# Tasks

**Goal**: Turn the design into one stack of small PRs, in the order they are built, with the lines between them. Each requirement is proven by a test named after its ID.

**Skip this phase when:** The size is not Large or Complex and there are ≤3 obvious PRs. In that case, the PRs are implicit - go straight to Execute and list them inline in your implementation plan.

**Write each fact once.** tasks.md holds what no other file holds: the PRs, the lines between them, the gate commands and the live `## Handoff`. What a requirement means lives in spec.md, how it is built in design.md, how the repo tests in `.specs/STATE.md`. A PR names the IDs it closes; it does not restate them.

## One feature, one stack

- **A PR is one idea a reviewer can hold**, up to the repo's limit. Its tests come with it: "tested in a later PR" is test deferral.
- **The main branch works after every PR.** A PR that only works together with another names it: `Ships with: PR3 - <why>`.
- **A goal never adds a PR.** Several goals in one feature share one stack. Each user story of the spec is a checkpoint inside it: when the last PR that closes its requirements is done, it is proven before the build goes on ([implement.md](implement.md) step 7).
- **A PR may close no requirement** when others build on it, or when it only removes what is no longer used: `none: <why>`. The stack closes them all.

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

- **A `Run` line runs the feature's tests and prints each test's name.** Many runners print only a summary for passing tests when the output is not a terminal; give the line a reporter that lists them (verbose, spec, or junit written to stdout - for example `bun test --reporter=junit --reporter-outfile=/dev/stdout <files>`). Discover the flag from the repo's runner, then run the line once to see the names.
- **Runs go one at a time.** `check_proofs.py` never runs two `Run` lines side by side, so tests that share a database or a port stay safe.
- **`**PR gate**:`** is the command that runs the feature's tests after each PR; a PR that needs more (a regression file it changes) says so on its own line.
- **`**Build**:`** names the repo's build, type check and lint commands and its whole test command (the one CI runs, every existing test included), `;`-separated - a feature's own tests never show that it broke a test it did not touch. `**Build**: none - <why>` only when there are none.
- **What a test does not prove goes in an optional `## Checks`.** A state a capture draws is proven by its picture, a state no capture draws by a visit, a check no test can make by a command run alone. Each check names the requirement ID it covers:

```markdown
## Checks

**C1** - The suspended banner matches the capture (BILL-04)
Proof: browser captures/suspended.running.png
```

### 4. Plan the PRs

1. **Read the repo's own rules** for the size of a PR, the order and the branches, in `AGENTS.md`, `CONTRIBUTING.md` and the docs they point to. Write the limit and its source on the `**PR size**:` line. When the repo names none, use 200 lines of logic, tests and generated code not counted.
2. **Divide the work into the simplest tasks**, each one change you can describe in a few words.
3. **Combine tasks into PRs.** Put together the tasks that change the same code or need each other, not the ones that only look alike. Stop at the limit, or earlier when the PR stops being about one idea. A task too small to review alone always joins another.
4. **Draw the lines.** `Needs:` names each PR this one cannot work without. "It would be nicer after" is not a line: every line makes a PR wait. Put what several PRs need - a contract, a type, a table - in the earliest one, so the rest can start.
5. **Order the stack.** A PR comes after everything it needs. Start with the goal on the longest line, since the feature is not done before that line is, and finish a goal before you start the next. Connect the parts of a goal in the PR that closes it; do not build every part first and connect them all at the end.

**One stack is the default.** Propose a second queue only when two groups of PRs need nothing from each other, change no file in common, and the user says a second person or session is there to build one. The PRs both need come first, both queues start from them, and the stack is one line again before the last PR, so the final check sees the whole feature at one `HEAD`. Say in the PR's title which queue it is in.

**One list item per PR**, in stack order: the title, then the IDs it closes (`COUNT-04..06` names a range) or `none: <why>`. A requirement stands only on the PR that finishes it. Under it, indented: `Needs:`, `Lines:` (your estimate) and, when it cannot ship alone, `Ships with:`; then `Tasks:`, the tasks it combines; then `Where:`, a capture it builds (full path) or a further gate, only when the design does not already say it.

A PR is done when the tests named after its IDs pass, the PR gate passes and no existing test was removed or skipped. That holds for every PR, so it is not written under each one.

A `tasks.md` approved with slices (`**S1**`) is built as it is: read each slice as a PR.

### 5. Validate before presenting (MANDATORY)

Run `python3 <skill-dir>/scripts/validate_tasks.py <tasks-path-or-feature>`. It checks that the plan was read cold with no finding open and that the user approved the design, that each PR names IDs the spec defines or why it closes none, that every requirement is closed by one PR, the lines between the PRs and their size, the `PR gate`, `Run` and `Build` lines, and a proof on each optional check. A non-zero exit means fix before presenting.

### 6. Present and stop

Judge the size again (SKILL.md, Auto-Sizing): the PRs show the real amount of work. Then present them for approval and stop: the PRs as a small drawing with an arrow for each line between them, then what the script printed - the longest line and the checkpoints - and the size if it changed. This is the third stop for a human, after the spec and the design. When the user approves, write `**Approved**: <YYYY-MM-DD> - user: "<their words>"`; an approval the user did not give is never written.

---

## Template: `.specs/features/[feature]/tasks.md`

```markdown
# [Feature] Tasks

**Approved**: [written when the user approves - YYYY-MM-DD - user: "their words"]
**PR size**: [200] - [what counts, and where the repo says so]
**PR gate**: `[the command that runs this feature's tests]`
**Run all**: `[the command that runs this feature's tests and prints each test's name]`
**Build**: `[build]; [type check]; [lint]; [whole test suite]`

## PRs

- [ ] **PR1** [What the others build on - e.g. the shared types and the client] - none: [PR2 and PR3 build on it]
  Needs: nothing; Lines: ~[150]
  Tasks: [task]; [task]
- [ ] **PR2** [The first goal, connected end to end] - [FEAT]-01..03
  Needs: PR1; Lines: ~[180]
  Tasks: [task]; [task]
- [ ] **PR3** [The second goal, connected end to end] - [FEAT]-04, [FEAT]-05
  Needs: PR1; Lines: ~[120]; Ships with: PR2 - [why it cannot ship alone]
  Tasks: [task]; [task]
  Gate also runs: `[a regression file this PR changes]`

## Checks

[Only what a test does not prove - delete the section when every requirement has a test]

## Handoff

The feature's live state, written as it happens - a compaction gives no warning.

**Settled mid-build:** [each answer the user gave during Execute, in their words, the turn it arrived - or none]
**Dispatched:** [each sub-agent before it is sent: Verifier, screens round 1 or 2 - at which `HEAD`, and `returned` when it does]
**Walked:** [each story's Independent Test as you did it - what the screen showed, and how the user reaches each state: sign-in, data, path]
```

A PR's box is checked in the turn of its commit, before the commit.
