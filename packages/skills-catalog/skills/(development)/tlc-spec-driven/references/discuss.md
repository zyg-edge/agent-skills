# Specify: Discuss Gray Areas

**Goal:** Capture HOW the user envisions the feature where the spec could go several ways: layout, interaction patterns, error handling, tone. Without it the agent guesses. It runs inside Specify and has no stop of its own: the answers are approved with the spec.

**When:** SKILL.md, Auto-Sizing, says when it triggers; the user can also ask for it. Skip it when the spec is unambiguous and none of the dimensions it names is present: a pure read endpoint, a config tweak.

## Process

### 1. Find the gray areas

Read `.specs/features/[feature]/spec.md`, identify the domain, and pick 3-4 concrete decisions for THIS feature, not generic categories:

| Domain                         | Gray areas to explore                                         |
| ------------------------------ | ------------------------------------------------------------- |
| Something users **SEE**        | Layout, density, interactions, empty states, visual hierarchy |
| Something users **CALL** (API) | Response format, errors, auth, versioning, rate limiting      |
| Something users **RUN** (CLI)  | Output format, flags, modes, error handling, verbosity        |
| Something users **READ**       | Structure, tone, depth, flow, navigation                      |
| Something being **ORGANIZED**  | Grouping criteria, naming, duplicates, exceptions             |
| Something with **backend / state / contract** | Failure & partial-failure states, idempotency/retry/dedup, auth boundaries & rate limits, data lifecycle/expiry, concurrency/ordering - see the dimensions in [specify.md](specify.md) step 1 |

### 2. Ask them

Put every gray area that is the user's to the user before the spec is presented: concrete options, your recommendation first with one line of why, so the user can accept or override in a word. Ask how they imagine it, never about architecture, performance or implementation: that is Design's job.

- What the code answers, you resolve yourself.
- A low-stakes default that is not a product decision is stated as an assumption for the user to correct, never asked.
- "You decide" is an answer: record the default with `user delegated`.
- An area the user declines goes to the spec's **Assumptions & Open Questions** with your default, the rationale and `user declined`.

### 3. Hold the scope

The feature boundary from spec.md is **fixed**. "How should posts be displayed?" is fine; "Should we also add comments?" is a new capability. When the user suggests one: "That sounds like a separate feature. I'll note it in Deferred Ideas. Back to [current area]."

### 4. Write context.md

Write it in the turn the answers arrive, with each reply quoted verbatim under spec.md `## Answers`. Write decisions, not vision: "Card-based layout with subtle shadows", not "Should feel modern". Design reads it to know what is locked and what is flexible; Tasks reads it for specific behaviors.

---

## Template: `.specs/features/[feature]/context.md`

```markdown
# [Feature] Context

**Gathered:** [date]
**Spec:** `.specs/features/[feature]/spec.md`
**Status:** Ready for design

---

## Feature Boundary

[Clear statement of what this feature delivers - the scope anchor from spec.md]

---

## Implementation Decisions

### [Area 1 that was discussed]

- [Specific decision made]
- [Another decision if applicable]

### [Area 2 that was discussed]

- [Specific decision made]

### [Area 3 that was discussed]

- [Specific decision made]

### Agent's Discretion

[Areas where user explicitly said "you decide" - agent has flexibility here during design/implementation]

### Declined / Undiscussed Gray Areas → Assumptions

[Gray areas the user declined to discuss or that were not covered. Each entry is written to the spec's Assumptions & Open Questions section with the agent's chosen default and rationale - not left silently unresolved.]

---

## Specific References

[Any "I want it like X" moments, product references, specific behaviors, interaction patterns mentioned during discussion]

[If none: "No specific requirements - open to standard approaches"]

---

## Deferred Ideas

[Ideas that came up during discussion but belong in other features/phases. Captured here so they're not lost, but explicitly out of scope]

[If none: "None - discussion stayed within feature scope"]
```
