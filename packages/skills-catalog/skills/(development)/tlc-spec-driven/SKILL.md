---
name: tlc-spec-driven
description: Feature planning and implementation with 4 adaptive phases (Specify, Design, Tasks, Execute). Auto-sizes depth by complexity. Asks every product decision before the spec is approved, writes testable requirements in EARS notation, parallel queues of small PRs with a gate and a commit each, and a test named after each requirement ID that proves it. Captures that come with the request bind, and each screen is judged against them. Deterministic Python scripts enforce the gates; the project's own tests run once at the end, and an independent Verifier reads the diff and reports only Major behavior a probe confirmed. Use when (1) planning features, (2) implementing PR by PR with verification, (3) validating an implementation against a spec. Triggers on "specify feature", "discuss feature", "design", "tasks", "implement", "validate", "verify work", "UAT", "record decision", "pause work", "resume work". Do NOT use for pure architecture decomposition analysis or standalone technical design documents.
license: CC-BY-4.0
metadata:
  author: Felipe Rodrigues - github.com/felipfr
  version: 5.5.0
---

# Tech Lead's Club - Spec-Driven Development

Plan and implement features with precision. Parallel queues of small PRs. Right tools. Zero ceremony.

```
┌──────────┐   ┌──────────┐   ┌─────────┐   ┌─────────┐
│ SPECIFY  │ → │  DESIGN  │ → │  TASKS  │ → │ EXECUTE │
└──────────┘   └──────────┘   └─────────┘   └─────────┘
   required      optional*      optional*     required

* Agent auto-skips when scope doesn't need it
```

## Critical Rules (read before acting)

**Loading this skill's files.** Reference files live under `references/` in this skill's own directory (where this `SKILL.md` resides). Resolve them relative to the skill directory, never the workspace root. When a step tells you to read a reference, read it to the end before acting.

**Running this skill's scripts.** Every `scripts/*.py` lives under that same skill directory: run `python3 <skill-dir>/scripts/<name>.py ...`, never `python3 scripts/...` from the project root. Project data under `.specs/` is read and written relative to the project root (pass `--root` when the cwd is elsewhere). Run a script rather than read it: its messages say what to change. On Windows, where `python3` may be the Microsoft Store alias, run `python` or `py -3`.

**Execution contract - every PR, non-negotiable (holds even if you do not open the reference files):**

1. **Ask, then stop for approval.** Every gray area that is the user's - scope, product behaviour, a departure from a binding source - is asked before the spec is presented; an assumption never stands in for one. There are three stops for a human: approving the spec, the design and the tasks, each when the feature has that file. Tasks has one more before it: the user agrees to the split into queues before any task is written. When nobody is there to answer, end your turn with the questions. Each approval is written as `**Approved**: <date> - user: "<their words>"` in spec.md, design.md and tasks.md; one the user did not give is never written. Every answer goes into its file in the turn it arrives, quoted verbatim under spec.md `## Answers` with the criteria that carry it - the chat does not survive a compaction. An Assumptions row with `Confirmed? n` is a question not yet asked: ask it before the approval; none survives it.
2. **The plan is read cold before it is built.** A feature with a `design.md` and no binding capture gets one fresh sub-agent that never saw the chat. It reports what contradicts the code, what nobody decided and the failures nothing handles; you resolve each finding as fixed, contested with a file, or escalated to the user. Only then is the design presented for approval. One round ([review.md](references/review.md)).
3. Tests derive from the spec's acceptance criteria and assert spec-defined outcomes - they never mirror the implementation.
4. A feature is divided into queues of small PRs that move at the same time: a base per service for what they share, a queue per sub-feature that waits only for the base, and a finish when something has to be switched on ([tasks.md](references/tasks.md)). One session builds one queue, PR by PR; each PR changes one service, stays within the repo's size, and names the requirements it finishes. When the last PR of a goal is done, `check_proofs.py --closed` proves that goal before the next PR. The gate must pass before a PR is done - the test runner decides, not self-assessment. One commit per PR, with `tasks.md` marked complete before it - and inside it when the repo tracks `.specs/`; where the repo ignores `.specs/`, the commit holds only the code and its tests, and never forces them in. Never two PRs in one commit; never weaken, skip, or delete tests to make them pass - `check_commit.py` refuses a commit that does.
5. **Every requirement has a test named after its ID** (`BILL-02 suspends the account on a failed charge`). tasks.md names the commands that run the feature's tests and print each test's name, one `**Run <name>**:` line each; what a test does not prove - a screen's picture, a walk - goes in an optional `## Checks`, naming the requirement it covers. After the LAST PR, `check_proofs.py` runs each `Run` line once at `HEAD`, one at a time, passes each requirement whose ID a green run prints, and runs the build; then a fresh **Verifier** (author ≠ verifier) runs **always**, never prompted - it reads the diff against the spec and the user's quoted answers, confirms each suspected Major behavior with one throwaway probe at `HEAD`, and reports only what a probe showed wrong; anything else, a weak test included, is a note. Done means every finding is closed by a commit, or by the user's decision in their words, and `validate_verification.py` exits 0.
6. **A screen is held to its design.** A capture that comes with the request binds unless the user called it inspiration; its criterion cites the capture file. Each state a capture draws is saved as `captures/<capture>.running.png` from a browser window at the capture's size - an image resized afterwards shows another layout - and a fresh screens sub-agent retakes and judges it ([verify-screens.md](references/verify-screens.md)).
7. **Where rules run.** Every rule that changes what a user sees - including filtering, searching, sorting and counting - runs in a layer the repo's tests reach.
8. **Blast radius:** approving a spec, a design or tasks authorizes local implementation and local commits only. `git push`, force-push, deploy, production DB changes, and other remote or destructive operations need an explicit go-ahead for that action.

