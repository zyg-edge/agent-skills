---
name: tlc-spec-driven
description: Feature planning and implementation with 4 adaptive phases (Specify, Design, Tasks, Execute). Auto-sizes depth by complexity. Asks every product decision before the spec is approved, writes testable requirements in EARS notation, parallel queues of small PRs with a gate and a commit each, and a test named after each requirement ID that proves it. Captures that come with the request bind, and each screen is judged against them. Deterministic Python scripts enforce the gates; the project's own tests run once at the end, and an independent Verifier reads the diff and reports only Major behavior a probe confirmed. Use when (1) planning features, (2) implementing PR by PR with verification, (3) validating an implementation against a spec. Triggers on "specify feature", "discuss feature", "design", "tasks", "implement", "validate", "verify work", "UAT", "record decision", "pause work", "resume work". Do NOT use for pure architecture decomposition analysis or standalone technical design documents.
license: CC-BY-4.0
metadata:
  author: Felipe Rodrigues - github.com/felipfr
  version: 5.6.0
---

# Tech Lead's Club - Spec-Driven Development

```
┌──────────┐   ┌──────────┐   ┌─────────┐   ┌─────────┐
│ SPECIFY  │ → │  DESIGN  │ → │  TASKS  │ → │ EXECUTE │
└──────────┘   └──────────┘   └─────────┘   └─────────┘
   required      optional*      optional*     required

* Agent auto-skips when scope doesn't need it
```

## Critical Rules (read before acting)

**Files and scripts.** `<skill-dir>` is the directory that holds this `SKILL.md`. References live in `<skill-dir>/references/`; when a step tells you to read one, read it to the end before acting. Scripts run as `python3 <skill-dir>/scripts/<name>.py ...`, never `python3 scripts/...`; on Windows, where `python3` may be the Microsoft Store alias, use `python` or `py -3`. `.specs/` is relative to the project root (pass `--root` when the cwd is elsewhere). Run a script rather than read it: its messages say what to change.

**The contract. It holds for every PR, even if you never open a reference:**

1. **Ask, then stop for approval.** Every gray area that is the user's - scope, product behaviour, a departure from a binding source - is asked before the spec is presented; an assumption never stands in for one. When nobody is there to answer, end your turn with the questions. There are three stops for a human: the spec, the design and the tasks, each when the feature has that file. Before any task is written, the user also agrees to the split into queues. An approval is written in its file as `**Approved**: <YYYY-MM-DD> - user: "<their words>"`; one the user did not give is never written. Every answer goes into its file in the turn it arrives, verbatim under spec.md `## Answers` with the criteria that carry it: the chat does not survive a compaction. An Assumptions row with `Confirmed? n` is a question not yet asked, and none survives the approval.
2. **The plan is read cold before it is built.** A feature with a `design.md` and no binding capture gets one round with one fresh sub-agent that never saw the chat. Every finding is resolved before the design is presented ([review.md](references/review.md)).
3. **Tests derive from the spec's criteria** and assert the outcomes the spec defines; they never mirror the implementation. Never weaken, skip or delete a test to make it pass.
4. **Queues of small PRs move at the same time:** a base per service for what they share, a queue per sub-feature that waits only for the base, and a finish when something has to be switched on ([tasks.md](references/tasks.md)). One session builds one queue, PR by PR, in the main window, with no worker sub-agents; the user starts a session for each other queue. Each PR changes one service, stays within the repo's size and names the requirements it finishes.
5. **The gate passes before a PR is done:** the test runner decides, not self-assessment. One commit per PR, never two PRs in one, with its box in `tasks.md` checked before the commit, and inside it when the repo tracks `.specs/`. Where the repo ignores `.specs/`, never force it in.
6. **Every requirement has a test named after its ID** (`BILL-02 suspends the account on a failed charge`), and `check_proofs.py` proves each one by that name. What a test does not prove goes in an optional `## Checks`.
7. **Author is not verifier.** After the last PR and a green `check_proofs.py`, a fresh Verifier always runs, once, never prompted. It reports only wrong behavior that a probe confirmed. Done means every finding is closed by a commit, or by the user's words, and `validate_verification.py` exits 0 ([implement.md](references/implement.md) step 10).
8. **A screen is held to its design.** A capture that comes with the request binds unless the user called it inspiration, and its criterion cites the file. A fresh screens sub-agent retakes and judges each state it draws ([verify-screens.md](references/verify-screens.md)).
9. **Every rule that changes what a user sees** - filtering, searching, sorting and counting included - runs in a layer the repo's tests reach.
10. **Blast radius:** approving a spec, a design or tasks authorizes local implementation and local commits only. `git push`, force-push, deploy, production DB changes, and any other remote, externally visible or destructive operation need an explicit go-ahead for that action.

