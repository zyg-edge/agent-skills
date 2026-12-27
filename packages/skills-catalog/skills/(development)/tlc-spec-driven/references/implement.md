# Execute

**Goal**: Implement ONE PR at a time. Surgical changes. Verify. Commit. Repeat.

This is where code gets written. Every PR follows the same cycle: plan → implement → verify → commit. Verification is built into every PR, not a separate phase.

---

## MANDATORY: Before Starting Any Implementation

**Read [coding-principles.md](coding-principles.md) and state:**

1. **Assumptions** - What am I assuming? Any uncertainty?
2. **Files to touch** - List ONLY files this PR requires
3. **Success criteria** - How will I verify this works?

⚠️ **Do not proceed without stating these explicitly.**

---

## Process

### Before implementing: the approvals

Run `python3 <skill-dir>/scripts/validate_tasks.py <feature> --execute`. Run it when Tasks was skipped too. A Small feature has no `spec.md`, so there is nothing for it to read: skip it. Execute starts only when `spec.md`, and `design.md` and `tasks.md` when they exist, carry `**Approved**: <date> - user: "<their words>"`. A missing line means the user has not approved: present and stop, never write it yourself. The same run executes the `**Build**:` line once, the one in `spec.md` when there is no `tasks.md`; a command red before any change is not the repo's gate: name the repo's own commands, and when those are red, tell the user and stop.

When design.md has a `**Page**:` line, read the page and its comments for the whole picture, and carry over what the user edited there first ([design.md](design.md) step 2, "The user edits the page").

### 0. List the PRs (MANDATORY when Tasks phase was skipped)

If there is no `tasks.md` for this feature, you MUST list the PRs before writing any code. This is non-negotiable - it prevents the agent from losing focus and doing too many things at once.

```
## Execution Plan

1. [PR: what it does, and the IDs it closes] → files: [list] → verify: [how] → commit: [message]
2. [PR] → files: [list] → verify: [how] → commit: [message]
```

**Each PR must be:**

- One idea in one service, within the repo's PR size, and the main branch works after it
- Independently verifiable (its tests prove it before moving on)
- Independently committable (gets its own commit)

If listing reveals more than three PRs, STOP: the feature is Large. Tell the user the new size and the stops it adds, then write the `design.md` and the `tasks.md` it owes.

### 1. Pick the PR

The next open PR in tasks.md, in order, or the one the user names. A session that was given a queue takes only that queue's PRs.

**Offer the queues that can start.** When two or more can move at the same time, name them and give the user the line that starts each one in another session: `Build Queue B of <feature>. The plan is in <absolute path of the feature's folder>.` Then build yours. With one session, build the bases, the queues and the finish in the order written.

**A session with one queue** works in its own worktree and branches:

- Where git ignores `.specs/`, copy the feature's folder and `.specs/STATE.md` from the path you were given. Check off only your own queue's PRs, and when the queue is done, write its marks and its `**Settled mid-build:**` answers back to that path.
- Start from the main branch once the bases it needs are merged. Before that, build on their branches, or against the interface in design.md when they are not there yet, and move onto the main branch when they merge.
- An interface that has to change concerns the other queues too: stop, tell the user, and change design.md and the base before you go on.

**Each PR gets its own branch,** on top of the one before it in the queue, so each is reviewed on its own. Make it the way the repo's docs say when they name a tool for it, and with plain git when they do not. Pushing or opening a PR still needs an explicit go-ahead.

**When every queue is done,** the session that holds the plan brings them together at one `HEAD` - the main branch when they are merged, otherwise a local branch with all of them - builds the finish there, and goes on to step 9. With a finish, the feature is switched on for users only after step 10 passes. Without one, each queue is live once it is merged, as the user agreed at the split.

### 2. State Implementation Plan

Before writing code:

```
Files: [list]
Approach: [brief description]
Success: [how to verify]
```

### 3. Write Tests (derived from spec, not from implementation)

