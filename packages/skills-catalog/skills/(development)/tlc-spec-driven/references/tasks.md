# Tasks

**Goal**: Divide the feature into queues of small PRs that move at the same time, so no agent and no reviewer waits for another. Each requirement is proven by a test named after its ID.

**Skip this phase when:** The size is not Large or Complex and there are ≤3 obvious PRs. In that case, the PRs are implicit - go straight to Execute and list them inline in your implementation plan.

**Write each fact once.** tasks.md holds what no other file holds: the split, the queues and their PRs, the gate commands and the live `## Handoff`. What a requirement means lives in spec.md, how it is built in design.md, how the repo tests in `.specs/STATE.md`. A PR names the IDs it closes; it does not restate them.

## Base, queues, finish

```
Base 1   PR1 <- PR2          what queues stand on, one short queue per service or chain of services
Base 2   PR3
Queue A  PR4 <- PR5          one queue per sub-feature, each its own stack; needs Base 1 and Base 2
Queue B  PR6                 needs only Base 2, so it does not wait for Base 1
Finish   PR7                 switches the feature on, only when something needs it
```

- **A queue waits only for the base,** never for another queue. When it needs something from one, move that part to the base or the finish, or join the two.
- **A base may serve one queue only.** `Needs:` names the bases a queue really uses and no other, so an open base holds back only the queues that stand on it.
- **Base queues wait for nothing**, so each goes to its own reviewer at the same time. A service gets one only when a queue needs something from it, and services that build on each other, such as a table and the service that reads it, share one. The one exception is `Base 0`: a package of types that several services use merges before the other bases.
- **A base is an interface first.** Its literal shape stands in design.md, so a queue can be built against it before the base is merged. The queue's PRs merge after the bases they need.
- **A PR is one idea in one service**, up to the repo's size, with its tests in it. The main branch works after every PR, on its own: what must not be live yet stays switched off until the finish.
- **A queue merges as one stack:** its PRs are reviewed one by one, and go in together, in order. A queue holds as many PRs as its sub-feature needs.
- **Fewer queues is simpler.** A split that saves no time and gives no reviewer less to read is one queue, with no base.

---

## Process

### 1. Read the design

Read `.specs/features/[feature]/design.md` and its `review.md` before planning the PRs. Every review finding is resolved and the user has approved the design first ([review.md](review.md)).

### 2. How this repo tests - once per repo

`.specs/STATE.md` `## Testing` records, for the whole repo, which test type each code layer gets, how deep, where the files go and the commands that run them. When it is there, use it. When it is not, write it once, before this feature's PRs:

- **Read the project's own guidelines first:** `AGENTS.md`, any tool-specific rules file, `CONTRIBUTING.md`, `docs/`, the README's testing section, coverage thresholds in the runner's config or CI. They set the depth; existing tests set only style, location and framework, and are a floor, not a ceiling.
- **No guideline:** domain and business logic map 1:1 to the spec's criteria and every listed edge case; routes cover happy, edge and error paths; schema and config get the build gate only.
- **Commands come from the repo** - its manifests, test config and CI workflows, linter and type check included. Never invent one. **No tests at all:** ask the user which test types and commands the project uses.