**Deterministic gates run before human review - not from memory.** A non-zero exit means STOP and fix:

| When | Command |
| --- | --- |
| Before presenting the spec | `validate_spec.py <feature>` - the size and its reason, EARS criteria each starting with its requirement ID, `## Must never` rows each proven by a criterion, `## External behavior` rows each verified (an `assumed` one blocks), filled assumptions, no `n` row left unasked, no `y` with no quoted answer, `## Answers` quoted and carried, and with captures: binding or quoted, cited, shown, departures approved |
| Before presenting the tasks | `validate_tasks.py <feature>` - a design.md when the size is Large or Complex, the plan read cold unless a capture binds (design.md `**Reviewed**:`, no review.md finding open), the design approved in the user's words, each spec `Must never` row has a mechanism in design.md, its `## What Changes` tables can be read, the split agreed in the user's words, no more than three PRs unless the size is Large or Complex, no queue waiting for another, each PR with its service, its size and the IDs it closes or why none, every requirement closed by one PR, `PR gate`, `Run` and `**Build**:` lines, a proof on each optional check |
| When you show the design | `draw_design.py <feature>` - what changes, as a C4 map to publish and as text; `--page <saved page>` lists the edits the user made on it, to copy into design.md first |
| When you show the split or the tasks | `draw_plan.py <feature>` - the queues as a page to publish, and as text |
| Before the first PR | `validate_tasks.py <feature> --execute` - the same checks, the spec, design and tasks each approved in the user's words, and the `**Build**:` line run once: red before any change stops. Run it with no `tasks.md` too: `spec.md` then owes the `**Build**:` line. Small has no `spec.md` and skips it |
| Before each commit | `check_commit.py --message "<msg>"` - the message, and no test deleted, skipped, suppressed or with assertions lost against `HEAD`; it also prints what follows the last PR |
| When the last PR of a goal is done | `check_proofs.py <feature> --closed` (`--queue "Queue B"` when queues are built in several sessions) - the requirements of the PRs checked off, no build |
| After the last PR, and after the fix | `check_proofs.py <feature>` - one row per requirement, writes `proofs.md` |
| Before declaring the feature done | `validate_verification.py <feature>` - proofs green at the last code commit (only `.specs/` files other than spec.md and tasks.md may change after it), clean tree, findings closed (a commit, or the user's words), a Large or Complex feature has its design.md and tasks.md, pictures judged in round 1 or 2 (a row the user accepted passes), walk logged, every approval written |
| After editing a script or a template | `selftest.py` |

Skip a script only when no code-execution tool is available; then perform the same checks by reading the artifact.

**Before Execute:** read [implement.md](references/implement.md) completely and run `validate_tasks.py <feature> --execute` (not for Small), which also requires every approval in the user's words. The PRs are built in the main window, one at a time.

**Write each fact once.** A criterion lives in spec.md, a user's answer under `## Answers`, a build decision in design.md, how the repo tests in STATE.md `## Testing`, the queues and their PRs in tasks.md. Every other file names it by its ID; nothing is copied to be kept in step by hand.

## Auto-Sizing: The Core Principle

**The complexity determines the depth, not a fixed pipeline.** Before starting any feature, assess its scope, say the size to the user, and apply only what's needed:

| Scope       | What                     | Specify                                                 | Design                                          | Tasks                         | Execute                                               |
| ----------- | ------------------------ | ------------------------------------------------------- | ----------------------------------------------- | ----------------------------- | ----------------------------------------------------- |
| **Small**   | ≤3 files, one sentence   | One-liner spec (inline)                                 | Skip                                            | Skip                          | Implement + verify inline                             |
| **Medium**  | Clear feature, ≤3 PRs    | Spec (brief)                                            | Skip - design inline                            | Skip - PRs implicit           | Implement + verify                                    |
| **Large**   | More than 3 PRs          | Full spec + requirement IDs                             | Today and after, per level + components         | PRs + checks                  | Implement + verify per PR                             |
| **Complex** | Ambiguity, new domain    | Full spec + [discuss gray areas](references/discuss.md) | [Research](references/design.md) + architecture | PRs + checks                  | Implement + [interactive UAT](references/validate.md) |

**Rules:**

- **The number of PRs separates Medium from Large**, not the number of services or queues: count the base, the queues and the finish together, and three or fewer is never Large. Estimate it before the spec is written and put it in the reason: `Large - about 5 PRs, <why>`
- **Specify and Execute are always required** - you always need to know WHAT and DO it
- **Large and Complex always have a design.md and a tasks.md**: `validate_tasks.py` refuses them without, because each stop hangs on its file
- **Design is skipped** for Small, and for Medium when the change is straightforward (no architectural decisions, no new patterns)
- **Tasks is skipped** for Small, and for Medium when there are ≤3 obvious PRs (they become implicit in Execute); the `Run` and `**Build**:` lines then go at the end of `spec.md`
- **Discuss is triggered within Specify** when the agent detects gray areas that need user input, or when the feature has any implicit-requirement dimension present (persistence/state, external calls, auth, payments, concurrency, state transitions)
- **Interactive UAT is triggered within Execute** only for user-facing features with complex behavior

**The user knows the size.** It decides which stops they get, so it is never picked in silence:

- **Say the size when you present the spec:** the size, why, and the stops it brings. Write it as `**Size**: <size> - <reason>` in spec.md. For Small there is no spec.md: say it in chat, in one line. Change it when the user asks.
- **Judge the size again** when the spec, the design, the split or the tasks are finished, and when the build shows more work than planned.
- **When it changes,** tell the user the new size, why it changed and which stops that adds or drops, and update the `**Size**:` line in the same turn.
- **When it gets smaller,** ask the user before you drop a stop, and keep the stop until they agree.

**Safety valve:** Even when Tasks is skipped, Execute ALWAYS starts by listing the PRs inline (see [implement.md](references/implement.md)). If that listing reveals more than three PRs, STOP: the feature is Large, so tell the user, and write the `design.md` and the `tasks.md` it owes.

## .specs Structure

```
.specs/
├── STATE.md            # Project memory: Decisions log (AD-NNN), ## Testing (once per repo), ## Commits (the repo's own commit format), Handoff snapshot
├── LESSONS.md          # Self-improving lessons playbook (rendered by scripts/lessons.py - do not hand-edit)
├── lessons.json        # Canonical lessons state (machine-owned)
└── features/
    └── [feature]/
        ├── spec.md          # Size, Must never, External behavior, criteria each starting with its ID, Answers quoted, Differences from the source, Sources
        ├── captures/        # binding design files, and <capture>.running.png pictures
        ├── context.md       # User decisions for gray areas (only when discuss is triggered)
        ├── design.md        # Today and after for each level that changes, what it means for the existing parts, components, and the mechanism behind each Must never row (only for Large/Complex)
        ├── design-map.html # drawn by draw_design.py from design.md; the published page can be edited, this file never
        ├── review.md        # the cold reviewer's findings, each resolved
        ├── tasks.md         # Gate, Run and Build lines; the split, the queues and their PRs; ## Handoff
        ├── pr-plan.html    # drawn by draw_plan.py from tasks.md, never edited or committed
        ├── proofs.md        # written by check_proofs.py: every proof at HEAD, and each run's output
        ├── screens.md       # the screens sub-agent's inventory and verdict, per picture
        └── verification.md  # the Verifier's findings, each closed by a commit, and its notes
```

**Create artifacts lazily.** Write each file only when its phase produces content - never scaffold empty `context.md`, `design.md`, or `tasks.md` up front. Absence is the correct state for a skipped phase.

## Workflow

**New feature:**

1. Specify → (Design) → (Tasks) → Execute (depth auto-sized)

**Resume work - a new session, or after a compaction:**

1. Re-read this file, then the reference for the phase the files show. A summary keeps the task, not these rules.
2. Read `.specs/STATE.md` Decisions and the feature's files - `spec.md`, `design.md` and `tasks.md` (their `**Approved**:` lines, marks and `## Handoff`), `proofs.md`, `verification.md`, `screens.md` - and reconcile them against git: evidence wins over a note. Where each file puts you: [memory.md](references/memory.md).
3. After a compaction in the middle of a run, continue when the files and git agree; stop only on a conflict. In a new session, propose the reconciled next step before writing code.

## Context Loading Strategy

Load only what the current step needs:

- `.specs/STATE.md` - Decisions section (read at Specify and Design, re-read on resume); Handoff section (read on resume only)
- confirmed lessons - load at Specify and Design via `python3 <skill-dir>/scripts/lessons.py list --status confirmed` ([lessons.md](references/lessons.md)); confirmed only, never candidates
- spec.md, context.md, design.md, tasks.md - when the step works from them

Never load several feature specs or several architecture docs at once.

## Sub-Agent Delegation

**PRs run in the main window**, one at a time; no worker sub-agents. Queues run in parallel in sessions the user starts, one each ([implement.md](references/implement.md), step 1). A queue too long for one window goes on in a new session, from the files.

**Verifier and screens sub-agent (always-on, never prompted):** after the final PR, run `check_proofs.py`, then dispatches both in parallel over the same `HEAD` - the Verifier with [validate.md](references/validate.md), the screens sub-agent with [verify-screens.md](references/verify-screens.md) when a criterion cites a capture. Each dispatch is written on the `**Dispatched:**` line of tasks.md `## Handoff` before it is sent, so a compacted session waits instead of sending a second. Every finding is fixed in one pass; round 2 is `check_proofs.py` again and the screens sub-agent on the rows that differed, with `**Round**: 2` in screens.md. No second Verifier and no third round - not for a fix, nor for the user's decision on a finding, which is built in that fix pass and proven by `check_proofs.py`; what still fails goes to the user. A Verifier that finds a report already judged at another commit refuses. Then the gate, then lessons ([lessons.md](references/lessons.md)).

**Model tier per role** (only if the harness supports choosing a model per sub-agent): Design on a high-reasoning tier, the Verifier mid-to-high. Rubric in [sub-agents.md](references/sub-agents.md).

**Standalone fallback:** without sub-agents, run `validate.md` and `verify-screens.md` each in a new session after the final commit and write `self-verified` in the report; the gate warns.

## Commands

**Feature-level (auto-sized):**
| Trigger Pattern | Reference |
|----------------|-----------|
| Specify feature, define requirements | [specify.md](references/specify.md) |
| Discuss feature, capture context, how should this work | [discuss.md](references/discuss.md) |
| Design feature, architecture | [design.md](references/design.md) |
| Break into tasks, create tasks | [tasks.md](references/tasks.md) |
| Implement PR, build, execute | [implement.md](references/implement.md) |
| Validate, verify, test, UAT, walk me through it | [validate.md](references/validate.md) |
| Judge the screens against the design | [verify-screens.md](references/verify-screens.md) |

**Memory:**
| Trigger Pattern | Reference |
|----------------|-----------|
| Record decision, this is a project-level decision | [memory.md](references/memory.md) |
| Pause work, end session, I need to stop | [memory.md](references/memory.md) |
| Resume work, continue, pick up where we left off | [memory.md](references/memory.md) |
| Load lessons, what have we learned, apply past lessons | [lessons.md](references/lessons.md) |
| Record lesson, distill lessons (runs after the gate) | [lessons.md](references/lessons.md) |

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

## Output Behavior

**Do the work; do not narrate the machinery.** Produce the right artifact for the phase instead of announcing the phase. The user judges the output.

**Write generated artifacts in a plain, decided voice.** Specs, decisions, reports, commit messages and chat summaries follow the writing rules in [coding-principles.md](references/coding-principles.md): lead with the verdict, state decisions definitively, cut filler and hedging. Section headings stay in English; prose follows the project; identifiers are never translated.
