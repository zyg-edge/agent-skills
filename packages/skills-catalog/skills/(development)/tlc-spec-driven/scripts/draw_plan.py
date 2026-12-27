#!/usr/bin/env python3
"""
draw_plan.py - draw the queues of a tasks.md for the user: a page to click through, and the same as text.

The page is one self-contained HTML file with no network access, so it can be published where the agent
has a tool for that, or opened from disk. It shows a map of what waits for what, which queues can merge
once others are in, and the four answers behind the split. It works before any PR is written, from the queue headings
alone, because the user agrees to the split first.

Usage:
  python3 <skill-dir>/scripts/draw_plan.py [tasks.md path | feature name] [--root DIR] [--out FILE]

Writes pr-plan.html beside tasks.md unless --out names another file, and prints the text drawing.
Exit codes: 0 drawn, 1 nothing to draw, or a line it cannot read, 2 usage error.
"""

import argparse
import html
import json
import os
import re
import sys

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

from pr_plan import describe, goal_ends, problems, read_plan, read_queues
from validate_tasks import resolve_tasks

ANSWER_RE = re.compile(r"^\d+\.\s+\**([^*:]+?)\**\s*:\s*\**\s*(.+)$")
QUESTIONS = [("What are the sub-features?", "The queues"), ("What do they have in common?", "The bases"),
             ("Which services do they touch?", "How the bases are divided, and who reviews what"),
             ("Is this the most logical way to divide it?", "Whether to move a shared part, join two queues, or add a finish")]


def answers(lines):
    """The text of the numbered answers under `## Split`, in order."""
    out, inside = [], False
    for ln in (x.strip() for x in lines):
        if re.match(r"^#{1,3}\s", ln):
            inside = re.match(r"^##\s+Split\b", ln, re.IGNORECASE) is not None
            continue
        m = ANSWER_RE.match(ln) if inside else None
        if m:
            out.append(m.group(2).strip())
    return out


def waits_for(name, queues):
    """The queues that have to be merged before `name` can merge."""
    if name == "Finish":
        return [q for q in queues if q != name]
    if name.startswith("Base"):
        return ["Base 0"] if name != "Base 0" and "Base 0" in queues else []
    return [q for q in queues[name]["needs"] or [] if q in queues and q != name]


def titles_of(lines):
    """{PR id: what its line says, without the requirement IDs or the reason that follow the last dash}."""
    out = {}
    for ln in lines:
        m = re.match(r"^\s*-\s*\[[ xX]\]\s*\**\s*(PR\d+)\b\**\s*(.*)$", ln)
        if m:
            text = re.sub(r"\s+-\s+(?:none\b.*|(?:[A-Z][A-Z0-9]*-\d+[\s,.\dA-Z-]*))$", "", m.group(2))
            out[m.group(1)] = text.strip()
    return out


TEMPLATE = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "templates", "pr-plan.html")


def page(feature, lines, spec_lines):
    """The template with this plan's data in it. The page draws everything from that data."""
    plan, queues, titles = read_plan(lines), read_queues(lines), titles_of(lines)
    count = {k: sum(1 for q in queues if q.startswith(k)) for k in ("Base", "Queue")}
    total = sum(pr["size"] or 0 for pr in plan.values())
    kinds = [f"{n} {word} queue{'' if n == 1 else 's'}" for n, word in ((count["Base"], "base"), (count["Queue"], "feature")) if n]
    name = feature.replace("-", " ").replace("_", " ").strip()
    listed = {pr["queue"] for pr in plan.values()}
    # `products (about 3 PRs)` is the estimate for the split; once the PRs are listed it only cuts the name short.
    named = {q: re.sub(r"\s*\((?:about|~)[^)]*\)\s*$", "", queues[q]["title"], flags=re.IGNORECASE) if q in listed
             else queues[q]["title"] for q in queues}
    data = {
        "name": f"{name[:1].upper()}{name[1:]} PR queues",
        "count": (f"{len(plan)} PRs, about {total} lines, in " if plan else "") + " and ".join(kinds) + ".",
        "queues": [{"id": q, "title": named[q], "waits": waits_for(q, queues),
                    "prs": [{"id": pid, "title": titles.get(pid, ""), "service": pr["service"], "lines": pr["size"]}
                            for pid, pr in plan.items() if pr["queue"] == q]} for q in queues],
        "answers": [[question, answer, decides] for (question, decides), answer in zip(QUESTIONS, answers(lines))],
        "goals": [{"title": re.sub(r"^P\d+:\s*", "", title), "after": last, "queues": [plan[pid]["queue"] for pid in last]}
                  for title, last in goal_ends(lines, spec_lines)],
    }
    with open(TEMPLATE, encoding="utf-8") as f:
        text = f.read()
    # `<` cannot stand in a script block as it is: a title could close it.
    filled = json.dumps(data, ensure_ascii=False).replace("<", "\\u003c")
    return (text.replace("<title>PR queues</title>", f"<title>{html.escape(data['name'])}</title>", 1)
            .replace('id="plan">{}</script>', f'id="plan">{filled}</script>', 1))


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows writes a pipe in the ANSI code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    p = argparse.ArgumentParser(prog="draw_plan.py", description="Draw the queues of a tasks.md as a page and as text.")
    p.add_argument("target", nargs="?", default=None)
    p.add_argument("--root", default=".")
    p.add_argument("--out", default=None, help="the HTML file to write (default: pr-plan.html beside tasks.md)")
    args = p.parse_args(argv)
    path = resolve_tasks(args.target, args.root)
    if not path:
        print("draw_plan: could not locate a tasks.md. Pass a path or a feature name.", file=sys.stderr)
        return 2
    with open(path, encoding="utf-8", errors="replace") as f:
        lines = f.read().splitlines()
    fdir = os.path.dirname(os.path.abspath(path))
    spec, spec_lines = os.path.join(fdir, "spec.md"), []
    if os.path.isfile(spec):
        with open(spec, encoding="utf-8", errors="replace") as f:
            spec_lines = f.read().splitlines()
    wrong = problems(lines)
    if wrong:
        print("draw_plan: the drawing would not match the file\n" + "\n".join(f"  ERROR {w}" for w in wrong))
        return 1
    if not read_queues(lines):
        print("draw_plan: no `### Base 1:` or `### Queue A:` heading in the file - nothing to draw")
        return 1
    print("\n".join(describe(lines, spec_lines)))
    out = args.out or os.path.join(fdir, "pr-plan.html")
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(page(os.path.basename(fdir), lines, spec_lines))
    print(f"\nPage: {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
