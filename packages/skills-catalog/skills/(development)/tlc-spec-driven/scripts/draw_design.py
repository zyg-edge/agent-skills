#!/usr/bin/env python3
"""
draw_design.py - draw the `## What Changes` section of a design.md: a C4 map to zoom into, and the same as text.

The page is one HTML file with no network access. It shows each level as it is today, what changes, and as it is
after. The script places the boxes. Where the page can save itself, the user can edit it: pass the saved page with
--page, and the script lists the edits design.md does not hold yet. It draws again only once design.md holds them.

Usage:
  python3 <skill-dir>/scripts/draw_design.py [design.md path | feature name] [--root DIR] [--out FILE] [--page SAVED.html]

Writes design-map.html beside design.md unless --out names another file, and prints the text drawing.
Exit codes: 0 drawn, 1 nothing to draw, a line it cannot read, or edits to copy first, 2 usage error.
"""

import argparse
import functools
import html
import json
import math
import os
import random
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

from design_map import describe, missing, notes, read_design

TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "design-map.html")
DATA_RE = re.compile(r'(<script type="application/json" id="data">)(.*?)(</script>)', re.DOTALL)
W, H, GAP_X, GAP_Y = 200, 124, 172, 126  # a box, and the room between two for an arrow's label
FRAMED = {"services": ("service", "web", "database", "queue")}
SIDE = {"l": (-1, 0), "r": (1, 0), "t": (0, -1), "b": (0, 1)}


# --- where the boxes go -------------------------------------------------------------------------------------------

@functools.lru_cache(maxsize=None)
def _through(a, b, c):
    """True when the straight line between the cells a and b passes the box in cell c."""
    ax, ay, bx, by = (a[0] * (W + GAP_X), a[1] * (H + GAP_Y), b[0] * (W + GAP_X), b[1] * (H + GAP_Y))
    x, y = c[0] * (W + GAP_X), c[1] * (H + GAP_Y)
    low, high = 0.0, 1.0
    for start, delta, middle, half in ((ax, bx - ax, x, W / 2), (ay, by - ay, y, H / 2)):
        if delta == 0:
            if abs(start - middle) > half:
                return False
            continue
        one, two = sorted(((middle - half - start) / delta, (middle + half - start) / delta))
        low, high = max(low, one), min(high, two)
    return low < high


@functools.lru_cache(maxsize=None)
def _cross(a, b, c, d):
    def turn(p, q, r):
        return (q[0] - p[0]) * (r[1] - p[1]) - (q[1] - p[1]) * (r[0] - p[0])
    return turn(a, b, c) * turn(a, b, d) < 0 and turn(c, d, a) * turn(c, d, b) < 0


def _cost(at, pairs):
    total, lines = 0.0, [(at[a], at[b]) for a, b in pairs]
    for (a, b), (p, q) in zip(pairs, lines):
        dx, dy = q[0] - p[0], q[1] - p[1]
        total += abs(dx) + abs(dy) + (0.4 if dx and dy else 0) + (0.5 if dy < 0 or (dy == 0 and dx < 0) else 0)
        total += 12 * sum(1 for part, cell in at.items() if part not in (a, b) and _through(p, q, cell))
    for i, (a, b) in enumerate(lines):
        total += 4 * sum(1 for c, d in lines[i + 1:] if _cross(a, b, c, d))
    xs, ys = [c[0] for c in at.values()], [c[1] for c in at.values()]
    wide, tall = (max(xs) - min(xs) + 1) * (W + GAP_X), (max(ys) - min(ys) + 1) * (H + GAP_Y)
    return total + 9 * max(wide / 1100, tall / 760)