**The scripts are the gates.** A non-zero exit means STOP and fix:

| When | Command |
| --- | --- |
| Before presenting the spec | `validate_spec.py <feature>` |
| When you show the design | `draw_design.py <feature>`; `--page <saved page>` lists the edits the user made on it, to copy into design.md first |
| When you show the split or the tasks | `draw_plan.py <feature>` |
| Before presenting the tasks | `validate_tasks.py <feature>` |
| Before the first PR, with no `tasks.md` too (Small has no `spec.md` and skips it) | `validate_tasks.py <feature> --execute` |
| Before each commit | `check_commit.py --message "<msg>"` |
| When the last PR of a goal is done, before the next PR | `check_proofs.py <feature> --closed` (`--queue "Queue B"` when queues are built in several sessions) |
| After the last PR, and after the fix | `check_proofs.py <feature>`, which writes `proofs.md` |
| Before declaring the feature done | `validate_verification.py <feature>` |
| After editing a script or a template | `selftest.py` |

Skip a script only when no code-execution tool is available; then make the same checks by reading the artifact. The reference for each phase lists them.

**Write each fact once.** A criterion lives in spec.md, a user's answer under its `## Answers`, a build decision in design.md, how the repo tests in STATE.md `## Testing`, the queues and their PRs in tasks.md. Every other file names it by its ID.

## Auto-Sizing

**The complexity determines the depth.** Before starting a feature, assess its scope, say the size to the user, and apply only what it needs:

| Scope | What | Specify | Design | Tasks | Execute |
| --- | --- | --- | --- | --- | --- |
| **Small** | ≤3 files, one sentence | One-liner spec, in chat | Skip | Skip | Implement + verify inline |
| **Medium** | Clear feature, ≤3 PRs | Brief spec | Skip - design inline | Skip - PRs implicit | Implement + verify |
| **Large** | More than 3 PRs | Full spec + requirement IDs | Today and after, per level + components | PRs + checks | Implement + verify per PR |
| **Complex** | Ambiguity, new domain | Full spec + [discuss gray areas](references/discuss.md) | [Research](references/design.md) + architecture | PRs + checks | Implement + [interactive UAT](references/validate.md) |

- **The number of PRs separates Medium from Large,** not the number of services or queues: count the base, the queues and the finish together, and three or fewer is never Large. Estimate it before the spec is written and put it in the reason: `Large - about 5 PRs, <why>`.
- **Specify and Execute are always required.** Large and Complex always have a design.md and a tasks.md.
- **Medium gets a design** when the change is not straightforward (an architectural decision, a new pattern, component interactions to plan), and tasks when its PRs are not obvious. With no tasks.md, two kinds of line go at the end of `spec.md`: one `**Run <name>**:` line for each command that runs the feature's tests and prints each test's name, and the `**Build**:` line. Execute then starts by listing the PRs. More than three makes the feature Large.
- **Discuss runs within Specify** when there are gray areas that need the user, or when the feature has any of these: persistence or state, external calls, auth, payments, concurrency, state transitions.
- **Interactive UAT runs within Execute** only for user-facing features with complex behavior.

**The user knows the size,** because it decides which stops they get:

- **Say it when you present the spec:** the size, why, and the stops it brings. Write it as `**Size**: <size> - <reason>` in spec.md; for Small, say it in chat in one line. Change it when the user asks.
- **Judge it again** when the spec, the design, the split or the tasks are finished, and when the build shows more work than planned.
- **When it changes,** tell the user the new size, why, and which stops that adds or drops, and update the `**Size**:` line in the same turn. A feature that became Large owes its `design.md` and `tasks.md` before the build goes on.
- **When it gets smaller,** keep each stop until the user agrees to drop it.

## .specs Structure

