# Lessons

Turns verification failures into project-local guidance that later features load. You supply the judgment: read the failure, phrase the lesson, cite its source. `<skill-dir>/scripts/lessons.py` owns the bookkeeping: IDs, counting, promotion, pruning, rendering.

- **Only a finding feeds it.** A lesson with no source in a real verification outcome is an opinion, and the script refuses it.
- **Only lessons about this codebase.** An opinion about how to run this skill ("we should always discuss earlier") is not recorded.
- **Never hand-edit** `.specs/lessons.json` (the state) or `.specs/LESSONS.md` (rendered from it).
- **Three states:** `confirmed` lessons are the guidance you load. A `candidate` is not trusted until `promote_threshold` distinct features (default 2) hit it. A `quarantined` one failed when applied.

## Write - the last action of Execute, after the gate passes

Record one lesson for each finding in `verification.md` and each `diverges` row the second screens round left. A report with no finding records nothing.

| Finding | `--signal` value |
| ------- | ---------------- |
| A probe showed wrong behavior that every test passed over - the test held less than its criterion | `weak_test` |
| A criterion that fixed no precise outcome, so no test could hold it | `spec_precision_gap` |
| An example of the Verifier's own that broke a rule | `ac_gap` |
| A check or criterion that contradicts a binding capture | `spec_deviation` |
| A red row in `proofs.md` (a proof or the build) | `gate_fail` |

```bash
python3 <skill-dir>/scripts/lessons.py add \
  --feature "[feature folder name]" \
  --signal  "[signal value from table above]" \
  --source  "[file:line or check id from the finding - mandatory]" \
  --text    "[the one-sentence lesson]" \
  --scope   "[optional: path/layer/tag, e.g. billing, routes, repo-layer]"
```

**Phrase it so that repeats merge.** The script merges only lessons with the same words (case, accents and punctuation aside), and a lesson that never merges is never promoted.

- One terse, actionable sentence with the general rule, not the incident. ✅ `"Assert the exact persisted status value, not just that a status field exists"` ❌ `"The subscription test on line 88 was too weak"`
- One lesson per signal.

**Self-check:** when there were findings and you recorded no lesson, say so in chat, and record it now or say why it is out of scope.

**Demote:** when a `confirmed` lesson was loaded for this feature and the same failure came back anyway, run `python3 <skill-dir>/scripts/lessons.py penalize --id L-NNN`. Two penalties quarantine it. Use it only on real repeats.

## Read - mandatory at Specify, and again at Design

```bash
python3 <skill-dir>/scripts/lessons.py list --status confirmed   # narrow with --scope billing or --query "idempotency"
```

Apply what comes back while you write. Never load `candidate` or `quarantined` lessons as guidance. With no store yet, go on.

## Without Python, or without lessons

- **No code tool:** maintain `.specs/LESSONS.md` by hand under the same rules - grounded entries only, confirmed after 2 distinct features, stale candidates pruned - and say once in chat that the accounting is best-effort.
- **To turn it off for a project:** delete `.specs/lessons.json` and `.specs/LESSONS.md`, and skip the read and the write.