If the PR includes tests (per `.specs/STATE.md` `## Testing` for each layer it touches):

1. Write the test file(s) covering the PR's acceptance criteria.
2. Tests MUST be derived from the `spec.md` criteria of the IDs the PR closes - **not** from the implementation. Each test encodes what the spec requires; never write tests by reading the code and asserting what it currently does.
3. Each of those criteria maps to at least one test assertion whose asserted value matches the **spec-defined expected outcome**. Where the spec does not define a precise outcome, note it as a **spec-precision gap** rather than writing a vague assertion and passing silently.
4. **A control owes a gesture.** A test for a control performs the gesture its criterion names - clicks the button, fills and submits the form - and asserts what the screen shows afterwards. A label in the markup, or a request posting the finished form, proves the control renders, not that it works.

**Build against the binding source.** When a criterion cites a capture, open it before the first line of that screen and compare as you build: run the app in a browser window at the capture's size and put each state next to its capture. A difference gets fixed; one the spec does not allow gets asked.

**HARD CONSTRAINTS (test integrity - never violate):**

- Do NOT weaken assertions (making them less specific to pass more easily)
- Do NOT delete or skip test cases
- Do NOT use the test framework's skip/disable/pending mechanism to bypass failing tests

If a test is genuinely wrong (tests the wrong behavior per spec), STOP and ask the user
before modifying it. Never silently change a test.

If the PR does NOT include tests (e.g., entity-only, config-only), skip to step 4.

### 4. Implement

Write the minimum implementation needed to satisfy the PR's success criteria: pass all relevant tests (when present) and meet the defined verification/gate checks when there are no direct tests.

**HARD CONSTRAINTS:**

- The test-integrity rules from step 3 still hold: do NOT weaken, delete, or skip/disable tests. The tests are the spec - implementation conforms to them, not the reverse.
- Modify a test only to fix a genuinely wrong assertion, and ask the user first.
- Minimum code to pass - save structural improvements for later

Follow [coding-principles.md](coding-principles.md):

- Simplest code that works
- Touch ONLY listed files
- No scope creep

### 5. Gate Check (VERIFY)

Run the PR's gate command. This is MANDATORY - not "if applicable."

1. Run the `**PR gate**:` line of tasks.md, which runs the feature's tests, plus any gate the PR adds; after the last PR, the `**Build**:` line
2. Non-zero exit code = STOP. Fix the failure. Re-run. Do not proceed until it passes.
3. Confirm the test count matches expectations (no tests were silently deleted or skipped)

**Tiered gates (from the header of tasks.md):**

| PR                    | Gate level | What runs                                             |
| --------------------- | ---------- | ----------------------------------------------------- |
| Every PR              | PR         | The feature's tests, those of earlier PRs included    |
| The last PR of a goal | Checkpoint | `check_proofs.py <feature> --closed`                  |
| The last PR           | Build      | Build + lint + all tests                              |

The gate check is deterministic. The test runner decides if the code is correct,
not the agent's self-assessment.

### 6. Post-Gate Review

After the gate check passes:

1. Verify test count: Are there at least as many test cases as before? (prevents silent deletion)
2. Verify no SPEC_DEVIATION: If implementation diverged from spec/design, add a marker:

```
// SPEC_DEVIATION: [what diverged]
// Reason: [why the deviation was necessary]
```

3. Quick complexity check: "Would senior engineer flag this as overcomplicated?"
   - Yes → Simplify, re-run gate
   - No → Proceed

