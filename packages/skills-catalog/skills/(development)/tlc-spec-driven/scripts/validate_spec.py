#!/usr/bin/env python3
"""
validate_spec.py - deterministic closure-gate checks for a feature spec.md.

Turns the Requirement Closure Gate (Specify phase) into a checkable pass/fail
run BEFORE a spec is presented for confirmation, instead of trusting the model
to remember the checks. Pure standard library, zero dependencies. Operates only
on the spec.md markdown artifact - never on the target codebase - so it stays
stack-agnostic and tool-agnostic.

What it checks (heuristic markdown inspection, not a full parser):
  ERROR  - a required section is missing
  ERROR  - an acceptance criterion has no SHALL (not testable / not EARS-shaped)
  ERROR  - an Assumptions row has an empty "Chosen default" or "Rationale" cell
  ERROR  - an acceptance criterion does not start with its requirement ID, or two share an ID
  ERROR  - a capture under captures/ with no Sources line, non-binding with no quote of the user,
           not cited by a criterion, or not shown as an image (`![..](captures/..)`)
  ERROR  - a binding source and no `## Differences from the source`, or a row not confirmed under an
           active AD-NNN in .specs/STATE.md
  ERROR  - no `**Size**: <Small|Medium|Large|Complex> - <reason>` line, or one in another shape
  ERROR  - before the approval: no `## For you` as the first section, one of its four lines missing or empty,
           or `nothing` where the sections below hold an open question or a harm
  WARN   - `## For you` is longer than a reader takes in at a glance
  WARN   - the spec is longer than its size calls for (`## Answers` not counted)
  WARN   - an AC has SHALL but no recognizable EARS lead keyword
  WARN   - template placeholder rows are still present (spec not filled in)
  WARN   - open questions are not explicitly resolved
  ERROR  - an Assumptions row is Confirmed n while Open questions reads none, or after the approval
  ERROR  - a `## Answers` line with no quoted reply, or naming nothing that carries it
  ERROR  - an Assumptions row is Confirmed y while `## Answers` holds no quoted reply
  ERROR  - a Must never row citing no requirement ID the spec has; no rows and no `None - user: "<words>"`
  ERROR  - an External behavior row whose Verified by is not sandbox, test, production, doc, vendor
           support or assumed, or with no evidence; an `assumed` row with no `blocks` open question;
           no rows and no `None - <why>`

Usage:
  python3 <skill-dir>/scripts/validate_spec.py [target] [--root DIR] [--strict]

  Invoke from the skill directory that ships this script (not the project root).
  target    Path to a spec.md, a feature directory, or a project root.
            Omitted -> auto-detect the single feature under <root>/.specs/features/.
  --root    Project root that contains .specs/ (default: current dir).
  --strict  Treat warnings as errors.

Exit codes: 0 pass, 1 errors found (or warnings under --strict), 2 usage error.
"""

import argparse
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

from lean_config import APPROVED_RE, BINDING_RE, NOT_BINDING_RE, criterion_id
from pr_plan import makes_large

IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp", ".gif")
USER_QUOTE_RE = re.compile(r"\buser\b[^\"“]*[\"“][^\"”]{3,}[\"”]", re.IGNORECASE)
AD_ID_RE = re.compile(r"\bAD-\d{3,}\b")

REQUIRED_SECTIONS = [
    "Problem Statement",
    "Out of Scope",
    "Must never",
    "External behavior",
    "Assumptions & Open Questions",
    "Answers",
    "User Stories",
]

FOR_YOU = ["What changes", "You decide", "Picked for you", "Must never happen"]
FOR_YOU_WORDS = 200
NOTHING_RE = re.compile(r"^\W*(nothing|none)\b\s*([.!]?\W*$|[-\u2013\u2014:,;(])", re.IGNORECASE)
# Words a spec may hold before it is worth cutting. A judgement, not a measurement: tune it with real specs.
SPEC_WORDS = {"small": 1500, "medium": 1500, "large": 2500, "complex": 4000}

