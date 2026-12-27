# Execute

**Goal**: Build ONE PR at a time: plan → tests → code → gate → commit. Repeat.

## Before the first PR

1. **Read [coding-principles.md](coding-principles.md).**
2. **Run `python3 <skill-dir>/scripts/validate_tasks.py <feature> --execute`,** also when Tasks was skipped. Small has no `spec.md` and skips it. It refuses a missing `**Approved**:` line in any of the files the feature has: the user has not approved, so present and stop. It also runs the `**Build**:` line once (the one in `spec.md` when there is no `tasks.md`). A command red before any change is not the repo's gate: name the repo's own commands, and when those are red, tell the user and stop.
3. **When design.md has a `**Page**:` line,** read the page and its comments, and carry over what the user edited there first ([design.md](design.md) step 2, "The user edits the page").

### 0. List the PRs (MANDATORY with no `tasks.md`)

```
## Execution Plan

1. [PR: what it does, and the IDs it closes] → files: [list] → verify: [how] → commit: [message]
2. [PR] → files: [list] → verify: [how] → commit: [message]
```

Each PR is one idea in one service, within the repo's PR size. The main branch works after it, its tests prove it before you move on, and it gets its own commit.

More than three PRs: STOP, the feature is Large. Tell the user the new size and the stops it adds, then write the `design.md` and the `tasks.md` it owes.

## The cycle, for each PR

### 1. Pick the PR

The next open PR in tasks.md, in order, or the one the user names. A session that was given a queue takes only that queue's PRs. A queue too long for one window goes on in a new session, from the files.

**Offer the queues that can start.** When two or more can move at the same time, name them and give the user the line that starts each one in another session: `Build Queue B of <feature>. The plan is in <absolute path of the feature's folder>.` Then build yours. With one session, build the bases, the queues and the finish in the order written.

**A session with one queue** works in its own worktree and branches:

- Where git ignores `.specs/`, copy the feature's folder and `.specs/STATE.md` from the path you were given. Check off only your own queue's PRs, and when the queue is done, write its marks and its `**Settled mid-build:**` answers back to that path.
- Start from the main branch once the bases it needs are merged. Before that, build on their branches, or against the interface in design.md when they are not there yet, and move onto the main branch when they merge.
- An interface that has to change concerns the other queues too: stop, tell the user, and change design.md and the base before you go on.

**Each PR gets its own branch,** on top of the one before it in the queue, so each is reviewed on its own. Make it the way the repo's docs say when they name a tool for it, and with plain git when they do not. Pushing or opening a PR still needs an explicit go-ahead.

**When every queue is done,** the session that holds the plan brings them together at one `HEAD` - the main branch when they are merged, otherwise a local branch with all of them - builds the finish there, and goes on to step 9. With a finish, the feature is switched on for users only after step 10 passes. Without one, each queue is live once it is merged, as the user agreed at the split.

### 2. State the plan

Before any code, state it explicitly:

```
Assumptions: [what you assume, and what is uncertain]
Files: [ONLY the files this PR requires]
Approach: [brief description]
Success: [how you will verify it]
```

### 3. Write the tests, from the spec

Write the tests that `.specs/STATE.md` `## Testing` asks for in each layer the PR touches. When it asks for none (entity-only, config-only), go to step 4.

- **From the criteria, never from the code.** Each criterion of the IDs the PR closes maps to at least one assertion whose value is the outcome the spec defines. Where the spec defines no precise outcome, note a **spec-precision gap** instead of writing a vague assertion.
- **The name starts with the requirement ID it proves:** `check_proofs.py` finds it by that ID.
- **A control owes a gesture.** A test for a control performs the gesture its criterion names - clicks the button, fills and submits the form - and asserts what the screen shows afterwards. A label in the markup, or a request posting the finished form, proves the control renders, not that it works.

**Test integrity - never violate:**

