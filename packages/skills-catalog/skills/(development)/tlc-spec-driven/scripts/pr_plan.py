"""
pr_plan.py - the queues and PRs of a tasks.md, read the same way by every script.

A feature is built as queues that move at the same time. Each queue is one stack: a PR sits on the
one listed before it.

    ### Base 1: storage
    - [ ] **PR1** Add the table
      Service: database; Lines: ~40

    ### Queue A: read the products
    Needs: Base 1
    - [ ] **PR2** Read the product data - EXT-01..03
      Service: reader; Lines: ~180

    ### Finish: switch it on
    - [ ] **PR3** Turn the reader on - none: the switch, once every queue is in
      Service: reader; Lines: ~10

A base queue holds what the queues share and waits for nothing, except that `Base 0`, a package of
types several services use, merges before the other bases. A queue waits only for bases. The IDs on a
PR's line are the requirements it finishes; outside the base, `none: <why>` stands there when it
finishes none. A tasks.md written before 5.4 lists slices (`**S1**`, or a `### S1:` heading with a
`**Closes**:` field) and is read as it is.
"""

import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

SECTION_RE = re.compile(r"^##\s+PRs\s*$", re.IGNORECASE)
QUEUE_RE = re.compile(r"^###\s+(Base\s+\d+|Queue\s+[A-Z]|Finish)\s*(?::\s*(.*))?$", re.IGNORECASE)
# What was meant as a queue heading, at any level. A bold line in another section is a note.
LOOSE_QUEUE_RE = re.compile(r"^#{1,6}\s*(?:Base\s+\d+|Queue\s+\w+|Finish)\b", re.IGNORECASE)
FIELD_RE = re.compile(r"^\**(Needs|Service|Lines|Tasks|Where|Gate also runs)\**\s*:\s*\**\s*(.*)$", re.IGNORECASE)
QUEUE_NAME_RE = re.compile(r"(Base\s+\d+|Queue\s+[A-Z]|Finish)", re.IGNORECASE)
AGREED_RE = re.compile(
    r"^\**\s*Split agreed\s*\**\s*:\s*\**\s*\d{4}-\d{2}-\d{2}\b.*\buser\s*:\s*[\"\u201c][^\"\u201d]*\S[^\"\u201d]*[\"\u201d]",
    re.IGNORECASE)
ITEM_RE = re.compile(r"^-\s*\[([ xX])\]\s*\**\s*((?:PR|S)\d+)\b\**\s*(.*)$")
HEADING_RE = re.compile(r"^#{2,4}\s+(S\d+)\s*:", re.IGNORECASE)
CLOSES_RE = re.compile(r"^\*{0,2}closes\*{0,2}\s*:\s*(.*)$", re.IGNORECASE)
NUMBER = r"\d{1,3}(?:[,. ]\d{3})+(?!\d)|\d+(?:\.\d+)?\s*k\b|\d+"  # 1200, 1,200, 1.200, 1 200 and 1.2k
# One number, then any note. A range or a decimal is not one number.
LINES_RE = re.compile(r"^(?:~|about|around|\s)*(" + NUMBER + r")(?![\w%])(?!\s*(?:[-–—.,/]|to\b|or\b)?\s*\d)", re.IGNORECASE)
SIZE_LIMIT_RE = re.compile(r"^\**\s*PR size\s*\**\s*:\s*\**\D{0,12}(" + NUMBER + ")", re.IGNORECASE)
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


def _number(text):
    """1200 for `1,200` and for `1.2k`."""
    text = text.strip().lower()
    return round(float(text[:-1]) * 1000) if text.endswith("k") else int(re.sub(r"\D", "", text))


def _queue_name(text):
    return " ".join(text.split()).title()


def _needs(text):
    """The names on a `Needs:` line; [] for `nothing`. What is no queue name stays as written, brackets and
    all, so check_plan refuses it instead of losing it."""
    names = [n.strip(" .`*") for n in re.split(r",|&|\band\b", text, flags=re.IGNORECASE)]
    names = [n for n in names if n]
    if len(names) == 1 and re.fullmatch(r"nothing|none", names[0], re.IGNORECASE):
        return []
    return [_queue_name(n) if QUEUE_NAME_RE.fullmatch(n) else n for n in names]