def _places(inner, outer, pairs):
    """Good ways to put the parts on a grid, best first: the inner ones in a block, the others around it."""
    found = []
    count = max(len(inner), 1)
    for cols in range(1, min(count, 4) + 1):
        rows = math.ceil(count / cols)
        if rows > 4 and cols < 4:
            continue
        block = [(x, y) for y in range(rows) for x in range(cols)]
        ring = ([(x, -1) for x in range(cols)] + [(-1, y) for y in range(rows)] + [(cols, y) for y in range(rows)]
                + [(x, rows) for x in range(cols)])
        for corner in ((-1, -1), (cols, -1), (-1, rows), (cols, rows)):
            if len(ring) < len(outer) + 2:
                ring.append(corner)
        while len(ring) < len(outer):
            ring.append((len(ring), rows + 1))
        rng = random.Random(7)  # the same design always gives the same picture
        for _ in range(2):
            slots = [list(inner) + [None] * (len(block) - len(inner)), list(outer) + [None] * (len(ring) - len(outer))]
            for s in slots:
                rng.shuffle(s)

            def spread():
                return {p: c for s, cells in zip(slots, (block, ring)) for p, c in zip(s, cells) if p is not None}
            now = _cost(spread(), pairs)
            best, best_at = now, spread()
            tries = 260 * (len(inner) + len(outer))
            for step in range(tries):
                s = slots[0] if outer == [] or (inner and rng.random() < len(inner) / (len(inner) + len(outer))) else slots[1]
                if len(s) < 2:
                    continue
                i, j = int(rng.random() * len(s)), int(rng.random() * len(s))
                if s[i] is s[j]:
                    continue
                s[i], s[j] = s[j], s[i]
                new, heat = _cost(spread(), pairs), 4 * (1 - step / tries) + 0.01
                if new <= now or rng.random() < math.exp((now - new) / heat):
                    now = new
                    if new < best:
                        best, best_at = new, spread()
                else:
                    s[i], s[j] = s[j], s[i]
            found.append((best, sorted(best_at.items())))
    found.sort(key=lambda f: f[0])
    out = []
    for _, at in found:
        if at not in out:
            out.append(at)
    return [dict(at) for at in out[:3]]


# --- where the arrows go ------------------------------------------------------------------------------------------

def _point(box, side, share):
    x, y = box
    return {"l": (x, y + H * share), "r": (x + W, y + H * share), "t": (x + W * share, y), "b": (x + W * share, y + H)}[side]


def _curve(start, end, sa, fa, sb, fb, head):
    """The points of the arrow. templates/design-map.html draws the same curve."""
    p, e = _point(start, sa, fa), _point(end, sb, fb)
    reach = 8 + (head if sb == "t" else 0)
    q = (e[0] + SIDE[sb][0] * reach, e[1] + SIDE[sb][1] * reach)
    k = max(24, (abs(q[0] - p[0]) * abs(SIDE[sa][0]) + abs(q[1] - p[1]) * abs(SIDE[sa][1])) / 2)
    c = (p[0] + SIDE[sa][0] * k, p[1] + SIDE[sa][1] * k)
    d = (q[0] + SIDE[sb][0] * k, q[1] + SIDE[sb][1] * k)
    out = []
    for n in range(21):
        t = n / 20
        u = 1 - t
        w = (u * u * u, 3 * u * u * t, 3 * u * t * t, t * t * t)
        out.append((w[0] * p[0] + w[1] * c[0] + w[2] * d[0] + w[3] * q[0], w[0] * p[1] + w[1] * c[1] + w[2] * d[1] + w[3] * q[1]))
    return out


def label_width(sa, sb):
    return 112 if {sa, sb} <= {"l", "r"} else 160


def _label(arrow, width):
    text = max(arrow["today"], arrow["after"], key=len)
    wide = min(width, max(len(text) * 6.4, len(arrow["tech"]) * 5.6 + 8, 30) + 8)
    return wide, 15 * math.ceil(len(text) * 6.9 / (width - 8)) + (13 if arrow["tech"] else 0) + 4


def _overlap(a, b):
    return max(0, min(a[2], b[2]) - max(a[0], b[0])) * max(0, min(a[3], b[3]) - max(a[1], b[1]))


