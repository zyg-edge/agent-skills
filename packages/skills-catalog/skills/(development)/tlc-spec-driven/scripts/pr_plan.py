"""
pr_plan.py - the PRs of a tasks.md, read the same way by every script.

A feature is one stack of PRs, listed in the order they are built:

    - [ ] **PR2** Read the product data - EXT-01..03
      Needs: PR1; Lines: ~180; Ships with: PR3 - <why>
      Tasks: parse the product page; map the fields; store them

The IDs on the first line are the requirements that PR finishes; `none: <why>` stands there when it
finishes none. `Needs` are the lines between the PRs. A tasks.md written before 5.4 lists slices
(`**S1**`, or a `### S1:` heading with a `**Closes**:` field) and is read as it is.
"""

import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

ITEM_RE = re.compile(r"^-\s*\[([ xX])\]\s*\**\s*((?:PR|S)\d+)\b\**\s*(.*)$")
HEADING_RE = re.compile(r"^#{2,4}\s+(S\d+)\s*:", re.IGNORECASE)
CLOSES_RE = re.compile(r"^\*{0,2}closes\*{0,2}\s*:\s*(.*)$", re.IGNORECASE)
SIZE_LIMIT_RE = re.compile(r"^\**\s*PR size\s*\**\s*:\s*\**\D{0,12}(\d+)", re.IGNORECASE)
NONE_RE = re.compile(r"\bnone\s*[:–—-]\s*[^\s\[]", re.IGNORECASE)
ID_IN_TEXT_RE = re.compile(r"(?<![\w-])([A-Z][A-Z0-9]*)-(\d+)(?:\s*(?:\.\.|–|to)\s*(?:\1-)?(\d+))?")


def ids_in(text):
    """Requirement IDs named in `text`; `COUNT-04..06` and `COUNT-04..COUNT-06` name a range."""
    out = []
    for m in ID_IN_TEXT_RE.finditer(text):
        prefix, a, b = m.group(1), m.group(2), m.group(3)
        width = len(a)
        nums = range(int(a), int(b) + 1) if b and int(b) >= int(a) else [int(a)]
        out += [f"{prefix}-{n:0{width}d}" for n in nums]
    return out


def id_key(rid):
    """COUNT-4 and COUNT-04 are one requirement."""
    prefix, n = rid.rsplit("-", 1)
    return prefix, int(n)


def _named(field, text):
    m = re.search(r"\b" + field + r"\s*:\s*([^;]*)", text, re.IGNORECASE)
    return m.group(1).strip() if m else None


def read_plan(lines):
    """{id: {done, old, closes, none, needs, ships_with, size}} in the order of the file, outside code blocks.
    `needs` is None when the PR has no `Needs:`; `size` is None when it has no `Lines:`."""
    plan, current, in_fence = {}, None, False
    for ln in (x.strip() for x in lines):
        if ln.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        item, heading = ITEM_RE.match(ln), HEADING_RE.match(ln)
        if item or heading:
            pid = (item.group(2) if item else heading.group(1)).upper()
            title = item.group(3) if item else ""
            current = plan[pid] = {
                "done": bool(item and item.group(1) != " "), "old": pid.startswith("S"), "closes": ids_in(title),
                "none": bool(NONE_RE.search(title)), "needs": None, "ships_with": [], "size": None}
            continue
        if current is None:
            continue
        if re.match(r"^#{1,2}\s", ln):
            current = None
            continue
        closes = CLOSES_RE.match(ln)
        if closes:
            current["closes"] += ids_in(closes.group(1))
        needs, ships, size = _named("Needs", ln), _named("Ships with", ln), _named("Lines", ln)
        if needs is not None and current["needs"] is None:
            current["needs"] = re.findall(r"\bPR\d+\b", needs)
            if not current["needs"] and not re.match(r"(nothing|none)\b", needs, re.IGNORECASE):
                current["needs"] = None
        if ships is not None:
            current["ships_with"] = re.findall(r"\bPR\d+\b", ships)
        if size is not None and re.search(r"\d+", size):
            current["size"] = int(re.search(r"\d+", size).group())
    return plan


