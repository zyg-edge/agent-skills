#!/usr/bin/env python3
"""
validate_tasks.py - deterministic pre-approval checks for a feature tasks.md.

Checks the queues and their PRs, the checks and the build line BEFORE the
tasks are presented for approval. Pure standard library, zero dependencies. Operates only on the tasks.md
markdown artifact, so it is stack-agnostic and tool-agnostic.

What it checks (heuristic markdown inspection, not a full parser):
  ERROR  - a required section is missing
  ERROR  - a PR names no requirement ID and no `none: <why>`, or an ID the spec does not define
  ERROR  - a requirement of spec.md that no PR closes, or that two PRs close
  ERROR  - no `**Split agreed**:` line in the user's words, or no `**PR size**:` line
  ERROR  - more than three PRs, or slices, in a feature whose spec.md does not say Large or Complex
  ERROR  - a tasks.md with no spec.md
  ERROR  - a line of `## PRs` the script cannot read, or a queue or PR outside that section
  ERROR  - a PR or a queue listed twice
  ERROR  - a queue that waits for anything but a base, a base that waits for anything, or one no queue needs
  ERROR  - a PR under no queue, or with no `Service:` or `Lines:`
  ERROR  - slices with none checked off yet and no `**Split agreed**:` line
  ERROR  - a line of design.md `## What Changes` the script cannot read, or tables that contradict each other
  WARN   - with two queues or more, a `Run` or `PR gate` command that seems to name a test file
  WARN   - a PR over the `**PR size**:` limit, or one that changes more than one service
  ERROR  - a spec `## Must never` row with no mechanism row in design.md `## Must never`
  ERROR  - a design.md read by nobody cold: no `**Reviewed**:` line, a reviewer still `dispatched`, no
           review.md, a review.md not written by an independent sub-agent, or a finding in it left open,
           contested with no file the reviewer could read, or escalated with no user's words
  WARN   - `**Reviewed**: not run - <why>` (a degraded gate)
  ERROR  - no `PR gate:` line, no `Run <name>:` line, or no `Build:` line
  ERROR  - in the optional `## Checks`: a check with no `Proof:`, or a `run <name>` proof with no
           `Run <name>:` line or no expected line after `|`
  ERROR  - with --execute: spec.md still holds a Confirmed n assumption after its approval
  ERROR  - design.md has no `**Approved**: <date> - user: "<their words>"`; with --execute, spec.md and tasks.md too
  ERROR  - spec.md says `**Size**: Large` or `Complex` and there is no design.md; with --execute, no tasks.md either
  ERROR  - spec.md has no `**Size**:` line, or one this script cannot read, which could hide a Large feature
  ERROR  - with --execute and no tasks.md: spec.md has no `**Build**:` line
  ERROR  - with --execute, when nothing else failed: a `Build:` command is red before the first PR

Usage:
  python3 <skill-dir>/scripts/validate_tasks.py [target] [--root DIR] [--strict] [--execute]

  Invoke from the skill directory that ships this script (not the project root).
  target    Path to a tasks.md, a feature directory, or a project root.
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

from design_map import LOOSE_SECTION_RE, notes, read_design
from lean_config import BINDING_RE, NOT_BINDING_RE, RUN_PROOF_RE, _section, read_runs, requirement_ids, unapproved
from pr_plan import check_plan, describe, id_key, owes_reason, problems, read_plan, read_queues
from validate_spec import check as check_spec, owed_files

CHECK_RE = re.compile(r"^\**\s*(C\d+)\s*\**\s*[-–—:]\s*(.+)$")
PROOF_RE = re.compile(r"^\**\s*Proof\s*\**\s*:\s*(.+)$", re.IGNORECASE)
BUILD_RE = re.compile(r"^\**\s*Build\s*\**\s*:\s*(.+)$", re.IGNORECASE)
PR_GATE_RE = re.compile(r"^\**\s*(?:PR|Slice) gate\s*\**\s*:\s*(.+)$", re.IGNORECASE)


def resolve_tasks(target, root):
    if target:
        if os.path.isfile(target):
            return target
        if os.path.isdir(target):
            cand = os.path.join(target, "tasks.md")
            if os.path.isfile(cand):
                return cand
            found = _autodetect(target)
            if found:
                return found
            # a folder of the project may only share the feature's name
        # Not a path to a tasks.md: treat as a feature name under <root>/.specs/features/<name>/
        cand = os.path.join(root, ".specs", "features", target, "tasks.md")
        if os.path.isfile(cand):
            return cand
        return None
    return _autodetect(root)


def _autodetect(root):
    base = os.path.join(root, ".specs", "features")
    if not os.path.isdir(base):
        return None
    features = [d for d in sorted(os.listdir(base)) if os.path.isfile(os.path.join(base, d, "tasks.md"))]
    if len(features) == 1:
        return os.path.join(base, features[0], "tasks.md")
    if len(features) == 0:
        return None
    raise SystemExit(
        "validate_tasks: multiple features found; pass one explicitly:\n  "
        + "\n  ".join(os.path.join(base, f, "tasks.md") for f in features)
    )


def resolve_feature(target, root):
    """The folder of a feature whose Tasks phase was skipped (spec.md or design.md, no tasks.md), or None."""
    def planned(d):
        return any(os.path.isfile(os.path.join(d, name)) for name in ("design.md", "spec.md"))
    if target:
        for d in (target, os.path.join(root, ".specs", "features", target)):
            if planned(d):
                return d
        if not os.path.isdir(target):
            return None
        root = target
    base = os.path.join(root, ".specs", "features")
    if not os.path.isdir(base):
        return None
    found = [os.path.join(base, d) for d in sorted(os.listdir(base)) if planned(os.path.join(base, d))]
    if len(found) > 1:
        raise SystemExit("validate_tasks: multiple features found; pass one explicitly:\n  " + "\n  ".join(found))
    return found[0] if found else None


def section_present(lines, name):
    return any(re.match(r"^#{1,4}\s+" + re.escape(name) + r"\b", ln.strip()) for ln in lines)


def check_proofs_owed(lines):
    """The checks the build is held to, each with the proof that settles it, the `Run` groups those
    proofs read, and the build commands: check_proofs.py and the completion gate read exactly these."""
    errors, warnings = [], []
    stripped = [ln.strip() for ln in lines]
    checks, current = [], None
    for ln in stripped:
        m = CHECK_RE.match(ln)
        if m:
            current = [m.group(1), []]
            checks.append(current)
        elif current and PROOF_RE.match(ln):
            current[1].append(PROOF_RE.match(ln).group(1).strip().strip("`").strip())
    runs, read = read_runs(stripped), set()
    if not runs:
        errors.append("no `Run <name>: <command>` line - name the command that runs this feature's tests and prints "
                      "each test's name; check_proofs.py proves each requirement by a passing test that names its ID")
    for cid, proofs in checks:
        if not proofs:
            errors.append(f"{cid}: no `Proof:` line - name the test command whose filter selects the test that settles it")
        for text in proofs:
            rm = RUN_PROOF_RE.match(text) or re.match(r"^run\s+([\w-]+)\s*$", text, re.IGNORECASE)
            if not rm or (rm.re is not RUN_PROOF_RE and rm.group(1) not in runs):
                continue
            read.add(rm.group(1))
            if rm.group(1) not in runs:
                errors.append(f"{cid}: proof reads `run {rm.group(1)}` and no `Run {rm.group(1)}: <command>` line defines it")
            if rm.re is not RUN_PROOF_RE or not rm.group(2).strip("`").strip():
                errors.append(f"{cid}: `run {rm.group(1)}` names no line after `|` - write the line the run prints "
                              f"when this test passes, pass marker included")
    if not any(PR_GATE_RE.match(ln) for ln in stripped):
        errors.append("no `PR gate:` line - name the command that runs this feature's tests after each PR")
    if not any(BUILD_RE.match(ln) for ln in stripped):
        errors.append("no `Build:` line - name the repo's build, type check, lint and whole test suite commands, `;`-separated "
                      "(or `Build: none - <why>`); check_proofs.py runs them")
    return errors, warnings


def check(tasks_path):
    with open(tasks_path, "r", encoding="utf-8") as f:
        lines = f.read().splitlines()
    errors, warnings = [], []

    # A tasks.md written before 5.4 lists its work under `## Slices`.
    if not (section_present(lines, "PRs") or section_present(lines, "Slices")):
        errors.append("missing required section: ## PRs")

    owed_errors, owed_warnings = check_proofs_owed(lines)
    errors += owed_errors
    warnings += owed_warnings

    plan = read_plan(lines)
    if not plan:
        errors += problems(lines)
        errors.append("no PRs (`- [ ] **PR1** ...`) parsed - a tasks.md with no PR closes no requirement")
        return errors, warnings
    spec = os.path.join(os.path.dirname(os.path.abspath(tasks_path)), "spec.md")
    spec_ids = []
    if os.path.isfile(spec):
        with open(spec, encoding="utf-8", errors="replace") as f:
            spec_lines = f.read().splitlines()
        spec_ids = requirement_ids([ln.strip() for ln in spec_lines])
    known = {id_key(r) for r in spec_ids}
    closed = set()
    for pid, pr in plan.items():
        if owes_reason(pr) or (pr["old"] and not pr["closes"]):
            errors.append(f"{pid}: names no requirement ID - write the IDs it closes on its line"
                          + ("" if pr["old"] else ", or `none: <why it is there>`"))
        for rid in pr["closes"]:
            if known and id_key(rid) not in known:
                errors.append(f"{pid}: closes {rid}, which no criterion of spec.md starts with")
        closed.update(id_key(r) for r in pr["closes"])
    plan_errors, plan_warnings = check_plan(lines)
    errors += plan_errors
    warnings += plan_warnings
    warnings += named_test_files(lines)
    errors += must_never_mechanisms(os.path.dirname(os.path.abspath(tasks_path)))
    for rid in spec_ids:
        if id_key(rid) not in closed:
            errors.append(f"{rid}: no PR closes it - name it on the PR that finishes it")

    return errors, warnings


TEST_FILE_RE = re.compile(r"[\w./-]*(?:[\w-]+\.(?:test|spec|e2e)\.\w+|\btest_\w+\.\w+|\w+_(?:test|spec)\.\w+)")


def named_test_files(lines):
    """With queues in parallel, a branch does not hold the test files of the others, so a `Run` or `PR gate`
    command that names a file fails there. A name is only a hint, so this warns."""
    if sum(1 for q in read_queues(lines) if q.startswith("Queue")) < 2:
        return []
    stripped = [ln.strip() for ln in lines]
    commands = [(f"Run {name}", cmd) for name, cmd in read_runs(stripped).items()]
    commands += [("PR gate", m.group(1)) for m in map(PR_GATE_RE.match, stripped) if m]
    return [f"`{name}` seems to name the test file `{TEST_FILE_RE.search(cmd).group()}`; if it is one, the branches of the other "
            f"queues do not have it - select the tests by folder, pattern or tag" for name, cmd in commands if TEST_FILE_RE.search(cmd)]


def _rows(path, heading):
    """{row id: rest of the row} for `N<n>` rows of the table under `## <heading>` in a file."""
    if not os.path.isfile(path):
        return None
    out, inside = {}, False
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            st = ln.strip()
            if re.match(r"^#{1,3}\s", st):
                inside = re.match(r"^#{1,3}\s+" + re.escape(heading) + r"\b", st, re.IGNORECASE) is not None
                continue
            m = re.match(r"^\|\s*\**(N\d+)\**\s*\|(.*)$", st) if inside else None
            if m:
                out[m.group(1).upper()] = m.group(2).strip().strip("|").strip()
    return out


def must_never_mechanisms(fdir):
    """Each harm the spec promises never to cause needs the mechanism that prevents it, in design.md.
    Without a design, nothing is checked here."""
    harms = _rows(os.path.join(fdir, "spec.md"), "Must never") or {}
    design = _rows(os.path.join(fdir, "design.md"), "Must never")
    if design is None or not harms:
        return []
    errors = []
    for n in harms:
        mech = design.get(n, "")
        if not mech or re.match(r"^\[.*\]$", mech):
            errors.append(f"Must never {n}: design.md names no mechanism - the guard, constraint or decision that "
                          f"prevents it, or ask the user")
    return errors


RESOLUTION_RE = re.compile(r"^(fixed|contested|escalated)\b\s*[-:\u2013\u2014]?\s*(.*)$", re.IGNORECASE)
USER_QUOTE_RE = re.compile(r'user\s*:\s*["\u201c][^"\u201d]{2,}["\u201d]', re.IGNORECASE)
EVIDENCE_RE = re.compile(r"[\w./-]+\.\w+(:\d+|\s*[#>]|\s+`?##?\s)|[\w./-]+\.\w+:\d+|\.md\b")


def _field(lines, name):
    for ln in lines:
        m = re.match(r"^\**\s*" + re.escape(name) + r"\s*\**\s*:\s*\**\s*(.+?)\s*$", ln.strip(), re.IGNORECASE)
        if m:
            return m.group(1).strip("* `")
    return None


def screen_led(fdir):
    """A spec whose `## Sources` binds a capture is held by the screens sub-agent; the cold plan
    review is skipped there (on screens it cost +30% for no measured gain)."""
    spec = os.path.join(fdir, "spec.md")
    if not os.path.isfile(spec):
        return False
    with open(spec, encoding="utf-8", errors="replace") as f:
        sources = _section(f.read().splitlines(), "Sources")
    return any(BINDING_RE.search(x) and not NOT_BINDING_RE.search(x) for x in sources)


def check_review(fdir):
    """A design is read cold, once, by a fresh sub-agent before Tasks (references/review.md).
    Without a design.md nothing is checked. When a capture binds the screen, or the review did not
    run, no review is owed; a finding that stands open in review.md still stops the tasks."""
    errors, warnings = [], []
    design = os.path.join(fdir, "design.md")
    path = os.path.join(fdir, "review.md")
    if not os.path.isfile(design):
        return errors, warnings
    if screen_led(fdir):
        return check_findings(path, owed=False), warnings
    with open(design, encoding="utf-8", errors="replace") as f:
        mark = _field(f.read().splitlines(), "Reviewed")
    if not mark:
        errors.append("design.md has no `**Reviewed**:` line - a fresh sub-agent reads the plan cold before Tasks "
                      "(references/review.md)")
        return errors, warnings
    low = mark.lower()
    if low.startswith("not run"):
        if not re.match(r"^not run\s*[-:\u2013\u2014]\s*\S", low):
            errors.append("`**Reviewed**: not run` names no reason - write what failed")
        else:
            warnings.append(f"design.md: the plan review did not run ({mark}) - a degraded gate")
        return errors + check_findings(path, owed=False), warnings
    if low.startswith("dispatched"):
        errors.append("design.md says the plan reviewer is `dispatched` - wait for review.md, resolve every "
                      "finding, then write `**Reviewed**: review.md`")
        return errors, warnings
    if not os.path.isfile(path):
        errors.append(f"design.md says `**Reviewed**: {mark}` and there is no review.md beside it")
        return errors, warnings
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    who = (_field(lines, "Reviewer") or "").lower()
    if "independent" not in who and "sub-agent" not in who:
        errors.append("review.md: `**Reviewer**:` is not an independent sub-agent - a read in the author's context "
                      "is `**Reviewed**: not run - <why>`, never a review")
    return errors + check_findings(path), warnings


def check_design(fdir):
    """The tables of `## What Changes` have to say what the page shows. A design from before the tables only warns."""
    path = os.path.join(fdir, "design.md")
    if not os.path.isfile(path):
        return [], []
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        text = f.read()
    design, errors = read_design(text)
    if design is None:
        shows = any(LOOSE_SECTION_RE.match(ln.strip()) for ln in text.splitlines())
        return [], ["design.md: `## What Changes` has no table of parts, so there is no page to draw (references/design.md step 2)"
                    ] if shows else []
    return errors, [] if errors else notes(design)


def check_findings(path, owed=True):
    """Each finding of review.md with no resolution, or with one that settles nothing. Without a review
    `owed`, a file that is missing or holds no table is no error."""
    errors = []
    if not os.path.isfile(path):
        return errors
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    inside, header, rows, none = False, None, [], False
    for ln in lines:
        st = ln.strip()
        if re.match(r"^#{1,3}\s", st):
            inside = re.match(r"^#{1,3}\s+Findings\b", st, re.IGNORECASE) is not None
            continue
        if not inside:
            continue
        if st.lower().startswith("none"):
            none = True
        if st.startswith("|"):
            cells = [c.strip() for c in st.strip("|").split("|")]
            if header is None:
                header = [c.lower() for c in cells]
            elif not re.match(r"^[\s:|-]+$", st):
                rows.append(cells)
    if header is None:
        if owed and not none:
            errors.append("review.md: no findings table under `## Findings`, and no `None - <what was probed>`")
        return errors
    col = {k: next((i for i, h in enumerate(header) if h.startswith(k)), None) for k in ("severity", "resolution", "evidence")}
    if col["resolution"] is None:
        errors.append("review.md: the findings table has no `Resolution` column")
        return errors
    for r in rows:
        fid = r[0] if r else "?"
        res = r[col["resolution"]] if col["resolution"] < len(r) else ""
        m = RESOLUTION_RE.match(res.strip("` "))
        if not res.strip():
            errors.append(f"review.md {fid} is open - fix it, contest it with a file the reviewer could read, or "
                          f"escalate it to the user")
        elif not m:
            errors.append(f"review.md {fid}: resolution `{res[:50]}` - write `fixed - <what changed>`, "
                          f"`contested - <file and line or heading>` or `escalated - user: \"<their words>\"`")
        elif m.group(1).lower() == "fixed" and not m.group(2).strip():
            errors.append(f"review.md {fid}: `fixed` names no change - write what changed and where")
        elif m.group(1).lower() == "contested" and not EVIDENCE_RE.search(m.group(2)):
            errors.append(f"review.md {fid}: contested with no file the reviewer could read - cite file:line or a "
                          f"file and its heading, or fix it")
        elif m.group(1).lower() == "escalated" and not USER_QUOTE_RE.search(m.group(2)):
            errors.append(f"review.md {fid}: escalated with no answer - ask the user and write `escalated - user: "
                          f"\"<their words>\"`")
    return errors


def names_build(path):
    """True when the file has a `Build:` line outside code blocks."""
    if not os.path.isfile(path):
        return False
    in_fence = False
    with open(path, encoding="utf-8", errors="replace") as f:
        for ln in f:
            if ln.strip().startswith("```"):
                in_fence = not in_fence
            elif not in_fence and BUILD_RE.match(ln.strip()):
                return True
    return False


def red_build(path, root):
    """Each `Build:` command that fails on this tree, run once as check_proofs.py runs it."""
    from check_proofs import read_checks, run, shell_of
    _, _, build, _ = read_checks(path)
    bash, _ = shell_of()
    errors = []
    for cmd in build:
        code, output = run(root, cmd, bash)
        if code:
            lines = output.strip().splitlines()
            first = next((ln for ln in lines if "error" in ln.lower()), lines[-1] if lines else "")
            errors.append(
                f"Build is red before the first PR: `{cmd}` exit {code} - {first.strip()[:100]}. check_proofs.py "
                f"and the gate hold the feature to this line, so name the repo's own build, type check and lint "
                f"commands; if those are red before any change, tell the user and stop")
    return errors


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows writes a pipe in the ANSI code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="validate_tasks.py", description="Pre-approval checks for a feature tasks.md.")
    p.add_argument("target", nargs="?", default=None)
    p.add_argument("--root", default=".")
    p.add_argument("--strict", action="store_true")
    p.add_argument("--execute", action="store_true",
                   help="Before the first PR: also require the spec and the tasks approved in the user's words, "
                        "and run the Build line once")
    args = p.parse_args(argv)

    tasks_path = resolve_tasks(args.target, args.root)
    fdir = os.path.dirname(os.path.abspath(tasks_path)) if tasks_path else resolve_feature(args.target, args.root)
    if not fdir:
        print("validate_tasks: could not locate a tasks.md, or a feature with a spec.md. Pass a path or run from the "
              "project root.", file=sys.stderr)
        return 2

    # With Tasks skipped there is no PR to check, and the review and the approvals still hold.
    errors, warnings = check(tasks_path) if tasks_path else ([], [])
    e, w = check_review(fdir)
    errors += e
    warnings += w
    e, w = check_design(fdir)
    errors += e
    warnings += w
    errors += owed_files(fdir, ("design.md", "tasks.md") if args.execute else ("design.md",))
    for name in unapproved(fdir):
        if args.execute or name == "design.md":
            before = "Execute starts" if args.execute else "Tasks starts"
            errors.append(
                f"{name} has no `**Approved**: <YYYY-MM-DD> - user: \"<their words>\"` line - {before} "
                f"after the user approves; present it and stop, never write the approval yourself")
    if args.execute:
        spec = os.path.join(fdir, "spec.md")
        if os.path.isfile(spec):
            errors += [e for e in check_spec(spec)[0] if "never asked" in e]
        if not tasks_path and not names_build(spec):
            errors.append("spec.md has no `**Build**:` line - with no tasks.md it names the repo's build, type check, lint "
                          "and whole test suite commands, `;`-separated (or `**Build**: none - <why>`)")
        if not errors:
            errors += red_build(tasks_path or spec, os.path.abspath(args.root))
    for w in warnings:
        print(f"  WARN  {w}")
    for e in errors:
        print(f"  ERROR {e}")
    if tasks_path and not errors:
        spec = os.path.join(fdir, "spec.md")
        with open(tasks_path, encoding="utf-8", errors="replace") as f:
            tasks_lines = f.read().splitlines()
        spec_lines = []
        if os.path.isfile(spec):
            with open(spec, encoding="utf-8", errors="replace") as f:
                spec_lines = f.read().splitlines()
        print("\n".join(describe(tasks_lines, spec_lines)))
    fail = errors or (warnings and args.strict)
    print(f"\nvalidate_tasks: {len(errors)} error(s), {len(warnings)} warning(s) in {tasks_path or fdir}")
    return 1 if fail else 0


if __name__ == "__main__":
    raise SystemExit(main())