- Do NOT weaken an assertion so that it passes more easily.
- Do NOT delete a test, or use the framework's skip, disable or pending mechanism to get past a failing one.
- Do NOT change a PR's tests afterwards to fit the implementation: the tests are the spec.
- A test that is genuinely wrong per the spec: STOP and ask the user before you change it.

### 4. Implement

Write the minimum code that passes the tests and the PR's gate, in the listed files only. Structural improvements wait.

**Build against the binding source.** When a criterion cites a capture, open it before the first line of that screen and compare as you build: run the app in a browser window at the capture's size and put each state next to its capture. A difference gets fixed; one the spec does not allow gets asked.

### 5. Run the gate

Run the `**PR gate**:` line of tasks.md, which runs the feature's tests, those of earlier PRs included, plus any gate the PR adds. After the last PR, run the `**Build**:` line too. A non-zero exit means STOP: fix it and run again.

### 6. Check your own work

1. **At least as many tests as before.** None was silently deleted or skipped.
2. **Mark a departure.** Where the implementation diverged from the spec or the design, add:

```
// SPEC_DEVIATION: [what diverged]
// Reason: [why the deviation was necessary]
```

3. **Would a senior engineer call it overcomplicated?** Then simplify, and run the gate again.
4. **Read each new test again:**
   - **It asserts something.** A test the runner reports as having no assertions is a failure.
   - **It is not shallow.** It is shallow if it would still pass under a plausible *wrong* implementation: a tautology, "no error thrown" as the only assertion (unless that IS the spec), call counts or spies where the criterion demands the resulting state, the happy path only when the PR lists edge cases. For a payload (event, returned object, persisted record), assert each field the spec names.
   - **It traces to a criterion.** Remove speculative "what if" tests and tests of framework or library behaviour.

   On any failure, rewrite or remove the test, run the gate again, then repeat this check.

### 7. Mark it done, then commit

1. **Check the PR's box in `tasks.md` before the commit.** A crash between the two is how a resume redoes finished work. Nothing else is marked.
2. **Check the commit,** with the PR's changes in the tree: `python3 <skill-dir>/scripts/check_commit.py --message "<your message>"`. It checks the message, and refuses a test file deleted, a skip or only marker, a suppression with no link, or fewer assertions than at `HEAD`. Fix what it refuses, never by weakening a test. A test that leaves with its requirement is named in the message body: `Test deleted: <path> - <why>`.
3. **Make one commit** with the PR's code and its tests, and only files the PR touches. Where the repo tracks `.specs/`, the `tasks.md` mark and a `## Commits` section just saved or corrected go in too.

**The message** follows the repo's own commit convention, or [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) when it has none: `<type>(<scope>): <description>`, imperative, lowercase, no period. It says what was done, not what was planned.

**Read [commit-format.md](commit-format.md)** before the first commit when `.specs/STATE.md` has no `## Commits`, once per project, and whenever a message is refused by `check_commit.py`, a hook or the CI. Never change the saved format only to let your message through.

**Checkpoint, with a `tasks.md`.** When this PR was the last one a user story of the spec waited for, run `python3 <skill-dir>/scripts/check_proofs.py <feature> --closed` before the next PR. It proves the requirements of every PR checked off so far, with no build. When queues are built in several sessions, add `--queue "Queue B"` with the name of yours: the code of the other queues is not in your branch. A red row is fixed now, in a commit of its own on that PR's branch.

**Longer than planned.** When a PR passes the limit while you build it, split it at the next clean point, and update the list and the estimates. A split inside the queue that adds no scope needs no new approval: tell the user. One that takes a Medium feature past three PRs makes it Large, and it owes a design.

### 8. Stay in scope

You will notice things that could be improved. **"Is this in my PR?" If no, don't touch it:**