def _route(arrows, boxes, parts, frame, name, opens):
    """Sides, places and label of each arrow, and how much still overlaps. `name` is how wide the frame's name is."""
    walls = {p: (x - 7, y - (42 if parts[p]["kind"] == "person" else 13), x + W + 9, y + H + (15 if p in opens else 6))
             for p, (x, y) in boxes.items()}
    signs = [(frame[0], frame[3] - 32, frame[0] + name, frame[3] - 4)] if frame else []
    done = {}

    def options(a):
        start, end = boxes[a["from"]], boxes[a["to"]]
        dx, dy = end[0] - start[0], end[1] - start[1]
        toward = [s for s in "rlbt" if SIDE[s][0] * dx + SIDE[s][1] * dy > 0]
        back = [s for s in "rlbt" if SIDE[s][0] * dx + SIDE[s][1] * dy < 0]
        pairs = [(s, t) for s in toward for t in back] + [(s, s) for s in "rlbt" if s not in toward and s not in back]
        head = 36 if parts[a["to"]]["kind"] == "person" else 0
        out = []
        for sa, sb in pairs:
            for fa in (0.5, 0.25, 0.75):
                for fb in (0.5, 0.25, 0.75):
                    if sa == "b" and fa == 0.25 and a["from"] in opens or sb == "b" and fb == 0.25 and a["to"] in opens:
                        continue  # the Zoom in button is there
                    if sa == "t" and fa == 0.75 or sb == "t" and fb == 0.75:
                        continue  # the badge is there
                    pts = _curve(start, end, sa, fa, sb, fb, head)
                    hit = sum(1 for p, w in walls.items() for i, (x, y) in enumerate(pts) if w[0] < x < w[2] and w[1] < y < w[3]
                              and not (p == a["from"] and i < 4 or p == a["to"] and i > 16))
                    hit += 0.2 * sum(1 for s in signs for x, y in pts if s[0] < x < s[2] and s[1] < y < s[3])
                    long = sum(math.dist(p, q) for p, q in zip(pts, pts[1:]))
                    base = 60 * hit + long / 60 + (fa != 0.5) * 0.4 + (fb != 0.5) * 0.4 + (sa == sb) * 3
                    wide, tall = _label(a, label_width(sa, sb))
                    for at in (10, 8, 12, 6, 14):
                        x, y = pts[at]
                        box = (x - wide / 2, y - tall / 2, x + wide / 2, y + tall / 2)
                        over = sum(_overlap(box, w) for w in list(walls.values()) + signs)
                        out.append((base + over / 12 + abs(at - 10) * 0.2, over, hit, box, pts, [sa, fa, sb, fb, round(x), round(y)]))
        return sorted(out, key=lambda o: o[0])[:60]

    choices = {a["id"]: options(a) for a in arrows}
    for _ in range(3):
        for a in arrows:
            best = None
            for o in choices[a["id"]]:
                if best and o[0] >= best[0]:
                    break
                cost = o[0]
                for other, b in done.items():
                    if other != a["id"]:
                        cost += _overlap(o[3], b[3]) / 8
                        cost += 1.5 * sum(1 for x, y in b[4] if o[3][0] < x < o[3][2] and o[3][1] < y < o[3][3])
                        cost += 1.5 * sum(1 for x, y in o[4] if b[3][0] < x < b[3][2] and b[3][1] < y < b[3][3])
                        cost += 4 * sum(1 for p, q in ((o[4][0], b[4][0]), (o[4][-1], b[4][-1])) if math.dist(p, q) < 18)
                        cost += 14 * sum(1 for p, q in ((o[4][0], b[4][-1]), (o[4][-1], b[4][0])) if math.dist(p, q) < 18)
                if best is None or cost < best[0]:
                    best = (cost, o)
            done[a["id"]] = best[1]
    clash = 0
    left = list(done.items())
    total = sum(o[0] for _, o in left)
    bad = [i for i, o in left if o[1] > 40 or o[2] >= 1]
    for i, (one, a) in enumerate(left):
        for two, b in left[i + 1:]:
            # Two labels on each other, or an arrow that starts where another ends and looks like one with two heads.
            if _overlap(a[3], b[3]) > 40 or math.dist(a[4][0], b[4][-1]) < 18 or math.dist(a[4][-1], b[4][0]) < 18:
                clash += 1
                bad.append(two)
    return {i: o[5] for i, o in left}, total + 40 * clash, list(dict.fromkeys(bad))


