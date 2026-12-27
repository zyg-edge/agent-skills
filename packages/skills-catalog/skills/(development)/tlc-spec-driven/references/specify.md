# Specify

**Goal**: Capture WHAT to build with testable, traceable requirements.

## Process

### 1. Clarify the requirements

**Load the confirmed lessons first:** `python3 <skill-dir>/scripts/lessons.py list --status confirmed` (narrow with `--scope [area]` or `--query [term]`), and apply them. Skip silently with no store or no code tool.

**Read `.specs/STATE.md` `## Decisions`:** every `active` `AD-NNN` constrains this feature.

**Scan the code before you ask.** Look briefly, within 40k tokens, at the existing code, patterns and neighboring features, so your questions are grounded. The spec captures what is needed, not only what exists.

**Facts you look up; decisions you ask.** Ask only what is the user's to decide: scope, priorities, product behavior, trade-offs.

**Be a thinking partner, not an interviewer.** Start open, let the user dump their mental model, and dig where they put the emphasis. In conversation, not as a checklist: what problem are you solving, who is the user and what is their pain, what does success look like? If needed: what are the constraints, and what is out of scope?

**Challenge vagueness.** "Good" means what? "Users" means who? Make it concrete: "Walk me through using this."

**Gray areas** - user-facing behavior that could go several ways - go through [discuss.md](discuss.md) (SKILL.md, Auto-Sizing, says when).

**Then sweep the dimensions.** When you know what they build, why, for whom and what done looks like, go through the implicit requirements that are easy to miss:

| Dimension | What to cover |
| --------- | ------------- |
| Input validation & bounds | Limits, formats, sanitization |
| Failure / partial-failure states | Timeouts, partial saves, rollbacks |
| Idempotency / retry / duplicate handling | Safe retries, dedup keys |
| Auth boundaries & rate limits | Who can call what, throttle rules |
| Concurrency / ordering | Race conditions, ordering guarantees |
| Data lifecycle / expiry | TTL, archival, deletion |
| Observability | Logging, metrics, tracing hooks |
| External-dependency failure | Circuit breakers, fallbacks |
| State-transition integrity | Valid transitions, guards |

- **Large / Complex:** each dimension resolves to a requirement or to `N/A because [reason]`. No blanks.
- **Medium:** cover the ones obviously present; collapse the rest to `remaining dimensions N/A for this scope`.
- **Small:** skip the sweep.

Stay inside this feature's boundary: never invent a requirement to fill the list.

**Ask what must never happen.** Once per spec, before the criteria are final, ask "what must never happen?" with your own list as the recommendation: harm to a user (an email they should not get, access they should not have, data lost), to the business (money or stock misstated, a charge, a token another job needs), to a third party. Each item is a `## Must never` row, numbered `N1`, `N2`..., with the requirement ID whose test fails if it happens. `None - user: "<their words>"` only when the user said nothing can go wrong.

**Verify what the outside does.** List in `## External behavior` each third-party behavior the spec relies on: what a call does and what it does besides (an email, a notification, access granted, a record created elsewhere); what a read hides or pages away; what a repeat, a retry or a call on a removed record does; the rate limit and who else spends the token. Each row says how it is known:

- `sandbox` - you made the call and saw it; date it
- `test` - a repo test exercises the real behaviour
- `production` - a read-only observation; date it
- `doc` - the vendor's reference; link it
- `vendor support` - quote it
- `assumed` - settled before the spec is presented: a spike turns it into `sandbox`, or it is an open question marked `blocks` and the spec waits on it

`None - <why no third party is touched>` is complete.

### 2. Write the user stories

**P1 = MVP** (must ship), **P2** (should have), **P3** (nice to have). Each story is **independently testable**: you can implement and demo just that one, not only its backend or its frontend.

### 3. Write the acceptance criteria (EARS notation)

Each criterion starts with its requirement ID and follows exactly one pattern, the one that fits:

| Pattern | Keyword | Template | Use for |
| ------- | ------- | -------- | ------- |
| Ubiquitous | (none) | The [system] SHALL [response] | Always-on invariants and constraints |
| Event-driven | WHEN | WHEN [trigger] THEN the [system] SHALL [response] | A response to a discrete trigger |
| State-driven | WHILE | WHILE [state] the [system] SHALL [response] | Behavior that holds during a state |
| Optional-feature | WHERE | WHERE [feature is present] the [system] SHALL [response] | Behavior gated behind an optional capability or flag |
| Unwanted-behavior | IF / THEN | IF [undesired condition] THEN the [system] SHALL [response] | Errors, failures, invalid input, timeouts |
| Complex | combination | WHILE [state], WHEN [trigger] the [system] SHALL [response] | Richer behavior combining the above |