def read_plan(lines):
    """{id: {done, old, queue, closes, none, service, size}} in the order of the file, outside code blocks.
    `queue` is None for a PR under no queue heading; `service` and `size` are None when not written."""
    return _read(lines)[0]


def read_queues(lines):
    """{name: {title, needs}} for each queue heading; `needs` is None with no `Needs:` line."""
    return _read(lines)[1]


def problems(lines):
    """What the script cannot read in the plan. A line it skipped would change the plan in silence."""
    return _read(lines)[2]


def _entry(pid, title, done, queue):
    return {"done": done, "old": pid.startswith("S"), "queue": queue, "closes": ids_in(title),
            "none": bool(NONE_RE.search(title)), "service": None, "size": None}


def _read(lines):
    """(plan, queues, problems). A file with a `## PRs` section is read strictly; one without lists slices."""
    if not any(SECTION_RE.match(ln.strip()) for ln in lines):
        return _read_slices(lines)
    plan, queues, wrong, seen = {}, {}, [], set()
    current, queue, inside, fence = None, None, False, None

    def refuse(number, text, why):
        wrong.append(f"line {number}: `{text[:60]}` {why}")

    for number, ln in enumerate((x.strip() for x in lines), 1):
        if ln.startswith("```"):
            fence = None if fence else number
            if inside and fence:
                refuse(number, ln, "opens a code block in `## PRs` - nothing in it would be read")
            continue
        if fence or not ln or re.fullmatch(r"-{3,}", ln):
            continue
        if re.match(r"^##\s", ln) and not LOOSE_QUEUE_RE.match(ln):
            inside, current, queue = SECTION_RE.match(ln) is not None, None, None
            continue
        item = ITEM_RE.match(ln)
        if not inside:
            if LOOSE_QUEUE_RE.match(ln) or item:
                refuse(number, ln, "stands outside `## PRs` - queues are `###` headings and PRs list items inside that section")
            continue
        q = QUEUE_RE.match(ln)
        if q:
            queue, current = _queue_name(q.group(1)), None
            if queue in queues:
                wrong.append(f"{queue}: is listed twice - give each queue its own name")
            queues[queue] = {"title": (q.group(2) or "").strip(), "needs": None}
            continue
        if item and item.group(2).startswith("PR"):
            pid = item.group(2)
            if pid in plan:
                wrong.append(f"{pid}: is listed twice - give each PR its own number")
            current = plan[pid] = _entry(pid, item.group(3), item.group(1) != " ", queue)
            current_id = pid
            continue
        m = FIELD_RE.match(ln)
        key = m.group(1).capitalize() if m else ""
        if key == "Needs":
            if current is not None or queue is None:
                refuse(number, ln, "- `Needs:` goes right under the heading of a queue, before its PRs")
            elif queues[queue]["needs"] is not None:
                refuse(number, ln, f"- {queue} has a `Needs:` line already; write one")
            elif not m.group(2).strip(" *"):
                refuse(number, ln, "names nothing - write the bases, or `Needs: nothing`")
            else:
                queues[queue]["needs"] = _needs(m.group(2))
        elif key in ("Service", "Lines") and current is not None:
            for part in ln.split(";"):
                f = FIELD_RE.match(part.strip())
                name, value = (f.group(1).capitalize(), f.group(2).strip(" `*")) if f else ("", "")
                if name not in ("Service", "Lines"):
                    refuse(number, part.strip(), "is not read here - this line holds `Service:` and `Lines:` only")
                elif (current_id, name) in seen:
                    refuse(number, part.strip(), f"- {current_id} has a `{name}:` already")
                else:
                    seen.add((current_id, name))
                    size = LINES_RE.match(value)
                    if name == "Service" and value and not value.startswith("["):
                        current["service"] = value
                    elif name == "Lines" and size:
                        current["size"] = _number(size.group(1))
                    elif name == "Lines" and re.search(r"\d", value) and "[" not in value:
                        refuse(number, part.strip(), "is not one number of lines - write `Lines: ~150`")
        elif not (key in ("Tasks", "Where", "Gate also runs") and current is not None):
            refuse(number, ln, "is not read - a queue is `### Queue A: <title>`, a PR `- [ ] **PR1** <title>`, and under a PR "
                               "each line starts with `Service:`, `Lines:`, `Tasks:`, `Where:` or `Gate also runs:`")
    if fence:
        wrong.append(f"line {fence}: a code block opens and never closes - everything after it is lost")
    return plan, queues, wrong


