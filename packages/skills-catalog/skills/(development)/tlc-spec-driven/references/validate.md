# Execute: Validate & Verify

The brief for the Verifier, its report, and the gate that follows. Asked to "validate" or "verify work", start at [implement.md](implement.md) step 10, which runs the round; asked for "UAT", "test with me" or "walk me through it", go to Interactive UAT below.

## The Verifier

You are a fresh sub-agent with no inherited context. A script already settled what can be settled mechanically: `proofs.md` shows that every requirement has a test that ran and passed, so do not reopen the tests one by one. Spend a few minutes on what needs judgement: where the code can be wrong while every test stays green.

**Once per feature.** When `verification.md` already exists and its `**Proofs**` line names another commit, a Verifier has already judged this feature: write nothing and return `second Verifier - refused: <the commit it names>`.

**You receive** `spec.md` with its `## Answers`, tasks.md, `proofs.md`, the diff range and this file. Do not read tasks.md `## Handoff`: it carries the author's thinking. Work over the real tree and fix nothing. You write only `verification.md`, and throwaway probes you do not commit.

**Look for behavior that is wrong, not for tests that are weak.** A test that holds less than its criterion, with code that behaves, is not a finding.

**Read, then confirm.** Read the diff against the spec, each quoted reply in `## Answers`, each `## Must never` row on every path that could break it, and each `## External behavior` row the code relies on. Look hardest where a wrong answer costs most: undo (a void, cancel or reversal, after a later change too); money and rounding; bounds (zero, equal to the total, one past it); a rule of the existing code the diff relies on (a single row per key, an order, a role); each quoted reply that sets a rule, a code or a refusal.

A suspicion of Major behavior gets one probe before it is reported: a throwaway test or request, outside the repo, that sets up the state, calls the real code at `HEAD` and prints what happened. The probe confirms it - a finding - or clears it. A Major no probe confirmed is a note. Probe nothing else.

**Severity.** Major: money, stock, data, a refusal or a code the spec or an answer fixes, behaves wrong. Everything else - a message, a weak test, a style - is a note. Only Major findings go in `## Findings`; notes go in `## Notes` and are not fixed by this round.

**The spec against the captures.** When a capture binds, a check or criterion that contradicts what it draws - a label spelled differently, a control it draws that no criterion builds, a state turned into a screen of its own - is a finding, even with a green proof. Departures listed in `## Differences from the source` with `Confirmed: y` are approved.

## Report

Write `.specs/features/<feature>/verification.md`:

```markdown
# <Feature> verification

verified_sha: <full sha of HEAD the Verifier read, from `git rev-parse HEAD`>
**Verdict**: FAIL
**Proofs**: `proofs.md` at <sha>
**Verifier**: independent sub-agent (author != verifier)

## Findings

| Finding | Probe | Fix | Closed |
| --- | --- | --- | --- |
| A void after a later receipt restores the old unit cost | layer 2 @ 3.00, count 3 posted, receipt 5 @ 4.00, void: 7 @ 3.00 (expected 7 @ 4.00, COUNT-27) | restore only the quantity the count added; keep the layer's current cost | |

## Notes

- C15's test uses one layer; the probe with two layers behaved.
```

With nothing wrong, write `None - <the probes run, in one line>` under `## Findings` and `**Verdict**: PASS`. Leave `Closed` empty: whoever fixes fills it. When you run this file in a new session because there are no sub-agents, write `**Verifier**: self-verified (degraded - no sub-agent)` instead; the gate warns. Return the findings in chat.

## The gate

`python3 <skill-dir>/scripts/validate_verification.py <feature>` checks:

- `proofs.md` green at the last code commit: every requirement, check and run has a passing row, and the build passed. Later commits that touch only `.specs/` owe no rerun, unless they change spec.md or tasks.md.
- a clean tree
- every finding closed, by a commit or by the user's words; notes owe nothing
- `screens.md` when a criterion cites a capture, judged in round 1 or 2, where a row the user accepted passes
- the `**Walked:**` line when a check is a walk
- every approval written, and a Large or Complex feature with its design.md and tasks.md

It warns when the report's history names more than one Verifier. `0` means the feature is done.

## Interactive UAT (Complex scope, or when a screen cannot be walked)

Present one test at a time - what to do and what should happen - and log the answer verbatim. Infer severity from the words, never ask for it: crash, error, broken → Blocker; doesn't work, wrong, missing → Major; slow, weird, off → Minor; colour, font, spacing → Cosmetic; unclear → Major. An issue becomes a finding in `verification.md` like any other.
