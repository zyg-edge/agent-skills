#!/usr/bin/env python3
"""
draw_plan.py - draw the queues of a tasks.md for the user: a page to click through, and the same as text.

The page is one self-contained HTML file with no network access, so it can be published where the agent
has a tool for that, or opened from disk. It shows the queues side by side, which of them can merge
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
QUESTIONS = ["What are the sub-features?", "What do they have in common?", "Which services do they touch?",
             "Is this the most logical way to divide it?"]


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


STYLE = """
:root{--bg:#f4f6f6;--card:#fff;--fg:#16262b;--muted:#54686e;--line:#c3d0d2;--done:#1f6b5c;--done-fg:#fff;
--ready:#9a5200;--ready-bg:#fff1da}
@media (prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0f1a1d;--card:#172529;--fg:#e4eeee;
--muted:#9bb0b4;--line:#3a4e53;--done:#5cc2aa;--done-fg:#08211c;--ready:#f3b255;--ready-bg:#3a2a10;color-scheme:dark}}
:root[data-theme="dark"]{--bg:#0f1a1d;--card:#172529;--fg:#e4eeee;--muted:#9bb0b4;--line:#3a4e53;--done:#5cc2aa;
--done-fg:#08211c;--ready:#f3b255;--ready-bg:#3a2a10;color-scheme:dark}
*{box-sizing:border-box}
body{margin:0;background:var(--bg);color:var(--fg);font:16px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
main{max-width:1080px;margin:0 auto;padding-block:32px 56px;padding-left:max(16px,env(safe-area-inset-left,0px));
padding-right:max(16px,env(safe-area-inset-right,0px));display:grid;gap:36px}
main>*{min-width:0}h1,h2,h3,p,ol,ul{margin:0}
h1{font-size:28px;line-height:1.2;overflow-wrap:anywhere}h2{font-size:20px}h3{font-size:15px}
header,section{display:grid;gap:12px}.muted{color:var(--muted)}
.steps{display:flex;flex-wrap:wrap;gap:8px}
button{font-family:inherit;font-size:14px;font-weight:600;line-height:1.2;color:var(--fg);background:var(--card);border:1px solid var(--line);
border-radius:6px;padding:11px 14px;cursor:pointer}
button[aria-pressed="true"]{background:var(--fg);color:var(--bg)}
button:disabled{opacity:.55;cursor:default}
button:focus-visible{outline:3px solid var(--ready);outline-offset:2px}
#say{min-height:3em}
.board{display:grid;gap:28px;grid-template-columns:repeat(auto-fit,minmax(min(100%,260px),1fr));align-items:start}
.phase{display:grid;gap:16px;align-content:start;min-width:0}
.phase>h2{font-size:14px;color:var(--muted);border-bottom:3px solid var(--line);padding-bottom:6px}
.queue{display:grid;gap:8px;min-width:0}.queue ol{list-style:none;padding:0;display:grid;gap:18px}
.queue li{position:relative;background:var(--card);border:2px dashed var(--line);border-radius:6px;padding:10px 12px;
display:grid;gap:2px;overflow-wrap:anywhere}
.queue li+li::before{content:"\\2193";position:absolute;top:-21px;left:14px;font-size:14px;line-height:20px;color:var(--muted)}
.queue li.ready{background:var(--ready-bg);border:2px solid var(--ready)}
.queue li.done{background:var(--done);border:2px solid var(--done);color:var(--done-fg)}
.small{font-size:14px;color:var(--muted)}.done .small{color:inherit}
.state{font-size:14px;font-weight:700}.ready .state{color:var(--ready)}
dl{margin:0;display:grid;gap:14px}dt{font-weight:600}dd{margin:0;overflow-wrap:anywhere}ul{padding-left:20px}
"""

SCRIPT = """
const D=JSON.parse(document.getElementById("plan").textContent),names=Object.keys(D);
const cards=[...document.querySelectorAll("[data-card]")];
const buttons=[...document.querySelectorAll("[data-merge]")];
const list=a=>a.length<2?a.join(""):a.slice(0,-1).join(", ")+" and "+a[a.length-1];
const full=q=>q+(D[q].prs.length?" ("+D[q].prs.join(", ")+")":"");
let merged=new Set();
const open=q=>D[q].waits.filter(w=>!merged.has(w));
function show(){
  const ready=names.filter(q=>!merged.has(q)&&!open(q).length);
  buttons.forEach(b=>{const q=b.dataset.merge;b.setAttribute("aria-pressed",merged.has(q));b.disabled=open(q).length>0});
  cards.forEach(c=>{
    const q=c.dataset.queue,done=merged.has(q),now=ready.includes(q);
    c.className=done?"done":now?"ready":"";
    c.querySelector(".state").textContent=done?"Merged":now?"Ready to merge":"Waits for "+list(open(q));
  });
  document.getElementById("say").textContent=ready.length
    ?"Can merge now: "+list(ready.map(full))+"."+(ready.some(q=>D[q].prs.length>1)?" The PRs of a queue go in together, in order.":"")
    :merged.size===names.length?"Every PR is in. The whole feature is checked once at the end.":"Nothing can merge: these queues wait for each other.";
}
buttons.forEach(b=>b.addEventListener("click",()=>{
  const q=b.dataset.merge;
  if(!merged.delete(q))merged.add(q);
  // Taking a base back also takes back what stands on it.
  for(let n=-1;n!==merged.size;){n=merged.size;merged=new Set([...merged].filter(m=>!open(m).length))}
  show();
}));
show();
"""


def page(feature, lines, spec_lines):
    plan, queues, titles = read_plan(lines), read_queues(lines), titles_of(lines)
    esc = html.escape
    # Before the PRs are written each queue is one card, named after the queue.
    cards = {q: [pid for pid, pr in plan.items() if pr["queue"] == q] or [q] for q in queues}
    state = {q: {"waits": waits_for(q, queues), "prs": [c for c in cards[q] if c in plan]} for q in queues}
    count = {k: sum(1 for q in queues if q.startswith(k)) for k in ("Base", "Queue")}

    phases = [("Base", "What the queues stand on"), ("Queue", "The sub-features"), ("Finish", "Last")]
    board = []
    for kind, label in phases:
        members = [q for q in queues if q.startswith(kind)]
        if not members:
            continue
        board.append(f'<div class="phase"><h2>{esc(label)}</h2>')
        for q in members:
            waits = waits_for(q, queues)
            after = "every queue" if q == "Finish" else " and ".join(waits)
            title = f"{q}: {queues[q]['title']}" if queues[q]["title"] else q
            board.append(f'<div class="queue"><h3>{esc(title)}</h3>'
                         + (f'<p class="small">After {esc(after)}</p>' if after else "") + "<ol>")
            for c in cards[q]:
                pr = plan.get(c)
                size = f", ~{pr['size']} lines" if pr and pr["size"] else ""
                detail = f"{pr['service'] or 'service not named'}{size}" if pr else "PRs are listed once the split is agreed"
                head = f"<strong>{esc(c)}</strong> {esc(titles.get(c, ''))}" if pr else f"<strong>{esc(q)}</strong>"
                board.append(f'<li data-card="{esc(c)}" data-queue="{esc(q)}"><span>{head}</span>'
                             f'<span class="small">{esc(detail)}</span><span class="state"></span></li>')
            board.append("</ol></div>")
        board.append("</div>")

    buttons = "".join(f'<button type="button" data-merge="{esc(q)}" aria-pressed="false">{esc(q)}</button>' for q in queues)
    given = answers(lines)
    why = "".join(f"<div><dt>{esc(q)}</dt><dd>{esc(a)}</dd></div>" for q, a in zip(QUESTIONS, given))
    ends = "".join(f"<li>{esc(title)}: after {esc(' and '.join(last))}</li>" for title, last in goal_ends(lines, spec_lines))
    # `<` cannot stand in a script block as it is: a title could close it.
    data = json.dumps(state).replace("<", "\\u003c")
    total = sum(pr["size"] or 0 for pr in plan.values())
    what = f"{len(plan)} PRs, about {total} lines, in " if plan else ""
    # No html, head or body tags: the browser adds them, and a host that wraps the page in its own keeps it valid.
    return f"""<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1,viewport-fit=cover">
<title>{esc(feature)} PR plan</title>
<style>{STYLE}</style>
<main>
<header><h1>{esc(feature)} PR plan</h1>
<p>{what}{count["Base"]} base queue{"" if count["Base"] == 1 else "s"} and {count["Queue"]} feature queue{"" if count["Queue"] == 1 else "s"}. {"Line counts are estimates." if plan else ""}</p></header>
<section><h2>What can merge, and when</h2><p class="muted">Choose a queue to mark it as merged and see what that lets in next.</p>
<div class="steps" role="group" aria-label="Queues merged">{buttons}</div>
<p id="say" aria-live="polite"></p><div class="board">{"".join(board)}</div></section>
{f'<section><h2>Why it is divided this way</h2><dl>{why}</dl></section>' if why else ""}
{f'<section><h2>When each goal is done</h2><ul>{ends}</ul></section>' if ends else ""}
</main><script type="application/json" id="plan">{data}</script><script>{SCRIPT}</script>
"""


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