```
.specs/
├── STATE.md            # Project memory: Decisions log (AD-NNN), ## Testing (once per repo), ## Commits (the repo's own commit format), Handoff snapshot
├── LESSONS.md          # Self-improving lessons playbook (rendered by scripts/lessons.py - do not hand-edit)
├── lessons.json        # Canonical lessons state (machine-owned)
└── features/
    └── [feature]/
        ├── spec.md          # Size, For you (what the user reads), Must never, External behavior, criteria each starting with its ID, Answers quoted, Differences from the source, Sources
        ├── captures/        # binding design files, and <capture>.running.png pictures
        ├── context.md       # User decisions for gray areas (only when discuss is triggered)
        ├── design.md        # Today and after for each level that changes, what it means for the existing parts, components, and the mechanism behind each Must never row (only for Large/Complex)
        ├── design-map.html  # drawn by draw_design.py from design.md; the published page can be edited, this file never
        ├── review.md        # the cold reviewer's findings, each resolved
        ├── tasks.md         # Gate, Run and Build lines; the split, the queues and their PRs; ## Handoff
        ├── pr-plan.html     # drawn by draw_plan.py from tasks.md, never edited or committed
        ├── proofs.md        # written by check_proofs.py: every proof at HEAD, and each run's output
        ├── screens.md       # the screens sub-agent's inventory and verdict, per picture
        └── verification.md  # the Verifier's findings, each closed by a commit, and its notes
```

Write each file only when its phase produces content; never scaffold an empty one.

## Workflow

**New feature:** Specify → (Design) → (Tasks) → Execute.

**Resume, in a new session or after a compaction:** re-read this file, because a summary keeps the task and not these rules, then follow Resume in [memory.md](references/memory.md). Evidence in the files and git wins over a note.

**Load only what the current step needs.** Never load several feature specs or several architecture docs at once.

| The user says | Read |
| --- | --- |
| Specify feature, define requirements | [specify.md](references/specify.md) |
| Discuss feature, capture context, how should this work | [discuss.md](references/discuss.md) |
| Design feature, architecture | [design.md](references/design.md) |
| Break into tasks, create tasks | [tasks.md](references/tasks.md) |
| Implement PR, build, execute | [implement.md](references/implement.md), completely, before any code |
| Validate, verify, test, UAT, walk me through it | [validate.md](references/validate.md) |
| Judge the screens against the design | [verify-screens.md](references/verify-screens.md) |
| Record decision, pause work, end session, resume work, continue | [memory.md](references/memory.md) |
| A commit message is refused, or the project's first commit | [commit-format.md](references/commit-format.md) |
| Load, record or distill lessons | [lessons.md](references/lessons.md) |

**Model tier,** only when the harness can choose a model per sub-agent: a high-reasoning tier for Design, mid-to-high for Specify, Tasks and the Verifier, and never the cheapest for the Verifier. No gate depends on it.

## Knowledge

Facts you look up, decisions you ask. Look in the codebase and its conventions first, then the project docs and `.specs/STATE.md`, then library documentation, then the web. Never invent an API, a pattern or a behaviour: "I could not find documentation for this" beats a plausible fabrication, and anything you could not confirm is said to be uncertain.

## Requires

| Needs | For | Without it |
| --- | --- | --- |
| Python 3.8+ (standard library only) | every script | the gates do not run; the phases still apply |
| git | `check_proofs.py` (HEAD, clean tree) | no HEAD check: say so in the report |
| bash (Git for Windows' on Windows) | `check_proofs.py` runs proofs and the `Build:` line in bash with pipefail, so a pipeline fails when any command in it does | proofs run in `/bin/sh` or `cmd.exe`, a proof with a pipe is refused, and the script warns |
| sub-agents | the Verifier and the screens sub-agent | run inline; verify in a new session and write `self-verified` |
| a model that reads images | binding captures and the screens sub-agent | ask the user to describe each state; hand the pictures to the user |
| a browser the agent can drive | the walk and the pictures | hand the steps to the user |

Test runners: none is built in. `check_proofs.py` runs the commands tasks.md names as the project runs them, one at a time, with no timeout; a run's own parallelism is whatever the project configured ([tasks.md](references/tasks.md)).

## Output

Do the work; do not narrate the machinery or announce the phase. Specs, decisions, reports, commit messages and chat summaries follow the writing rules in [coding-principles.md](references/coding-principles.md). Section headings stay in English; prose follows the project; identifiers are never translated.
