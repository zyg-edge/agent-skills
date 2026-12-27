# Design

**Goal**: Define HOW to build it: what is there today, what it becomes, the components, what to reuse.

**Skip this phase when:** The size is not Large or Complex and the change is straightforward - no architectural decisions, no new patterns, no component interactions to plan. For simple features, design happens inline during Execute.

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

**Show what changes, level by level.** The reader approves a change to something that runs today, so show both sides of it and what it does to the parts that stay. Fill `## What Changes` from the outside in:

| Level | What counts as a part |
| --- | --- |
| System | the people who use it, and the systems outside it that it talks to |
| Services | what runs or stores on its own: a service, an app, a job, a queue, a database |
| Inside `<service>` | the modules of one service: a level for each new service, with every module under Added, and for each service that changes inside; none for a removed service |

- **A level where nothing is added, changed or removed is left out**: no row, no diagram, no "none" line. Code is not a level: signatures go under Components, shapes under Data Models.
- **One row per level, then two diagrams: Today and After.** Today draws the parts that change or go, with the neighbours they talk to directly, as the code works now and with no marks. After draws the same place once the feature is in, every added, changed or removed part marked. Nothing further away in either. A level with nothing there today, such as the modules of a new service, has only After.
- **Then what it means for the existing parts:** one row for each part that changes or goes, and for each neighbour that stays but will notice - more traffic, a new failure to handle, data that moves, a caller that has to change. Say what it does today, what it does after, and the effect. A neighbour that notices nothing gets no row.
- **Today is the code from before the feature.** When part of the feature is built already - the feature grew, and owes a design only now - that part is still a change: it is listed, and drawn in After, marked `(new, built)`, `(changed, built)` or `(removed, built)`. The user approves the whole feature, not only what is left.
- **Mark each part of After in words**, `(new)`, `(changed)` or `(removed)`, so the diagram reads without its colours. A neighbour that stays as it is has no mark. A new, changed or removed connection carries the same mark on its arrow.
- **Order of calls:** add a `sequenceDiagram` only when the order or a failure branch is a decision the reader has to approve.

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

## What Changes

[The approach, in one or two sentences]

| Level | Added | Changed | Removed |
| ----- | ----- | ------- | ------- |
| System | [payment provider] | - | - |
| Services | - | [web app, billing service] | [nightly charge job] |
| Inside [billing service] | [provider client] | [charge handler] | - |

### [Services]

[One block like this per row of the table, under the name of its level]

**Today**

```mermaid
flowchart LR
    job["nightly charge job"] -->|"charge"| billing["billing service"]
    web["web app"] -->|"plan"| billing
    billing --> db[("billing database")]
```

**After**

```mermaid
flowchart LR
    web["web app (changed)"] -->|"card token (new)"| billing["billing service (changed)"]
    billing -->|"charge (new)"| provider["payment provider (new)"]
    job["nightly charge job (removed)"] -.->|"charge (removed)"| billing
    billing --> db[("billing database")]
    classDef new fill:#d3f9d8,stroke:#2b8a3e,color:#000
    classDef changed fill:#fff3bf,stroke:#e67700,color:#000
    classDef removed fill:#ffe3e3,stroke:#c92a2a,color:#000,stroke-dasharray:4
    class provider new
    class web,billing changed
    class job removed
```

**What it means for the existing parts**

| Part | Today | After | Effect |
| ---- | ----- | ----- | ------ |
| [billing service] | [waits for the nightly job to charge] | [charges when the card is entered] | [a failed charge shows at once; it now depends on the provider being up] |
| [nightly charge job] | [charges every account at 02:00] | [gone] | [the billing service takes over; accounts still queued that night are charged by a one-off run] |
| [billing database] | [written once a night] | [written on each charge] | [no change to the schema; writes spread over the day] |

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

---

## Components

[Only the parts `## What Changes` lists as added or changed]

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
- **Draw both sides** - Today and After for each level that changes; a level that stays as it is earns neither
- **Small components** - If component does 3+ things, split it
- **Flag concerns inline** - Risks found during research go in Risks & Concerns with a mitigation
- **Read cold before Tasks** - A fresh sub-agent reads the plan; its findings are resolved, then the user approves the design, before the slices are written