def layout(design):
    """Put every box and arrow in place. Returns the arrows that still lie over something."""
    parts, crowded = design["parts"], []
    for key, level in design["levels"].items():
        opens = {p for p in level["parts"] if parts[p].get("inside")}
        kinds = FRAMED.get(key, ("module",) if level["name"] else ())
        inner = [p for p in level["parts"] if parts[p]["kind"] in kinds and (key == "services" or p in level["home"])]
        outer = [p for p in level["parts"] if p not in inner]
        if not inner:
            inner, outer = outer, []
        pairs = list(dict.fromkeys((a["from"], a["to"]) for a in level["arrows"]))
        name = 110 + 8 * len(parts[level["of"]]["name"] if level["of"] in parts else "the system")
        best = None
        for at in _places(inner, outer, pairs):
            left, top = min(c[0] for c in at.values()), min(c[1] for c in at.values())
            boxes = {p: ((x - left) * (W + GAP_X), (y - top) * (H + GAP_Y)) for p, (x, y) in at.items()}
            frame = None
            if kinds:
                xs, ys = [boxes[p][0] for p in inner], [boxes[p][1] for p in inner]
                frame = (min(xs) - 24, min(ys) - 34, max(xs) + W + 24, max(ys) + H + 40)
            routes, cost, bad = _route(level["arrows"], boxes, parts, frame, name, opens)
            cost += 0.4 * _cost(at, pairs)
            if best is None or cost < best[0]:
                best = (cost, boxes, routes, bad)
        level["pos"] = {p: list(best[1][p]) for p in level["parts"]}
        for a in level["arrows"]:
            a["route"] = best[2][a["id"]]
        names = {a["id"]: f"{parts[a['from']]['name']} to {parts[a['to']]['name']}" for a in level["arrows"]}
        crowded += [(key, names[i]) for i in best[3]]
    return crowded


# --- the page -----------------------------------------------------------------------------------------------------

def _shape(design, level):
    names = {p: v["name"].lower() for p, v in design["parts"].items()}
    return ({names[p] for p in level["parts"]}, sorted((names[a["from"]], names[a["to"]]) for a in level["arrows"]))


def keep_places(design, saved):
    """Take over the levels where the user moved a box, when the page still shows the same boxes and arrows."""
    old, base = saved["design"], saved["base"]
    for key, level in design["levels"].items():
        was = old["levels"].get(key)
        if not was or was["pos"] == base["levels"].get(key, {}).get("pos") or _shape(design, level) != _shape(old, was):
            continue
        ids = {v["name"].lower(): p for p, v in old["parts"].items()}
        level["pos"] = {p: was["pos"][ids[design["parts"][p]["name"].lower()]] for p in level["parts"]}
        routes = {}
        for a in was["arrows"]:
            routes.setdefault((a["from"], a["to"]), []).append(a.get("route"))
        for a in level["arrows"]:
            ends = tuple(ids[design["parts"][a[end]]["name"].lower()] for end in ("from", "to"))
            a["route"] = routes[ends].pop(0)


def page(title, design):
    with open(TEMPLATE, encoding="utf-8") as f:
        text = f.read()
    # `<` cannot stand in a script block as it is: a text could close it.
    data = json.dumps({"title": title, "design": design, "base": design}, ensure_ascii=False).replace("<", "\\u003c")
    text = re.sub(r"<title>.*?</title>", lambda _: f"<title>{html.escape(title)}</title>", text, count=1)
    return DATA_RE.sub(lambda m: m.group(1) + data + m.group(3), text, count=1)


def saved_page(path):
    """The data in a page this script drew, or None."""
    with open(path, encoding="utf-8", errors="replace") as f:
        m = DATA_RE.search(f.read())
    try:
        data = json.loads(m.group(2)) if m else None
        return data if data and data["design"]["levels"] and data["base"]["parts"] else None
    except (ValueError, KeyError, TypeError):
        return None


