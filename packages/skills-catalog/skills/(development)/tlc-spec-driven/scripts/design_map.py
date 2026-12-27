"""
design_map.py - read the `## What Changes` section of a design.md.

Each level that changes (`### System`, `### Services`, `### Inside: <service>`) has a `Today:` and an `After:` line,
a table of parts and a table of arrows. What happens to a part or an arrow follows from its cells: `-` under Today is
new, `gone` under After is removed, `same` stays, `same, but <what it will notice>` is affected, anything else is changed.

Used by draw_design.py and validate_tasks.py.
"""

import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

SECTION_RE = re.compile(r"^##\s+What Changes\s*$", re.IGNORECASE)
LEVEL_RE = re.compile(r"^###\s+(?:(System|Services)|Inside\s*:?\s+(.+?))\s*$", re.IGNORECASE)
SAID_RE = re.compile(r"^\**(Today|After)\**\s*:\s*\**\s*(.*)$", re.IGNORECASE)
RULE_RE = re.compile(r"^\|(?:\s*:?-+:?\s*\|)+$")
SAME_RE = re.compile(r"^same(?:\s*[,:;]?\s*but\s+(.*)|\s*[.]?)$", re.IGNORECASE)
GONE_RE = re.compile(r"^(?:gone|removed)(?:\s*[.:,]\s*(.*))?$|^[-–—]$", re.IGNORECASE)
NONE_RE = re.compile(r"^[-–—]$")
PART_HEAD, ARROW_HEAD = ["Part", "Kind", "Today", "After", "Watch out"], ["From", "To", "Today", "After", "With"]
KINDS = ("person", "outside", "system", "service", "web", "database", "queue", "module")
KIND_HELP = "person, outside, system, service, web, database, queue or module, then the technology: `service, Go`"
LONG = 110  # a box shows about this much of a text
MANY = 12


def cells(line):
    """The cells of a table row; `\\|` is a bar in the text."""
    row = re.split(r"(?<!\\)\|", line.strip())[1:]
    if row and not row[-1].strip():
        row.pop()
    return [c.strip().replace("\\|", "|") for c in row]


def plain(name):
    return re.sub(r"\s+", " ", re.sub(r"[*`]", "", name)).strip()


def _state(today, after):
    """(state, today, after) of a row, or a text that says what is wrong."""
    if not today or not after:
        return "has an empty Today or After - write `-` under Today for a new one, `gone` or `same` under After"
    if NONE_RE.match(today):
        if SAME_RE.match(after) or GONE_RE.match(after):
            return "was not there today, so After says what it does"
        return "add", "", after
    gone, same = GONE_RE.match(after), SAME_RE.match(after)
    if gone:
        return "rem", today, (gone.group(1) or "").strip()
    if same:
        return ("feel" if same.group(1) else "same"), today, (same.group(1) or "").strip()
    return "chg", today, after