def size_limit(lines):
    """The number on the `**PR size**:` line, or None."""
    return next((int(m.group(1)) for m in (SIZE_LIMIT_RE.match(ln.strip()) for ln in lines) if m), None)


def check_plan(plan, limit):
    """(errors, warnings) for the lines between the PRs and their size. Old slices owe neither."""
    errors, warnings, seen, closers = [], [], [], {}
    new = {pid: pr for pid, pr in plan.items() if not pr["old"]}
    if new and limit is None:
        errors.append("no `**PR size**:` line - write the repo's limit in lines and where it says so, or 200 when it "
                      "names none")
    for pid, pr in new.items():
        if pr["needs"] is None:
            errors.append(f"{pid}: no `Needs:` - name the PRs it cannot work without, or `Needs: nothing`")
        for other in pr["needs"] or []:
            if other not in plan:
                errors.append(f"{pid}: needs {other}, which is not in the list")
            elif other not in seen:
                errors.append(f"{pid}: needs {other}, which does not come before it - put {other} first")
        for other in pr["ships_with"]:
            if other not in plan or other == pid:
                errors.append(f"{pid}: ships with {other}, which is not another PR of the list")
        if pr["size"] is None:
            errors.append(f"{pid}: no `Lines: ~<number>` - estimate it, so the limit and the longest line can be read")
        elif limit and pr["size"] > limit:
            warnings.append(f"{pid}: ~{pr['size']} lines is over the limit of {limit} - split it, or tell the user why not")
        for rid in pr["closes"]:
            first = closers.setdefault(id_key(rid), pid)
            if first != pid:
                errors.append(f"{pid}: {rid} is already on {first} - name a requirement only on the PR that finishes it")
        seen.append(pid)
    return errors, warnings


def longest_line(plan):
    """The chain of PRs that need each other with the most lines: the feature is not done before it is."""
    best = {}  # id -> (lines up to and with this PR, chain)
    for pid, pr in plan.items():
        before = max((best[n] for n in pr["needs"] or [] if n in best), key=lambda x: x[0], default=(0, []))
        best[pid] = (before[0] + (pr["size"] or 0), before[1] + [pid])
    return max(best.values(), key=lambda x: x[0], default=(0, []))


def goals(spec_lines):
    """[(story title, [requirement IDs])] of the spec's `## User Stories`, stories with no criterion left out."""
    out, inside, in_fence = [], False, False
    for ln in (x.strip() for x in spec_lines):
        if ln.startswith("```"):
            in_fence = not in_fence
        if in_fence:
            continue
        if re.match(r"^#{1,2}\s", ln):
            inside = re.match(r"^#{1,2}\s+User Stories\b", ln, re.IGNORECASE) is not None
        elif inside and re.match(r"^###\s", ln):
            out.append((ln.lstrip("# ").strip(), []))
        elif inside and out:
            m = re.match(r"^\d+\.\s+[*`]*([A-Z][A-Z0-9]*-\d+)\b", ln)
            if m:
                out[-1][1].append(m.group(1))
    return [(title, ids) for title, ids in out if ids]


def describe(plan, spec_lines):
    """What the script reads out of the plan, for the message that presents it. Empty for old slices."""
    if not plan or any(pr["old"] for pr in plan.values()):
        return []
    out = ["Lines between the PRs:"]
    for pid, pr in plan.items():
        needs = f"needs {', '.join(pr['needs'])}" if pr["needs"] else "needs nothing"
        ships = f", ships with {', '.join(pr['ships_with'])}" if pr["ships_with"] else ""
        out.append(f"  {pid} {needs}{ships}")
    total, chain = longest_line(plan)
    out.append(f"Longest line: {' -> '.join(chain)} (~{total} of ~{sum(pr['size'] or 0 for pr in plan.values())} lines)")
    closer = {id_key(rid): pid for pid, pr in plan.items() for rid in pr["closes"]}
    order = list(plan)
    for title, ids in goals(spec_lines):
        if all(id_key(r) in closer for r in ids):
            last = max((closer[id_key(r)] for r in ids), key=order.index)
            out.append(f"Checkpoint after {last}: {title}")
    return out