One requirement per criterion. Use concrete values (a status code, a message, a bound), never "quickly" or "gracefully". Every criterion has a SHALL and can be written as a test; if it cannot, rewrite it.

### 4. Screens and their design

Skip this step when the feature puts no screen in front of a user.

**Walk each screen's decisions.** Every screen carries the same ones: empty, loading, error and unauthorised states; the order of its content; the window widths it must work at (the captures' sizes, or asked when no capture settles it); what a long list or a wide table does - what scrolls and what stays in view; what a destructive action confirms; what each control does when used. Each lands on a criterion, an existing behaviour you name, or a question.

**A control owes a gesture.** Every control gets a criterion naming who acts, which control, and what the page shows afterwards. A screenshot shows the button, never what it does.

**Which references bind.** A capture, screenshot, design frame or live site that comes with the request binds, and the user does not have to say so. It is `non-binding` only when the user called it inspiration, and its `Sources` line quotes them: `non-binding - user: "<their words>"`. Something the source draws that the stored model cannot hold - a code, a field - is a departure you ask about, never a reason to make the source non-binding.

**A binding source lives in files.** Export each frame or state to `.specs/features/[feature]/captures/` and show each one on its `Sources` line, `![<name>](captures/<file>) - binding - <what it draws>`, so whoever approves sees the screen. Each screen or state it draws gets one criterion naming the gesture that reaches it and its capture file:

```
3. **BILL-03** WHEN a member uses "Update card" THEN the system SHALL show the form in
   `.specs/features/billing/captures/card-form.png`
```

The builder matches the image for composition and look, so do not retype the screen into criteria; add criteria for what the source cannot show: what a control does, states nobody captured, the rules behind a form. Labels and sentences the capture draws are copied character for character. Its sample data - names, quantities, dates - is not transcribed: the builder recreates it with the capture open.

**Departing from a binding source is the user's call.** Removing, renaming or changing something it draws is asked, with your recommendation. The answer becomes an `AD-NNN` in `.specs/STATE.md` whose rationale quotes the question and the option chosen, and each departure gets a row in `## Differences from the source` citing it.

**A screen with no reference gets outcomes, not layout.** Say what a user can see and do, never where things sit; layout is the builder's call, held to the design system.

### 5. Close every gap before you present

Large and Complex go through all four checks. Medium resolves the obvious ambiguities and logs the rest as assumptions. Small skips this step. The checks clarify requirements; they never add new ones.

1. **One reading, one outcome.** Every criterion has a single interpretation and a precise expected outcome. One that fails is resolved with the user, split, or logged as an assumption with the interpretation you chose and why.
2. **Every open decision is asked or logged.** One that is the user's is asked, with your recommendation. Only a default the code settles, or one the user delegated ("you decide") or declined to discuss, is recorded as an assumption with its rationale. `Confirmed?` `y` means a human said so. An `n` row is a question not yet asked: name it on the `**Open questions:**` line and ask it in the message that presents the spec, because a user approves what they were asked, not a row they scrolled past. By the approval each `n` becomes `y`, answered or delegated, or moves to `Out of Scope`.
3. **Declined gray areas are in the assumptions,** marked `user declined`, never silently dropped.
4. **The request, sentence by sentence.** Read the request again: each sentence lands on a criterion, an `Out of Scope` row or an open question. Nobody downstream reads the request again.

**Run the script:** `python3 <skill-dir>/scripts/validate_spec.py <spec-path-or-feature>` checks:

- the size and its reason, and the required sections
- `## For you` first, with its four lines filled and no `nothing` where a question is open or a `Must never` row exists (a spec approved before the block existed owes none), and a warning when it passes 200 words
- the length: a warning over 1,500 words for Medium, 2,500 for Large, 4,000 for Complex, with `## Answers` not counted
- criteria in an EARS pattern, each starting with a well-formed requirement ID
- each `## Must never` row proven by a criterion, each `## External behavior` row verified (an `assumed` one blocks)
- assumptions filled, no `n` row left unasked, no `y` with no quoted answer, `## Answers` quoted and carried by criteria
- with captures: each one binding or quoted as inspiration, cited by a criterion and shown in the spec, and every departure confirmed under an active `AD-NNN`

**Write `## For you` last, and put it first.** It is the part the user has to read: about 10 lines, in plain words, that make sense without the rest. It holds what changes for whoever uses the product, each decision still theirs with your recommendation, the defaults you picked for them to correct, and what must never happen. It sums up the sections below and adds nothing they do not say. When an answer or an edit changes one of those, update the block in the same turn.

**Keep the spec short.** On a length warning, cut what is said twice, what design.md will say and what no test needs. Never cut a criterion, a `Must never` row or evidence to fit. When it stays over, tell the user why when you present it.