def _read_slices(lines):
    """A tasks.md from before 5.4: slices, read as they always were."""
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
            current = plan[pid] = _entry(pid, item.group(3) if item else "", bool(item and item.group(1) != " "), None)
        elif re.match(r"^#{1,2}\s", ln):
            current = None
        elif current is not None and CLOSES_RE.match(ln):
            current["closes"] += ids_in(CLOSES_RE.match(ln).group(1))
    return plan, {}, [] if not any(pid.startswith("PR") for pid in plan) else [
        "the PRs stand under no `## PRs` section - put the queues and their PRs under one"]


LARGE_ABOVE = 3  # PRs in the base, the queues and the finish together, or slices (SKILL.md, Auto-Sizing)


def makes_large(lines):
    """`5 PRs` when the plan alone makes the feature Large, or None."""
    plan = read_plan(lines)
    word = "slices" if any(pr["old"] for pr in plan.values()) else "PRs"
    return f"{len(plan)} {word}" if len(plan) > LARGE_ABOVE else None


def size_limit(lines):
    """The number on the `**PR size**:` line, or None."""
    return next((_number(m.group(1)) for m in (SIZE_LIMIT_RE.match(ln.strip()) for ln in lines) if m), None)


def _kind(queue):
    return queue.split()[0]  # Base, Queue or Finish


def check_plan(lines):
    """(errors, warnings) for the queues, the PRs in them and their size. Old slices owe none of it."""
    plan, queues, wrong = _read(lines)
    new = {pid: pr for pid, pr in plan.items() if not pr["old"]}
    agreed = any(AGREED_RE.match(ln.strip()) for ln in lines)
    if not new:
        # A build under way goes on as it is. A slice checked off is what shows it is under way.
        if plan and not agreed and not any(pr["done"] for pr in plan.values()):
            wrong = wrong + ["the plan lists slices and has no `**Split agreed**: <YYYY-MM-DD> - user: \"<their words>\"` line - "
                             "divide the work into queues (references/tasks.md step 4), show the user the split, and stop"]
        return wrong, []
    errors, warnings, closers = list(wrong), [], {}
    limit = size_limit(lines)
    if limit is None:
        errors.append("no `**PR size**:` line - write the repo's limit in lines and where it says so, or 200 when it "
                      "names none")
    if not agreed:
        errors.append("no `**Split agreed**: <YYYY-MM-DD> - user: \"<their words>\"` line - show the user the four "
                      "answers and the queues, and stop; never write the agreement yourself")

    bases = [q for q in queues if _kind(q) == "Base"]
    rank = {"Base": 0, "Queue": 1, "Finish": 2}
    kinds = [rank[_kind(q)] for q in queues]
    if kinds != sorted(kinds):
        errors.append("the queues are out of order - list the bases first, then the queues, then the finish")
    if queues and not any(_kind(q) == "Queue" for q in queues):
        errors.append("no `### Queue A: <sub-feature>` heading - a feature has at least one queue")
    for name, q in queues.items():
        if not any(pr["queue"] == name for pr in new.values()):
            errors.append(f"{name}: has no PR - remove it")
        needs = q["needs"]
        if _kind(name) == "Base" and [n for n in needs or [] if n != "Base 0" or name == "Base 0"]:
            errors.append(f"{name}: needs {', '.join(needs)} - a base waits for nothing; put what depends on "
                          f"another base in the same base queue, or in the queue that uses it")
        if _kind(name) != "Queue":
            continue
        if needs is None and bases:
            errors.append(f"{name}: no `Needs:` line - name the bases it uses, or `Needs: nothing`")
        for other in needs or []:
            if not re.fullmatch(r"Base \d+", other):
                errors.append(f"{name}: needs `{other}`, and a queue waits only for the base - move the shared part to a "
                              f"base or to the finish, or join the two")
            elif other not in queues:
                errors.append(f"{name}: needs {other}, which is not in the list")
    used = {n for q in queues.values() for n in q["needs"] or []}
    for name in bases:
        if name not in used and name != "Base 0":
            errors.append(f"{name}: no queue needs it - move its PRs to the queue that uses them")

    owner = {}
    for pid, pr in new.items():
        if pr["queue"] is None:
            errors.append(f"{pid}: stands under no queue - put it under a `### Base 1:`, `### Queue A:` or `### Finish:` "
                          f"heading")
        if pr["service"] is None:
            errors.append(f"{pid}: no `Service: <name>` - name the one service, app or package it changes")
        elif re.search(r",|\+| and ", pr["service"]):
            warnings.append(f"{pid}: changes more than one service ({pr['service']}) - split it so each reviewer gets "
                            f"their own, or tell the user why not")
        elif pr["queue"] in bases and owner.setdefault(pr["service"].lower(), pr["queue"]) != pr["queue"]:
            warnings.append(f"{pid}: {pr['service']} is already in {owner[pr['service'].lower()]} - one base queue per "
                            f"service, so the two do not touch the same files")
        if pr["size"] is None:
            errors.append(f"{pid}: no `Lines: ~<number>` - estimate it, so the limit can be read")
        elif limit and pr["size"] > limit:
            warnings.append(f"{pid}: ~{pr['size']} lines is over the limit of {limit} - split it, or tell the user why not")
        for rid in pr["closes"]:
            first = closers.setdefault(id_key(rid), pid)
            if first != pid:
                errors.append(f"{pid}: {rid} is already on {first} - name a requirement only on the PR that finishes it")
    return errors, warnings