4. **Test self-check (before the commit, no tables).**

   - **Every new test asserts something.** A test the runner reports as having no assertions is a failure.
   - **Not shallow.** An assertion is shallow if it would still pass under a plausible *wrong* implementation: tautologies, "no error thrown" as the only assertion (unless that IS the spec), call counts or spies where the criterion demands the resulting state, happy path only when the PR lists edge cases. For a payload (event, returned object, persisted record), assert each field the spec names.
   - **Every test traces to the spec.** Each maps to a criterion of spec.md. Remove speculative tests and tests of framework or library behaviour.
   - **Its name starts with the requirement ID it proves** (`BILL-02 suspends the account on a failed charge`) - `check_proofs.py` finds it by that ID.

   **Anti-patterns - known verification cheats (any of these fails the self-check):**

   | Anti-pattern | Why it fails |
   | ------------ | ------------ |
   | Committing before the gate check passes | Skips the deterministic verifier - the gate is not optional |
   | Asserting call count / spy invocation instead of the resulting state | Proves the method ran, not that it did the right thing |
   | Weakening an assertion (making it less specific) to force a pass | Moves the goalposts instead of fixing the code |
   | Deleting or skipping a test to make the suite pass | Destroys coverage permanently; a failing test is a signal, not noise |
   | Speculative "what if" tests with no spec anchor | Expands scope beyond the ceiling |
   | Testing framework or library behavior | Tests a dependency, not the feature |

   **On any failure** → rewrite or remove the affected test(s), re-run the gate, then re-run this self-check. The `file:line` evidence per criterion is not built here: `check_proofs.py` runs the tests once at the end and proves each requirement by name, and the Verifier judges what a script cannot.

### 7. Status + Commit

After the gate is green, close the PR record **before** creating the commit. Never leave `tasks.md` still open after a successful PR commit - a crash between those steps is how resume redoes finished work.

1. Check the PR's box in `tasks.md`. Nothing else is marked: proofs come from the test names at the end.
2. Create **one** commit with the PR's implementation and its tests. Where the repo tracks `.specs/`, that mark goes in the same commit; where its `.gitignore` excludes `.specs/`, they stay local and are not forced in - the repo decides what it versions.

Each PR gets its own commit immediately after verification. Never put two PRs in one commit.

**Checkpoint, with a `tasks.md`.** When this PR was the last one a user story of the spec waited for, run `python3 <skill-dir>/scripts/check_proofs.py <feature> --closed` before the next PR. It proves the requirements of every PR checked off so far. When queues are built in several sessions, add `--queue "Queue B"` with the name of yours: the code of the other queues is not in your branch. A red row is fixed now, while the next goal is not built on it yet, in a commit of its own on that PR's branch.

**Longer than planned.** When a PR passes the limit while you build it, split it at the next clean point, and update the list and the estimates. A split inside the queue that adds no scope needs no new approval: tell the user. One that takes a Medium feature past three PRs makes it Large, and it owes a design.

**Format:** the repo's own commit convention; [Conventional Commits 1.0.0](https://www.conventionalcommits.org/en/v1.0.0/) when it has none - `<type>(<scope>): <description>`, imperative, lowercase, no period.

**Save the repo's format before the first commit**, once per project. When `## Commits` already holds a format, in this copy or in the main one, use it and save nothing. Otherwise look in `AGENTS.md`, `CONTRIBUTING.md`, the commit hooks and the CI checks, then in the last commits on the main branch.

- The repo uses Conventional Commits, or names no format: leave the section out. `check_commit.py` holds the message to Conventional Commits.
- The repo uses another format: write it under `## Commits` in `.specs/STATE.md`, in the shape [memory.md](memory.md) shows. `check_commit.py` holds every header to it, and still refuses a weakened test. Save at least one real commit message of the project beside it, copied from the history, as an example it accepts. When no commit uses the format yet, take the example the repo's docs give, and replace it with a real one once there is one.
- Which copy of `.specs/STATE.md`, for a first save: run `git check-ignore -q .specs/STATE.md`. Exit 0 means git ignores it, so save in the project's main working copy, where every worktree reads it. Exit 1 means the repo shares it, so save in this working copy: the first commit of the feature carries it.

**Learn from a refused message.** When `check_commit.py`, a hook of the project or its CI refuses a message, first find out which is wrong, the message or the saved format:

1. **Look for evidence:** the project's docs, its commit history, or its own check. Without evidence, ask the user; never change the format only to let your message through.
2. **The message is wrong:** rewrite it, and leave the format alone.
3. **The saved format is wrong:** correct it, and save the message beside it so the mistake does not come back: under `**Accepts**:` when the project takes it, under `**Refuses**:` when the project refuses it. Then run `check_commit.py` again; it holds the format to every saved example.
4. **Write to the file the check read.** A refusal names it. After a refusal by the project's own check, it is this working copy's `.specs/STATE.md` when that one holds a format, otherwise the main working copy's. When no copy holds a format yet, it is a first save.

**Rules:**

- One PR = one commit
- Description references what was DONE, not what was planned
- Include only files the PR touches - plus the `tasks.md` mark for this PR, and a `## Commits` section just saved or corrected, when the repo tracks `.specs/`
- Never sneak in "while I'm here" changes
- The PR's tests go in the same commit

**Deterministic check.** Before committing, with the PR's changes in the tree: `python3 <skill-dir>/scripts/check_commit.py --message "<your message>"`. It checks the message and the tests the commit would take: a test file deleted, a skip or only marker, a suppression with no link, or fewer assertions than at `HEAD` fails it. A non-zero exit means fix it first - never by weakening a test. A test that leaves with its requirement is named in the message body as `Test deleted: <path> - <why>`.

**Optional git-level guard (git only, no agent dependency).** In a git repo the same check can run on every commit by wiring it as a `commit-msg` hook, so a malformed message is rejected regardless of who or what drives the commit:

```bash
# from the repo root, one time (resolve <skill-dir> to the directory that contains this skill's SKILL.md):
printf '#!/bin/sh\nexec python3 "<skill-dir>/scripts/check_commit.py" "$1"\n' > .git/hooks/commit-msg && chmod +x .git/hooks/commit-msg
```

It writes a small hook file instead of a symlink, so it also works where symlinks do not (Windows without developer mode). On Windows, write `python` instead of `python3` in the hook. PowerShell has no `printf` or `chmod`; write the same file with `Set-Content`, and Git for Windows runs it with its own shell:

```powershell
Set-Content .git/hooks/commit-msg -NoNewline -Encoding ascii -Value "#!/bin/sh`nexec python `"<skill-dir>/scripts/check_commit.py`" `"`$1`"`n"
```

This is a plain git hook, not tied to any editor or assistant. Skip it if the project manages hooks its own way (for example a pre-commit framework); the manual check above still applies.

### 8. Scope Guardrail

During implementation, you will notice things that could be improved, refactored, or added. **Do not act on them.** Instead:

- If the PR takes more work than planned: judge the size again (SKILL.md, Auto-Sizing) and tell the user when it changes, with the stops that adds
- If it's a bug: surface it to the user (or capture it for a later PR)
- If it's an improvement: add it to the feature's `context.md` under "Deferred Ideas" (or surface it to the user if there is no `context.md`)
- If it's related to the current PR: only include it if a criterion the PR closes asks for it
- If the user settles something mid-build: write it in the turn it arrives - into `spec.md` when it changes a criterion (an `AD-NNN` when it departs from a binding source), otherwise on the `**Settled mid-build:**` line of tasks.md `## Handoff`, in their words

**The heuristic:** "Is this in my PR?" If no, don't touch it.

**Blast radius (approval ≠ remote authority):** Approving a spec, a design or tasks authorizes local implementation and local commits only. Before `git push`, force-push, deploy, production DB migration, or any other remote / externally visible / destructive operation, STOP and get an explicit go-ahead for that action - even if Execute was already approved.

### 9. Walk It Before You Stop (features with a screen)

When the last PR is done and the feature has a screen, open the running app and do what each story's **Independent Test** promises, as the user would - the clicks, not a request carrying a finished payload. Something broken that a test covers is a red test you missed; something broken that no test covers is a missing criterion: append it to the spec as a criterion with a new requirement ID and a test named after it, then fix it.