ID_RE = re.compile(r"^[A-Z][A-Z0-9]*-\d+$")
PLACEHOLDER_RE = re.compile(r"^\s*\[.+\]\s*$")
SIZE_LINE_RE = re.compile(r"^\**\s*Size\s*\**\s*:\s*\**\s*(.*)$", re.IGNORECASE)
SIZE_RE = re.compile(r"^(Small|Medium|Large|Complex)\s+[-\u2013\u2014]\s+(\S.*)$", re.IGNORECASE)
SIZE_SHAPE = "`**Size**: <Small|Medium|Large|Complex> - <reason>`"
STATUS_VALUES = {"pending", "in design", "in tasks", "implementing", "verified"}


def resolve_spec(target, root):
    """Return the path to a spec.md from a file, dir, or auto-detect."""
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            cand = os.path.join(target, "spec.md")
            if os.path.isfile(cand):
                return cand
            # maybe it's a project root
            return _autodetect(target)
        # Not a path: treat as a feature name under <root>/.specs/features/<name>/
        cand = os.path.join(root, ".specs", "features", target, "spec.md")
        if os.path.isfile(cand):
            return cand
        return None
    return _autodetect(root)


def _autodetect(root):
    base = os.path.join(root, ".specs", "features")
    if not os.path.isdir(base):
        return None
    features = [
        d for d in sorted(os.listdir(base))
        if os.path.isfile(os.path.join(base, d, "spec.md"))
    ]
    if len(features) == 1:
        return os.path.join(base, features[0], "spec.md")
    if len(features) == 0:
        return None
    # Ambiguous: signal the caller with the list.
    raise SystemExit(
        "validate_spec: multiple features found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f, "spec.md") for f in features)
    )


def split_row(line):
    cells = line.strip().strip("|").split("|")
    return [c.strip() for c in cells]


def is_separator(line):
    return bool(re.match(r"^\s*\|?[\s:|-]+\|?\s*$", line)) and "-" in line


def section_bounds(lines, name):
    """Return (start, end) line indices for a `## name` section body."""
    start = None
    for i, ln in enumerate(lines):
        if re.match(r"^#{1,3}\s+" + re.escape(name) + r"\s*$", ln.strip()):
            start = i + 1
            break
    if start is None:
        return None
    end = len(lines)
    for j in range(start, len(lines)):
        if re.match(r"^#{1,3}\s+\S", lines[j]):
            end = j
            break
    return (start, end)


def classify_ears(text):
    """Return (ok, note). ok requires a SHALL; note records the EARS pattern."""
    t = text.strip()
    low = t.lower()
    has_shall = bool(re.search(r"\bshall\b", low))
    if not has_shall:
        return (False, "no SHALL")
    kws = []
    if re.search(r"\bwhile\b", low):
        kws.append("WHILE")
    if re.search(r"\bwhen\b", low):
        kws.append("WHEN")
    if re.match(r"^\s*if\b", low) or re.search(r"\bif\b.*\bthen\b", low):
        kws.append("IF/THEN")
    if re.search(r"\bwhere\b", low):
        kws.append("WHERE")
    if len(kws) >= 2:
        return (True, "complex (" + "+".join(kws) + ")")
    if kws:
        pattern = {
            "WHILE": "state-driven",
            "WHEN": "event-driven",
            "IF/THEN": "unwanted-behavior",
            "WHERE": "optional-feature",
        }[kws[0]]
        return (True, pattern)
    if re.match(r"^\s*the\b", low):
        return (True, "ubiquitous")
    return (True, "warn: SHALL present but no EARS lead keyword")


def size_line(lines):
    """What the first `**Size**:` line outside code blocks says, or None when there is none."""
    in_fence = False
    for ln in lines:
        if ln.strip().startswith("```"):
            in_fence = not in_fence
            continue
        m = None if in_fence else SIZE_LINE_RE.match(ln.strip())
        if m:
            return m.group(1).strip()
    return None


def size_of(lines):
    """`large` for `**Size**: Large - <reason>`; None with no size line, or one in another shape."""
    size = SIZE_RE.match(size_line(lines) or "")
    return size.group(1).lower() if size else None


def check_size(lines):
    """The size decides which stops the user gets, so the spec names it and says why."""
    text = size_line(lines)
    if text is None:
        return [f"the spec names no size - write {SIZE_SHAPE} under the approval line"]
    size = SIZE_RE.match(text)
    if size and not re.match(r"^(\[.+\]|<.+>)$", size.group(2)):
        return []
    return [f"the size reads '{text[:40]}' - write {SIZE_SHAPE}"]