def read_design(text):
    """(design, errors). The design is {"parts": {id: part}, "levels": {key: level}}; None when no level has a table."""
    lines, inside, fence, body = text.splitlines(), False, False, []
    for number, ln in enumerate(lines, 1):
        s = ln.strip()
        if s.startswith(("```", "~~~")):
            fence = not fence
        elif not fence and re.match(r"^#{1,2}\s", s):
            inside = SECTION_RE.match(s) is not None
            continue
        if inside:
            body.append((number, s, fence))
    heads = {tuple(c.lower() for c in cells(s))[:2] for _, s, _ in body if s.startswith("|")}
    if not heads & {("part", "kind"), ("from", "to")}:
        return None, []

    parts, levels, errors, ids, level, table = {}, {}, [], {}, None, None
    rows = []  # arrows, joined to the parts once every level is read

    def refuse(number, line, why):
        errors.append(f"design.md line {number}: `{line[:80]}` {why}")

    for number, s, fenced in body:
        m = LEVEL_RE.match(s)
        if m:
            name = plain(m.group(2) or "")
            key = "in-" + re.sub(r"\W+", "-", name.lower()) if name else m.group(1).lower()
            if key in levels:
                refuse(number, s, "is there twice")
            level = levels.setdefault(key, {"name": name, "today": None, "after": None, "home": [], "arrows": []})
            table = None
            continue
        if re.match(r"^#", s):
            refuse(number, s, "is not a level - write `### System`, `### Services` or `### Inside: <service>`")
            level = None
            continue
        if not s:
            table = None if level is None else table
            continue
        if level is None:
            if s.startswith("|"):
                refuse(number, s, "is a table under no level - put it under `### System`, `### Services` or `### Inside: <service>`")
            continue
        said = SAID_RE.match(s)
        if said:
            level[said.group(1).lower()] = said.group(2).strip()
            continue
        if fenced or not s.startswith("|"):
            refuse(number, s, "is not read - a level has a `Today:` line, an `After:` line, a table of parts and a table of arrows; "
                              "a note goes under the approach, above the levels")
            continue
        if RULE_RE.match(s.replace(" ", "")):
            continue
        row = cells(s)
        low = [c.lower() for c in row]
        if low[:2] in (["part", "kind"], ["from", "to"]):
            want = PART_HEAD if low[0] == "part" else ARROW_HEAD
            if low != [c.lower() for c in want]:
                refuse(number, s, f"is not the header - write `| {' | '.join(want)} |`")
            table = low[0]
            continue
        if table is None:
            refuse(number, s, "is a row under no header")
            continue
        if len(row) not in (4, 5):
            refuse(number, s, f"has {len(row)} cells and the table has 5 - write a bar inside a text as `\\|`")
            continue
        row += [""] * (5 - len(row))
        if any(re.search(r"(?:^|[ ,:])\[[^\]]+\](?!\()", c) for c in row):
            refuse(number, s, "still holds a [placeholder]")
            continue
        state = _state(row[2], row[3])
        if isinstance(state, str):
            refuse(number, s, state)
            continue
        extra = "" if NONE_RE.match(row[4]) else row[4]
        if table == "from":
            if state[0] == "feel":
                refuse(number, s, "- an arrow is new, changed, gone or the same; what a part will notice goes on its part")
            else:
                rows.append((number, s, level, plain(row[0]), plain(row[1]), state, extra))
            continue
        name = plain(row[0])
        kind, _, tech = (x.strip() for x in row[1].partition(","))
        kind = kind.lower()
        in_system, in_module = level is levels.get("system"), level["name"] != ""
        if kind not in KINDS:
            refuse(number, s, f"has the kind `{kind}` - write {KIND_HELP}")
        elif (kind == "system") != in_system and kind == "system":
            refuse(number, s, "is a `system`, which belongs under `### System` - another system is `outside`")
        elif kind in ("service", "web", "database", "queue", "module") and in_system:
            refuse(number, s, f"is a `{kind}`, which belongs under `### Services` or `### Inside: <service>`")
        elif kind == "module" and not in_module:
            refuse(number, s, "is a `module`, which belongs under `### Inside: <service>`")
        elif not name:
            refuse(number, s, "has no name")
        elif name.lower() in ids:
            refuse(number, s, f"- `{name}` is described already; describe a part once and name it in the arrows of the other levels")
        else:
            pid = f"p{len(parts)}"
            ids[name.lower()] = pid
            level["home"].append(pid)
            parts[pid] = {"name": name, "kind": kind, "tech": tech, "state": state[0], "today": state[1], "after": state[2],
                          "watch": extra}

    for number, s, level, start, end, state, tech in rows:
        lost = [n for n in (start, end) if n.lower() not in ids]
        if lost:
            refuse(number, s, f"names `{lost[0]}`, which no table of parts describes")
            continue
        a, b = ids[start.lower()], ids[end.lower()]
        new = [parts[p]["name"] for p in (a, b) if parts[p]["state"] == "add"]
        old = [parts[p]["name"] for p in (a, b) if parts[p]["state"] == "rem"]
        if a == b:
            refuse(number, s, "starts and ends at the same part")
        elif level is not levels.get("system") and "system" in (parts[a]["kind"], parts[b]["kind"]):
            refuse(number, s, "names the whole system - under this level, name the part of it")
        elif new and state[0] != "add":
            refuse(number, s, f"- `{new[0]}` is new, so nothing connects to it today: write `-` under Today")
        elif old and state[0] != "rem":
            refuse(number, s, f"- `{old[0]}` is gone after, so this arrow is `gone` too")
        else:
            level["arrows"].append({"id": f"{len(level['arrows'])}-{a}-{b}", "from": a, "to": b, "state": state[0], "today": state[1], "after": state[2],
                                    "tech": tech})

    systems = [p for p in levels.get("system", {}).get("home", []) if parts[p]["kind"] == "system"]
    if "system" in levels and len(systems) != 1:
        errors.append(f"design.md: `### System` has {len(systems)} parts of the kind `system` - it has one, the system this repo builds")
    for key, level in levels.items():
        title = heading(level["name"], key)
        level["parts"] = list(dict.fromkeys(level["home"] + [p for a in level["arrows"] for p in (a["from"], a["to"])]))
        for side in ("today", "after"):
            if not level[side]:
                errors.append(f"design.md: `{title}` has no `{side.title()}:` line - one sentence on how it works, or `-` when nothing is there")
        states = {parts[p]["state"] for p in level["parts"]} | {a["state"] for a in level["arrows"]}
        if not states & {"add", "chg", "rem"} and not errors:
            errors.append(f"design.md: nothing is added, changed or removed under `{title}` - leave the level out")
        if level["name"]:
            of = ids.get(level["name"].lower())
            if of is None or of not in levels.get("services", {}).get("home", []):
                errors.append(f"design.md: `{title}` opens a part that `### Services` does not describe")
            level["of"] = of
        else:
            level["of"] = systems[0] if systems else None
    return {"parts": parts, "levels": levels}, errors


