# Coding Principles

Read before every implementation.

## Before Coding

- State assumptions explicitly. If something is unclear, stop, name it and ask.
- More than one interpretation? Present them all, don't pick silently.
- A simpler approach exists, or the user's approach seems wrong? Say so honestly.

## Simplicity

- No features, flexibility or configurability beyond what was asked
- No abstractions for single-use code
- No error handling for impossible scenarios
- 200 lines that could be 50? Rewrite it.
- After each change, ask: "Would a senior engineer call this overcomplicated?" If yes, simplify before proceeding.

## Surgical Changes

- Every changed line traces directly to the user's request
- Don't improve adjacent code, comments or formatting, and don't refactor what isn't broken
- Match the existing style, even if you'd do it differently
- Remove only the imports, variables and functions your changes orphaned. Mention other dead code; don't delete it unless asked.

## Goals

- Turn a vague task into a goal you can verify
- Multi-step work? State a brief plan with verify checkpoints

The test rules are in [implement.md](implement.md) step 3.

## Writing Voice (specs, ADRs, reports, commits, summaries)

- **Lead with the verdict.** Reports and chat summaries open with PASS/FAIL and the one thing that matters; a commit body opens with what changed.
- **Decisions are definitive:** "we will", not "we might". If it still hedges, it is not a decision yet.
- **Cut filler and mechanical hedging:** "it is worth noting", "in order to", "may/might/could" on claims you are sure about. Hedge only genuine uncertainty.
- **One idea per short sentence,** with the plain verb: "evaluated", not "performed an evaluation of".
- **Avoid the em dash as a default connector.** Use a comma, a colon or two sentences.
- **Writing in Portuguese:** keep sentences short and direct, without long subordinate clauses.

Simplify the prose, never the content.