def is_approved(lines):
    return any(re.match(r"^\**\s*Approved\s*\**\s*:", ln.strip(), re.IGNORECASE)
               and re.search(r"\d{4}-\d{2}-\d{2}", ln) for ln in lines)


def count_words(lines):
    """Words a reader reads: a table's bars and rules, and list marks, are not words."""
    return sum(1 for w in " ".join(lines).split() if re.search(r"[^\W_]", w))


def says_something(text):
    """False for an empty text, a placeholder left in, or a stand-in such as TBD."""
    text = re.sub(r"\[[^\]]*\](?!\()|<[^>]*>|\b(?:TBD|TODO|n/a)\b", " ", text, flags=re.IGNORECASE)
    return bool(re.search(r"[^\W\d_]", text))


def still_to_decide(lines):
    """What the sections below leave to the user: an open question, or a row nobody confirmed."""
    b = section_bounds(lines, "Assumptions & Open Questions")
    if b is None:
        return False
    asked = re.sub(r"[*_]", "", " ".join(lines[i] for i in range(*b) if "open questions" in lines[i].lower()))
    rows = [c for c in table_rows(lines, b) if len(c) > 3]
    return bool(re.search(r"open questions[^:]*:\s*(?!none\b)\S", asked, re.IGNORECASE)) \
        or any(re.match(r"^\W*n(o)?\b", c[3], re.IGNORECASE) for c in rows)


def check_for_you(lines):
    """The block the user reads before approving. A spec approved without one is left as it is."""
    at = next((i for i, ln in enumerate(lines) if re.match(r"^##\s+For you\s*:?\s*$", ln, re.IGNORECASE)), None)
    approved = any(APPROVED_RE.match(ln.strip()) for ln in lines)
    if at is None:
        return ([] if approved else
                ["no `## For you` section - open the spec with the few lines the user has to read"]), []
    end = next((j for j in range(at + 1, len(lines)) if re.match(r"^#{1,3}\s+\S", lines[j])), len(lines))
    errors = []
    if any(re.match(r"^##\s+\S", ln) for ln in lines[:at]):
        errors.append("`## For you` is not the first section - the user reads it before anything else")
    # Each line starts with its bold label; what follows, up to the next label, belongs to it.
    said, label = {}, None
    for ln in lines[at + 1:end]:
        m = re.match(r"^\s*(?:[-*+]|\d+[.)])?\s*\*\*([^*]+?)\s*(?:\(\d+\))?\s*:?\*\*\s*:?\s*(.*)$", ln)
        name = next((x for x in FOR_YOU if m and x.lower() == m.group(1).strip().lower()), None)
        if name:
            label, ln = name, m.group(2)
        if label:
            said[label] = (said.get(label, "") + " " + ln.strip()).strip()
    for name in FOR_YOU:
        if not says_something(said.get(name, "")):
            errors.append(f"`## For you` has no `**{name}**:` line, or an empty one - write `nothing` when there is nothing")
    if not approved:
        b = section_bounds(lines, "Must never")
        for name, open_below, where in (
                ("You decide", still_to_decide(lines), "a question is still open under Assumptions & Open Questions"),
                ("Must never happen", bool(b and table_rows(lines, b)), "`## Must never` has rows")):
            if open_below and NOTHING_RE.match(said.get(name, "")):
                errors.append(f"`## For you` says nothing under {name}, and {where} - the user reads this block, so say it here")
    words = count_words(lines[at + 1:end])
    return errors, ([f"`## For you` is {words} words, over {FOR_YOU_WORDS} - keep what the user has to know or decide, "
                     "and leave the detail to the sections below"] if words > FOR_YOU_WORDS else [])


def check_length(lines):
    """A long spec is approved unread. The user's own words, in `## Answers`, are never cut, so they do not count."""
    limit = SPEC_WORDS.get(size_of(lines))
    b = section_bounds(lines, "Answers")
    words = count_words(lines[:b[0]] + lines[b[1]:] if b else lines)
    if not limit or words <= limit:
        return []
    return [f"the spec is {words} words without `## Answers`, over {limit} for {size_of(lines).capitalize()} - cut what is "
            "said twice, what design.md will say and what no test needs; never a criterion or a rule to fit"]


