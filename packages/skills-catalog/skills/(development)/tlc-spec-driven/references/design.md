# Design

**Goal**: Define HOW to build it. Architecture, components, what to reuse.

**Skip this phase when:** The change is straightforward - no architectural decisions, no new patterns, no component interactions to plan. For simple features, design happens inline during Execute.

## Process

### 1. Load Context

Read `.specs/features/[feature]/spec.md` before designing. If `.specs/features/[feature]/context.md` exists, load it too - it contains implementation decisions that constrain the design (layout choices, behavior preferences, interaction patterns). Decisions marked as "Agent's Discretion" are yours to decide.

**Mandatory: read `.specs/STATE.md` `## Decisions` now.** This MUST happen before any architectural choices are made. Every `active` `AD-NNN` entry is a project-level constraint this design must conform to. If a decision from a prior feature conflicts with what is best for this feature, you have two options - both require an explicit choice:

1. **Conform** - Design within the active constraint.
2. **Supersede** - Append a new `AD-NNN` entry to `.specs/STATE.md` `## Decisions` that supersedes the old one (set the old entry's `status` to `superseded by AD-NNN`) and document the reason. The new decision becomes the project standard going forward.

Silently ignoring an active decision is not an option - it creates invisible inconsistency across features.

**Also load confirmed lessons** relevant to this feature: `python3 <skill-dir>/scripts/lessons.py list --status confirmed` (filter with `--scope`/`--query`). These are past verification failures distilled into guidance - apply them while designing. Load only `confirmed`. Skip silently if no store or no code tool. See [lessons.md](lessons.md).

### 1.5. Research (Optional but Recommended)

If the feature involves unfamiliar technology, patterns, or integrations, research before designing. Document findings briefly in the design doc or as inline notes. This prevents incorrect assumptions from propagating into tasks.

Follow the **Knowledge Verification Chain** (see SKILL.md) in strict order:

```
Codebase → Project docs → Context7 MCP → Web search → Flag as uncertain
```

**CRITICAL: NEVER assume or fabricate information.** If you cannot find an answer through the chain, explicitly say "I don't know" or "I couldn't find documentation for this". Inventing an API, a pattern, or a behavior that doesn't exist is far worse than admitting uncertainty. Wrong assumptions propagate through design → tasks → implementation and cause cascading failures.

Good triggers for research: new libraries, unfamiliar APIs, performance-sensitive features, security-sensitive features, patterns you haven't used in this codebase before.

**Concern flagging (MUST do while reading code):** While walking the codebase via the Knowledge Verification Chain, flag any concerns you encounter in the areas this feature touches. Capture each finding in the `## Risks & Concerns` section of `design.md`:

- **Fragile code** - tight coupling, large functions, implicit state
- **Tech debt** - hacks, workarounds, deprecated APIs
- **Security risks** - unvalidated input, auth gaps, exposed secrets
- **Performance bottlenecks** - N+1 queries, unbounded loops, missing indexes
- **Test coverage gaps** - untested paths the feature depends on

Every flagged concern MUST include a mitigation - how the design (or a follow-up task) addresses it.

### 2. Define Architecture

**Large/Complex only - walk the user through the approaches.** When more than one approach is viable, the user picks it, before you detail any component:

1. Say how many approaches there are and which one you recommend. All of them deliver the same scoped thing (no alternative scopes).
2. Show them one at a time, one per message, the recommended one first: what it is, why you propose it, its pluses and its minuses, in plain words. End with a question, talk it over, and show the next one only when the user is ready.
3. After the last one, compare them in a short table, repeat your recommendation if it still holds, and ask the user to decide. Then stop.
4. Write each approach under `## Approaches Considered` and the choice on its `**Chosen**:` line, in the user's words. The user may also pick a mix, or something new from the talk.

An approach the talk adds behavior to changes the spec: write the criterion, and ask for the spec's approval again. With one viable approach, say so and why, and go on. Medium features: skip - design inline.

Overview of how components interact, drawn in mermaid: a `sequenceDiagram` for a request and its answer, a `flowchart` when it branches or hands off to a queue or job.

**Where the rules run.** Every rule that changes what a user sees - a state, a total, a count, filtering, searching, sorting - runs in a layer the repo's tests reach, as its `AGENTS.md` or test docs say. Filtering, searching, sorting and counting are rules, not presentation: put in the browser, they ship with no test behind them.

### 3. Identify Code Reuse

**CRITICAL**: What existing code can we leverage? This saves tokens and reduces errors.

Flag any concerns found here per step 1.5 into `## Risks & Concerns`.

### 4. Define Components and Interfaces

Each component: Purpose, Location, Interfaces, Dependencies, What it reuses.

### 5. Define Data Models

If the feature involves data, define models before implementation.

---

**Write each fact once.** The design says how it is built: components, data, decisions and the order of operations that matters (checks before writes, atomicity, undo). It does not restate the spec's criteria, answers or error codes - name the requirement ID instead.

### 6. Read the plan cold (MANDATORY when design.md exists and no capture binds)

When the design is complete and before Tasks, one fresh sub-agent that never saw the chat reads spec.md and design.md and reports what contradicts the code, what nobody decided and the failures nothing handles. One round; you resolve each finding as fixed, contested with a file, or escalated to the user. Follow [review.md](review.md). `validate_tasks.py` refuses the tasks while design.md has no `**Reviewed**:` line or review.md has an open finding.

### 7. Present and stop

When every finding is resolved - at once when a capture binds and nothing was read cold - judge the size again (SKILL.md, Auto-Sizing), then present the design and stop: this is a stop for a human, after the spec and before Tasks. Lead with what will change and how it works, in plain words, then what the review changed, then the size if it changed. When the user approves, write `**Approved**: <YYYY-MM-DD> - user: "<their words>"`; an approval the user did not give is never written. `validate_tasks.py` refuses the tasks, and the build, without it.

## Template: `.specs/features/[feature]/design.md`

````markdown
# [Feature] Design

**Spec**: `.specs/features/[feature]/spec.md`
**Approved**: [written when the user approves - YYYY-MM-DD - user: "their words"]
**Reviewed**: [dispatched, then review.md - or not run - <what failed>; omit when a capture binds]

---

## Architecture Overview

[Brief description of the architecture approach]

```mermaid
graph TD
    A[User Action] --> B[Component A]
    B --> C[Service Layer]
    C --> D[Data Store]
    B --> E[Component B]
```

---

## Approaches Considered

[Only when more than one was viable]

| Approach | Why proposed | Pluses | Minuses |
| -------- | ------------ | ------ | ------- |
| [Name]   | [Why]        | [...]  | [...]   |

**Chosen**: [approach] - user: "[their words]"

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component            | Location            | How to Use                |
| -------------------- | ------------------- | ------------------------- |
| [Existing Component] | `src/path/to/file`  | [Extend/Import/Reference] |
| [Existing Utility]   | `src/utils/file`    | [How it helps]            |
| [Existing Pattern]   | `src/patterns/file` | [Apply same pattern]      |

### Integration Points

| System         | Integration Method                      |
| -------------- | --------------------------------------- |
| [Existing API] | [How new feature connects]              |
| [Database]     | [How data connects to existing schemas] |

---

## Components

### [Component Name]

- **Purpose**: [What this component does - one sentence]
- **Location**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType` - [description]
  - `methodName(param: Type): ReturnType` - [description]
- **Dependencies**: [What it needs to function]
- **Reuses**: [Existing code this builds upon]

### [Component Name]

- **Purpose**: [What this component does]
- **Location**: `src/path/to/component/`
- **Interfaces**:
  - `methodName(param: Type): ReturnType`
- **Dependencies**: [Dependencies]
- **Reuses**: [Existing code]

---

## Data Models (if applicable)

### [Model Name]

```typescript
interface ModelName {
  id: string
  field1: string
  field2: number
  createdAt: Date
}
```

**Relationships**: [How this relates to other models]

### [Model Name]

```typescript
interface AnotherModel {
  id: string
  // ...
}
```

---

## Error Handling

[Only what the criteria do not already say: where errors are mapped, what rolls back, the order of checks before any write. The criteria name each error and its code; do not list them again. Omit the section when there is nothing to add.]

---

## Must never

One row per spec `## Must never` row: the mechanism that prevents it - a guard in the tested layer, a constraint, a transaction, a one-way decision. A row with no mechanism goes back to the user as a question.

| # | Mechanism |
| --- | --- |
| N1 | [the guard, constraint or decision that prevents it, and where it lives] |

---

## Risks & Concerns

| Concern | Location (file:line) | Impact | Mitigation |
| ------- | -------------------- | ------ | ---------- |
| [Fragile code / tech debt / security / perf / test gap] | `src/path/file.ts:42` | [What breaks or degrades] | [How the design or a follow-up task addresses it] |

> None found - is a valid entry.

---

## Tech Decisions (only non-obvious ones)

| Decision          | Choice          | Rationale     |
| ----------------- | --------------- | ------------- |
| [What we decided] | [What we chose] | [Why - brief] |

> **Project-level decisions:** If a decision here sets a convention, pattern, or constraint that future features must follow, append it to `.specs/STATE.md` `## Decisions` as the next `AD-NNN` entry (see [memory.md](memory.md)). Feature-local decisions stay only in this table.

---
````

## Tips

- **Load context first** - If context.md exists, decisions there are locked
- **Research when uncertain** - 5 minutes of research prevents hours of rework
- **Reuse is king** - Every component should reference existing patterns
- **Interfaces first** - Define contracts before implementation
- **Keep it visual** - Diagrams save 1000 words
- **Small components** - If component does 3+ things, split it
- **Flag concerns inline** - Risks found during research go in Risks & Concerns with a mitigation
- **Read cold before Tasks** - A fresh sub-agent reads the plan; its findings are resolved, then the user approves the design, before the slices are written