### 6. Present the spec and stop

Judge the size again (SKILL.md, Auto-Sizing), then present the `## For you` block: the questions that block first, then the defaults you picked for the user to correct. Then say the size, why, and the stops it brings ("Large: you also approve the design and the tasks").

**Each answer goes into the spec twice, in the turn it arrives:** the user's words, verbatim, under `## Answers`, and what they change - a criterion, an `Out of Scope` row, or an `AD-NNN` for a departure. It is not written again as an Assumptions row; only a delegation becomes a row, holding the default you chose. Each clause of a reply - a rule, a code, a refusal, a value - is carried by a criterion named on its `## Answers` line; a clause no criterion carries is a gap. The Verifier reads the quotes, not your reading of them.

When the user approves, write the `**Approved**:` line under the title. Design, Tasks and the build do not start without it.

---

## Template: `.specs/features/[feature]/spec.md`

```markdown
# [Feature Name] Specification

**Approved**: [written when the user approves - YYYY-MM-DD - user: "their words"]
**Size**: [Small / Medium / Large / Complex] - [about how many PRs, and why]

## For you

- **What changes**: [what whoever uses the product will see or be able to do, in one or two sentences]
- **You decide**: [each question still open, in a line, with your recommendation - or nothing]
- **Picked for you**: [each default you chose that the user may want to correct - or nothing]
- **Must never happen**: [the harms, in a line - or nothing]

## Problem Statement

[Describe the problem in 2-3 sentences. What pain point are we solving? Why now?]

## Goals

- [ ] [Primary goal with measurable outcome]
- [ ] [Secondary goal with measurable outcome]

## Out of Scope

Explicitly excluded. Documented to prevent scope creep.

| Feature     | Reason         |
| ----------- | -------------- |
| [Feature X] | [Why excluded] |
| [Feature Y] | [Why excluded] |

---

## Must never

| # | Must never | Criterion |
| --- | --- | --- |
| N1 | [the harm, as the user said it] | [the requirement ID whose test fails if it happens] |

<or: None - user: "their words">

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| [what the third party does, or does besides] | [sandbox / test / production / doc / vendor support / assumed] | [date and what ran, the link, the quote; for assumed, the `blocks` question] |

<or: None - [why no third party is touched]>

## Assumptions & Open Questions

Every ambiguity is resolved or recorded here - nothing is left silently unclear.

Only what no quoted reply settles: a default the code settles, one the user delegated or declined, and each question not yet asked (`n`). A question the user answered lives in `## Answers` and its criteria, never again here.

| Assumption / decision | Chosen default  | Rationale | Confirmed? |
| --------------------- | --------------- | --------- | ---------- |
| [ambiguity]           | [what we'll do] | [why]     | [y - Q<n> delegated / n] |

**Open questions:** none - all resolved or logged above (required before the spec is confirmed).

## Answers

- Q<n> <the question, in a few words>: "<the user's reply, verbatim>" - criteria <ID, ID> / AD-NNN / Assumptions / Out of Scope
<or: none - no question was asked>

---

## User Stories

### P1: [Story Title] ⭐ MVP

**User Story**: As a [role], I want [capability] so that [benefit].

**Why P1**: [Why this is critical for MVP]

**Acceptance Criteria** (each line is one EARS pattern, and starts with its requirement ID):

1. **[FEAT]-01** WHEN [user action/event] THEN system SHALL [expected behavior]
2. **[FEAT]-02** IF [invalid input / failure] THEN system SHALL [graceful handling]
3. **[FEAT]-03** WHILE [state holds] system SHALL [behavior during that state]
4. **[FEAT]-04** The system SHALL [always-on invariant]

**Independent Test**: [How to verify this story works alone - e.g., "Can demo by doing X and seeing Y"]

---

### P2: [Story Title]

[The same parts as P1: User Story, Why P2, Acceptance Criteria with the IDs continued, Independent Test]

---

### P3: [Story Title]

[The same parts]

---

**Edge cases are criteria.** An error, an empty or huge input, a boundary: write it under the story it belongs to, as an IF/THEN or WHEN criterion with its own ID, so a test proves it.

**ID format:** `[CATEGORY]-[NUMBER]` (e.g., `AUTH-01`, `CART-03`). Tasks, tests and proofs name requirements by these IDs; `check_proofs.py` reads them from the criteria.

---

## Differences from the source

Only when a source binds. Every way the product departs from what it draws, each one approved.

| Source shows | Product shows | Confirmed |
| ------------ | ------------- | --------- |
| [label, control or state in the capture] | [what the product shows instead, or nothing] | y - [AD-NNN] |

## Sources

- [ticket or document] - [what it settles]
- ![[capture]](captures/[capture].png) - binding - [what it draws]
```