def resolve_design(target, root):
    if target and os.path.isfile(target):
        return target
    if target and os.path.isfile(os.path.join(target, "design.md")):
        return os.path.join(target, "design.md")
    features = os.path.join(root, ".specs", "features")
    if target:
        path = os.path.join(features, target, "design.md")
        return path if os.path.isfile(path) else None
    found = [os.path.join(features, d, "design.md") for d in (os.listdir(features) if os.path.isdir(features) else [])]
    found = [p for p in found if os.path.isfile(p)]
    return found[0] if len(found) == 1 else None


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows writes a pipe in the ANSI code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="draw_design.py", description="Draw what a design.md changes, as a page and as text.")
    p.add_argument("target", nargs="?", default=None)
    p.add_argument("--root", default=".")
    p.add_argument("--out", default=None, help="the HTML file to write (default: design-map.html beside design.md)")
    p.add_argument("--page", default=None, help="the page as the user saved it: list its edits, or keep the boxes they moved")
    args = p.parse_args(argv)
    path = resolve_design(args.target, args.root)
    if not path:
        print("draw_design: could not locate a design.md. Pass a path or a feature name.", file=sys.stderr)
        return 2
    if args.page and not os.path.isfile(args.page):
        print(f"draw_design: there is no file {args.page}", file=sys.stderr)
        return 2
    with open(path, encoding="utf-8-sig", errors="replace") as f:
        design, wrong = read_design(f.read())
    if wrong:
        print("draw_design: the drawing would not match the file\n" + "\n".join(f"  ERROR {w}" for w in wrong))
        return 1
    if design is None:
        print("draw_design: `## What Changes` has no `| Part | Kind | Today | After | Watch out |` table - nothing to draw")
        return 1
    saved = saved_page(args.page) if args.page else None
    if args.page and not saved:
        print(f"draw_design: {args.page} is not a page this script drew", file=sys.stderr)
        return 2
    if saved:
        left, unsure = missing(saved["base"], saved["design"], design)
        if left:
            print("draw_design: the user edited the page. Copy these edits into design.md, then run this again.")
            for title, gone, came in left:
                print(f"\n{title}\n" + "\n".join([f"- {x}" for x in gone] + [f"+ {x}" for x in came]))
            if any(re.search(r"\[[^\]]+\]", x) for _, _, came in left for x in came):
                print("\nA text in [brackets] reads as a placeholder and stays on this list: write it another way, then draw without --page.")
        if unsure:
            print(("\n" if left else "") + "draw_design: the user deleted these on the page. design.md has no such row, and has rows the page never "
                  "had, so one may be the same thing under a new name. Take it out if so, then draw without --page.\n"
                  + "\n".join(f"- {x}" for x in unsure))
        if left or unsure:
            return 1
    fdir = os.path.dirname(os.path.abspath(path))
    name = os.path.basename(fdir).replace("-", " ").replace("_", " ").strip()
    title = f"{name[:1].upper()}{name[1:]} design"
    for key, level in design["levels"].items():  # a box that opens a level says which
        if level["of"]:
            design["parts"][level["of"]].update({"inside": key} if key != "system" else {})
        elif key == "services":
            level["of"] = "frame"
        level["depth"] = {"system": 1, "services": 2}.get(key, 3)
        level["box"] = None if key == "system" else level["of"]
    crowded = layout(design)
    if saved:
        keep_places(design, saved)
    if any(level["of"] == "frame" for level in design["levels"].values()):
        design["parts"]["frame"] = {"name": "this system", "kind": "system", "tech": "", "state": "same", "today": "",
                                    "after": "", "watch": ""}
    print("\n".join(describe(design)))
    out = args.out or os.path.join(fdir, "design-map.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(title, design))
    for note in notes(design) + [f"the arrow {arrow} still lies over something ({key}) - look at it" for key, arrow in crowded]:
        print(f"\nNOTE {note}", end="")
    print(f"\n\nPage: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