def queue_scope(lines, queue):
    """`queue` and the bases it stands on - what a session that builds it has in its code. None when unknown."""
    queues, name = read_queues(lines), _queue_name(queue)
    if name not in queues:
        return None
    return {name, "Base 0", *(queues[name]["needs"] or [])}


def owes_reason(pr):
    """True when a PR that finishes no requirement has to say why: a base is there for others by nature."""
    return not pr["closes"] and not pr["none"] and not (pr["queue"] or "").startswith("Base")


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


def goal_ends(lines, spec_lines):
    """[(story title, [the last PR of each queue it waits for])] for each story whose requirements are all planned."""
    plan, out = read_plan(lines), []
    closer = {id_key(rid): pid for pid, pr in plan.items() for rid in pr["closes"]}
    for title, ids in goals(spec_lines):
        if all(id_key(r) in closer for r in ids):
            last = {}
            for pid in plan:
                if pid in {closer[id_key(r)] for r in ids}:
                    last[plan[pid]["queue"]] = pid
            out.append((title, list(last.values())))
    return out


def describe(lines, spec_lines):
    """The queues as a drawing in text. Empty for old slices; a queue with no PR yet shows its title."""
    plan, queues, _ = _read(lines)
    if not queues or any(pr["old"] for pr in plan.values()):
        return []
    out = []
    for name, q in queues.items():
        prs = [(pid, pr) for pid, pr in plan.items() if pr["queue"] == name]
        inside = [", ".join(dict.fromkeys(pr["service"] or "no service" for _, pr in prs))] if prs else []
        if _kind(name) == "Finish":
            inside.append("after every queue")
        elif _kind(name) == "Base" and name != "Base 0" and "Base 0" in queues:
            inside.append("after Base 0")
        elif q["needs"]:
            inside.append(f"after {' and '.join(q['needs'])}")
        what = " <- ".join(pid for pid, _ in prs) or q["title"] or "no PR yet"
        out.append(f"{name}: {what}" + (f"  ({', '.join(inside)})" if inside else ""))
    together = [sum(1 for q in queues if _kind(q) == kind and q != "Base 0") for kind in ("Base", "Queue")]
    out.append(f"At the same time: {together[0]} base queue(s), {together[1]} queue(s)")
    out += [f"Checkpoint after {' and '.join(last)}: {title}" for title, last in goal_ends(lines, spec_lines)]
    return out