def heading(name, key):
    return f"### Inside: {name}" if name else f"### {key.title()}"


def notes(design):
    """What makes the picture hard to read; none of it stops the design."""
    out, parts = [], design["parts"]
    for key, level in design["levels"].items():
        title = heading(level["name"], key)
        if len(level["parts"]) > MANY:
            out.append(f"design.md: `{title}` has {len(level['parts'])} parts - keep the ones that change and their direct neighbours, "
                       f"{MANY} or fewer")
        joined = {p for a in level["arrows"] for p in (a["from"], a["to"])}
        out += [f"design.md: no arrow of `{title}` reaches `{parts[p]['name']}`" for p in level["home"] if p not in joined
                and len(level["parts"]) > 1]
        out += [f"design.md: `{parts[p]['name']}` says more than its box shows - keep Today and After under {LONG} characters each"
                for p in level["home"] if max(len(parts[p]["today"]), len(parts[p]["after"])) > LONG]
    return out


def _cells_of(row):
    """Today and After as design.md writes them."""
    today, after, state = row["today"].strip(), row["after"].strip(), row["state"]
    return {"add": ("-", after), "rem": (today, f"gone: {after}" if after else "gone"), "same": (today, "same"),
            "feel": (today, f"same, but {after}"), "chg": (today, after)}[state]


def _row(*texts):
    return "| " + " | ".join(re.sub(r"\s+", " ", str(t)).strip().replace("|", "\\|") for t in texts) + " |"


def write_design(design):
    """{heading: lines}: the levels in one fixed spelling, so that two designs can be compared line by line."""
    parts, out = design["parts"], {}
    for key, level in design["levels"].items():
        of = parts.get(level.get("of") or "")
        title = heading(of["name"] if level["name"] and of else level["name"], key)
        lines = [f"{side.title()}: {' '.join((level[side] or '').split())}" for side in ("today", "after")]
        for pid in level["home"]:
            if pid in parts:
                p = parts[pid]
                lines.append(_row(p["name"], p["kind"] + (f", {p['tech']}" if p["tech"].strip() else ""), *_cells_of(p), p["watch"]))
        for a in level["arrows"]:
            if a["from"] in parts and a["to"] in parts:
                lines.append(_row(parts[a["from"]]["name"], parts[a["to"]]["name"], *_cells_of(a), a["tech"]))
        out[title] = lines
    return out


def edits(base, design):
    """[(heading, removed lines, added lines)] between the design a page was drawn from and the page as it was saved."""
    old, new = write_design(base), write_design(design)
    out = []
    for title in list(old) + [t for t in new if t not in old]:
        was, now = old.get(title, []), new.get(title, [])
        gone, came = [x for x in was if x not in now], [x for x in now if x not in was]
        if gone or came or (title in old) != (title in new):
            out.append((title, gone, came))
    return out


def missing(changes, current):
    """The part of `changes` that the current design.md does not hold yet."""
    have, out = write_design(current), []
    for title, gone, came in changes:
        lines = have.get(title, [])
        gone, came = [x for x in gone if x in lines], [x for x in came if x not in lines]
        if gone or came:
            out.append((title, gone, came))
    return out


SIGN = {"add": "+", "chg": "~", "rem": "-", "feel": "!", "same": "="}


def describe(design):
    """The design as text, for a reader with no page."""
    parts, out = design["parts"], ["+ new   ~ changed   - gone   ! same, but it will notice   = same", ""]

    def both(row, sentence="{}"):
        old, new = sentence.format(row["today"]), sentence.format(row["after"])
        return {"add": new, "rem": old + (f" (gone: {row['after']})" if row["after"] else " (gone)"), "same": old,
                "feel": f"{old} | same, but {row['after']}", "chg": f"{old} | after: {new}"}[row["state"]]

    for key, level in design["levels"].items():
        out += [heading(level["name"], key)[4:], f"  Today: {level['today']}", f"  After: {level['after']}", "  Parts"]
        for pid in level["parts"]:
            p = parts[pid]
            if pid in level["home"]:
                out.append(f"    {SIGN[p['state']]} {p['name']} ({p['kind']}{', ' + p['tech'] if p['tech'] else ''}): {both(p)}")
                if p["watch"]:
                    out.append(f"        Watch out: {p['watch']}")
            else:
                out.append(f"    {SIGN[p['state']]} {p['name']}")
        out.append("  Steps")
        for n, a in enumerate(level["arrows"], 1):
            text = both(a, parts[a["from"]]["name"] + " {} " + parts[a["to"]]["name"])
            out.append(f"    {n}. {SIGN[a['state']]} {text}{' [' + a['tech'] + ']' if a['tech'] else ''}")
        out.append("")
    return out[:-1]