```markdown
## Testing

> From `AGENTS.md`, `package.json`, `test/*.integration.test.ts` - confirmed by the user on [date].

| Code layer | Test type | Depth | Location | Command |
| --- | --- | --- | --- | --- |
| Service | unit | all branches; 1:1 to criteria; every edge case | `test/*.service.test.ts` | `bun test <file>` |
| Route + DB | integration | every route: happy, edge, error | `test/*.integration.test.ts` | `bun test <file>` |
| Entity / config | none | build gate only | - | - |
```

A new `## Testing` is shown to the user with the PRs and is confirmed by the same approval.

### 3. Name the tests after the requirements

Each requirement is proven by a test whose name starts with its ID: `BILL-02 suspends the account on a failed charge`. A requirement with several cases gets several tests, each named with the ID. There is no list of checks to write: `check_proofs.py` reads the IDs from the criteria in spec.md, runs each `**Run <name>**:` line once at the end, and passes a requirement when a line of a green run names its ID.

- **A `Run` line runs the feature's tests and prints each test's name.** Many runners print only a summary for passing tests when the output is not a terminal; give the line a reporter that lists them (verbose, spec, or junit written to stdout - for example `bun test --reporter=junit --reporter-outfile=/dev/stdout <folder>`). Discover the flag from the repo's runner, then run the line once to see the names.
- **A `Run` line and the PR gate find the tests, they never list them.** Select by folder, name pattern or tag. The branch of one queue does not hold the test files of another, so a command that names files fails there. The command also has to pass before the first test exists; many runners have a flag for that.
- **Runs go one at a time.** `check_proofs.py` never runs two `Run` lines side by side, so tests that share a database or a port stay safe.
- **`**PR gate**:`** is the command that runs the feature's tests after each PR; a PR that needs more (a regression file it changes) says so on its own line.
- **`**Build**:`** names the repo's build, type check and lint commands and its whole test command (the one CI runs, every existing test included), `;`-separated - a feature's own tests never show that it broke a test it did not touch. `**Build**: none - <why>` only when there are none.
- **What a test does not prove goes in an optional `## Checks`.** A state a capture draws is proven by its picture, a state no capture draws by a visit, a check no test can make by a command run alone. Each check names the requirement ID it covers:

```markdown
## Checks

**C1** - The suspended banner matches the capture (BILL-04)
Proof: browser captures/suspended.running.png
```

### 4. Agree on the split

Answer four questions, a line or two each:

1. **What are the sub-features?** Each one is a queue.
2. **What do they have in common?** That is the base: a table, a contract, a client, a type. What one sub-feature alone needs from another service first is a base too, for that queue only.
3. **Which services do they touch?** That divides the base, and says who reviews what.
4. **Is this the most logical way to divide it?** Change the split until each answer is yes:
   - Can every queue move without waiting for another queue?
   - Can one person review each PR: one service, within the size limit?
   - Is every PR safe to merge alone?
   - Is it fine that a queue is live as soon as it merges, before the check of the whole feature? If not, add a finish.
   - Does each split save time or divide the review? Join the ones that do neither.

**Judge the size again** (SKILL.md, Auto-Sizing): the split shows how many PRs there are. More than three makes a Medium feature Large: tell the user, and write the design and get it approved before you go on.

Write the answers under `## Split` and the queues as headings under `## PRs`, with their `Needs:`, about how many PRs each will hold (`### Queue A: products (about 3 PRs)`), and no PR yet. **Draw it** (below), show the user the four answers and the drawing, then **stop, before you write any task**: a wrong split is cheap to fix here. When a base needs an interface design.md does not have, show its shape in the same message and add it there. Write the reply as `**Split agreed**: <YYYY-MM-DD> - user: "<their words>"`. When the split changes later, show it and ask again.

**Draw it every time you show the plan**, here and at step 7: `python3 <skill-dir>/scripts/draw_plan.py <feature>` writes `pr-plan.html`, a page where the user marks queues as merged and sees what that lets in, and prints the same as text.

- With a tool that publishes a page the user can open, such as an artifact, publish that file as it is, private to the user, and give the link. After a change, draw again and update the same page, so the link stays.
- Without one, or when it fails, show the text drawing. Never hold the stop back for the page.
- The page is generated: never edit it by hand, and leave it out of the commits.

### 5. Write the PRs

1. **Read the repo's own rules** for the size of a PR and its branches, in `AGENTS.md`, `CONTRIBUTING.md` and the docs they point to. Write the limit and its source on the `**PR size**:` line. When the repo names none, use 200 lines of logic, tests and generated code not counted.
2. **Divide each queue into the simplest tasks**, then combine the ones that change the same code into PRs, up to the limit or until the PR stops being about one idea.
3. **List the PRs under their queue**, bases first, then the queues, then the finish. A PR sits on the one before it in the same queue. `Needs:` under a queue's heading names its bases.

One list item per PR: the title, then the IDs it finishes (`COUNT-04..06` names a range). A requirement stands only on the PR that finishes it. Outside the base, a PR that finishes none says `none: <why>`. Under it, indented: `Service:` and `Lines:` (your estimate); then `Tasks:`, the tasks it combines; then `Where:`, a capture it builds (full path) or a further gate, only when the design does not already say it.

A PR is done when the tests named after its IDs pass, the PR gate passes and no existing test was removed or skipped. That holds for every PR, so it is not written under each one.

The script reads every line under `## PRs` and refuses one it does not know, so keep notes and code blocks in other sections.

A `tasks.md` with slices (`**S1**`) whose build is under way goes on as it is: read each slice as a PR. With no slice checked off yet, it owes the split like any plan: do step 4, and write it as queues.

### 6. Validate before presenting (MANDATORY)

Run `python3 <skill-dir>/scripts/validate_tasks.py <tasks-path-or-feature>`. It checks that the plan was read cold with no finding open and that the user approved the design, that each PR names IDs the spec defines or why it closes none, that every requirement is closed by one PR, that the user agreed to the split and no queue waits for another, the service and size of each PR, the `PR gate`, `Run` and `Build` lines, and a proof on each optional check. A non-zero exit means fix before presenting.

### 7. Present and stop

Judge the size again (SKILL.md, Auto-Sizing): the PRs show the real amount of work. Then present them for approval and stop: the drawing (step 4), what each PR does, and the size if it changed. This is the third stop for a human, after the spec and the design. When the user approves, write `**Approved**: <YYYY-MM-DD> - user: "<their words>"`; an approval the user did not give is never written.

---

## Template: `.specs/features/[feature]/tasks.md`

```markdown
# [Feature] Tasks

**Approved**: [written when the user approves - YYYY-MM-DD - user: "their words"]
**Split agreed**: [written when the user agrees to the split - YYYY-MM-DD - user: "their words"]
**PR size**: [200] - [what counts, and where the repo says so]
**PR gate**: `[the command that finds and runs this feature's tests, by folder, pattern or tag]`
**Run all**: `[the command that finds this feature's tests, by folder, pattern or tag, and prints each test's name]`
**Build**: `[build]; [type check]; [lint]; [whole test suite]`

## Split

1. **Sub-features**: [each one, a queue]
2. **In common**: [what the base holds]
3. **Services**: [which ones, and who reviews each when you know]
4. **Why this way**: [why no queue waits for another, and what was joined]

## PRs

### Base 1: [what it gives]

- [ ] **PR1** [e.g. the table]
  Service: [database]; Lines: ~[40]
- [ ] **PR2** [e.g. read and save its rows]
  Service: [data service]; Lines: ~[90]

### Base 2: [what it gives]

- [ ] **PR3** [e.g. the client]
  Service: [service]; Lines: ~[60]

### Queue A: [sub-feature]
Needs: Base 1, Base 2

- [ ] **PR4** [what it does] - [FEAT]-01..03
  Service: [service]; Lines: ~[180]
  Tasks: [task]; [task]
- [ ] **PR5** [what it adds on top] - [FEAT]-04
  Service: [service]; Lines: ~[90]

### Queue B: [sub-feature]
Needs: Base 2

- [ ] **PR6** [what it does] - [FEAT]-05
  Service: [service]; Lines: ~[120]
  Gate also runs: `[a regression file this PR changes]`

### Finish: [what it switches on - delete when nothing needs it]

- [ ] **PR7** [Switch it on] - none: [the switch, once every queue is in]
  Service: [service]; Lines: ~[10]

## Checks

[Only what a test does not prove - delete the section when every requirement has a test]

## Handoff

The feature's live state, written as it happens - a compaction gives no warning.

**Settled mid-build:** [each answer the user gave during Execute, in their words, the turn it arrived - or none]
**Dispatched:** [each sub-agent before it is sent: Verifier, screens round 1 or 2 - at which `HEAD`, and `returned` when it does]
**Walked:** [each story's Independent Test as you did it - what the screen showed, and how the user reaches each state: sign-in, data, path]
```

A PR's box is checked in the turn of its commit, before the commit.