- **More work than planned:** judge the size again (SKILL.md, Auto-Sizing).
- **A bug:** surface it to the user, or capture it for a later PR.
- **An improvement:** add it to `context.md` under "Deferred Ideas", or tell the user when there is no `context.md`.
- **Related to this PR:** include it only if a criterion the PR closes asks for it.
- **The user settles something mid-build:** write it in the turn it arrives, in their words - into `spec.md` when it changes a criterion (an `AD-NNN` when it departs from a binding source), otherwise on the `**Settled mid-build:**` line of tasks.md `## Handoff`.

When work pauses or the session ends early, follow Pause in [memory.md](memory.md).

## After the last PR

### 9. Walk it (features with a screen)

Open the running app and do what each story's **Independent Test** promises, as the user would: the clicks, not a request carrying a finished payload. Something broken that a test covers is a red test you missed. Something broken that no test covers is a missing criterion: append it to the spec with a new requirement ID and a test named after it, then fix it.

Save each state a capture draws beside it as `captures/<capture>.running.png`, taken in a browser window at the capture's size, so the page lays out as the capture does; an image resized afterwards does not. A state no capture draws gets no picture. Write the `**Walked:**` line in tasks.md `## Handoff`: each story, what the screen showed, and how the user reaches each state (sign-in, data, path), so the screens sub-agent can reach them too. Leave the dev database with data the user can open those states on.

### 10. Validate the feature (MANDATORY, always runs)

1. **Run the proofs.** `python3 <skill-dir>/scripts/check_proofs.py <feature>` runs each `Run` line once at `HEAD`, one at a time, proves each requirement by a passing test that names its ID, runs any optional check and the `**Build**:` commands, and checks the pictures and the walk. It writes `proofs.md` with the tail of every run. A red row is fixed before anyone verifies.
2. **Dispatch two fresh sub-agents in parallel, over the same `HEAD`:** the **Verifier** with [validate.md](validate.md), and when a criterion cites a capture, the **screens sub-agent** with [verify-screens.md](verify-screens.md). Neither is the author, and neither fixes anything. The dispatch names the feature, the files and the diff range, and nothing about what to accept or how you reasoned. Write both on the `**Dispatched:**` line of tasks.md `## Handoff` before sending them, with the `HEAD`, and mark each `returned` when it does. A session that finds one there with no report on disk waits for it.
3. **Fix every finding in one pass,** with the smallest change that makes the probe right, and turn the probe into a test. The fix goes in the PR it belongs to while that one is not merged, with the PRs above it restacked, or else on top.
   - **Fill the finding's `Closed`** with the commit, or, when the user decides it instead - a known limit, a departure they accept - with `user: "<their words>"`.
   - **A finding that needs the user** goes to them in the message that reports the round, with the fix you recommend. Their answer is built in this same pass; a new criterion gets a new requirement ID and its test, and an approved one is never edited.
   - **A rule that depends on timing, the runtime's scheduler or the environment** is fixed once. If its test cannot hold it steadily, it goes to the user as a known limit in `Closed`, with the commit that wrote the limit down.
   - **In `verification.md`, never edit** the `**Proofs**` line or `verified_sha`. When the pass committed code, add `fix_pass_sha: <full sha of its last commit>` on the line below `verified_sha`. A pull request hook may read the two: code may change between them, and nothing after `fix_pass_sha`.
4. **Round 2 is the script:** `check_proofs.py <feature>` again over the fixes, and the screens sub-agent again on the rows that read `differs` only, which writes `**Round**: 2`. There is no second Verifier and no third round. What still fails goes to the user, once, together; a screen row they accept carries `user: "<their words>"` in screens.md.
5. **Gate, then lessons.** `python3 <skill-dir>/scripts/validate_verification.py <feature>` exits 0 ([validate.md](validate.md), The gate). Then distill lessons ([lessons.md](lessons.md)). Close only when every sub-agent you dispatched has returned.

**Without sub-agents,** run `validate.md` and `verify-screens.md` each in a new session after the final commit, and write `self-verified (degraded - no sub-agent)` in the report; the gate warns.