Save each state a capture draws beside it as `captures/<capture>.running.png`, taken in a browser window at the capture's size so the page lays out as the capture does - an image resized afterwards does not. A state no capture draws gets no picture. Write the `**Walked:**` line in tasks.md `## Handoff`: each story, what the screen showed, and how the user reaches each state (sign-in, data, path), so the screens sub-agent can reach them too. Leave the dev database with data the user can open those states on.

### 10. Feature-Level Validation (after the LAST PR - MANDATORY, always runs)

When the last PR of the feature is committed, close it:

1. **Run the proofs.** `python3 <skill-dir>/scripts/check_proofs.py <feature>` runs each `Run` line once at `HEAD`, one at a time, proves each requirement by a passing test that names its ID, runs any optional check and the `**Build**:` commands, and checks the pictures and the walk; it writes `proofs.md` with the tail of every run. A red row goes back to an implementer before anyone verifies.
2. **Dispatch two fresh sub-agents in parallel, over the same `HEAD`:** the **Verifier** with [validate.md](validate.md), and when a criterion cites a capture, the **screens sub-agent** with [verify-screens.md](verify-screens.md). Author ≠ verifier: neither is the author, and neither fixes anything. Write both on the `**Dispatched:**` line of tasks.md `## Handoff` before sending them, with the `HEAD`, and mark each `returned` when it does.
3. **Fix every finding in one pass,** in the PR it belongs to while that one is not merged, with the PRs above it restacked, or else on top, each closed by a commit the report's `Closed` column cites. A finding the user decides instead - a known limit, a departure they accept - is closed by their words: `user: "<their words>"`.
4. **Round 2 is the script:** `check_proofs.py <feature>` again over the fixes, and the screens sub-agent again on the rows that read `differs` only, which writes `**Round**: 2`. There is no second Verifier and no third round. What still fails goes to the user, once, together; a screen row they accept carries `user: "<their words>"` in screens.md, and the gate passes it.
5. **Gate:** `python3 <skill-dir>/scripts/validate_verification.py <feature>` exits 0, then distill lessons ([lessons.md](lessons.md)). Close only when every sub-agent you dispatched has returned.

## Tips

- **One PR at a time** - One idea, tested, committed
- **Reuses save tokens** - Copy patterns, don't reinvent
- **Status then commit** - Mark the PR complete in `tasks.md` before its commit, and include that update in it when the repo tracks `.specs/`
- **Stay surgical** - Touch only what's necessary
- **Commit per PR** - Clean git history enables bisect and rollback
- **Never "while I'm here"** - Scope creep during implementation is the #1 quality killer
- **Approval is local** - Push, deploy, and other remote/destructive ops need an explicit go-ahead
- **Learn from mistakes** - If something goes wrong, surface it to the user so it informs the next PR
- **Don't stop at the last commit** - Feature-level validation (step 10) is the final step of Execute, not optional
- **Plain voice in prose** - Commit bodies and the validation summary follow the writing rules in [coding-principles.md](coding-principles.md): lead with what changed, no filler
- **Validate the commit message** - `python3 <skill-dir>/scripts/check_commit.py --message "..."` before committing

---

## Pause / End of Session

When work is interrupted, paused, or a session ends before the feature is complete:

1. Open `.specs/STATE.md`.
2. Locate the `## Handoff` section.
3. **Replace only that section's body** with the current snapshot (feature, phase/PR, completed, in-progress `file:line`, next step, blockers, uncommitted files, branch). See [memory.md](memory.md) for the exact format.
4. Do NOT touch the `## Decisions` section above it - decisions are written only during Design.

**Section-scoped write (critical):** Replace the content between the `## Handoff` header and the next `##` header (or end of file). Never overwrite the full file - doing so silently destroys the Decisions log.
