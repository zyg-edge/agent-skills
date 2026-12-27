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

QUEUE_RE = re.compile(r"^###\s+(Base\s+\d+|Queue\s+[A-Z]|Finish)\b\s*:?\s*(.*)$", re.IGNORECASE)
QUEUE_NAME_RE = re.compile(r"(Base\s+\d+|Queue\s+[A-Z]|Finish)", re.IGNORECASE)
AGREED_RE = re.compile(
    r"^\**\s*Split agreed\s*\**\s*:\s*\**\s*\d{4}-\d{2}-\d{2}\b.*\buser\s*:\s*[\"\u201c][^\"\u201d]*\S[^\"\u201d]*[\"\u201d]",
    re.IGNORECASE)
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


def _queue_name(text):
    return " ".join(text.split()).title()


def _needs(text):
    """The names on a `Needs:` line, [] for `nothing`, None when it is empty or left as the template. What is
    no queue name stays as written, so check_plan can refuse it instead of losing it."""
    names = [n.strip(" .`*") for n in re.split(r",|;|&|\band\b", re.sub(r"\([^)]*\)", "", text), flags=re.IGNORECASE)]
    names = [n for n in names if n]
    if not names or names[0].startswith("["):
        return None
    if len(names) == 1 and re.fullmatch(r"nothing|none", names[0], re.IGNORECASE):
        return []
    return [_queue_name(n) if QUEUE_NAME_RE.fullmatch(n) else n for n in names]


def read_plan(lines):
    """{id: {done, old, queue, closes, none, service, size}} in the order of the file, outside code blocks.
    `queue` is None for a PR under no queue heading; `service` and `size` are None when not written."""
    return _read(lines)[0]


def read_queues(lines):
    """{name: {title, needs}} for each `###` queue heading; `needs` is None with no `Needs:` line."""
    return _read(lines)[1]


def _read(lines):
    """(plan, queues, the PRs and queue headings listed twice): a second one would hide the first."""
    plan, queues, twice, current, queue, in_fence = {}, {}, [], None, None, False
    for ln in (x.strip() for x in lines):
        if ln.startswith("```"):
            in_fence = not in_fence
            continue
        if in_fence:
            continue
        q = QUEUE_RE.match(ln)
        if q:
            queue, current = _queue_name(q.group(1)), None
            twice += [queue] if queue in queues else []
            queues[queue] = {"title": q.group(2).strip(), "needs": None}
            continue
        item, heading = ITEM_RE.match(ln), HEADING_RE.match(ln)
        if item or heading:
            pid = (item.group(2) if item else heading.group(1)).upper()
            title = item.group(3) if item else ""
            twice += [pid] if pid in plan else []
            current = plan[pid] = {
                "done": bool(item and item.group(1) != " "), "old": pid.startswith("S"), "queue": queue,
                "closes": ids_in(title), "none": bool(NONE_RE.search(title)), "service": None, "size": None}
            continue
        if re.match(r"^#{1,3}\s", ln):
            current = queue = None
            continue
        if current is None:
            m = re.match(r"^\**Needs\**\s*:\s*\**(.*)$", ln, re.IGNORECASE) if queue else None
            if m:
                queues[queue]["needs"] = _needs(m.group(1))
            continue
        closes = CLOSES_RE.match(ln)
        if closes:
            current["closes"] += ids_in(closes.group(1))
        service, size = _named("Service", ln), _named("Lines", ln)
        if service and not service.startswith("["):
            current["service"] = service.strip("`* ")
        if size is not None and re.search(r"\d+", size):
            current["size"] = int(re.search(r"\d+", size).group())
    return plan, queues, twice


def size_limit(lines):
    """The number on the `**PR size**:` line, or None."""
    return next((int(m.group(1)) for m in (SIZE_LIMIT_RE.match(ln.strip()) for ln in lines) if m), None)


def _kind(queue):
    return queue.split()[0]  # Base, Queue or Finish


def check_plan(lines):
    """(errors, warnings) for the queues, the PRs in them and their size. Old slices owe none of it."""
    plan, queues, twice = _read(lines)
    new = {pid: pr for pid, pr in plan.items() if not pr["old"]}
    if not new:
        return [], []
    errors, warnings, closers = [], [], {}
    errors += [f"{name}: is listed twice - give each PR and each queue its own name" for name in dict.fromkeys(twice)]
    limit = size_limit(lines)
    if limit is None:
        errors.append("no `**PR size**:` line - write the repo's limit in lines and where it says so, or 200 when it "
                      "names none")
    if not any(AGREED_RE.match(ln.strip()) for ln in lines):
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