def owed_files(fdir, names):
    """An error for each of `names` that a Large or Complex feature owes the user and has not written, or
    for a size that is missing or that nobody can read. Each stop hangs on its file, so a file never
    written would skip its stop in silence. A Small feature has neither spec.md nor tasks.md and owes
    nothing. The plan's own count has the last word on whether a feature is Large."""
    spec, tasks = os.path.join(fdir, "spec.md"), os.path.join(fdir, "tasks.md")
    if not os.path.isfile(spec):
        return ["there is a tasks.md and no spec.md - the spec says the size and holds the requirements; write it and "
                "stop for the user's approval"] if os.path.isfile(tasks) else []
    with open(spec, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    if check_size(lines):
        return [f"spec.md: {e}" for e in check_size(lines)]
    size = size_of(lines)
    if size not in ("large", "complex"):
        large = None
        if os.path.isfile(tasks):
            with open(tasks, encoding="utf-8", errors="replace") as f:
                large = makes_large(f.read().splitlines())
        return [f"{large} make this feature Large, and spec.md says {size.capitalize()} - tell the user, change the "
                f"`**Size**:` line, and get the design approved"] if large else []
    return [f"spec.md says the size is {size.capitalize()} and there is no {name} - write it and stop for the user's "
            f"approval; when the feature turned out smaller, ask the user before you change the size"
            for name in names if not os.path.isfile(os.path.join(fdir, name))]


def check(spec_path):
    with open(spec_path, "r", encoding="utf-8") as f:
        text = f.read()
    lines = text.splitlines()
    errors, warnings = [], []

    # 1. Required sections.
    for name in REQUIRED_SECTIONS:
        if section_bounds(lines, name) is None:
            errors.append(f"missing required section: ## {name}")
    errors += check_size(lines)
    missing, long = check_for_you(lines)
    errors += missing
    warnings += long + check_length(lines)

    # 2. Acceptance criteria are EARS-shaped (have a SHALL) and each starts with its own ID.
    in_ac = False
    seen_ids = set()
    for i, ln in enumerate(lines, start=1):
        stripped = ln.strip()
        if re.match(r"^\*{0,2}Acceptance Criteria\b", stripped):
            in_ac = True
            continue
        if in_ac:
            m = re.match(r"^\s*\d+\.\s+(.*)$", ln)
            if m:
                item = m.group(1).strip()
                if PLACEHOLDER_RE.match(item):
                    continue  # untouched template row
                rid = criterion_id(item)
                if not rid:
                    errors.append(f"L{i}: acceptance criterion does not start with its requirement ID "
                                  f"(`**AUTH-01** WHEN ...`) - tasks, tests and proofs name it: {item[:60]}")
                elif rid in seen_ids:
                    errors.append(f"L{i}: requirement ID {rid} is used by two criteria")
                else:
                    seen_ids.add(rid)
                if rid:
                    item = re.sub(r"^[*`\s]*" + re.escape(rid) + r"\b[*`]*\s*[-:\u2013\u2014]?\s*", "", item)
                ok, note = classify_ears(item)
                if not ok:
                    errors.append(f"L{i}: acceptance criterion has no SHALL (not testable): {item[:70]}")
                elif note.startswith("warn"):
                    warnings.append(f"L{i}: AC has SHALL but no EARS keyword (WHEN/WHILE/WHERE/IF or ubiquitous 'The … shall'): {item[:60]}")
            elif re.match(r"^#{1,3}\s", ln) or stripped.startswith("**") or stripped.startswith("---"):
                in_ac = False

    # 3. Assumptions table cells filled.
    b = section_bounds(lines, "Assumptions & Open Questions")
    if b:
        rows = [lines[i] for i in range(*b) if lines[i].strip().startswith("|")]
        data = [r for r in rows if not is_separator(r)]
        # drop the header row (first table row)
        if data:
            data = data[1:]
        template_seen = False
        for r in data:
            cells = split_row(r)
            if len(cells) < 3:
                continue
            assumption, chosen, rationale = cells[0], cells[1], cells[2]
            if PLACEHOLDER_RE.match(assumption) and PLACEHOLDER_RE.match(chosen):
                template_seen = True
                continue
            if not chosen or PLACEHOLDER_RE.match(chosen):
                errors.append(f"assumption '{assumption[:40]}' has empty 'Chosen default'")
            if not rationale or PLACEHOLDER_RE.match(rationale):
                errors.append(f"assumption '{assumption[:40]}' has empty 'Rationale'")
        if template_seen:
            warnings.append("Assumptions table still contains template placeholder rows")
        # open questions line
        oq = [lines[i] for i in range(*b) if "open questions" in lines[i].lower()]
        oq_clean = re.sub(r"[*_]", "", " ".join(oq)).lower()
        if not oq:
            warnings.append("no 'Open questions:' line in Assumptions section")
        elif not re.search(r"open questions.*:\s*none", oq_clean):
            warnings.append("open questions do not read as resolved ('Open questions: none')")
        # An n row is a question not yet asked; none survives the approval.
        approved = is_approved(lines)
        for r in data:
            cells = split_row(r)
            if len(cells) < 4 or not cells[0] or PLACEHOLDER_RE.match(cells[0]):
                continue
            if re.match(r"^\W*n(o)?\b", cells[3], re.IGNORECASE):
                if approved:
                    errors.append(f"assumption '{cells[0][:40]}' is still Confirmed n after the approval - it was never asked")
                elif oq and re.search(r"open questions.*:\s*none", oq_clean):
                    errors.append(f"assumption '{cells[0][:40]}' is Confirmed n but Open questions reads none - name it there and ask it")

    # Answers: each reply quoted, and each pointing at what carries it.
    b = section_bounds(lines, "Answers")
    if b:
        for ln in (lines[i].strip() for i in range(*b)):
            if not ln.startswith("-") or re.match(r"^-{3,}$|^-\s*none\b", ln, re.IGNORECASE):
                continue
            if not re.search(r'["\u201c].+["\u201d]', ln):
                errors.append(f"## Answers line has no quoted reply: {ln[:80]}")
            elif not re.search(r"criteri|AC\s*\d|\b[A-Z][A-Z0-9]*-\d+\b|Assumptions|Out of scope", ln, re.IGNORECASE):
                errors.append(f"## Answers line names nothing that carries it (criteria, requirement ID, AD-NNN, Assumptions, Out of scope): {ln[:80]}")

    # A y says a human confirmed it, so some quoted reply has to stand behind it.
    ab = section_bounds(lines, "Assumptions & Open Questions") or section_bounds(lines, "Assumptions")
    qb = section_bounds(lines, "Answers")
    quoted = qb and any(lines[i].strip().startswith("-") and re.search(r'["\u201c].+["\u201d]', lines[i])
                        for i in range(*qb))
    if ab and not quoted:
        for i in range(*ab):
            cells = split_row(lines[i]) if lines[i].strip().startswith("|") else []
            if len(cells) >= 4 and cells[0] and not PLACEHOLDER_RE.match(cells[0]) \
                    and re.match(r"^\W*y(es)?\b", cells[3], re.IGNORECASE):
                errors.append(f"assumption '{cells[0][:40]}' is Confirmed y and ## Answers quotes no reply - "
                              f"y means the user said so: ask it (n) and quote the answer, or the delegation")

    # 4. Requirement traceability IDs (a spec written before 4.8 may still carry the table).
    b = section_bounds(lines, "Requirement Traceability")
    if b:
        rows = [lines[i] for i in range(*b) if lines[i].strip().startswith("|")]
        data = [r for r in rows if not is_separator(r)]
        if data:
            data = data[1:]
        template_seen = False
        real_ids = 0
        for r in data:
            cells = split_row(r)
            if not cells:
                continue
            rid = cells[0]
            if PLACEHOLDER_RE.match(rid) or "[" in rid:
                template_seen = True
                continue
            if not rid:
                continue
            if not ID_RE.match(rid):
                errors.append(f"malformed requirement ID: '{rid}' (expected e.g. AUTH-01)")
            else:
                real_ids += 1
        if template_seen and real_ids == 0:
            warnings.append("Requirement Traceability has only template rows (no real IDs yet)")

    errors += check_must_never(lines, seen_ids)
    errors += check_external(lines)
    errors += check_sources(lines, spec_path)
    return errors, warnings


NONE_RE = re.compile(r"^\W*none\b", re.IGNORECASE)
VERIFIED_RE = re.compile(r"^\W*(sandbox|test|production|doc|vendor support|assumed)\b", re.IGNORECASE)
CITED_ID_RE = re.compile(r"\b([A-Z][A-Z0-9]*-\d+)\b")


def table_rows(lines, bounds):
    """The data rows of the first table in a section, header and separator dropped, template rows out."""
    rows = [lines[i] for i in range(*bounds) if lines[i].strip().startswith("|")]
    data = [r for r in rows if not is_separator(r)][1:]
    return [split_row(r) for r in data if split_row(r) and split_row(r)[0]
            and not PLACEHOLDER_RE.match(split_row(r)[0])
            and not (len(split_row(r)) > 1 and PLACEHOLDER_RE.match(split_row(r)[1]))]


def check_must_never(lines, spec_ids):
    """A harm the spec promises never to cause is held by a test that fails if it happens; the design
    names the mechanism. A row with no criterion is a hope."""
    b = section_bounds(lines, "Must never")
    if b is None:
        return []
    rows = table_rows(lines, b)
    if not rows:
        body = [lines[i].strip() for i in range(*b) if lines[i].strip()]
        if not any(NONE_RE.search(x.lstrip("<*_ ")) and USER_QUOTE_RE.search(x) for x in body):
            return ["Must never has no rows - ask the user what must never happen; `None - user: \"<their words>\"` "
                    "only when they said nothing can"]
        return []
    errors = []
    known = {r.rsplit("-", 1)[0] + "-" + str(int(r.rsplit("-", 1)[1])) for r in spec_ids}
    for cells in rows:
        harm = (cells[1] if len(cells) > 2 else cells[0])[:40]
        cited = CITED_ID_RE.findall(" ".join(cells[1:]))
        cited = [c for c in cited if not re.match(r"^AD-", c)]
        if not cited:
            errors.append(f"Must never '{harm}': cites no requirement ID - name the criterion whose test fails if it happens")
        elif known and not any(c.rsplit("-", 1)[0] + "-" + str(int(c.rsplit("-", 1)[1])) in known for c in cited):
            errors.append(f"Must never '{harm}': cites {', '.join(cited)}, which no criterion starts with")
    return errors


def check_external(lines):
    """Each third-party behaviour the spec rests on says how it is known. An assumed one is settled
    before approval: a spike turns it into `sandbox`, or a `blocks` question holds the spec."""
    b = section_bounds(lines, "External behavior") or section_bounds(lines, "External behaviour")
    if b is None:
        return []
    rows = table_rows(lines, b)
    if not rows:
        body = [lines[i].strip() for i in range(*b) if lines[i].strip()]
        if not any(NONE_RE.search(x.lstrip("<*_ ")) for x in body):
            return ["External behavior has no rows and does not state `None - <why no third party is touched>`"]
        return []
    errors, assumed = [], []
    for cells in rows:
        behavior = cells[0][:40]
        verified = cells[1] if len(cells) > 1 else ""
        evidence = cells[2] if len(cells) > 2 else ""
        if not VERIFIED_RE.match(verified):
            errors.append(f"External behavior '{behavior}': Verified by is '{verified[:20]}' - write sandbox, test, "
                          "production, doc, vendor support or assumed")
            continue
        if not evidence or PLACEHOLDER_RE.match(evidence):
            errors.append(f"External behavior '{behavior}': no evidence - the date and what ran, the link, the quote, "
                          "or for assumed the `blocks` question")
        if verified.strip().lower().startswith("assumed"):
            assumed.append(behavior)
    if assumed:
        ab = section_bounds(lines, "Assumptions & Open Questions") or section_bounds(lines, "Assumptions")
        oq = " ".join(lines[i] for i in range(*ab)) if ab else ""
        oq = oq[oq.lower().find("open questions"):] if "open questions" in oq.lower() else ""
        if not re.search(r"\bblocks\b", oq, re.IGNORECASE):
            errors += [f"External behavior '{x}' is assumed and no open question is marked `blocks` - run a spike "
                       "and write what it showed, or ask it as a `blocks` question" for x in assumed]
    return errors


def _body(lines, name):
    """A `## name` section with its `###` subsections, up to the next `#` or `##` heading."""
    out, inside = [], False
    for ln in lines:
        s = ln.strip()
        if re.match(r"^#{1,2}\s+\S", s):
            inside = re.match(r"^#{1,2}\s+" + re.escape(name) + r"\s*$", s) is not None
            continue
        if inside:
            out.append(s)
    return out


def _active_decisions(spec_path):
    """AD ids marked active in .specs/STATE.md (the project root is the folder holding .specs/)."""
    cur = os.path.dirname(os.path.abspath(spec_path))
    while True:
        state = os.path.join(cur, ".specs", "STATE.md")
        if os.path.isfile(state):
            with open(state, encoding="utf-8") as f:
                return {m.group(0) for ln in f if "active" in ln.lower() for m in AD_ID_RE.finditer(ln)}
        parent = os.path.dirname(cur)
        if parent == cur:
            return set()
        cur = parent


def check_sources(lines, spec_path):
    """A capture that comes with the request binds; it is non-binding only on the user's quoted word.
    With a binding source, every capture is cited by a criterion and shown in the spec, and every
    departure from it is in `## Differences from the source`, approved under an active AD-NNN."""
    errors = []
    cdir = os.path.join(os.path.dirname(os.path.abspath(spec_path)), "captures")
    images = sorted(f for f in os.listdir(cdir) if f.lower().endswith(IMAGE_EXT) and ".running." not in f) \
        if os.path.isdir(cdir) else []
    sources = _body(lines, "Sources")
    binding = any(BINDING_RE.search(x) and not NOT_BINDING_RE.search(x) for x in sources)
    if images and section_bounds(lines, "Sources") is None:
        errors.append("captures/ holds the design but there is no `## Sources` section - one line per capture, "
                      "`![<name>](captures/<file>) - binding - <what it draws>`")
    stories = "\n".join(_body(lines, "User Stories"))
    shown = "\n".join(x for x in lines if "![" in x)
    for f in images:
        cited = [x for x in sources if f in x]
        bound = any(BINDING_RE.search(x) and not NOT_BINDING_RE.search(x) for x in cited)
        if sources and not cited:
            errors.append(f"Sources: the capture `{f}` has no line - a capture that comes with the request binds")
        elif cited and not bound and not all(USER_QUOTE_RE.search(x) for x in cited):
            errors.append(f"Sources: `{f}` is not binding and no line quotes the user calling it inspiration - "
                          "write `non-binding - user: \"<their words>\"` only when they said so")
        if binding and f.split(".")[0] not in stories:
            errors.append(f"no acceptance criterion cites the capture `{f}` - each screen's criterion names its "
                          "capture file, or the builder never aims at the picture")
        if f not in shown:
            errors.append(f"the capture `{f}` is not shown in the spec - put `![<name>](captures/{f})` on its "
                          "Sources line so whoever approves sees the screen")
    if binding:
        b = section_bounds(lines, "Differences from the source")
        if b is None:
            errors.append("a source binds but there is no `## Differences from the source` section - list every way "
                          "the product departs from it, or `None - the product matches the source`")
        else:
            active = _active_decisions(spec_path)
            rows = [lines[i] for i in range(*b) if lines[i].strip().startswith("|") and not is_separator(lines[i])][1:]
            for r in rows:
                cells = split_row(r)
                if not cells or not cells[0] or PLACEHOLDER_RE.match(cells[0]):
                    continue
                confirmed = cells[-1]
                if not re.match(r"^\W*y(es)?\b", confirmed, re.IGNORECASE):
                    errors.append(f"Differences '{cells[0][:40]}': Confirmed is '{confirmed[:20]}' - departing from a "
                                  "binding source is the user's call; ask it")
                elif not any(m in active for m in AD_ID_RE.findall(confirmed)):
                    errors.append(f"Differences '{cells[0][:40]}': cites no active AD-NNN in .specs/STATE.md - the "
                                  "decision holds the question and the answer")
    return errors


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows writes a pipe in the ANSI code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="validate_spec.py", description="Closure-gate checks for a feature spec.md.")
    p.add_argument("target", nargs="?", default=None)
    p.add_argument("--root", default=".")
    p.add_argument("--strict", action="store_true")
    args = p.parse_args(argv)

    spec = resolve_spec(args.target, args.root)
    if not spec:
        print("validate_spec: could not locate a spec.md. Pass a path or run from the project root.", file=sys.stderr)
        return 2

    errors, warnings = check(spec)
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    fail = errors or (warnings and args.strict)
    print(f"\nvalidate_spec: {len(errors)} error(s), {len(warnings)} warning(s) in {spec}")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
