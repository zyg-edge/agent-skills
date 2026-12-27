# Memory Layer

`.specs/STATE.md` holds four sections, each written on its own: `## Decisions`, `## Testing` ([tasks.md](tasks.md) step 2), `## Commits` ([commit-format.md](commit-format.md)) and `## Handoff`. When the file does not exist, create it with the headers `## Decisions` and `## Handoff` and empty bodies.

**Write one section, never the whole file (critical).** Find the section's header and replace or append only between it and the next `##` header, or the end of the file. A whole-file write silently loses the decisions log or the handoff.

## `## Decisions` - append-only

Only **project-level** decisions: a convention, pattern, constraint or technology choice that a different feature would need to know about. A feature-local one stays in design.md, Tech Decisions.

Record one only when all three hold:

1. **Hard to reverse** - changing course later carries real cost.
2. **Surprising without context** - a future reader will wonder "why did they do it this way?"
3. **A real trade-off** - there were genuine alternatives, and you chose one for specific reasons.

```markdown
## Decisions

### AD-001
- **Decision**: [what was decided - one sentence]
- **Reason**: [why this option was chosen]
- **Trade-off**: [what was given up]
- **Scope**: [which features / packages / layers this governs]
- **Date**: YYYY-MM-DD
- **Status**: active | superseded by AD-NNN
```

Numbers are sequential across the project and never reused; check the existing entries first. **To supersede,** append a new entry and set the old one's `Status` to `superseded by AD-NNN`. Never delete an old entry.

## `## Handoff` - pause snapshot (~500 tokens)

Written only when the user pauses or a session ends on purpose. The live state of a feature is never here: it is in the feature's own files and git.

```markdown
## Handoff

- **Feature**: [feature name / .specs path]
- **Phase / PR**: [e.g., Execute / PR2 - the void path]
- **Completed**: [comma-separated PR IDs or "none"]
- **In-progress** (file:line): [e.g., `src/billing/subscription.service.ts:88` - mid-write]
- **Next step**: [one sentence - exactly what to do next]
- **Blockers**: [none | description]
- **Uncommitted files**: [list or "none"]
- **Branch**: [git branch name]
```

## Pause

Replace the body of `## Handoff` with the current snapshot, and touch nothing else in the file. Commit or stash outstanding changes as appropriate.

## Resume - a new session, or after a compaction

1. Re-read `SKILL.md`, then the reference for the phase the files show (table below).
2. Read `.specs/STATE.md`, every section, and re-confirm the active decisions: nothing superseded since?
3. Read the feature's files: `spec.md`, `design.md` and `tasks.md` (their `**Approved**:` lines, marks and `## Handoff`), `proofs.md`, `verification.md`, `screens.md`. The `STATE.md` `## Handoff`, when present, is a **hypothesis**, not ground truth.
4. **Reconcile with git before editing anything:** the current branch against the Handoff's, `git status --porcelain`, the recent commits (messages and touched files), and the marks in `tasks.md`.
5. **Resolve conflicts with evidence:**
   - A PR with a green gate and its commit already on the branch → do **not** redo it; mark it complete in `tasks.md` if it still shows open, then go on from the next open PR
   - Partial unverified work in the working tree → preserve it, re-run the relevant gate, then finish the mark and the commit
   - Stale or missing Handoff → rebuild the next step from git and the feature's files
   - Unexplained local changes you cannot map to the current PR → STOP and ask; do not discard them
6. After a compaction in the middle of a run, continue when the files and git agree, and stop only on a conflict. In a new session, propose the reconciled next step to the user before writing any code.

**Where the files put you** - the first row that holds:

| The files show | Next |
| --- | --- |
| `spec.md` with no `**Approved**:` line | Specify: open questions still the user's - present the spec with them and stop |
| `design.md` reading `**Reviewed**: dispatched` | wait for review.md, then resolve every finding |
| `design.md` still being written: a section of the design missing, or a `[placeholder]` left in it | Design: finish it first, then the review when one is owed, then the design stop |
| `design.md` reviewed, or complete and bound by a capture, with no `**Approved**:` line | the design stop: ask any escalation still open, carry over what the user edited on the `**Page**:`, then present the design and stop |
| no `design.md` and the size is Large or Complex, even with PRs already built | Design, for the whole feature: what is built already counts as a change ([design.md](design.md) step 2), then the design stop |
| no `tasks.md`, and the scope owes one | Design, or Tasks when the design is approved |
| `tasks.md` with no `**Split agreed**:` line (one with a slice checked off owes none) | show the split and stop |
| `tasks.md` with no `**Approved**:` line | present the tasks and stop |
| the last PR checked off finishes a user story, and another PR of your queue is open | the checkpoint ([implement.md](implement.md) step 7), then Execute the open PR |
| an open PR in your queue | Execute it; one whose commit is on the branch is done - mark it |
| your queue done, another one open | write your marks back (implement.md step 1), and tell the user which queues are still open |
| every queue done, no `**Walked:**` line (a feature with a screen) | the walk and the pictures (implement.md step 9) |
| no `proofs.md`, or one at another commit than `HEAD` before any dispatch | `check_proofs.py` (step 10.1) |
| `**Dispatched:**` names a sub-agent whose file is not on disk (`verification.md`, `screens.md`) | wait for it; send it again only when it cannot return - a new session - and say so on the line |
| `verification.md` with an open finding, or `screens.md` `**Round**: 1` that diverges | the fix pass, then round 2 |
| `screens.md` `**Round**: 2` | the script and the gate; what still fails goes to the user - there is no third round |
