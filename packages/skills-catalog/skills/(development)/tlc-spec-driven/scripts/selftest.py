#!/usr/bin/env python3
"""
selftest.py - mutation testing against this skill's own gates, plus a smoke run of its tooling.

The gates in validate_spec.py, validate_tasks.py and validate_verification.py are only
worth their invocation if they FAIL when the artifact is wrong. A validator that exits 0
on everything is decoration, and nothing about running it would reveal that. So the same
discipline the skill demands of a feature applies to the skill: mutate the artifact, run
the gate, and require the mutant to be killed.

Run this after editing any validator, and after editing the templates in references/ -
a template change that drifts from what a validator parses shows up here as a broken
baseline rather than as a silent pass in six months.

Fixtures live in scripts/fixtures/ as a complete, filled-in worked example (a real feature
shape, not placeholders). They double as the reference for what a passing artifact looks like.

Usage:
  python3 <skill-dir>/scripts/selftest.py [-v]

Exit codes: 0 all mutants killed and the baseline is clean, 1 otherwise.
"""

import contextlib
import json
import importlib.util
import io
import os
import re
import shutil
import subprocess
import sys
import tempfile

sys.dont_write_bytecode = True  # no __pycache__ in the skill folder

HERE = os.path.dirname(os.path.abspath(__file__))
FIXTURES = os.path.join(HERE, "fixtures")
FEATURE = "billing"


def shipped(script):
    """The plan and implement skills ship part of these scripts; a case for one they lack is skipped."""
    return os.path.isfile(os.path.join(HERE, script if script.endswith(".py") else script + ".py"))


def report_skipped(cases):
    """One line per script this skill does not ship, with the number of its cases that did not run."""
    counts = {}
    for case in cases:
        script = case[0] if case[0].endswith(".py") else case[0] + ".py"
        if not shipped(script):
            counts[script] = counts.get(script, 0) + 1
    for script, n in sorted(counts.items()):
        print(f"  skipped {script}: {n} case(s) - this skill does not ship it")


def bytecode():
    """{file: time written} of the skill's __pycache__, to tell what this run left from what stood before it."""
    folder = os.path.join(HERE, "__pycache__")
    if not os.path.isdir(folder):
        return {}
    return {name: os.path.getmtime(os.path.join(folder, name)) for name in os.listdir(folder)}


# (validator, artifact, description, mutation, expected exit, expected message fragment)
CASES = [
    ("validate_checks", "checks.md", "no Build line",
     lambda s: s.replace("Build: `bin/rubocop app/billing`\n", "", 1),
     1, "no `Build:` line"),
    ("validate_checks", "checks.md", "drop one member from a size-5 set",
     lambda s: s.replace(" · `trial_will_end` C10 | - |", " | - |", 1),
     1, "declares 5 members but only 4"),
    ("validate_checks", "checks.md", "remove a check's Proof line",
     lambda s: re.sub(r"\nProof: `bin/rails test test/billing/access_test\.rb[^\n]*\n", "\n", s),
     1, "C4 has no `Proof:` line"),
    ("validate_checks", "checks.md", "delete the concurrency sweep line",
     lambda s: s.replace("- concurrency: C7\n", ""),
     1, "dimension 'concurrency' has no line"),
    ("validate_checks", "checks.md", "bare n/a with no reason",
     lambda s: re.sub(r"- data lifecycle: n/a[^\n]*", "- data lifecycle: n/a", s),
     1, "`n/a` with no reason"),
    ("validate_checks", "checks.md", "a run proof with no Run line",
     lambda s: re.sub(r"^Run billing: [^\n]*\n", "", s, flags=re.M),
     1, "no `Run billing: <command>` line defines it"),
    ("validate_checks", "checks.md", "a run proof with no expected line",
     lambda s: s.replace("Proof: run billing | test_failed_charge_suspends = .", "Proof: run billing"),
     1, "names no line after `|`"),
    ("validate_checks", "checks.md", "a run proof with an empty expected line",
     lambda s: s.replace("Proof: run billing | test_failed_charge_suspends = .", "Proof: run billing |"),
     1, "names no line after `|`"),
    ("validate_checks", "checks.md", "a Run line no proof reads (warn)",
     lambda s: s.replace("Build: `bin/rubocop app/billing`\n", "Build: `bin/rubocop app/billing`\nRun e2e: `npx playwright test`\n"),
     0, "`Run e2e` is read by no proof"),
    ("validate_checks", "checks.md", "reference an undefined check",
     lambda s: s.replace("into it C1 ·", "into it C99 ·"),
     1, "C99 is referenced in Coverage"),
    ("validate_checks", "checks.md", "duplicate check id",
     lambda s: s.replace("**C6** - A `Suspended` subscription returns", "**C5** - A `Suspended` subscription returns"),
     1, "duplicate check id C5"),
    ("validate_checks", "checks.md", "non-empty Unproven cell",
     lambda s: s.replace("| C2, table-driven over all 9 | - |", "| C2, table-driven over all 9 | `paused` |"),
     1, "Unproven is '`paused`'"),
    ("validate_checks", "checks.md", "proof with no test selector (warn)",
     lambda s: s.replace('Proof: `bin/rails test test/billing/access_test.rb -n "/suspended_denies_paid_groups/"`',
                         "Proof: `bin/rails test`"),
     0, "names no test selector"),
    ("validate_checks", "checks.md", "vague claim (warn)",
     lambda s: s.replace("denies access to paid access groups", "handles access gracefully"),
     0, "instead of a concrete value"),

    ("validate_plan", "plan.md", "missing Shape section",
     lambda s: s.replace("## Shape", "## How it hangs together"),
     1, "missing required section: ## Shape"),
    ("validate_plan", "plan.md", "empty Shape section",
     lambda s: re.sub(r"## Shape\n.*?\n## Surface", "## Shape\n\n## Surface", s, flags=re.S),
     1, "Shape section is empty"),
    ("validate_plan", "plan.md", "a Shape with no Changes underneath",
     lambda s: s.replace("**Changes underneath**", "**What moves**"),
     1, "no `Changes underneath` part"),
    ("validate_plan", "plan.md", "empty Surface section",
     lambda s: re.sub(r"## Surface\n.*?\n## Landing", "## Surface\n\n## Landing", s, flags=re.S),
     1, "Surface section is empty"),
    ("validate_plan", "plan.md", "empty Landing section",
     lambda s: re.sub(r"## Landing\n.*?\n## Criteria", "## Landing\n\n## Criteria", s, flags=re.S),
     1, "Landing section is empty"),
    ("validate_plan", "plan.md", "Landing door with no rejected alternative",
     lambda s: s.replace("| a boolean `is_suspended` - cannot express the next state |", "|  |"),
     1, "no rejected alternative"),
    ("validate_plan", "plan.md", "Landing door with no literal shape",
     lambda s: s.replace("| enum value, not null, existing rows backfilled to `active` |", "|  |"),
     1, "no literal shape"),
    ("validate_plan", "plan.md", "columns and types creep into the stored shape",
     lambda s: s.replace(
         "    Subscription ||--o{ WebhookDelivery : \"reported by\"",
         "    Subscription {\n        string status\n        datetime suspended_at\n    }\n"
         "    Subscription ||--o{ WebhookDelivery : \"reported by\""),
     1, "carries an attribute block"),
    ("validate_plan", "plan.md", "a Surface route with no statuses",
     lambda s: s.replace("| `200`, `401`, `409`, `422` |", "|  |"),
     1, "names no status code"),
    ("validate_plan", "plan.md", "check ids written into Surface before checks exist",
     lambda s: s.replace("anything else gets `401` |", "anything else gets `401` | C7, C8, C9 |"),
     1, "does not exist yet"),
    ("validate_plan", "plan.md", "a restricted Surface route with no status for the callers it refuses",
     lambda s: s.replace("| `200`, `401`, `409`, `422` |", "| `200`, `409`, `422` |"),
     1, "names no code for the rest"),
    ("validate_plan", "plan.md", "a Surface table with no Who column",
     lambda s: s.replace("| Status | Who |\n| --- | --- | --- | --- | --- |", "| Status |\n| --- | --- | --- | --- |")
                .replace(" | the provider, with a valid signature; anything else gets `401` |", " |"),
     1, "no Who column"),
    ("validate_plan", "plan.md", "a Flow hop naming a module that neither exists nor is a door (warn)",
     lambda s: s.replace(
         "3. `Billing::StatusMap` (new) - provider status -> local status",
         "3. `Billing::StatusMapFactory` - provider status -> local status"),
     0, "without marking it as existing or as a"),
    ("validate_checks", "plan.md", "a route reviewed in the plan that no check mentions (warn)",
     lambda s: s.replace("`POST /webhooks/provider`", "`POST /webhooks/provider/v2`"),
     0, "owe a Coverage row, or the route is dead"),

    ("validate_plan", "plan.md", "acceptance criterion with no SHALL",
     lambda s: s.replace("THEN the system SHALL set the subscription status", "THEN we set the subscription status"),
     1, "has no SHALL"),
    ("validate_plan", "plan.md", "a criterion after a rule's indented examples is still read",
     lambda s: s.replace("THEN the system SHALL leave the status unchanged", "THEN we leave the status unchanged"),
     1, "has no SHALL"),
    ("validate_plan", "plan.md", "assumption with no rationale",
     lambda s: s.replace("| the provider already retried 3 times before it reports a failure |", "|  |"),
     1, "empty 'Rationale'"),
    ("validate_plan", "plan.md", "missing required section",
     lambda s: s.replace("## Assumptions", "## Open Decisions"),
     1, "missing required section: ## Assumptions"),
    ("validate_plan", "plan.md", "out hop naming a slug in backticks is not an unresolved module",
     lambda s: s.replace(
         "5. out: `200` `{}`, and `AccessPolicy` (exists) reads `status` on the next request - no call from here",
         "5. out: `200` `{}`; `completo` stays"),
     0, "0 warning"),
    ("validate_plan", "plan.md", "flowchart node neither existing nor a door (warn)",
     lambda s: s.replace(
         "3. `Billing::StatusMap` (new) - provider status -> local status",
         "```mermaid\nflowchart TD\n    A[\"Billing::StatusMap\"] --> B[\"Billing::Ledger\"]\n```"),
     0, "belongs in the diff"),
    ("validate_plan", "plan.md", "a path with no drawing",
     lambda s: re.sub(r"```mermaid\nsequenceDiagram\n.*?```\n", "", s, flags=re.S),
     1, "does not draw it"),
    ("validate_plan", "plan.md", "a module on the path missing from its drawing",
     lambda s: s.replace("    participant M as Billing::StatusMap\n", "").replace("I->>M", "I->>S").replace("M->>S", "S->>S"),
     1, "`Billing::StatusMap` is on the path but not in its drawing"),
    ("validate_plan", "plan.md", "no data drawing and no `Data: none`",
     lambda s: re.sub(r"```mermaid\nerDiagram\n.*?```\n", "", s, flags=re.S),
     1, "no `erDiagram` of the data"),
    ("validate_plan", "plan.md", "a data drawing with no `New:` line",
     lambda s: s.replace("New: `WebhookDelivery` and its link to `Subscription`. ", ""),
     1, "has no `New:` line"),
    ("validate_plan", "plan.md", "a capture the plan does not show as an image",
     lambda s: s.replace("![card form](captures/billing--card-form.png) ", ""),
     1, "is not shown in the plan"),
    ("validate_plan", "plan.md", "a single-module path owes no drawing",
     lambda s: re.sub(r"```mermaid\nsequenceDiagram\n.*?```\n", "single module - `Billing::Subscription`\n", s, flags=re.S),
     0, "0 error"),
    ("validate_plan", "plan.md", "open question left unresolved (warn)",
     lambda s: s.replace("**Open questions:** none - all resolved or logged above.",
                         "**Open questions:** what happens on a chargeback?"),
     0, "do not read as resolved"),

    ("validate_verification", "verification.md", "self-verified report (warn)",
     lambda s: s.replace("independent sub-agent (author != verifier)", "self-verified (degraded - no sub-agent)"),
     0, "self-verified"),
]

LAST_AC = "7. IF a delivery carries no valid provider signature THEN the system SHALL return `401` and persist nothing\n"
SHOW_AC = "9. WHEN a member opens Billing THEN the system SHALL show `Card declined` above the plans\n"


def write_artifact(path, content):
    """Text artifacts are written as UTF-8; a picture is bytes."""
    if isinstance(content, bytes):
        with open(path, "wb") as f:
            f.write(content)
    else:
        with open(path, "w", encoding="utf-8") as f:
            f.write(content)


def read_artifact(path):
    """The artifact's text, or "" when it does not exist."""
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def png(width, height):
    """The header of a PNG of that size - all the size gate reads."""
    return (b"\x89PNG\r\n\x1a\n" + b"\x00\x00\x00\rIHDR"
            + width.to_bytes(4, "big") + height.to_bytes(4, "big") + b"\x08\x02\x00\x00\x00")



def with_screen(s):
    return s.replace(LAST_AC, LAST_AC + SHOW_AC, 1)


def with_binding_bare(s):
    return s.replace("- provider webhook reference - the 9 statuses",
                     "- design `03` - **binding for the interface** - the 9 statuses")


# The capture sits in the feature folder, where the scaffold always writes it.
CAPTURE = ".specs/features/billing/captures/billing--card-form.png"
DIFFERENCES = (
    "## Differences from the source\n\n| Source shows | Product shows | Confirmed |\n| --- | --- | --- |\n"
    "| Update card | Atualizar cartão | y - AD-002 |\n"
    "| invoice download link | nothing | y - AD-003 |\n\n"
)
STATE = (
    "# Project state\n\n## Decisions\n\n| ID | Decision | Rationale | Status | Date |\n| --- | --- | --- | --- | --- |\n"
    "| AD-002 | Billing copy is Portuguese, not the design's English | asked \"Which language?\", answered Portuguese | active | 2026-10-23 |\n"
    "| AD-003 | Billing ships without the invoice link | asked \"Invoice link now?\", answered TLC-420 | active | 2026-10-23 |\n"
    "| AD-004 | Billing shows a download link | superseded by AD-003 | superseded by AD-003 | 2026-10-22 |\n"
)
SCREEN_AC = f"8. WHEN a member opens Billing THEN the system SHALL show the screen in `{CAPTURE}`\n"
SCREEN_CHECK = (f"\n**C99** - A member opening Billing sees the screen in `{CAPTURE}` (AC 8)\n"
                "Proof: `bin/rails test test/system/billing_test.rb -n \"/billing screen matches capture/\"`\n")


def with_screen_check(s):
    return s.replace("\n## Coverage", SCREEN_CHECK + "\n## Coverage", 1)


def with_binding(s):
    return (with_binding_bare(s).replace("## Sources", DIFFERENCES + "## Sources", 1)
            .replace(LAST_AC, LAST_AC + SCREEN_AC, 1))


def with_diff(old, new):
    return lambda s: with_binding(s).replace(old, new)


RUNNING = "screens/billing.running.png"


def screens_md(verdict, round_line="**Round**: 1\n"):
    return lambda s: (
        "# Billing screens\n\n**Verifier**: independent sub-agent (author != verifier)\n" + round_line + "\n"
        "| Screen | Compared with | Verdict | Finding |\n| --- | --- | --- | --- |\n"
        f"| `{RUNNING}` | AC 9 | {verdict} | - |\n")


def with_browser_shot(rel):
    return lambda s: s.replace(
        "\n## Coverage", f"\nProof: browser - save `{rel}`\n\n## Coverage", 1)


def with_walk_proof(s):
    return s.replace("\n## Coverage", "\nProof: walk - open Items from the nav\n\n## Coverage", 1)


def with_walked(s):
    return s.replace("## Handoff\n", "## Handoff\n\n- **Walked:** opened Items from the nav, the list showed\n", 1)


# Mutants that need more than one artifact edited: the screen rules read plan.md and judge
# another file. (validator, description, {artifact: edit}, expected exit, expected fragment)
MULTI_CASES = [
    ("validate_verification", "a browser proof and no screens.md",
     {"plan.md": with_screen, "checks.md": with_browser_shot(RUNNING), RUNNING: lambda s: "png"},
     1, "no `screens.md`"),
    ("validate_verification", "a screen that diverges in screens.md next to PASS",
     {"plan.md": with_screen, "screens.md": screens_md("diverges - the card form sits below the plan list"),
      "checks.md": with_browser_shot(RUNNING), RUNNING: lambda s: "png"},
     1, "reads 'diverges"),
    ("validate_verification", "a plan citing a capture and no running screenshot",
     {"plan.md": lambda s: with_screen(with_binding(s)), "screens.md": screens_md("matches")},
     1, "no `*.running.png`"),
    ("validate_verification", "a cited capture with no running screenshot beside it",
     {"plan.md": lambda s: with_screen(with_binding(s)), "screens.md": screens_md("matches"),
      "screens/other.running.png": lambda s: "png"},
     1, "has no `billing--card-form.running.png`"),
    ("validate_verification", "a browser proof names a screenshot that is not on disk",
     {"plan.md": with_screen, "screens.md": screens_md("matches"),
      "checks.md": with_browser_shot("screens/missing.running.png"), RUNNING: lambda s: "png"},
     1, "which is not under the feature folder"),
    ("validate_verification", "a browser proof names no screenshot",
     {"plan.md": with_screen, "screens.md": screens_md("matches"),
      "checks.md": lambda s: s.replace("\n## Coverage", "\nProof: browser - click the button\n\n## Coverage", 1),
      RUNNING: lambda s: "png"},
     1, "names no `.running.png`"),
    ("validate_verification", "a browser proof alone makes a screen, and there is no screens.md",
     {"checks.md": with_browser_shot(RUNNING), RUNNING: lambda s: "png"},
     1, "no `screens.md`"),
    ("validate_verification", "a picture taken at another size than its capture",
     {"plan.md": lambda s: with_screen(with_binding(s)), "screens.md": screens_md("matches"),
      "captures/billing--card-form.png": lambda s: png(1024, 839),
      "captures/billing--card-form.running.png": lambda s: png(1440, 1200)},
     1, "take the picture at the capture's size"),
    ("validate_verification", "proofs.md with a failing proof",
     {"proofs.md": lambda s: re.sub(r"^(\| C5 \|.*\| )pass \|$", r"\1**no test ran** |", s, flags=re.M)},
     1, "C5 reads"),
    ("validate_verification", "proofs.md with no row for a check",
     {"proofs.md": lambda s: re.sub(r"^\| C12 \|[^\n]*\n", "", s, flags=re.M)},
     1, "has no row for C12"),
    ("validate_verification", "proofs.md where a run group failed",
     {"proofs.md": lambda s: s.replace("| Build |", "| Run billing | `bin/rails test test/billing -v` | **fail** - exit 1 |\n| Build |")},
     1, "Run billing reads"),
    ("validate_verification", "a screen that diverges and the user accepted it passes",
     {"plan.md": with_screen, "screens.md": screens_md('diverges - user: "keep the card form below the list"'),
      "checks.md": with_browser_shot(RUNNING), RUNNING: lambda s: "png"},
     0, "0 error(s)"),
    ("validate_verification", "a finding closed by the user's quoted decision passes",
     {"verification.md": lambda s: s.replace("| e4f5a6b C4 |", '| user: "ship it as it is" |')},
     0, "0 error(s)"),
    ("validate_verification", "a finding closed by an unquoted decision fails",
     {"verification.md": lambda s: s.replace("| e4f5a6b C4 |", "| accepted by the user |")},
     1, "is not closed"),
    ("validate_verification", "a finding with no commit in Closed",
     {"verification.md": lambda s: s.replace("| e4f5a6b C4 |", "|  |")},
     1, "is not closed"),
    ("validate_verification", "a report with no Findings section",
     {"verification.md": lambda s: s.split("## Findings")[0]},
     1, "no `## Findings` section"),
    ("validate_verification", "proofs.md where the build failed",
     {"proofs.md": lambda s: s.replace("| Build | `bin/rubocop app/billing` | pass |", "| Build | `bin/rubocop app/billing` | **fail** - 2 offenses |")},
     1, "Build reads"),
    ("validate_verification", "proofs.md with no Build row while checks.md names a build",
     {"proofs.md": lambda s: s.replace("| Build | `bin/rubocop app/billing` | pass |\n", "")},
     1, "has no Build row"),
    ("validate_verification", "proofs.md written over uncommitted changes",
     {"proofs.md": lambda s: s.replace("**Tree**: clean", "**Tree**: dirty - apps/x.ts")},
     1, "ran on uncommitted changes"),
    ("validate_verification", "a .jpg capture with no running picture beside it",
     {"plan.md": lambda s: with_screen(with_binding(s)).replace("billing--card-form.png", "billing--card-form.jpg"),
      "captures/billing--card-form.jpg": lambda s: "jpg", "screens.md": screens_md("matches")},
     1, "has no `billing--card-form.running.png`"),
    ("validate_verification", "a walk proof with no Walked line in the Handoff",
     {"checks.md": with_walk_proof},
     1, "no `**Walked:**` line"),
    ("validate_verification", "screens.md with no Round line",
     {"plan.md": with_binding, "screens.md": screens_md("matches", ""),
      "captures/billing--card-form.running.png": lambda s: "png"},
     1, "no `**Round**:` line"),
    ("validate_verification", "screens.md in a third round",
     {"plan.md": with_binding, "screens.md": screens_md("matches", "**Round**: 3\n"),
      "captures/billing--card-form.running.png": lambda s: "png"},
     1, "there is no third round"),
    ("validate_plan", "a binding source with no Differences section",
     {"plan.md": lambda s: with_binding(s).replace(DIFFERENCES, "")},
     1, "no `## Differences from the source` section"),
    ("validate_plan", "a difference the user never confirmed",
     {"plan.md": with_diff("| y - AD-003 |", "| n - the agent decided |")},
     1, "is the user's call"),
    ("validate_plan", "a difference with a blank Confirmed cell",
     {"plan.md": with_diff("| y - AD-002 |", "|  |")},
     1, "is the user's call"),
    ("validate_plan", "a confirmed difference that cites no decision",
     {"plan.md": with_diff("| y - AD-002 |", "| y - existing fields, 2026-10-23 |")},
     1, "cites no decision"),
    ("validate_plan", "a difference citing a decision STATE.md does not hold",
     {"plan.md": with_diff("| y - AD-002 |", "| y - AD-009 |")},
     1, "does not hold as active"),
    ("validate_plan", "a difference citing a superseded decision",
     {"plan.md": with_diff("| y - AD-003 |", "| y - AD-004 |")},
     1, "does not hold as active"),
    ("validate_plan", "a Differences section with no rows and no None",
     {"plan.md": lambda s: re.sub(r"## Differences from the source\n.*?\n## Sources",
                                  "## Differences from the source\n\nsee chat\n\n## Sources",
                                  with_binding(s), flags=re.S)},
     1, "has no rows"),
    ("validate_plan", "a capture a criterion cites that does not exist",
     {"plan.md": with_diff(f"`{CAPTURE}`", "`.specs/features/billing/captures/nope.png`")},
     1, "does not exist"),
    ("validate_plan", "a design-file link where an exported capture belongs",
     {"plan.md": with_diff(f"`{CAPTURE}`", "`https://design.example.com/file/abc?node-id=12-34`")},
     1, "is a link, not a capture"),
    ("validate_plan", "a capture under captures/ that no criterion cites",
     {"plan.md": lambda s: with_binding(s).replace(SCREEN_AC, "")},
     1, "no criterion cites the capture"),
    ("validate_plan", "a capture the planner made non-binding without the user's words",
     {"plan.md": lambda s: s.replace(' - user: "only the tone, the layout is ours"', "")},
     1, "no line quotes the user"),
    ("validate_plan", "a capture in captures/ that Sources never mentions and nothing binds",
     {"plan.md": lambda s: s.replace(
         '- ![card form](captures/billing--card-form.png) `captures/billing--card-form.png` - non-binding - user: "only the tone, the layout is ours" - the card form\'s wording\n', "")},
     1, "no line quotes the user"),
    ("validate_checks", "a screen criterion cites a capture and no check cites it",
     {"plan.md": with_binding},
     1, "no check proving AC 8 does"),
]

# Negative controls: a gate that fires where it should not is the same bug as one that never
# fires - it just fails loudly instead of silently.
NEGATIVE_CONTROLS = [
    ("validate_checks", "a run proof needs no test selector - its expected line is one",
     {"checks.md": lambda s: s.replace("test_failed_charge_suspends = .", "test_failed_charge_suspends PASS")},
     "names no test selector"),
    ("validate_checks", "an old checks.md with a Mutations line is still read",
     {"checks.md": lambda s: s.replace("Build: `bin/rubocop", "Mutations: 3\nBuild: `bin/rubocop")}),
    ("validate_verification", "an old checks.md with a Mutations line owes nothing",
     {"checks.md": lambda s: s.replace("Build: `bin/rubocop", "Mutations: 3\nBuild: `bin/rubocop")}),
    ("validate_plan", "a binding source with confirmed differences is accepted",
     {"plan.md": with_binding}),
    ("validate_plan", "a binding source that matches with no differences is accepted",
     {"plan.md": lambda s: with_binding(s).replace(
         DIFFERENCES, "## Differences from the source\n\nNone - the product matches the source\n\n")}),
    ("validate_plan", "a capture the Sources line binds needs no quote",
     {"plan.md": lambda s: with_binding(s).replace(
         '- ![card form](captures/billing--card-form.png) `captures/billing--card-form.png` - non-binding - user: "only the tone, the layout is ours" - the card form\'s wording',
         "- ![card form](captures/billing--card-form.png) `captures/billing--card-form.png` - binding - the card form")}),
    ("validate_plan", "a Surface route anyone may call owes no refusal status",
     {"plan.md": lambda s: s.replace(
         "| `200`, `401`, `409`, `422` | the provider, with a valid signature; anything else gets `401` |",
         "| `200`, `409`, `422` | anyone |")}),
    ("validate_checks", "a screen check citing the criterion's capture is accepted",
     {"plan.md": with_binding, "checks.md": with_screen_check}),
    ("validate_verification", "a plan with a binding source and matching pictures is accepted",
     {"plan.md": with_binding,
      "screens.md": screens_md("matches"),
      "captures/billing--card-form.running.png": lambda s: "png"}),
    ("validate_verification", "a picture at twice its capture's size is the same layout",
     {"plan.md": lambda s: with_screen(with_binding(s)), "screens.md": screens_md("matches"),
      "captures/billing--card-form.png": lambda s: png(1024, 839),
      "captures/billing--card-form.running.png": lambda s: png(2048, 1678),
      RUNNING: lambda s: png(1024, 839)}),
    ("validate_verification", "a screen no capture draws owes no picture and no screens.md",
     {"plan.md": with_screen}),
    ("validate_verification", "a report with no Checks table and a Notes section is accepted",
     {"verification.md": lambda s: re.sub(r"## Checks\n.*?\n## Findings", "## Findings", s, flags=re.S) + "\n## Notes\n\n- C7's test is loose; the probe behaved\n"}),
    ("validate_verification", "proofs.md green and no finding is accepted",
     {"verification.md": lambda s: s.split("## Findings")[0] + "## Findings\n\nNone - every rule probed held\n"}),
    ("validate_verification", "a browser proof whose screenshot exists is accepted",
     {"plan.md": with_screen, "screens.md": screens_md("matches"),
      "checks.md": with_browser_shot("screens/billing.running.png"), RUNNING: lambda s: "png"}),
    ("validate_verification", "a screen judged in screens.md is accepted",
     {"plan.md": with_screen, "screens.md": screens_md("matches"), RUNNING: lambda s: "png"}),
    ("validate_verification", "a capture judged again in round 2 is accepted",
     {"plan.md": with_binding, "screens.md": screens_md("matches", "**Round**: 2\n"),
      "captures/billing--card-form.running.png": lambda s: "png"}),
    ("validate_checks", "a walk proof needs no test selector and no picture",
     {"checks.md": with_walk_proof}, "names no test selector"),
    ("validate_verification", "a walk proof with its visit in the Walked line is accepted",
     {"checks.md": lambda s: with_walked(with_walk_proof(s))}),
]


def scaffold():
    root = tempfile.mkdtemp(prefix="tlc-selftest-")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    for name in ("plan.md", "checks.md", "verification.md", "proofs.md"):
        if os.path.isfile(os.path.join(FIXTURES, name)):
            shutil.copyfile(os.path.join(FIXTURES, name), os.path.join(fdir, name))
    # A capture the binding cases cite; the gates check that it exists, never its format.
    os.makedirs(os.path.join(fdir, "captures"))
    open(os.path.join(fdir, "captures", "billing--card-form.png"), "wb").close()
    with open(os.path.join(root, ".specs", "STATE.md"), "w", encoding="utf-8") as f:
        f.write(STATE)
    return root


def run(validator, root):
    p = subprocess.run(
        [sys.executable, os.path.join(HERE, f"{validator}.py"), FEATURE, "--root", root],
        capture_output=True, encoding="utf-8", errors="replace",
    )
    return p.returncode, p.stdout + p.stderr


def run_script(name, *args, cwd=None, env=None, here=HERE):
    """Run a shipped script directly and return (exit code, combined output)."""
    proc = subprocess.run(
        [sys.executable, os.path.join(here, name), *args],
        capture_output=True, encoding="utf-8", errors="replace", cwd=cwd,
        env=None if env is None else {**os.environ, **env},
    )
    return proc.returncode, proc.stdout + proc.stderr


# A path that does not exist: check_commit's diff checks do not run there, whatever repo holds the skill.
NO_REPO = os.path.join(tempfile.gettempdir(), "selftest-no-such-repo")

# (script, description, argv, expected exit, expected output fragment)
TOOLING = [
    ("check_commit.py", "a conventional message passes",
     ["feat: suspend the subscription on a failed charge", "--root", NO_REPO], 0, "OK"),
    ("check_commit.py", "a non-conventional message fails",
     ["Updated stuff.", "--root", NO_REPO], 1, "does not match"),
    ("check_commit.py", "a capitalized description fails",
     ["feat: Suspend the subscription", "--root", NO_REPO], 1, "start lowercase"),
    ("check_commit.py", "an unknown type fails",
     ["wip: suspend the subscription", "--root", NO_REPO], 1, "is not one of"),
    ("lessons.py", "normalization regressions pass", ["selftest"], 0, "ok"),
    ("lessons.py", "--root before the subcommand is the documented form",
     ["--root", tempfile.gettempdir(), "list", "--status", "confirmed"], 0, ""),
]


TASKS = """# Billing Tasks

{approval}**Split agreed**: 2026-10-25 - user: "ok"
**Slice gate**: `npx vitest run src/billing`
**Build**: `exit 0`
Run unit: `npx vitest run src/billing --reporter=verbose`

## Slices

- [ ] **S1** Suspend on a failed charge - BILL-02
  Where: `src/billing.ts`, `src/billing.test.ts`

## Checks

**C1** - A failed charge suspends the subscription (AC 1)
Proof: run unit | ✓ billing > suspends on a failed charge
"""


APPROVAL = '**Approved**: 2026-10-25 - user: "Aprovado, pode seguir."\n'
MEDIUM = "**Size**: Medium - one rule and its test\n"
REVIEW = ("# Billing Plan Review\n\n**Reviewer**: independent sub-agent (author != reviewer)\n\n## Findings\n\n"
          "| ID | Severity | Finding | Evidence | Resolution |\n| --- | --- | --- | --- | --- |\n"
          "| R1 | Major | no retry on a failed charge | src/billing.ts:42 | {resolution} |\n")


def run_design_stop():
    """The user approves design.md before Tasks, and no path to the build goes around that stop."""
    ok = True
    no_design = "design.md has no `**Approved**"
    no_file = "and there is no design.md"
    fixed = "fixed - design.md Components"
    if shipped("validate_tasks"):
        # (description, design approval or None for no design.md, resolution of R1, with tasks.md, argv, exit, message)
        for desc, mark, resolution, tasks, argv, want_code, want_frag in [
            ("STOP-01 a design with no approval fails", "", fixed, True, [], 1, no_design),
            ("STOP-01 a design with no approval fails with --execute", "", fixed, True, ["--execute"], 1, no_design),
            ("STOP-01 a design with no approval fails with no tasks.md", "", fixed, False, [], 1, no_design),
            ("STOP-01 a design with no approval fails with --execute and no tasks.md", "", fixed, False, ["--execute"],
             1, no_design),
            ("STOP-02 an approved design passes", APPROVAL, fixed, True, [], 0, "0 error"),
            ("STOP-02 an approved design passes with --execute", APPROVAL, fixed, True, ["--execute"], 0, "0 error"),
            ("STOP-02 an approved design passes with --execute and no tasks.md", APPROVAL, fixed, False, ["--execute"],
             0, "0 error"),
            ("STOP-03 a design approval with no date fails", '**Approved**: user: "ok"\n', fixed, True, [], 1, no_design),
            ("STOP-03 a design approval with no user's words fails", "**Approved**: 2026-10-25 - agent, it is complete\n",
             fixed, True, [], 1, no_design),
            ("STOP-05 no design.md asks for no design approval", None, fixed, True, ["--execute"], 0, "0 error"),
            ("STOP-05 no design.md and no tasks.md asks for no design approval", None, fixed, False, ["--execute"],
             0, "0 error"),
            ("STOP-09 an approved design with a finding open fails", APPROVAL, "", True, [], 1, "R1 is open"),
            ("STOP-09 an approved design with a finding open fails with no tasks.md", APPROVAL, "", False, ["--execute"],
             1, "R1 is open"),
        ]:
            root = tempfile.mkdtemp(prefix="design-stop-")
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            os.makedirs(fdir)
            write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + APPROVAL + MEDIUM + "**Build**: `exit 0`\n")
            if mark is not None:
                write_artifact(os.path.join(fdir, "design.md"),
                               "# Billing Design\n\n" + mark + "**Reviewed**: review.md\n\n## Components\n")
                write_artifact(os.path.join(fdir, "review.md"), REVIEW.replace("{resolution}", resolution))
            if tasks:
                write_artifact(os.path.join(fdir, "tasks.md"), TASKS.replace("{approval}", APPROVAL))
            code, out = run_script("validate_tasks.py", FEATURE, "--root", root, *argv)
            shutil.rmtree(root, ignore_errors=True)
            if code == want_code and want_frag in out and out.count(no_design) <= 1:
                print(f"  ok      validate_tasks.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_tasks.py: {desc} - expected exit={want_code} and {want_frag!r}, "
                      f"got exit={code}: {out.strip()[:300]}")

        # The file is owed as soon as the size says so: a Large or Complex feature that never writes one would go around it.
        large = "**Size**: Large - three services\n"
        for desc, size, files, argv, want_code, want_frag in [
            ("a Large feature with no design.md fails", large, ("tasks.md",), [], 1, no_file),
            ("a Large feature with no design.md fails with --execute", large, ("tasks.md",), ["--execute"], 1, no_file),
            ("a Large feature with no design.md and no tasks.md fails", large, (), ["--execute"], 1, no_file),
            ("a Complex feature with no design.md fails", "**Size**: complex - new domain\n", ("tasks.md",), [], 1, no_file),
            ("a Large feature with a design and no tasks.md fails with --execute", large, ("design.md",), ["--execute"], 1,
             "and there is no tasks.md"),
            ("a Large feature with a design and no tasks.md yet passes", large, ("design.md",), [], 0, "0 error"),
            ("a Large feature with both files passes", large, ("design.md", "tasks.md"), ["--execute"], 0, "0 error"),
            ("a Medium feature with no design.md passes", "**Size**: Medium - one rule\n", (), ["--execute"], 0, "0 error"),
            ("a Large size with no reason is refused", "**Size**: Large\n", ("tasks.md",), [], 1, "the size reads 'Large'"),
            ("a Large size in another shape is refused", "**Size**: Large (three services)\n", (), ["--execute"], 1,
             "the size reads 'Large (three services)'"),
            ("a size inside a code block is refused", "```\n" + large + "```\n", (), ["--execute"], 1, "the spec names no size"),
            ("a size written as a bullet is refused", "- " + large, (), ["--execute"], 1, "the spec names no size"),
            ("a spec with no size is refused", "", ("tasks.md",), [], 1, "the spec names no size"),
        ]:
            root = tempfile.mkdtemp(prefix="design-owed-")
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            os.makedirs(fdir)
            write_artifact(os.path.join(fdir, "spec.md"),
                           "# Billing Specification\n\n" + APPROVAL + size + "**Build**: `exit 0`\n")
            if "design.md" in files:
                write_artifact(os.path.join(fdir, "design.md"), "# Billing Design\n\n" + APPROVAL + "**Reviewed**: review.md\n")
                write_artifact(os.path.join(fdir, "review.md"), REVIEW.replace("{resolution}", fixed))
            if "tasks.md" in files:
                write_artifact(os.path.join(fdir, "tasks.md"), TASKS.replace("{approval}", APPROVAL))
            code, out = run_script("validate_tasks.py", FEATURE, "--root", root, *argv)
            shutil.rmtree(root, ignore_errors=True)
            if code == want_code and want_frag in out:
                print(f"  ok      validate_tasks.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_tasks.py: {desc} - expected exit={want_code} and {want_frag!r}, "
                      f"got exit={code}: {out.strip()[:300]}")

        # A review that says it did not run, or that a capture made unneeded, still holds what review.md left open.
        not_run = "**Reviewed**: not run - the sub-agent failed twice\n"
        capture = "\n## Sources\n\n- ![card](captures/card.png) - binding - the card form\n"
        for desc, mark, sources, resolution, want_code, want_frag in [
            ("a finding open fails when the review reads not run", not_run, "", "", 1, "R1 is open"),
            ("a finding open fails when a capture binds", "**Reviewed**: review.md\n", capture, "", 1, "R1 is open"),
            ("a finding fixed passes when the review reads not run", not_run, "", fixed, 0, "did not run"),
            ("a finding fixed passes when a capture binds", "", capture, fixed, 0, "0 error"),
        ]:
            for argv in ([], ["--execute"]):
                root = tempfile.mkdtemp(prefix="design-stop-")
                fdir = os.path.join(root, ".specs", "features", FEATURE)
                os.makedirs(fdir)
                write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + APPROVAL + MEDIUM + sources)
                write_artifact(os.path.join(fdir, "design.md"), "# Billing Design\n\n" + APPROVAL + mark)
                write_artifact(os.path.join(fdir, "review.md"), REVIEW.replace("{resolution}", resolution))
                write_artifact(os.path.join(fdir, "tasks.md"), TASKS.replace("{approval}", APPROVAL))
                code, out = run_script("validate_tasks.py", FEATURE, "--root", root, *argv)
                shutil.rmtree(root, ignore_errors=True)
                name = " ".join(["STOP-09", desc, *argv])
                if code == want_code and want_frag in out:
                    print(f"  ok      validate_tasks.py: {name}")
                else:
                    ok = False
                    print(f"  BROKEN  validate_tasks.py: {name} - expected exit={want_code}, got {code}: {out.strip()[:300]}")

        # A folder of the project named like the feature does not hide the feature's tasks.md.
        root = tempfile.mkdtemp(prefix="same-name-")
        fdir = os.path.join(root, ".specs", "features", FEATURE)
        os.makedirs(fdir)
        os.makedirs(os.path.join(root, FEATURE))
        write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + APPROVAL + MEDIUM)
        write_artifact(os.path.join(fdir, "tasks.md"), TASKS.replace("{approval}", APPROVAL).replace("`exit 0`", "`exit 3`")
                       .replace(" - BILL-02\n", "\n"))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root, cwd=root)
        write_artifact(os.path.join(fdir, "tasks.md"), TASKS.replace("{approval}", APPROVAL).replace("`exit 0`", "`exit 3`"))
        red, red_out = run_script("validate_tasks.py", FEATURE, "--root", root, "--execute", cwd=root)
        shutil.rmtree(root, ignore_errors=True)
        if code == 1 and "S1: names no requirement ID" in out and red == 1 and "`exit 3` exit 3" in red_out:
            print("  ok      validate_tasks.py: STOP-02 a project folder named like the feature does not hide its tasks.md")
        else:
            ok = False
            print(f"  BROKEN  validate_tasks.py: STOP-02 a project folder named like the feature - got {code}, {red}: {out.strip()[:300]}")

        # With no tasks.md the spec names the build commands: a missing line would read as a green build.
        for desc, doc, text, want_code, want_frag in [
            ("a spec with no Build line fails", "spec.md", "", 1, "spec.md has no `**Build**:` line"),
            ("a Build line inside a code block does not count", "spec.md", "```\n**Build**: `exit 0`\n```\n", 1,
             "spec.md has no `**Build**:` line"),
            ("a Build line that reads none with a reason passes", "spec.md", "**Build**: none - no commands yet\n", 0, "0 error"),
            ("a design with no spec.md fails", "design.md", "**Reviewed**: not run - no sub-agent\n", 1, "spec.md has no `**Build**:` line"),
        ]:
            root = tempfile.mkdtemp(prefix="no-build-")
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            os.makedirs(fdir)
            write_artifact(os.path.join(fdir, doc), "# Billing\n\n" + APPROVAL + MEDIUM + text)
            early, _ = run_script("validate_tasks.py", FEATURE, "--root", root)
            code, out = run_script("validate_tasks.py", FEATURE, "--root", root, "--execute")
            shutil.rmtree(root, ignore_errors=True)
            if early == 0 and code == want_code and want_frag in out and "Traceback" not in out:
                print(f"  ok      validate_tasks.py: with no tasks.md, {desc} with --execute")
            else:
                ok = False
                print(f"  BROKEN  validate_tasks.py: with no tasks.md, {desc} - got {early}, {code}: {out.strip()[-300:]}")

        # With no tasks.md the spec's own Build line is the one that has to be green.
        root = tempfile.mkdtemp(prefix="design-stop-")
        fdir = os.path.join(root, ".specs", "features", FEATURE)
        os.makedirs(fdir)
        write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + APPROVAL + MEDIUM + "**Build**: `exit 3`\n")
        red, red_out = run_script("validate_tasks.py", "--root", root, "--execute")
        empty, _ = run_script("validate_tasks.py", "nothing-here", "--root", root)
        shutil.rmtree(root, ignore_errors=True)
        if red == 1 and "`exit 3` exit 3" in red_out and empty == 2:
            print("  ok      validate_tasks.py: with no tasks.md, a red Build line in spec.md fails and no feature exits 2")
        else:
            ok = False
            print(f"  BROKEN  validate_tasks.py: with no tasks.md - red exit={red}, empty exit={empty}: {red_out.strip()[:300]}")

    if shipped("validate_verification"):
        for desc, mark, want_code in [("STOP-04 a feature whose design has no approval fails", "", 1),
                                      ("STOP-04 a feature whose design is approved passes", APPROVAL, 0)]:
            root = scaffold()
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            write_artifact(os.path.join(fdir, "design.md"), "# Billing Design\n\n" + mark)
            for old, new in (("checks.md", "tasks.md"), ("plan.md", "spec.md")):
                title, rest = read_artifact(os.path.join(fdir, old)).split("\n", 1)
                os.remove(os.path.join(fdir, old))
                write_artifact(os.path.join(fdir, new), f"{title}\n\n{APPROVAL}{MEDIUM}{rest}")
            code, out = run("validate_verification", root)
            shutil.rmtree(root, ignore_errors=True)
            if code == want_code and (no_design in out) == (want_code == 1) \
                    and ("the spec, the design and the tasks" in out) == (want_code == 1):
                print(f"  ok      validate_verification.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: {desc} - exit {code}: {out.strip()[:300]}")
        for desc, size, want in [("a Large feature with no design.md is not done", "Large - three services", no_file),
                                 ("a size in another shape is not done", "Large", "the size reads 'Large'"),
                                 ("a Medium feature with no design.md is done", "Medium - one rule", "")]:
            root = scaffold()
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            for old, new, extra in (("checks.md", "tasks.md", ""), ("plan.md", "spec.md", f"**Size**: {size}\n")):
                title, rest = read_artifact(os.path.join(fdir, old)).split("\n", 1)
                os.remove(os.path.join(fdir, old))
                write_artifact(os.path.join(fdir, new), f"{title}\n\n{APPROVAL}{extra}{rest}")
            code, out = run("validate_verification", root)
            shutil.rmtree(root, ignore_errors=True)
            if code == (1 if want else 0) and want in out:
                print(f"  ok      validate_verification.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: {desc} - exit {code}: {out.strip()[:300]}")
    return ok


STACK_SPEC = """# Shop Specification

{approval}**Size**: Large - three services

## User Stories

### P1: Read the products

1. **SHOP-01** WHEN a page is read THEN the system SHALL store its products
2. **SHOP-02** IF a page is empty THEN the system SHALL store nothing

### P2: Read the brand

1. **SHOP-03** WHEN a page is read THEN the system SHALL store its brand
"""
STACK = """# Shop Tasks

{approval}**Split agreed**: 2026-10-25 - user: "yes, two queues"
**PR size**: 200 - lines of logic, tests not counted, `AGENTS.md`
**PR gate**: `echo ok`
**Run all**: `cat results.txt`
**Build**: `exit 0`

## PRs

### Base 1: storage

- [x] **PR1** Add the tables
  Service: database; Lines: ~40
- [x] **PR2** Read and save rows
  Service: data gateway; Lines: ~90

### Base 2: the page client

- [x] **PR3** Fetch a page
  Service: fetcher; Lines: ~60

### Queue A: the products
Needs: Base 1, Base 2

- [x] **PR4** Store the products - SHOP-01
  Service: reader; Lines: ~150
- [x] **PR5** Skip an empty page - SHOP-02
  Service: reader; Lines: ~190

### Queue B: the brand
Needs: Base 2

- [ ] **PR6** Show the brand - SHOP-03
  Service: web app; Lines: ~80

### Finish: switch it on

- [ ] **PR7** Turn the reader on - none: the switch, once both queues are in
  Service: reader; Lines: ~10
"""


def run_queues():
    """tasks.md is queues that move at the same time: none waits for another, and a goal is proven once its PRs are done."""
    if not (shipped("validate_tasks") and shipped("check_proofs")):
        return True
    ok = True

    def tell(script, desc, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(f"  {'ok     ' if passed else 'BROKEN '} {script}: {desc}" + ("" if passed else f" - {detail.strip()[:400]}"))

    def feature(tasks, results=""):
        root = tempfile.mkdtemp(prefix="pr-stack-")
        fdir = os.path.join(root, ".specs", "features", FEATURE)
        os.makedirs(fdir)
        write_artifact(os.path.join(fdir, "spec.md"), STACK_SPEC.replace("{approval}", APPROVAL))
        write_artifact(os.path.join(fdir, "design.md"), "# Shop Design\n\n" + APPROVAL + "**Reviewed**: review.md\n")
        write_artifact(os.path.join(fdir, "review.md"), REVIEW.replace("{resolution}", "fixed - design.md Components"))
        write_artifact(os.path.join(fdir, "tasks.md"), tasks.replace("{approval}", APPROVAL))
        write_artifact(os.path.join(root, "results.txt"), results)
        return root, fdir

    one = STACK[:STACK.index("### Base 1")] + STACK[STACK.index("### Queue A"):STACK.index("### Queue B")].replace(
        "Needs: Base 1, Base 2\n", "") + "- [ ] **PR6** Show the brand - SHOP-03\n  Service: web app; Lines: ~80\n"
    # (description, text to replace, its replacement, exit, message)
    for desc, old, new, want_code, want_frag in [
        ("queues that hold pass", "", "", 0, "0 error(s), 0 warning(s)"),
        ("one queue with no base passes", STACK, one, 0, "0 error(s), 0 warning(s)"),
        ("one queue is said to be one", STACK, one, 0, "At the same time: 0 base queue(s), 1 queue(s)"),
        ("a base queue is drawn with its services", "", "", 0, "Base 1: PR1 <- PR2  (database, data gateway)"),
        ("a queue is drawn with the bases it waits for", "", "", 0, "Queue A: PR4 <- PR5  (reader, after Base 1 and Base 2)"),
        ("the finish waits for every queue", "", "", 0, "Finish: PR7  (reader, after every queue)"),
        ("what moves at the same time is counted", "", "", 0, "At the same time: 2 base queue(s), 2 queue(s)"),
        ("a goal is a checkpoint after its last PR", "", "", 0, "Checkpoint after PR5: P1: Read the products"),
        ("a goal in two queues is a checkpoint after both", STACK, STACK.replace("SHOP-02", "SHOP-0x").replace("SHOP-03", "SHOP-02")
         .replace("SHOP-0x", "SHOP-03"), 0, "Checkpoint after PR4 and PR6: P1: Read the products"),
        ("a shared package merges before the other bases", "### Base 1: storage",
         "### Base 0: shared types\n\n- [ ] **PR9** Add the types\n  Service: types; Lines: ~20\n\n### Base 1: storage", 0,
         "Base 1: PR1 <- PR2  (database, data gateway, after Base 0)"),
        ("a queue that waits for another queue fails", "Needs: Base 2\n", "Needs: Base 2, Queue A\n", 1,
         "Queue B: needs `Queue A`, and a queue waits only for the base"),
        ("a queue that waits for a PR fails", "Needs: Base 2\n", "Needs: Base 2, PR4\n", 1, "Queue B: needs `PR4`, and a queue waits only"),
        ("a queue that waits for something in words fails", "Needs: Base 2\n", "Needs: the products queue\n", 1,
         "Queue B: needs `the products queue`, and a queue waits only"),
        ("a need in brackets fails", "Needs: Base 2\n", "Needs: Base 2 (and Queue A)\n", 1, "and a queue waits only"),
        ("a Needs left as the template fails", "Needs: Base 2\n", "Needs: [Base 1]\n", 1, "Queue B: needs `[Base 1]`, and"),
        ("a base may name the shared package", "### Base 1: storage\n", "### Base 0: types\n\n- [ ] **PR9** Add the types\n  Service: types; "
         "Lines: ~20\n\n### Base 1: storage\nNeeds: Base 0\n", 0, "0 error(s), 0 warning(s)"),
        ("two PRs with one number fail", "**PR6** Show", "**PR5** Show", 1, "PR5: is listed twice"),
        ("two queues with one name fail", "### Queue B: the brand", "### Queue A: the brand", 1, "Queue A: is listed twice"),
        ("a base that waits for a base fails", "### Base 2: the page client\n", "### Base 2: the page client\nNeeds: Base 1\n", 1,
         "Base 2: needs Base 1 - a base waits for nothing"),
        ("a base no queue needs fails", "Needs: Base 1, Base 2\n", "Needs: Base 2\n", 1, "Base 1: no queue needs it"),
        ("a queue that needs an unknown base fails", "Needs: Base 2\n", "Needs: Base 7\n", 1, "Queue B: needs Base 7, which is not"),
        ("a queue with no Needs beside a base fails", "Needs: Base 2\n", "", 1, "Queue B: no `Needs:` line"),
        ("a queue that needs nothing passes", "Needs: Base 2\n", "Needs: nothing\n", 0, "Queue B: PR6  (web app)"),
        ("a queue with no PR fails", "### Finish", "### Queue C: nothing\nNeeds: Base 1\n\n### Finish", 1, "Queue C: has no PR"),
        ("a base after a queue fails", "### Finish: switch it on", "### Base 3: late", 1, "out of order"),
        ("a list of bases alone fails", STACK, STACK[:STACK.index("### Queue A")], 1, "a feature has at least one queue"),
        ("a PR under another heading fails", "### Queue B: the brand\nNeeds: Base 2\n", "### Extra\n", 1, "`### Extra` is not read"),
        ("a split nobody agreed to fails", '**Split agreed**: 2026-10-25 - user: "yes, two queues"\n', "", 1, "no `**Split agreed**"),
        ("a split agreed with no user's words fails", 'user: "yes, two queues"', "agent, it is clear", 1, "no `**Split agreed**"),
        ("a PR with no service fails", "Service: web app; ", "", 1, "PR6: no `Service:"),
        ("a PR that changes two services warns", "Service: web app;", "Service: web app, reader;", 0, "WARN  PR6: changes more than one"),
        ("a service in two base queues warns", "Service: fetcher", "Service: database", 0, "WARN  PR3: database is already in Base 1"),
        ("a PR with no Lines fails", "web app; Lines: ~80", "web app", 1, "PR6: no `Lines:"),
        ("a PR over the limit warns", "~190", "~260", 0, "WARN  PR5: ~260 lines is over the limit of 200"),
        ("a PR that closes nothing and gives no reason fails", " - none: the switch, once both queues are in", "", 1,
         "PR7: names no requirement ID"),
        ("a reason left as the template fails", "none: the switch, once both queues are in", "none: [why]", 1,
         "PR7: names no requirement ID"),
        ("a requirement on two PRs fails", "brand - SHOP-03", "brand - SHOP-02, SHOP-03", 1, "PR6: SHOP-02 is already on PR5"),
        ("a requirement on no PR fails", " - SHOP-02", " - none: a guard", 1, "SHOP-02: no PR closes it"),
        ("a list with no PR size fails", "**PR size**: 200 - lines of logic, tests not counted, `AGENTS.md`\n", "", 1, "no `**PR size**:` line"),
        ("a list with no PR gate fails", "**PR gate**: `echo ok`\n", "", 1, "no `PR gate:` line"),
        ("a PR inside a code block fails", "## PRs\n", "## PRs\n\n```\n- [ ] **PR8** x\n```\n", 1, "opens a code block in `## PRs`"),
        ("a code block in another section is left alone", "## PRs\n", "## Split\n\n```\nBase 1   PR1\n```\n\n## PRs\n", 0, "0 error(s), 0 warning(s)"),
        ("a code block that never closes fails", "## PRs\n", "```\n\n## PRs\n", 1, "opens and never closes"),
        ("a queue heading one level down fails", "### Queue B:", "#### Queue B:", 1, "is not read"),
        ("a queue heading one level up fails", "### Queue B:", "## Queue B:", 1, "is not read"),
        ("a queue in bold fails", "### Queue B: the brand", "**Queue B: the brand**", 1, "is not read"),
        ("two queues in one heading fail", "### Queue B: the brand", "### Queue B and Queue C: the brand", 1, "is not read"),
        ("a PR with a star fails", "- [ ] **PR6**", "* [ ] **PR6**", 1, "is not read"),
        ("a PR with no box fails", "- [ ] **PR6**", "- **PR6**", 1, "is not read"),
        ("a PR with a letter in its number fails", "**PR6**", "**PR6b**", 1, "is not read"),
        ("a PR in another section fails", "## PRs\n", "## Notes\n\n- [ ] **PR9** later\n\n## PRs\n", 1, "stands outside `## PRs`"),
        ("a slice in a list of PRs fails", "- [ ] **PR6**", "- [ ] **S6**", 1, "is not read"),
        ("a Needs under a PR fails", "- [ ] **PR6** Show the brand - SHOP-03\n", "- [ ] **PR6** Show the brand - SHOP-03\n  Needs: Queue A\n", 1,
         "`Needs:` goes right under the heading"),
        ("a Needs written twice fails", "Needs: Base 2\n", "Needs: Queue A\nNeeds: Base 2\n", 1, "has a `Needs:` line already"),
        ("a Needs line in brackets fails", "Needs: Base 2\n", "[Needs: Base 2]\n", 1, "is not read"),
        ("an empty Needs fails", "Needs: Base 2\n", "Needs:\n", 1, "names nothing"),
        ("a Service written twice fails", "  Service: web app; Lines: ~80", "  Service: web app; Service: reader; Lines: ~80", 1, "has a `Service:` already"),
        ("the tasks of a PR may say anything", "  Service: web app; Lines: ~80", "  Service: web app; Lines: ~80\n  Tasks: read; Lines: 900", 0,
         "0 error(s), 0 warning(s)"),
        ("queues that name a test file are warned", "`cat results.txt`", "`npx vitest run src/shop/brand.test.ts`", 0, "WARN  `Run all` seems to name the test file"),
        ("queues whose gate names a test file are warned", "`echo ok`", "`pytest -v tests/test_brand.py`", 0, "WARN  `PR gate` seems to name the test file"),
        ("a config named like a test does not stop the plan", "`echo ok`", "`npx vitest run --config vitest.e2e.config.ts src/shop`", 0, "0 error(s)"),
        ("a note with a bold queue name passes", "## PRs\n", "## Split\n\n**Queue A** goes first.\n\n## PRs\n", 0, "0 error(s), 0 warning(s)"),
        ("lines with a comma are read whole", "~190", "~1,200", 0, "WARN  PR5: ~1200 lines is over"),
        ("lines with a dot are read whole", "~190", "~1.200", 0, "WARN  PR5: ~1200 lines is over"),
        ("lines in thousands are read whole", "~190", "about 1.2k", 0, "WARN  PR5: ~1200 lines is over"),
        ("lines with their unit pass", "~190", "~190 lines", 0, "0 error(s), 0 warning(s)"),
        ("lines with a note pass", "~190", "~190, tests included (40 of them)", 0, "0 error(s), 0 warning(s)"),
        ("a range of lines in words fails", "~190", "150 to 250", 1, "is not one number of lines"),
        ("a range of lines fails", "~190", "150-250", 1, "is not one number of lines"),
        ("a decimal of a line fails", "~190", "~1.5", 1, "is not one number of lines"),
        ("a limit with a comma is read whole", "**PR size**: 200", "**PR size**: 1,000", 0, "0 error(s), 0 warning(s)"),
        ("queues that find their tests pass", "`echo ok`", "`npx vitest run src/shop --testNamePattern SHOP`", 0, "0 error(s), 0 warning(s)"),
    ]:
        root, _ = feature(STACK.replace(old, new, 1) if old else STACK)
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root)
        shutil.rmtree(root, ignore_errors=True)
        tell("validate_tasks.py", desc, code == want_code and want_frag in out and (not old or old in STACK), f"exit {code}: {out}")

    # The drawing works from the queue headings alone, since the user agrees to the split before any PR is written.
    split = STACK[:STACK.index("## PRs")] + """## Split

1. **Sub-features**: products & brand
2. **In common**: storage

## PRs

### Base 1: storage

### Queue A: the <products>
Needs: Base 1
"""
    for desc, tasks, want_code, want_text, want_page, no_page in [
        ("a plan is drawn as text and as a page", STACK, 0, "Queue A: PR4 <- PR5",
         ['"id": "Queue A", "title": "the products", "waits": ["Base 1", "Base 2"], "prs": [{"id": "PR4", "title": "Store the products"',
          '"id": "Queue B", "title": "the brand", "waits": ["Base 2"]', '"title": "Read the products", "after": ["PR5"], "queues": ["Queue A"]',
          "<title>Billing PR queues</title>"], "SHOP-0"),
        ("a split with no PR yet is drawn", split, 0, "Queue A: the <products>  (after Base 1)",
         ['"id": "Queue A", "title": "the \\u003cproducts>", "waits": ["Base 1"], "prs": []', "products & brand"], "<products>"),
        ("the estimate leaves a queue's name once its PRs are listed", STACK.replace("Queue B: the brand", "Queue B: the brand (about 2 PRs)"), 0, "Queue B: PR6",
         ['"id": "Queue B", "title": "the brand", "waits"'], "about 2 PRs"),
        ("the estimate stays while there is no PR", split.replace("### Queue A: the <products>", "### Queue A: products (about 3 PRs)"), 0,
         "products (about 3 PRs)", ['"title": "products (about 3 PRs)"'], "\0"),
        ("a title cannot close the script", STACK.replace("Fetch a page", "</script><b>x"), 0, "", ["\\u003c/script>"], "</script><b>"),
        ("queues that wait for each other are still drawn", split.replace("Needs: Base 1", "Needs: Queue B")
         + "\n### Queue B: b\nNeeds: Queue A\n", 0, "Queue B: b", ['"id": "Queue B", "title": "b", "waits": ["Queue A"]'], "\0"),
        ("a plan with a line it cannot read is not drawn", split.replace("### Queue A", "#### Queue A"), 1, "would not match the file", None, None),
        ("old slices have no queue to draw", TASKS, 1, "nothing to draw", None, None),
    ]:
        root, fdir = feature(tasks)
        code, out = run_script("draw_plan.py", FEATURE, "--root", root, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        path = os.path.join(fdir, "pr-plan.html")
        text = read_artifact(path) if os.path.exists(path) else None
        shutil.rmtree(root, ignore_errors=True)
        drawn = text is None if want_page is None else bool(text) and all(w in text for w in want_page) and no_page not in text
        tell("draw_plan.py", desc, code == want_code and want_text in out and drawn, f"exit {code}, page={text is not None}: {out}")

    for desc, size, tasks, want_code in [
        ("seven PRs in a Medium feature fail", "Medium", STACK, 1), ("seven PRs in a Large feature pass", "Large", STACK, 0),
        ("three PRs in a Medium feature pass", "Medium", one, 0)]:
        root, fdir = feature(tasks)
        write_artifact(os.path.join(fdir, "spec.md"), STACK_SPEC.replace("{approval}", APPROVAL).replace("Large", size))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root)
        shutil.rmtree(root, ignore_errors=True)
        tell("validate_tasks.py", desc, code == want_code and ("7 PRs make this feature Large" in out) == (want_code == 1),
             f"exit {code}: {out}")

    # Whatever slip a line of the plan has, the script refuses the file or reads the same plan as before.
    slips = [("list marker", lambda s: s.replace("- [", "* [", 1)), ("heading deeper", lambda s: "#" + s if s.startswith("#") else s),
             ("heading higher", lambda s: s[1:] if s.startswith("###") else s), ("no colon", lambda s: s.replace(":", "", 1)),
             ("in brackets", lambda s: f"({s.strip()})"), ("as a quote", lambda s: "> " + s), ("as a bullet", lambda s: "- " + s.strip()),
             ("commented out", lambda s: f"<!-- {s.strip()} -->"), ("struck out", lambda s: f"~~{s.strip()}~~"),
             ("space in the name", lambda s: s.replace("PR", "PR ", 1)), ("lower case", lambda s: s.lower()), ("in bold", lambda s: f"**{s.strip()}**")]
    body = STACK.splitlines()
    start = body.index("## PRs") + 1
    from pr_plan import check_plan, describe, read_plan
    clean = [ln.replace("{approval}", "") for ln in body]
    want, lost = (describe(clean, []), read_plan(clean)), []
    for at in range(start, len(clean)):
        for slip, change in slips:
            if clean[at].strip() and change(clean[at]) != clean[at]:
                bent = clean[:at] + [change(clean[at])] + clean[at + 1:]
                if not check_plan(bent)[0]:
                    same = [x.lower() for x in describe(bent, [])] == [x.lower() for x in want[0]] and [
                        p["closes"] for p in read_plan(bent).values()] == [p["closes"] for p in want[1].values()]
                    lost += [] if same else [f"{slip}: {bent[at]}"]
    tell("pr_plan.py", "no slip on one line changes the plan in silence", not lost, "; ".join(lost))

    five = "# Shop Tasks\n\n{approval}**Slice gate**: `echo ok`\n**Run all**: `echo ok`\n**Build**: `exit 0`\n\n## Slices\n\n" + "".join(
        f"- [ ] **S{n}** part {n} - SHOP-0{min(n, 3)}\n" for n in range(1, 6))
    for desc, size, tasks, spec, want_code, want_frag in [
        ("five slices in a Medium feature fail", "Medium", five, True, 1, "5 slices make this feature Large"),
        ("three slices in a Medium feature pass", "Medium", five.split("- [ ] **S4**")[0].replace("[ ] **S1", "[x] **S1"), True, 0, "0 error"),
        ("a new plan with slices owes the split", "Large", five, True, 1, "the plan lists slices and has no `**Split agreed**"),
        ("a plan with no spec fails", "Large", STACK, False, 1, "there is a tasks.md and no spec.md"),
    ]:
        root, fdir = feature(tasks)
        write_artifact(os.path.join(fdir, "spec.md"), STACK_SPEC.replace("{approval}", APPROVAL).replace("Large", size))
        if not spec:
            os.remove(os.path.join(fdir, "spec.md"))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root)
        shutil.rmtree(root, ignore_errors=True)
        tell("validate_tasks.py", desc, code == want_code and want_frag in out, f"exit {code}: {out}")
        if want_code and shipped("validate_verification"):
            root = scaffold()
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            title, rest = read_artifact(os.path.join(fdir, "plan.md")).split("\n", 1)
            for old in ("plan.md", "checks.md"):
                os.remove(os.path.join(fdir, old))
            if spec:
                write_artifact(os.path.join(fdir, "spec.md"), f"{title}\n\n{APPROVAL}**Size**: {size} - two parts\n{rest}")
            write_artifact(os.path.join(fdir, "tasks.md"), tasks.replace("{approval}", APPROVAL))
            code, out = run("validate_verification", root)
            shutil.rmtree(root, ignore_errors=True)
            tell("validate_verification.py", desc, code == 1 and want_frag in out, f"exit {code}: {out}")

    # Another queue's marks are in the plan before its code is in this branch.
    marked = STACK.replace("- [ ] **PR6**", "- [x] **PR6**")
    products = "ok SHOP-01 stores products\nok SHOP-02 stores nothing\n"
    for argv, want_code, want_frag in [
        (["--closed"], 1, "SHOP-03: **no test names it**"),
        (["--closed", "--queue", "queue a"], 0, "2 requirement(s) of the PRs checked off - 2 pass, 0 fail"),
        (["--closed", "--queue", "Queue Z"], 2, "has no `### Queue Z:` heading"),
        (["--queue", "Queue A"], 2, "--queue goes with --closed"),
    ]:
        root, _ = feature(marked, products)
        code, out = run_script("check_proofs.py", FEATURE, "--root", root, *argv)
        shutil.rmtree(root, ignore_errors=True)
        tell("check_proofs.py", f"with another queue marked, {' '.join(argv)}", code == want_code and want_frag in out, f"exit {code}: {out}")
    for desc, tasks, results, want_code, want_frag in [
        ("--closed passes when each finished goal is proven", STACK, products, 0, "2 requirement(s) of the PRs checked off - 2 pass, 0 fail"),
        ("--closed fails a finished requirement no test names", STACK, "ok SHOP-01 stores products\n", 1, "SHOP-02: **no test names it**"),
        ("--closed fails when the run is red", STACK.replace("`cat results.txt`", "`cat results.txt; exit 3`"), products, 1, "its run is red"),
        ("--closed does not run the build", STACK.replace("`exit 0`", "`exit 3`"), products, 0, "0 fail"),
        ("--closed leaves a picture for the end", STACK.replace("[x] **PR5**", "[ ] **PR5**")
         + "\n## Checks\n\n**C1** - the list matches (SHOP-01)\nProof: browser captures/list.running.png\n", "", 0, "0 fail"),
        ("--closed with no PR done is a usage error", STACK.replace("[x]", "[ ]"), products, 2, "found no requirement"),
    ]:
        root, fdir = feature(tasks, results)
        code, out = run_script("check_proofs.py", FEATURE, "--root", root, "--closed")
        wrote = os.path.exists(os.path.join(fdir, "proofs.md"))
        shutil.rmtree(root, ignore_errors=True)
        tell("check_proofs.py", desc, code == want_code and want_frag in out and not wrote, f"exit {code}, wrote={wrote}: {out}")
    return ok


TICKET = r"[A-Z][A-Z0-9]*-\d+: .+"
COMMITS_STATE = """# STATE

## Commits

**Commit format**: `{pattern}`
**Accepts**: `{accepts}`
**Source**: `AGENTS.md`

## Handoff
"""


DESIGN = """# Billing Design

{approval}**Reviewed**: review.md

## What Changes

Cards are charged when they are entered.

### System
Today: Cards are charged at night.
After: Cards are charged when they are entered.

| Part | Kind | Today | After | Watch out |
| --- | --- | --- | --- | --- |
| Customer | person | Enters a card | same | |
| Card provider | outside | - | Charges cards | It can be down |
| Billing | system | Charges at night | Charges at once | |

| From | To | Today | After | With |
| --- | --- | --- | --- | --- |
| Customer | Billing | enters a card in | same | HTTPS |
| Billing | Card provider | - | charges through | HTTPS |

### Services
**Today**: A job charges at night.
**After**: The API charges.

| Part | Kind | Today | After | Watch out |
| :--- | --- | --- | --- | --- |
| Web app | web, React | Saves the plan | Takes the card \\| plan | - |
| `API` | service, Go | Waits for the job | Charges at once | |
| Night job | service | Charges </script><b> at 02:00 | gone: the API charges | |
| Store | database, PostgreSQL | Written at night | same, but written on each charge | |

| From | To | Today | After | With |
| --- | --- | --- | --- | --- |
| Customer | Web app | picks a plan in | enters a card in | HTTPS |
| Web app | API | sends the plan to | sends the card to | HTTPS |
| Night job | API | starts charges in | gone | - |
| API | card provider | - | charges through | HTTPS |
| API | Store | saves charges in | same | SQL |

### Inside: API
Today: -
After: One module charges and one saves.

| Part | Kind | Today | After | Watch out |
| --- | --- | --- | --- | --- |
| Charger | module | - | Charges the card | |
| Saver | module | - | Saves the charge | |

| From | To | Today | After | With |
| --- | --- | --- | --- | --- |
| Web app | Charger | - | sends the card to | HTTPS |
| Charger | Saver | - | hands the charge to | |
| Saver | Store | - | saves the charge in | SQL |

## Order of calls

```mermaid
sequenceDiagram
```
"""


def run_design_map():
    """design.md draws the page, a line that cannot be read stops it, and the user's edits come back to design.md first."""
    if not shipped("draw_design"):
        return True
    ok = True
    from design_map import missing, read_design, rows_of

    def tell(desc, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(f"  {'ok     ' if passed else 'BROKEN '} draw_design.py: {desc}" + ("" if passed else f" - {detail.strip()[:400]}"))

    root = tempfile.mkdtemp(prefix="design-map-")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    where, drawn, saved = (os.path.join(fdir, "design.md"), os.path.join(fdir, "design-map.html"), os.path.join(root, "saved.html"))
    marker = '<script type="application/json" id="data">'

    def draw(text, *args):
        write_artifact(where, text)
        if os.path.exists(drawn):
            os.remove(drawn)
        code, out = run_script("draw_design.py", FEATURE, "--root", root, *args, env=dict(os.environ, PYTHONIOENCODING="cp1252"))
        return code, out, read_artifact(drawn) if os.path.exists(drawn) else None

    def data_of(text):
        return json.loads(text.split(marker, 1)[1].split("</script>", 1)[0])

    for desc, old, new, want in [
        ("an unknown kind is refused", "service, Go", "daemon, Go", "has the kind `daemon`"),
        ("a part with no text for today is refused", "| Waits for the job |", "| |", "has an empty Today or After"),
        ("a new part that stays the same is refused", "| - | Charges cards |", "| - | same |", "was not there today"),
        ("an arrow to an unknown part is refused", "| API | Store |", "| API | Stores |", "names `Stores`, which no table of parts describes"),
        ("a new part that something reached today is refused", "| Billing | Card provider | - |", "| Billing | Card provider | asks |", "`Card provider` is new"),
        ("a gone part with an arrow left is refused", "starts charges in | gone |", "starts charges in | same |", "`Night job` is gone after"),
        ("a part described twice is refused", "| Saver | module |", "| Store | module |", "is described already"),
        ("a module outside a service is refused", "| Web app | web, React |", "| Web app | module |", "belongs under `### Inside"),
        ("a service at the system level is refused", "| Card provider | outside |", "| Card provider | service |", "belongs under `### Services`"),
        ("the whole system inside its services is refused", "| API | card provider |", "| Billing | card provider |", "names the whole system"),
        ("a level of a service nobody described is refused", "### Inside: API", "### Inside: Mailer", "opens a part that `### Services` does not describe"),
        ("a level with no After is refused", "After: One module charges and one saves.\n", "", "has no `After:` line"),
        ("a note among the tables is refused", "### Services\n", "### Services\nThe job goes away.\n", "is not read"),
        ("another heading is refused", "### Services", "### Containers", "is not a level"),
        ("a bar that splits a cell is refused", "card \\| plan", "card | the | plan", "cells and the table has 5"),
        ("a placeholder is refused", "gone: the API charges", "gone: [what takes over]", "[placeholder]"),
        ("an affected arrow is refused", "enters a card in | same |", "enters a card in | same, but later |", "an arrow is new, changed, gone or the same"),
        ("other columns are refused", "| Part | Kind | Today | After | Watch out |\n| :---", "| Part | Kind | Was | After | Watch out |\n| :---", "is not the header"),
    ]:
        code, out, page = draw(DESIGN.replace(old, new, 1))
        tell(desc, old in DESIGN and code == 1 and want in out and page is None, f"exit {code}: {out}")
    same = DESIGN[:DESIGN.index("### Inside: API")] + "### Inside: API\nToday: x\nAfter: x\n\n| Part | Kind | Today | After | Watch out |\n| --- | --- | --- | --- | --- |\n| Saver | module | Saves | same | |\n"
    code, out, page = draw(same)
    tell("a level where nothing changes is refused", code == 1 and "leave the level out" in out, out)
    code, out, page = draw("# Billing Design\n\n## What Changes\n\n| Level | Added |\n| --- | --- |\n| Services | x |\n")
    tell("a design from before the tables has nothing to draw", code == 1 and "nothing to draw" in out, out)

    code, out, page = draw(DESIGN.replace("\n", "\r\n"))
    data = data_of(page) if page else None
    tell("a design is drawn as text and as a page", code == 0 and "    ! Store (database, PostgreSQL): Written at night | same, but written on each charge" in out
         and "    3. - Night job starts charges in API (gone)" in out and "NOTE" not in out and "<title>Billing design</title>" in page
         and "</script><b>" not in page, f"exit {code}: {out}")
    if not data:
        shutil.rmtree(root, ignore_errors=True)
        return False
    parts, levels = data["design"]["parts"], data["design"]["levels"]
    ids = {p["name"]: i for i, p in parts.items()}
    tell("a part and a system open the level inside them", parts[ids["API"]]["inside"] == "in-api" and parts[ids["Billing"]]["inside"] == "services", str(ids))
    apart = all(abs(a[0] - b[0]) > 230 or abs(a[1] - b[1]) > 170 for lv in levels.values() for i, a in enumerate(lv["pos"].values())
                for b in list(lv["pos"].values())[i + 1:])
    routed = all(len(a["route"]) == 6 for lv in levels.values() for a in lv["arrows"])
    tell("no box covers another and every arrow has a way", apart and routed, str(levels))
    again = draw(DESIGN.replace("\n\n", "\n\n\n"))[2]  # an empty line changes nothing on the page
    tell("the same design gives the same page", again == page, "the pages differ")
    read = read_design(DESIGN)[0]
    written = [(v["title"], list(v["texts"].values()), [x for w, x in v["rows"].values() if len(w) == 1],
                [x for w, x in v["rows"].values() if len(w) == 2]) for v in rows_of(read).values()]
    text = "\n\n".join("\n".join([title, *texts, "", "| Part | Kind | Today | After | Watch out |", *own, "",
                                 "| From | To | Today | After | With |", *arrows]) for title, texts, own, arrows in written)
    back, wrong = read_design("## What Changes\n\n" + text)

    def said(design):
        return [(v["title"], v["texts"], list(v["rows"].values())) for v in rows_of(design).values()]
    tell("what the script writes it reads back the same", not wrong and said(back) == said(read), str(wrong))

    # A slip in one cell or heading is refused, never read as something else.
    for old, new in [("gone: the API charges", x) for x in ("gone - the API", "gone (API)", "gone; API", "deleted", "removed in May", "No longer exists", "None", "goes away")] + [
            ("same, but written on each charge", x) for x in ("unchanged", "no change", "same (more often)", "same as today", "as today", "same, but", "-- same")] + [
            ("| outside | - | Charges cards", f"| outside | {x} | Charges cards") for x in ("n/a", "none", "new", "--", "(new)", "")] + [
            ("| outside | - |", "| outside |"), ("### Services", "## Services"), ("### Services", "# Services"), ("### Services", "#### Services"),
            ("### Inside: API", "## Inside: API"), ("## What Changes", "### What Changes"), ("## What Changes", "# What Changes"),
            ("## What Changes", "## Changes"), ("After: One module", "After: x\nAfter: One module")]:
        _, wrong = read_design(DESIGN.replace(old, new, 1))
        tell(f"a slip is refused: {new!r} for {old!r}", old in DESIGN and bool(wrong), "nothing was refused")
    honest = [("| Charges at once | |", f"| {x} | |") for x in (
        "No longer waits for the job", "No longer polls; reads events", "Deleted orders stay visible", "Removed items are kept 30 days",
        "Unchanged pages are skipped", "Same-day charges", "None of the requests wait", "Dropped messages are retried")] + [
        ("| Waits for the job |", f"| {x} |") for x in ("New orders wait for the job", "Nothing is charged by day", "None of the cards are saved")]
    for old, new in honest:
        _, wrong = read_design(DESIGN.replace(old, new))
        tell(f"an honest text is read: {new}", old in DESIGN and not wrong, str(wrong))
    guide = read_artifact(os.path.join(os.path.dirname(HERE), "references", "design.md"))
    filled = guide.split("````markdown", 1)[1].split("````", 1)[0]
    start = filled.index("### Inside: [")
    filled = filled[:start] + filled[filled.index("---", start):]
    read_back, wrong = read_design(re.sub(r"\[([^\]\n]+)\](?!\()", r"\1", filled))
    tell("the template passes once it is filled in", not wrong and read_back is not None and len(read_back["levels"]) == 2, str(wrong))

    # An edit on the page is never lost, also when design.md moved on since the page was drawn.
    def page_edit(change):
        after = json.loads(json.dumps(read))
        change(after, {p["name"]: i for i, p in after["parts"].items()}, after["levels"]["services"])
        return after

    def drop_arrow(d, i, s):
        s["arrows"] = [a for a in s["arrows"] if (a["from"], a["to"]) != (i["API"], i["Store"])]

    def drop_module(d, i, s):
        inside = d["levels"]["in-api"]
        inside["home"].remove(i["Saver"])
        inside["arrows"] = [a for a in inside["arrows"] if i["Saver"] not in (a["from"], a["to"])]
        del d["parts"][i["Saver"]]

    def twice(d, i, s):
        s["arrows"].append(dict(next(a for a in s["arrows"] if a["to"] == i["Store"]), id="arrow-2"))

    def star(d, i, s):
        d["parts"][i["Store"]]["name"] = "Store*"

    gone_row = "| API | Store | saves charges in | same | SQL |\n"
    for desc, change, text, listed in [
        ("a deleted arrow is listed while design.md has it", drop_arrow, DESIGN, True),
        ("a deleted arrow is listed when design.md says it in other words", drop_arrow, DESIGN.replace("saves charges in", "saves each charge in"), True),
        ("a deleted arrow is listed when its part has a new name", drop_arrow, DESIGN.replace("| Store |", "| Ledger |"), True),
        ("a deleted arrow is done once design.md has none", drop_arrow, DESIGN.replace(gone_row, ""), False),
        ("a deleted module is listed when its service has a new name", drop_module,
         DESIGN.replace("API |", "Gateway |").replace("`API`", "Gateway").replace("Inside: API", "Inside: Gateway"), True),
        ("a deleted module is done once design.md has none", drop_module,
         "\n".join(x for x in DESIGN.splitlines() if "Saver" not in x), False),
        ("a second arrow with the same text is listed", twice, DESIGN, True),
        ("a second arrow with the same text is done once it is there", twice, DESIGN.replace(gone_row, gone_row * 2), False),
        ("a star in a name is no edit", star, DESIGN, False)]:
        now, wrong = read_design(text)
        left = [] if wrong else missing(read, page_edit(change), now)
        tell(desc, not wrong and any(left) == listed, str(wrong or left))

    # The user edits the page: a text, a new box with an arrow, a name, and a box moved.
    parts[ids["Web app"]]["watch"] = "Old | cards"
    parts[ids["Store"]]["name"] = "Ledger"
    parts["box-1"] = {"name": "Mail", "kind": "queue", "tech": "", "state": "add", "today": "", "after": "Holds mails", "watch": ""}
    services = levels["services"]
    services["home"].append("box-1")
    services["parts"].append("box-1")
    services["arrows"].append({"id": "arrow-1", "from": ids["API"], "to": "box-1", "state": "add", "today": "", "after": "puts a mail in", "tech": "", "route": None})
    services["pos"]["box-1"] = [5, 2000]
    write_artifact(saved, "<html><body>" + marker + json.dumps(data).replace("<", "\\u003c") + "</script></body></html>")
    code, out, page = draw(DESIGN, "--page", saved)
    tell("edits on the page come before the drawing", code == 1 and page is None and "+ | Mail | queue | - | Holds mails |  |" in out
         and "Old \\| cards" in out and "- | API | Store | saves charges in | same | SQL |" in out, f"exit {code}: {out}")
    copied = (DESIGN.replace("card \\| plan | - |", "card \\| plan | Old \\| cards |").replace("Store |", "Ledger |")
              .replace("each charge | |\n", "each charge | |\n| Mail | queue | - | Holds mails | |\n")
              .replace("same | SQL |\n", "same | SQL |\n| API | Mail | - | puts a mail in | |\n", 1))
    half = copied.replace("Holds mails", "Holds letters")
    code, out, page = draw(half, "--page", saved)
    tell("an edit copied wrong is still listed", code == 1 and "Holds mails" in out and "Old" not in out and page is None, f"exit {code}: {out}")
    code, out, page = draw(copied, "--page", saved)
    now = data_of(page) if page else {"design": {"parts": {}, "levels": {"services": {"pos": {}}}}, "base": None}
    mail = [i for i, p in now["design"]["parts"].items() if p["name"] == "Mail"]
    tell("with the edits copied it draws, and a moved box stays", code == 0 and bool(mail) and now["design"] == now["base"]
         and now["design"]["levels"]["services"]["pos"][mail[0]] == [5, 2000], f"exit {code}: {out}")
    write_artifact(saved, "<html></html>")
    code, out, page = draw(DESIGN, "--page", saved)
    tell("another page is refused", code == 2 and "not a page this script drew" in out and page is None, f"exit {code}: {out}")

    # The gate before Tasks reads the same tables.
    write_artifact(os.path.join(fdir, "spec.md"), "# Billing\n\n" + APPROVAL + "**Size**: Large - x\n**Build**: none - docs\n")
    write_artifact(os.path.join(fdir, "review.md"), REVIEW.replace("{resolution}", "fixed - design.md Components"))
    for desc, text, want_code, want in [
        ("tables that can be read pass", DESIGN, 0, "0 error(s), 0 warning(s)"),
        ("a line that cannot be read fails", DESIGN.replace("service, Go", "daemon"), 1, "has the kind `daemon`"),
        ("a design from before the tables warns", DESIGN[:DESIGN.index("### System")], 0, "has no table of parts"),
        ("a long text warns", DESIGN.replace("| Charges at once |", "| Charges " + "at once " * 20 + "|"), 0, "says more than its box shows"),
    ]:
        write_artifact(where, text.replace("{approval}", APPROVAL))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root)
        tell(f"validate_tasks.py: {desc}", code == want_code and want in out, f"exit {code}: {out}")
    shutil.rmtree(root, ignore_errors=True)
    return ok


def state_of(pattern=TICKET, accepts="ABC-12: Add a login page"):
    return COMMITS_STATE.replace("{pattern}", pattern).replace("{accepts}", accepts)


def run_commit_format():
    """check_commit.py judges a header by the format the project saved, and by nothing else it did not save."""
    if not shipped("check_commit"):
        return True
    ok = True
    base = tempfile.mkdtemp(prefix="commit-format-")
    main, linked = os.path.join(base, "main"), os.path.join(base, "linked")

    def sh(*a, cwd=main):
        subprocess.run(["git", "-c", "user.email=s@t", "-c", "user.name=s", *a], cwd=cwd, capture_output=True, check=True)

    def save(root, text):
        path = os.path.join(root, ".specs", "STATE.md")
        if text is None:
            if os.path.exists(path):
                os.remove(path)
            return
        os.makedirs(os.path.dirname(path), exist_ok=True)
        write_artifact(path, text)

    def judge(desc, message, want_code, *frags, root=main, absent=(), as_file=False, env=None):
        nonlocal ok
        argv = ["--message", message]
        if as_file:
            msgfile = os.path.join(base, "COMMIT_EDITMSG")
            write_artifact(msgfile, message)
            argv = [msgfile]
        code, out = run_script("check_commit.py", *argv, "--root", root, env=env)
        if code == want_code and all(f in out for f in frags) and not any(f in out for f in absent):
            print(f"  ok      check_commit.py: {desc}")
        else:
            ok = False
            print(f"  BROKEN  check_commit.py: {desc} - expected exit={want_code} and {frags}, got exit={code}: "
                  f"{out.strip()[:400]}")

    try:
        test = os.path.join(main, "test", "billing.test.ts")
        body = 'test("BILL-01 suspends", () => {\n  expect(1).toBe(1)\n  expect(2).toBe(2)\n})\n'
        os.makedirs(os.path.dirname(test))
        os.makedirs(os.path.join(main, "packages", "api"))
        write_artifact(test, body)
        write_artifact(os.path.join(main, ".gitignore"), ".specs/\n")
        write_artifact(os.path.join(main, "packages", "api", "a.ts"), "1\n")
        sh("init", "-q")
        sh("add", "-A")
        sh("commit", "-qm", "init")
        sh("worktree", "add", "-q", "--detach", linked)
        conventional = "header does not match 'type(scope): description'"
        site = "https://www.conventionalcommits.org"
        main_state = os.path.join("main", ".specs", "STATE.md")  # git may spell the temp folder before it another way

        judge("COMMIT-01 with no STATE.md a ticket header fails as before", "ABC-123: Add x", 1, conventional, site)
        save(main, "# STATE\n\n## Decisions\n\n```markdown\n" + state_of() + "```\n")
        judge("COMMIT-01 with no saved format a ticket header fails as before", "ABC-123: Add x", 1, conventional, site)
        judge("COMMIT-01 with no saved format a conventional header passes", "feat: add x", 0, "check_commit: OK")
        judge("COMMIT-01 with no saved format a breaking marker still owes its footer", "feat!: add x", 1, "BREAKING CHANGE")

        save(main, state_of())
        judge("COMMIT-02 a header in the saved format passes", "ABC-123: Add x", 0, "check_commit: OK")
        judge("COMMIT-02 a header with a body passes", "ABC-123: Add x.\n\nWhy it matters.\n", 0, "check_commit: OK")
        judge("COMMIT-02 a message file with git's comments passes", "\n# a note\nABC-123: Add x\n# Please enter\n", 0,
              "check_commit: OK", as_file=True)
        judge("COMMIT-03 a header outside the saved format fails and names the file", "Add x", 1, TICKET,
              main_state, absent=(site,))
        judge("COMMIT-03 a conventional header fails when the format is another", "feat: add x", 1, TICKET)
        judge("COMMIT-03 a header that matches only in part fails", "see ABC-123: Add x", 1, TICKET)
        judge("COMMIT-03 a refused header prints on a Windows console", "Add \u2192 x", 1, TICKET, env={"PYTHONIOENCODING": "cp1252"})
        judge("COMMIT-03 a message of comments only fails", "# nothing\n", 1, "empty commit message")
        write_artifact(os.path.join(main, ".specs", "STATE.md"), state_of().replace("\n", "\r\n").encode("utf-8"))
        judge("COMMIT-02 a STATE.md with CRLF is read the same", "ABC-123: Add x", 0, "check_commit: OK")
        save(main, state_of(r"#\d+: .+", "#12: Add y"))
        judge("COMMIT-02 a header that starts with # passes when the format says so", "#123: Add x", 0, "check_commit: OK")

        save(main, state_of())
        for desc, edit, frag in [
            ("a skip marker", lambda: write_artifact(test, body.replace("test(", "test.skip(")), "skip or only"),
            ("a lost assertion", lambda: write_artifact(test, body.replace("  expect(2).toBe(2)\n", "")), "lose 1 assertion"),
            ("a deleted test", lambda: os.remove(test), "deletes it"),
        ]:
            edit()
            judge(f"COMMIT-04 with a format set, {desc} still fails", "ABC-123: Add x", 1, frag)
            sh("checkout", "-q", "--", ".")

        for desc, text, frags in [
            ("a format that is no valid pattern fails", state_of("[A-Z"), ("Commit format", "[A-Z", "STATE.md")),
            ("a format line with no value fails", state_of("").replace("``", ""), ("Commit format", "no value")),
            ("a format line with no backticks fails", state_of().replace(f"`{TICKET}`", TICKET), ("Commit format", "no value")),
            ("a pattern too large to compile fails", state_of("a{99999999999999999999}"), ("Commit format", "a{9999", "not a valid pattern")),
            ("a broken pattern with no example names both", state_of("[A-Z").replace(
                "**Accepts**: `ABC-12: Add a login page`\n", ""), ("not a valid pattern", "no `**Accepts**:`")),
            ("two format lines fail", state_of() + "\n**Commit format**: `x`\n", ("Commit format", "2 ")),
        ]:
            save(main, text)
            judge(f"COMMIT-05 {desc}", "ABC-123: Add x", 1, *frags, absent=(conventional,))

        good = "**Accepts**: `ABC-12: Add a login page`"
        save(main, state_of().replace(good, good + "\n**Accepts**: `ABC-7: second`\n**Refuses**: `Add a login`"))
        judge("COMMIT-07 a refusal shows a saved example and asks which side is wrong", "Add x", 1,
              "ABC-12: Add a login page", "Is the message wrong, or the saved format?", main_state)
        judge("COMMIT-07 a message that fits passes with several examples saved", "ABC-123: Add x", 0, "check_commit: OK")
        save(main, state_of(accepts="ABC-1: Preço → key"))
        judge("COMMIT-07 an example prints on a Windows console", "Add x", 1, "ABC-1: Preço → key", env={"PYTHONIOENCODING": "cp1252"})
        unjudged = "header does not match"
        for desc, text, frags in [
            ("an accepted example the format refuses fails", state_of(accepts="Add x"), ("**Accepts**: `Add x`", "does not match")),
            ("a second accepted example the format refuses fails", state_of().replace(good, good + "\n**Accepts**: `Add y`"),
             ("**Accepts**: `Add y`", "does not match")),
            ("an accepted example that matches only in part fails", state_of(accepts="see ABC-1: x"), ("**Accepts**: `see ABC-1: x`",)),
            ("a refused example the format accepts fails", state_of().replace(good, good + "\n**Refuses**: `ABC-9: Add z`"),
             ("**Refuses**: `ABC-9: Add z`", "matches")),
            ("a format with no accepted example fails", state_of().replace(good + "\n", ""), ("no `**Accepts**:`",)),
            ("an accepted example with no value fails", state_of().replace(good, "**Accepts**: ABC-1: x"), ("no value", "**Accepts**: ABC-1: x")),
            ("a refused example with no value fails", state_of().replace(good, good + "\n**Refuses**:"), ("no value", "**Refuses**:")),
        ]:
            save(main, text)
            for kind, message in (("a good", "ABC-123: Add x"), ("a bad", "Add x")):
                judge(f"COMMIT-08 {desc}, before {kind} message is judged", message, 1, main_state, *frags, absent=(unjudged,))

        save(main, state_of())
        judge("COMMIT-12 a linked worktree reads the format of the main copy", "ABC-123: Add x", 0, "check_commit: OK", root=linked)
        judge("COMMIT-12 a refusal in a linked worktree names the main copy's file", "Add x", 1,
              main_state, root=linked)
        save(linked, "# STATE\n\n## Decisions\n")
        judge("COMMIT-12 a STATE.md with no format does not hide the main copy's", "ABC-123: Add x", 0, "OK", root=linked)
        save(linked, state_of(r"X\d: .+", "X1: Add y"))
        judge("COMMIT-12 the worktree's own format wins", "X2: Add x", 0, "check_commit: OK", root=linked)
        save(linked, state_of(""))
        judge("COMMIT-12 a broken format in the worktree does not fall through", "ABC-123: Add x", 1, "no value", root=linked)
        save(linked, None)
        save(main, None)
        save(os.path.join(main, "packages", "api"), state_of())
        judge("COMMIT-12 a project in a subfolder reads the same subfolder of the main copy", "ABC-123: Add x", 0,
              "check_commit: OK", root=os.path.join(linked, "packages", "api"))
        link = os.path.join(base, "link")
        try:
            os.symlink(linked, link, target_is_directory=True)
        except OSError:
            link = linked  # Windows without developer mode
        judge("COMMIT-12 a project reached through a symlink reads it too", "ABC-123: Add x", 0, "check_commit: OK",
              root=os.path.join(link, "packages", "api"))
    finally:
        shutil.rmtree(base, ignore_errors=True)
    return ok


def run_cleanups():
    """What a script says is true: the file it names is there, and it leaves nothing in the skill folder."""
    ok = True

    def tell(script, desc, passed, detail=""):
        nonlocal ok
        ok = ok and passed
        print(f"  ok      {script}: {desc}" if passed else f"  BROKEN  {script}: {desc} - {detail.strip()[:300]}")

    told = io.StringIO()
    with contextlib.redirect_stdout(told):
        report_skipped([("not_shipped_a", 1), ("selftest", 2), ("not_shipped_b.py", 3), ("not_shipped_a", 4)])
    tell("selftest.py", "SELF-01 the cases of a script not shipped are counted, one line per script",
         told.getvalue().splitlines() == ["  skipped not_shipped_a.py: 2 case(s) - this skill does not ship it",
                                          "  skipped not_shipped_b.py: 1 case(s) - this skill does not ship it"], told.getvalue())

    # Each script runs from a copy of the folder, with bytecode allowed, on a feature that takes it through its imports.
    base = tempfile.mkdtemp(prefix="cleanups-")
    try:
        copy, root = os.path.join(base, "scripts"), os.path.join(base, "project")
        shutil.copytree(HERE, copy, ignore=shutil.ignore_patterns("__pycache__"))
        fdir = os.path.join(root, ".specs", "features", FEATURE)
        os.makedirs(fdir)
        write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + APPROVAL + MEDIUM + "**Build**: `exit 0`\n")
        for script, argv in [("validate_spec.py", [FEATURE]), ("validate_tasks.py", [FEATURE, "--execute"]),
                             ("check_proofs.py", [FEATURE]), ("validate_verification.py", [FEATURE]),
                             ("check_commit.py", ["feat: x"]), ("lessons.py", ["list"])]:
            if not shipped(script):
                continue
            argv = ["--root", root, *argv] if script == "lessons.py" else [*argv, "--root", root]
            code, out = run_script(script, *argv, here=copy, env={"PYTHONDONTWRITEBYTECODE": ""})
            left = os.path.join(copy, "__pycache__")
            tell(script, "SELF-02 leaves no __pycache__ in the skill folder", not os.path.isdir(left) and "Traceback" not in out, out)
            shutil.rmtree(left, ignore_errors=True)
        write_artifact(os.path.join(fdir, "spec.md"), SPEC.format(approval="", confirmed="y", open="none", answers="- none")
                       .replace(SIZE, "**Size**: \u2192", 1))
        code, out = run_script("validate_spec.py", FEATURE, "--root", root, env={"PYTHONIOENCODING": "cp1252"})
        tell("validate_spec.py", "a message with any character prints on a Windows console", code == 1 and "\u2192" in out, out)
    finally:
        shutil.rmtree(base, ignore_errors=True)

    if shipped("validate_verification"):
        # The gate names the file that holds the checks: tasks.md, or spec.md when Tasks was skipped.
        for holder in ("tasks.md", "spec.md"):
            root = scaffold()
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            checks = read_artifact(os.path.join(fdir, "checks.md")).split("\n", 1)[1]
            spec = read_artifact(os.path.join(fdir, "plan.md")).replace("\n", "\n\n" + APPROVAL, 1)
            os.remove(os.path.join(fdir, "checks.md"))
            os.remove(os.path.join(fdir, "plan.md"))
            checks += "\n**C99** - The card is reachable\nProof: walk the card page\n"
            if holder == "tasks.md":
                write_artifact(os.path.join(fdir, holder), "# Billing Tasks\n\n" + APPROVAL + checks)
                write_artifact(os.path.join(fdir, "spec.md"), spec)
            else:
                write_artifact(os.path.join(fdir, holder), spec + "\n" + checks)
            proofs = os.path.join(fdir, "proofs.md")
            write_artifact(proofs, re.sub(r"\| Build \|[^\n]*\n", "", read_artifact(proofs)))
            code, out = run("validate_verification", root)
            shutil.rmtree(root, ignore_errors=True)
            tell("validate_verification.py", f"TEXT-01 names {holder} when it holds the checks",
                 code == 1 and f"{holder} has a `walk` proof" in out and f"{holder} names `Build:` commands" in out
                 and "checks.md" not in out, out)
    return ok


def run_tooling():
    """Exercise the scripts the skill ships beyond the validators.

    A shipped script nothing ever calls is where a crash hides: check_commit.py once raised a
    traceback on the message form of its own argument, and no gate noticed because no gate ran it.
    """
    print("\ntooling - every shipped script must run, not just parse")
    ok = True
    for script, desc, argv, want_code, want_frag in TOOLING:
        if not shipped(script):
            continue
        code, out = run_script(script, *argv)
        if code == want_code and want_frag.lower() in out.lower():
            print(f"  ok      {script}: {desc}")
            continue
        ok = False
        print(f"  BROKEN  {script}: {desc} - expected exit={want_code} and {want_frag!r}, "
              f"got exit={code}")
        print("          " + out.strip().replace("\n", "\n          "))

    # A passing commit names what follows the build of a feature whose verification is still owed.
    root = tempfile.mkdtemp(prefix="commit-")
    try:
        fdir = os.path.join(root, ".specs", "features", FEATURE)
        os.makedirs(fdir)
        write_artifact(os.path.join(fdir, "tasks.md"), "# Billing Tasks\n\n## Checks\n")
        for desc, verified, want in [
            ("an unverified feature is told what follows its last slice", False, True),
            ("a verified feature is not", True, False),
        ]:
            if verified:
                write_artifact(os.path.join(fdir, "verification.md"), "# Billing verification\n")
            code, out = run_script("check_commit.py", "feat: suspend the subscription", "--root", root)
            if code == 0 and ("check_proofs.py billing" in out) == want:
                print(f"  ok      check_commit.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  check_commit.py: {desc} - exit {code}: {out.strip()[:300]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # A test is never weakened to pass: the commit check refuses a skip, a lost assertion and a deleted test.
    repo = tempfile.mkdtemp(prefix="anticheat-")
    try:
        def sh(*a):
            subprocess.run(["git", *a], cwd=repo, capture_output=True, check=True)
        os.makedirs(os.path.join(repo, "test"))
        test = os.path.join(repo, "test", "billing.test.ts")
        body = 'test("BILL-01 suspends", () => {\n  expect(1).toBe(1)\n  expect(2).toBe(2)\n})\n'
        write_artifact(test, body)
        sh("init", "-q")
        sh("add", "-A")
        sh("-c", "user.email=s@t", "-c", "user.name=s", "commit", "-qm", "init")
        for desc, edit, msg, want_code, want in [
            ("an untouched test passes", lambda: None, "feat: x", 0, "OK"),
            ("a skip marker fails", lambda: write_artifact(test, body.replace("test(", "test.skip(")), "feat: x", 1, "skip or only"),
            ("a parameterized skip fails", lambda: write_artifact(test, body.replace("test(", "test.skip.each([1])(")),
                "feat: x", 1, "skip or only"),
            ("two assertions joined on one line pass", lambda: write_artifact(test, body.replace(
                "  expect(1).toBe(1)\n  expect(2).toBe(2)\n", "  expect(1).toBe(1); expect(2).toBe(2)\n")), "feat: x", 0, "OK"),
            ("a lost assertion fails", lambda: write_artifact(test, body.replace("  expect(2).toBe(2)\n", "")), "feat: x", 1, "lose 1 assertion"),
            ("an assertion moved to another file passes", lambda: (write_artifact(test, body.replace("  expect(2).toBe(2)\n", "")),
                write_artifact(os.path.join(repo, "test", "more.test.ts"), 'test("BILL-01 b", () => { expect(2).toBe(2) })\n')), "feat: x", 0, "OK"),
            ("a deleted test fails", lambda: os.remove(test), "feat: x", 1, "deletes it"),
            ("a deleted test named in the body passes", lambda: os.remove(test),
                "refactor: drop billing\n\nTest deleted: test/billing.test.ts - BILL-01 left the spec", 0, "OK"),
        ]:
            sh("reset", "-q", "--hard")
            sh("clean", "-qfd")
            edit()
            code, out = run_script("check_commit.py", "--message", msg, "--root", repo)
            if code == want_code and want.lower() in out.lower():
                print(f"  ok      check_commit.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  check_commit.py: {desc} - exit {code}: {out.strip()[:300]}")
        # As the commit-msg hook, git passes a message file and records the index, not the tree.
        msgfile = os.path.join(tempfile.mkdtemp(prefix="msg-"), "COMMIT_EDITMSG")
        write_artifact(msgfile, "feat: x\n")
        for desc, staged, want_code in [("as the hook, a skip staged and undone in the tree fails", True, 1),
                                        ("as the hook, a skip left unstaged passes", False, 0)]:
            sh("reset", "-q", "--hard")
            write_artifact(test, body.replace("test(", "test.skip("))
            if staged:
                sh("add", "-A")
                write_artifact(test, body)
            code, out = run_script("check_commit.py", msgfile, "--root", repo)
            if code == want_code:
                print(f"  ok      check_commit.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  check_commit.py: {desc} - exit {code}: {out.strip()[:300]}")
        shutil.rmtree(os.path.dirname(msgfile), ignore_errors=True)
    finally:
        shutil.rmtree(repo, ignore_errors=True)

    # The completion gate must not go green on an empty run. This is a control, not a mutant:
    # "no report found" once exited 0, which reads as a pass to anything checking exit codes.
    empty = tempfile.mkdtemp(prefix="empty-root-")
    try:
        for argv, want, desc in [] if not shipped("validate_verification") else [
            (["--root", empty], 2, "gating nothing exits 2, not 0"),
            (["--root", empty, "--allow-empty"], 0, "an explicit empty sweep is allowed"),
            (["missing-feature", "--root", empty], 2, "an unresolvable feature exits 2"),
        ]:
            code, out = run_script("validate_verification.py", *argv)
            if code == want:
                print(f"  ok      validate_verification.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: {desc} - expected exit={want}, "
                      f"got {code}: {out.strip()}")
    finally:
        shutil.rmtree(empty, ignore_errors=True)

    # The spec-driven flow keeps its checks in tasks.md and its criteria in spec.md: the same gate
    # has to read them there, and still fail when a proof does.
    if shipped("validate_verification"):
        def spec_driven_layout():
            root = scaffold()
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            for old, new in (("checks.md", "tasks.md"), ("plan.md", "spec.md")):
                text = read_artifact(os.path.join(fdir, old))
                os.remove(os.path.join(fdir, old))
                title, rest = text.split("\n", 1)
                write_artifact(os.path.join(fdir, new),
                               f"{title}\n\n**Approved**: 2026-10-25 - user: \"Aprovado, pode seguir.\"\n{MEDIUM}{rest}")
            return root, fdir

        def edit(path, old, new):
            text = read_artifact(path)
            write_artifact(path, text.replace(old, new, 1))
            return text != text.replace(old, new, 1)

        approval = '**Approved**: 2026-10-25 - user: "Aprovado, pode seguir."'
        for desc, file, old, new, want_code, want_frag in [
            ("reads tasks.md and spec.md approved by the user", None, None, None, 0, ""),
            ("fails a missing proof in that layout", "proofs.md", "| C3 |", "| C3x |", 1, "C3"),
            ("fails a spec with no approval line", "spec.md", approval, "", 1, "spec.md has no `**Approved**"),
            ("fails tasks approved without the user's words", "tasks.md", approval,
             "**Approved**: 2026-10-25 - agent, the plan is complete", 1, "tasks.md has no `**Approved**"),
            ("fails an approval with no date", "spec.md", approval,
             '**Approved**: yes - user: "ok"', 1, "spec.md has no `**Approved**"),
        ]:
            root, fdir = spec_driven_layout()
            applied = file is None or edit(os.path.join(fdir, file), old, new)
            code, out = run("validate_verification", root)
            shutil.rmtree(root)
            if applied and code == want_code and want_frag in out:
                print(f"  ok      validate_verification.py: spec-driven layout {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: spec-driven layout {desc} - applied={applied} "
                      f"exit {code}: {out.strip()[:300]}")

    if shipped("validate_tasks"):
        approval = '**Approved**: 2026-10-25 - user: "Aprovado, pode seguir."\n'
        for desc, spec, tasks, argv, want_code, want_frag in [
            ("--execute passes with both approvals", approval, approval, ["--execute"], 0, ""),
            ("--execute fails with the spec unapproved", "", approval, ["--execute"], 1, "spec.md has no"),
            ("--execute fails with the tasks unapproved", approval, "**Status**: Approved\n", ["--execute"], 1,
             "tasks.md has no"),
            ("--execute fails a Build line red before the first PR", approval, approval, ["--execute"], 1,
             "Build is red before the first PR: `exit 3` exit 3"),
            ("a Build line red before approval is not run", "", "", [], 0, "0 error"),
            ("before approval the tasks are validated without one", "", "", [], 0, ""),
            ("a run proof with no Run line fails", "", "", [], 1, "no `Run unit: <command>` line defines it"),
            ("a run proof with no expected line fails", "", "", [], 1, "names no line after `|`"),
            ("a tasks.md with no Run line fails", "", "", [], 1, "no `Run <name>: <command>` line"),
            ("a tasks.md with no Checks section is accepted", "", "", [], 0, "0 error"),
            ("an old tasks.md with a Mutations line is accepted", "", "", [], 0, "0 error"),
            ("a slice with no IDs fails", "", "", [], 1, "S1: names no requirement ID"),
            ("a tasks.md with no slice fails", "", "", [], 1, "no PRs ("),
            ("a tasks.md with no Slice gate line fails", "", "", [], 1, "no `PR gate:` line"),
            ("a requirement no slice closes fails", "", "", [], 1, "BILL-01: no PR closes it"),
            ("a slice closing an ID the spec lacks fails", "", "", [], 1, "S1: closes BILL-02, which no criterion"),
            ("an old tasks.md with ### S1 and Closes is accepted", "", "", [], 0, "0 error"),
            ("a Must never row with no mechanism in design.md fails", "", "", [], 1, "Must never N1: design.md names no mechanism"),
            ("a Must never row with its mechanism in design.md passes", "", "", [], 0, "0 error"),
            ("review: a design with no Reviewed line fails", "", "", [], 1, "no `**Reviewed**:` line"),
            ("review: a plan reviewer still dispatched fails", "", "", [], 1, "`dispatched`"),
            ("review: a finding left open fails", "", "", [], 1, "R1 is open"),
            ("review: a finding escalated with no user's words fails", "", "", [], 1, "escalated with no answer"),
            ("review: a finding contested with no file fails", "", "", [], 1, "contested with no file"),
            ("review: a review written by the author fails", "", "", [], 1, "not an independent sub-agent"),
            ("review: every finding resolved passes", "", "", [], 0, "0 error"),
            ("review: not run with a reason warns", "", "", [], 0, "did not run"),
            ("review: no Reviewed line when a capture binds passes", "", "", [], 0, "0 error"),
        ]:
            root = tempfile.mkdtemp(prefix="tasks-")
            fdir = os.path.join(root, ".specs", "features", FEATURE)
            os.makedirs(fdir)
            tasks_md = TASKS.replace("{approval}", tasks)
            if "no Run line" in desc:
                tasks_md = tasks_md.replace("Run unit: `npx vitest run src/billing --reporter=verbose`\n", "")
            elif "no expected line" in desc:
                tasks_md = tasks_md.replace(" | ✓ billing > suspends on a failed charge", "")
            elif "no Run line" in desc and "tasks.md" in desc:
                tasks_md = tasks_md.split("## Checks")[0].replace("Run unit: `npx vitest run src/billing --reporter=verbose`\n", "")
            elif "no Checks section" in desc:
                tasks_md = tasks_md.split("## Checks")[0]
            elif "Mutations" in desc:
                tasks_md = tasks_md.replace("**Build**:", "**Mutations**: 3\n**Build**:")
            elif "no slice fails" in desc:
                tasks_md = tasks_md.replace("- [ ] **S1** Suspend on a failed charge - BILL-02\n", "")
            elif "no IDs" in desc:
                tasks_md = tasks_md.replace(" - BILL-02\n", "\n")
            elif "no Slice gate" in desc:
                tasks_md = tasks_md.replace("**Slice gate**: `npx vitest run src/billing`\n", "")
            elif "old tasks.md" in desc:
                tasks_md = tasks_md.replace("- [ ] **S1** Suspend on a failed charge - BILL-02\n",
                                            "### S1: Suspend on a failed charge\n\n**Closes**: BILL-02\n")
            elif "Build line red" in desc:
                tasks_md = tasks_md.replace("**Build**: `exit 0`", "**Build**: `exit 3`")
            crit = ""
            if "no slice closes" in desc:
                crit = ("\n## User Stories\n\n**Acceptance Criteria**:\n\n1. **BILL-01** WHEN a charge fails THEN the "
                        "system SHALL suspend\n2. **BILL-02** WHEN it is paid THEN the system SHALL resume\n")
            elif "the spec lacks" in desc:
                crit = "\n## User Stories\n\n**Acceptance Criteria**:\n\n1. **BILL-01** WHEN a charge fails THEN the system SHALL suspend\n"
            if "Must never row" in desc:
                crit += ("\n## Must never\n\n| # | Must never | Criterion |\n| --- | --- | --- |\n"
                         "| N1 | An account stays active after a failed charge | BILL-02 |\n")
                mech = "| N1 | the charge handler suspends in the same transaction |\n" if "passes" in desc else ""
                write_artifact(os.path.join(fdir, "design.md"), "# Billing Design\n\n" + approval + "**Reviewed**: review.md\n\n"
                               "## Must never\n\n| # | Mechanism |\n"
                               "| --- | --- |\n" + mech + "\n## Risks & Concerns\n\nNone found\n")
                write_artifact(os.path.join(fdir, "review.md"), "# Billing Plan Review\n\n**Reviewer**: independent "
                               "sub-agent (author != reviewer)\n\n## Findings\n\nNone - read every cited path\n")
            if desc.startswith("review:"):
                mark = {"no Reviewed": "", "dispatched": "**Reviewed**: dispatched\n",
                        "not run": "**Reviewed**: not run - no sub-agent in this harness\n"}
                line = next((v for k, v in mark.items() if k in desc), "**Reviewed**: review.md\n")
                write_artifact(os.path.join(fdir, "design.md"), "# Billing Design\n\n" + approval + line + "\n## Components\n")
                res = {"left open": "", "no user's": "escalated - the user decides",
                       "contested with no file": "contested - intentional",
                       "resolved": "fixed - design.md Components names the retry queue"}
                resolution = next((v for k, v in res.items() if k in desc), "fixed - design.md Components")
                who = "the author" if "by the author" in desc else "independent sub-agent (author != reviewer)"
                write_artifact(os.path.join(fdir, "review.md"),
                               f"# Billing Plan Review\n\n**Reviewer**: {who}\n\n## What this builds\n\nx\n\n## Findings\n\n"
                               "| ID | Severity | Where | Finding | Evidence | Smallest fix | Resolution |\n"
                               "| --- | --- | --- | --- | --- | --- | --- |\n"
                               f"| R1 | Major | design.md Components | no retry on a failed charge | src/billing.ts:42 | add one | {resolution} |\n")
            if "capture binds" in desc:
                crit += "\n## Sources\n\n- ![card](captures/card.png) - binding - the card form\n"
            write_artifact(os.path.join(fdir, "spec.md"), "# Billing Specification\n\n" + spec + MEDIUM + crit)
            write_artifact(os.path.join(fdir, "tasks.md"), tasks_md)
            code, out = run_script("validate_tasks.py", FEATURE, "--root", root, *argv)
            shutil.rmtree(root, ignore_errors=True)
            if code == want_code and want_frag in out:
                print(f"  ok      validate_tasks.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_tasks.py: {desc} - expected exit={want_code} and {want_frag!r}, "
                      f"got exit={code}: {out.strip()[:300]}")

    ok = run_design_stop() and ok
    ok = run_queues() and ok
    ok = run_design_map() and ok
    ok = run_commit_format() and ok
    ok = run_cleanups() and ok

    # the lessons store has to survive a real round-trip on disk, not only its unit checks
    if not shipped("lessons"):
        return ok
    root = tempfile.mkdtemp(prefix="lessons-")
    try:
        steps = [
            (["--root", root, "init"], "Initialized"),
            (["--root", root, "add", "--feature", FEATURE, "--signal", "weak_test",
              "--source", "app/billing/x.rb:31", "--text", "assert the dedup path returns the row"],
             "ADDED"),
            (["--root", root, "status"], "1 total"),
            (["status", "--root", root], "1 total"),
        ]
        for argv, frag in steps:
            code, out = run_script("lessons.py", *argv)
            if code != 0 or frag.lower() not in out.lower():
                ok = False
                print(f"  BROKEN  lessons.py: round-trip step {' '.join(argv)!r} - expected {frag!r}, "
                      f"got exit={code}: {out.strip()}")
                break
        else:
            for artifact in ("lessons.json", "LESSONS.md"):
                if not os.path.isfile(os.path.join(root, ".specs", artifact)):
                    ok = False
                    print(f"  BROKEN  lessons.py: round-trip wrote no .specs/{artifact}")
                    break
            else:
                print("  ok      lessons.py: init - add - status round-trip writes both artifacts")
    finally:
        shutil.rmtree(root, ignore_errors=True)

    # a store written before the signal was renamed reads as the new signal, and its lesson recurs
    root = tempfile.mkdtemp(prefix="lessons-")
    try:
        text = "assert the dedup path returns the row"
        old = {"schema": 1, "next_id": 2, "lessons": [{
            "id": "L-001", "key": "surviving_mutant::" + text, "text": text, "signal": "surviving_mutant",
            "scope": "", "status": "candidate", "features": ["older"], "recurrence": 1, "harmful": 0,
            "evidence": ["app/billing/x.rb:31"], "created": "2026-10-01", "last_seen": "2099-01-01"}]}
        os.makedirs(os.path.join(root, ".specs"))
        write_artifact(os.path.join(root, ".specs", "lessons.json"), json.dumps(old))
        code, out = run_script("lessons.py", "--root", root, "add", "--feature", FEATURE, "--signal", "weak_test",
                               "--source", "app/billing/x.rb:31", "--text", text)
        stored = read_artifact(os.path.join(root, ".specs", "lessons.json"))
        if code == 0 and "UPDATED L-001" in out and "surviving_mutant" not in stored:
            print("  ok      lessons.py: a surviving_mutant lesson loads as weak_test and recurs")
        else:
            ok = False
            print(f"  BROKEN  lessons.py: surviving_mutant migration - exit={code}: {out.strip()}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return ok


# A test runner nothing has to install: prints each argument after the exit code as a line,
# logs that it ran, and exits with that code. `{esc}` stands for the escape byte of a colour code.
RUNNER = ('import sys\n'
          'open("ran.log", "a").write(" ".join(sys.argv[1:]) + "\\n")\n'
          'for line in sys.argv[2:]:\n'
          '    print(line.replace("{esc}", "\\x1b"))\n'
          'sys.exit(int(sys.argv[1]))\n')


def proofs_md(runs, proofs, build="none - fixture", head=""):
    text = f"# Billing checks\n\n{head}Build: {build}\n"
    text += "".join(f"Run {name}: `{cmd}`\n" for name, cmd in runs.items())
    text += "\n## Checks\n\n"
    return text + "".join(f"**C{i}** - claim {i} (AC {i})\nProof: {p}\n\n" for i, p in enumerate(proofs, 1))


def result_rows(text):
    """{first cell: result cell} of proofs.md's table."""
    rows = {}
    for line in text.splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if line.startswith("| ") and len(cells) == 3 and cells[0] not in ("Check", "---"):
            rows[cells[0]] = cells[2]
    return rows


SIZE = "**Size**: Medium - one rule and its test"
SPEC = """# Billing Specification

{approval}
**Size**: Medium - one rule and its test

## For you

- **What changes**: a failed charge suspends the subscription.
- **You decide**: nothing.
- **Picked for you**: a replayed delivery suspends once.
- **Must never happen**: an account stays active after a failed charge.

## Problem Statement

A failed charge leaves the account active.

## Out of Scope

| Feature | Reason |
| --- | --- |
| Dunning emails | Another feature |

## Must never

| # | Must never | Criterion |
| --- | --- | --- |
| N1 | An account stays active after a failed charge | BILL-01 |

## External behavior

| Behavior relied on | Verified by | Evidence |
| --- | --- | --- |
| The provider retries a failed webhook | doc | https://example.com/webhooks#retries |

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --- | --- | --- | --- |
| Replayed delivery | Suspend once | The provider retries | {confirmed} |

**Open questions:** {open}

## Answers

{answers}

## User Stories

### P1: Suspend on a failed charge

**Acceptance Criteria**:

1. **BILL-01** WHEN a charge fails THEN the system SHALL suspend the subscription
"""


def run_proof_reuse():
    """validate_verification.py: proofs hold across commits that touch only the report, not across
    code, spec.md or tasks.md, nor from a commit HEAD does not descend from. The project sits in a
    subfolder of its repo, as in a monorepo."""
    import shutil
    repo = tempfile.mkdtemp(prefix="reuse-")
    root = os.path.join(repo, "packages", "api")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    os.makedirs(os.path.join(root, "src"))
    os.makedirs(os.path.join(repo, "web"))
    git = lambda *a: subprocess.run(["git", *a], cwd=repo, capture_output=True, encoding="utf-8")
    git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t")
    files = {"report": os.path.join(fdir, "verification.md"), "tasks": os.path.join(fdir, "tasks.md"),
             "spec": os.path.join(fdir, "spec.md"), "code": os.path.join(root, "src", "billing.ts"),
             "other package": os.path.join(repo, "web", "app.ts")}
    for path in files.values():
        write_artifact(path, "v1\n")
    git("add", "-A"); git("commit", "-qm", "proofs")
    base = git("rev-parse", "--short", "HEAD").stdout.strip()
    ok = True
    try:
        spec = importlib.util.spec_from_file_location("vv_reuse", os.path.join(HERE, "validate_verification.py"))
        vv = importlib.util.module_from_spec(spec); sys.path.insert(0, HERE); spec.loader.exec_module(vv)
        cases = [("a commit of the report only keeps the proofs", "report", None),
                 ("a commit to tasks.md owes a rerun", "tasks", "tasks.md"),
                 ("a commit to spec.md owes a rerun", "spec", "spec.md"),
                 ("a code commit owes a rerun", "code", "src/billing.ts"),
                 ("a commit in another package owes a rerun", "other package", "../web/app.ts"),
                 ("proofs from another branch do not hold", "side", "not an ancestor")]
        for desc, what, want in cases:
            git("checkout", "-q", "--detach", base)
            sha = base
            if what == "side":
                write_artifact(files["code"], "side\n"); git("commit", "-qam", "side")
                sha = git("rev-parse", "--short", "HEAD").stdout.strip()
                git("checkout", "-q", "--detach", base)
                write_artifact(files["report"], "v2\n"); git("commit", "-qam", "report")
            else:
                write_artifact(files[what], "v2\n"); git("commit", "-qam", what)
            got = vv._proofs_stale(root, fdir, sha)
            if (got is None) if want is None else (got is not None and want in got):
                print(f"  ok      validate_verification.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: {desc} - expected {want!r}, got {got!r}")
    finally:
        shutil.rmtree(repo, ignore_errors=True)
    return ok


def run_verifier_history():
    """validate_verification.py: a second Verifier shows in verification.md's history as a second
    `**Proofs**` commit, and is warned about; fixes that keep the Verifier's line are not."""
    import shutil
    root = tempfile.mkdtemp(prefix="verifiers-")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    git = lambda *a: subprocess.run(["git", *a], cwd=root, capture_output=True, text=True)
    git("init", "-q"); git("config", "user.email", "t@t"); git("config", "user.name", "t")
    report = "# F verification\n\n**Verdict**: FAIL\n**Proofs**: `proofs.md` at {sha}\n\n## Findings\n\n{body}\n"
    path = os.path.join(fdir, "verification.md")
    ok = True
    try:
        for i, (sha, body) in enumerate([("aaaa111", "None - first"), ("aaaa111", 'None - closed by a fix, user: "Á vista, não"')]):
            write_artifact(path, report.format(sha=sha, body=body))
            git("add", "-A"); git("commit", "-qm", f"r{i}")
        spec = importlib.util.spec_from_file_location("vv", os.path.join(HERE, "validate_verification.py"))
        vv = importlib.util.module_from_spec(spec); sys.path.insert(0, HERE); spec.loader.exec_module(vv)
        one = vv._verifiers_run(root, fdir)
        write_artifact(path, report.format(sha="bbbb222", body="None - a second Verifier"))
        git("add", "-A"); git("commit", "-qm", "r2")
        two = vv._verifiers_run(root, fdir)
        for desc, got, want in [("one Verifier, its report fixed twice, counts once (a non-ASCII report reads on Windows too)", one, ["aaaa111"]),
                                ("a second Verifier's report counts twice", two, ["aaaa111", "bbbb222"])]:
            if got == want:
                print(f"  ok      validate_verification.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_verification.py: {desc} - expected {want}, got {got}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return ok


def run_spec_tooling():
    """validate_spec.py: replies quoted with what carries them, and no Confirmed n row left unasked."""
    root = tempfile.mkdtemp(prefix="spec-")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    quoted = '- Q1 replayed delivery: "Suspend once; a replay changes nothing." - criteria BILL-01'
    approved = '**Approved**: 2026-01-02 - user: "ok"\n'
    cases = [
        ("a clean spec passes", dict(approval="", confirmed="y", open="none", answers=quoted), 0, "0 error"),
        ("no Answers section", dict(approval="", confirmed="y", open="none", answers=quoted), 1, "## Answers", True),
        ("an Answers line that paraphrases instead of quoting",
         dict(approval="", confirmed="y", open="none", answers="- Q1 replayed delivery: suspend once - criteria BILL-01"), 1, "no quoted reply"),
        ("an Answers line that names nothing carrying it",
         dict(approval="", confirmed="y", open="none", answers='- Q1 replayed delivery: "Suspend once."'), 1, "names nothing that carries it"),
        ("an n row while Open questions reads none",
         dict(approval="", confirmed="n", open="none", answers=quoted), 1, "name it there and ask it"),
        ("an n row named on Open questions before the approval passes",
         dict(approval="", confirmed="n", open="replayed delivery - suspend once?", answers=quoted), 0, "0 error", "fy-asks"),
        ("an n row after the approval",
         dict(approval=approved, confirmed="n", open="replayed delivery - suspend once?", answers=quoted), 1, "never asked"),
        ("no question asked, yet a row is Confirmed y",
         dict(approval="", confirmed="y", open="none", answers="- none - no question was asked"), 1, "Confirmed y and ## Answers quotes no reply"),
        ("a criterion that does not start with its ID",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "does not start with its requirement ID", "noid"),
        ("a Must never row citing no requirement",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "cites no requirement ID", "mn-nocrit"),
        ("a Must never row citing an ID the spec lacks",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "which no criterion starts with", "mn-badid"),
        ("an empty Must never with no user quote",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "Must never has no rows", "mn-empty"),
        ("an empty Must never the user cleared passes",
         dict(approval="", confirmed="y", open="none", answers=quoted), 0, "0 error", "mn-none"),
        ("an External behavior row verified by a hunch",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "Verified by is", "eb-bad"),
        ("an assumed External behavior with no blocks question",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "no open question is marked `blocks`", "eb-assumed"),
        ("an empty External behavior with no reason",
         dict(approval="", confirmed="y", open="none", answers=quoted), 1, "External behavior has no rows", "eb-empty"),
        ("External behavior: None with a reason passes",
         dict(approval="", confirmed="y", open="none", answers=quoted), 0, "0 error", "eb-none"),
    ]
    plain = dict(approval="", confirmed="y", open="none", answers=quoted)
    shape = "`**Size**: <Small|Medium|Large|Complex> - <reason>`"
    sizes = {
        "size-none": ("SIZE-01 a spec with no size fails and shows the line", "", 1, "no size - write " + shape),
        "size-fenced": ("SIZE-01 a size inside a code block does not count", "```\n" + SIZE + "\n```", 1, "no size"),
        "size-unknown": ("SIZE-02 an unknown size fails", "**Size**: Huge - many parts", 1, "write " + shape),
        "size-bare": ("SIZE-02 a size with no reason fails", "**Size**: Large", 1, "write " + shape),
        "size-dash": ("SIZE-02 a size with an empty reason fails", "**Size**: Large - ", 1, "write " + shape),
        "size-template": ("SIZE-02 a size line left as the template fails",
                          "**Size**: [Small / Medium / Large / Complex] - [why]", 1, "write " + shape),
        "size-hole": ("SIZE-02 a reason left as a placeholder fails", "**Size**: Large - [why]", 1, "write " + shape),
        "size-word": ("SIZE-02 a longer word is not a size with a reason", "**Size**: Large-scale", 1, "write " + shape),
        "size-angle": ("SIZE-02 a reason left as <why> fails", "**Size**: Large - <why>", 1, "write " + shape),
        "size-long-dash": ("SIZE-02 a size with a long dash passes", "**Size**: Large \u2014 three parts", 0, "0 error"),
        "size-any-case": ("SIZE-02 a size in any case passes", "**size**: large - three parts", 0, "0 error"),
    }
    head, rest = SPEC.split("## For you\n", 1)
    block, rest = rest.split("## Problem Statement\n", 1)
    block, problem = "## For you\n" + block, "## Problem Statement\n"
    decide = "- **You decide**: nothing.\n"
    filler = lambda n: "word " * n + "\n\n"
    long_reply = '- Q1 replayed delivery: "' + "word " * 1700 + '" - criteria BILL-01'
    blocks = {  # key: (what it shows, old text, new text, exit code, message, fields)
        "fy-none": ("a spec with no For you block fails", block, "", 1, "no `## For you` section", plain),
        "fy-old": ("a spec approved before the block existed still passes", block, "", 0, "0 error(s), 0 warning", dict(plain, approval=approved)),
        "fy-late": ("a For you block that is not first fails", block + problem, problem + "\nLate.\n\n" + block, 1, "not the first section", plain),
        "fy-line": ("a For you block with a line missing fails", decide, "", 1, "no `**You decide**:` line", plain),
        "fy-empty": ("a For you line left empty fails", decide, "- **You decide**:\n", 1, "no `**You decide**:` line", plain),
        "fy-last-empty": ("an empty last line is not filled by the --- below it", "- **Must never happen**: an account stays active after a failed charge.\n",
                          "- **Must never happen**:\n\n---\n", 1, "no `**Must never happen**:` line", plain),
        "fy-hole": ("a For you line left as the template fails", decide, "- **You decide**: [each question]\n", 1, "no `**You decide**:` line", plain),
        "fy-list": ("a For you line with its items under it passes", decide,
                    "- **You decide**:\n  1. Suspend at once, or after a retry? I recommend at once.\n", 0, "0 error(s), 0 warning", plain),
        "fy-long": ("a long For you block warns", decide, "- **You decide**: " + filler(210), 0, "`## For you` is 2", plain),
        "len-over": ("a Medium spec over its length warns", "A failed charge leaves the account active.\n", filler(1500), 0, "over 1500 for Medium", plain),
        "len-large": ("the same length is fine for Large", SIZE + "\n\n" + block + problem,
                      "**Size**: Large - five PRs\n\n" + block + problem + filler(1500), 0, "0 error(s), 0 warning", plain),
        "len-reply": ("the user's own words do not count", "", "", 0, "0 error(s), 0 warning", dict(plain, answers=long_reply)),
    }
    never = "- **Must never happen**: an account stays active after a failed charge.\n"
    asks = dict(plain, confirmed="n", open="replayed delivery - suspend once?")
    blocks.update({
        "fy-hides-n": ("nothing to decide while a question is open fails", "", "", 1, "says nothing under You decide", asks),
        "fy-hides-blocks": ("nothing to decide while a `blocks` question is open fails", "", "", 1, "says nothing under You decide",
                            dict(plain, open="keep old rows? blocks")),
        "fy-asks": ("an open question named in the For you block passes", decide, "- **You decide**: suspend once? I recommend yes.\n", 0, "0 error(s)", asks),
        "fy-hides-harm": ("no harm in the block while Must never has a row fails", never, "- **Must never happen**: none\n", 1,
                          "says nothing under Must never happen", plain),
        "fy-nothing-lost": ("a harm that starts with the word nothing passes", never,
                            "- **Must never happen**: nothing is deleted without a question.\n", 0, "0 error(s), 0 warning", plain),
        "fy-no-quote": ("an approval with no quoted words owes the block", block, "", 1, "no `## For you` section",
                        dict(plain, approval="**Approved**: 2026-01-02 pending\n")),
        "fy-table": ("a table's bars are not words", problem, problem + "\n" + "| - | - |\n" * 600 + "\n", 0, "0 error(s), 0 warning", plain),
    })
    for n, text in enumerate(("TBD", "...", "?", "-", "n/a", "**", "<question>", "[question].", "\n  1. [each question]")):
        blocks[f"fy-blank-{n}"] = (f"{text.strip()!r} is no answer in the For you block", decide, f"- **You decide**: {text}\n", 1,
                                   "no `**You decide**:` line", plain)
    for n, (old, new) in enumerate((("## For you\n", "## For You\n"), ("## For you\n", "## For you:\n"), (decide, "2. **You decide**: nothing.\n"),
                                    (decide, "- **You decide (0)**: nothing.\n"), (decide, "- **You decide:** None\n"))):
        blocks[f"fy-shape-{n}"] = (f"{new.strip()!r} is read", old, new, 0, "0 error(s), 0 warning", plain)
    cases += [(desc, fields, code, msg, key) for key, (desc, _, _, code, msg, fields) in blocks.items()]
    rule = '- Q1 replayed delivery: "Suspend once." - criteria BILL-01\n\n---'
    cases.append(("TEXT-06 the template's --- line after Answers is not read as an answer", dict(plain, answers=rule), 0, "0 error"))
    cases.append(("TEXT-06 an unquoted answer above the --- line still fails",
                  dict(plain, answers="- Q1 replayed delivery: suspend once - criteria BILL-01\n\n---"), 1, "no quoted reply: - Q1"))
    cases += [(desc, plain, code, msg, key) for key, (desc, _, code, msg) in sizes.items()]
    ok = True
    try:
        for desc, fields, want_code, want_msg, *drop in cases:
            text = SPEC.format(**fields)
            MN = "| N1 | An account stays active after a failed charge | BILL-01 |\n"
            EB = "| The provider retries a failed webhook | doc | https://example.com/webhooks#retries |\n"
            edits = {"mn-nocrit": (MN, MN.replace("BILL-01", "always")),
                     "mn-badid": (MN, MN.replace("BILL-01", "BILL-09")),
                     "mn-empty": (MN, ""),
                     "mn-none": (MN, "\nNone - user: \"Nada pode dar errado aqui.\"\n"),
                     "eb-bad": (EB, EB.replace("| doc |", "| pretty sure |")),
                     "eb-assumed": (EB, EB.replace("| doc |", "| assumed |")),
                     "eb-empty": (EB, ""),
                     "eb-none": (EB, "\nNone - no third party is called\n")}
            edits.update({key: (SIZE, line) for key, (_, line, _, _) in sizes.items()})
            edits.update({key: (old, new) for key, (_, old, new, *_) in blocks.items()})
            if drop and drop[0] in edits:
                old, new = edits[drop[0]]
                assert old in text, f"{desc}: the test spec no longer holds what this case edits"
                text = text.replace(old, new, 1)
            elif drop == ["noid"]:
                text = text.replace("**BILL-01** ", "", 1)
            elif drop:
                text = text.replace("## Answers\n", "", 1)
            write_artifact(os.path.join(fdir, "spec.md"), text)
            code, out = run_script("validate_spec.py", FEATURE, "--root", root)
            if code == want_code and want_msg in out:
                print(f"  ok      validate_spec.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  validate_spec.py: {desc} - expected exit={want_code} and {want_msg!r}, got {code}")
                print("          " + out.strip().replace("\n", "\n          "))
        # A spec approved before the size was asked for says its size before the build goes on.
        write_artifact(os.path.join(fdir, "spec.md"),
                       SPEC.format(approval=approved, confirmed="y", open="none", answers=quoted).replace(SIZE, "", 1))
        write_artifact(os.path.join(fdir, "tasks.md"), TASKS.format(approval=approved).replace("BILL-02", "BILL-01"))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root, "--execute")
        if code == 1 and "the spec names no size" in out:
            print("  ok      validate_tasks.py --execute: an approved spec with no size is refused")
        else:
            ok = False
            print(f"  BROKEN  validate_tasks.py --execute: an approved spec with no size - got {code}: {out.strip()[:300]}")
        write_artifact(os.path.join(fdir, "spec.md"),
                       SPEC.format(approval=approved, confirmed="n", open="none", answers=quoted))
        write_artifact(os.path.join(fdir, "tasks.md"), TASKS.format(approval=approved))
        code, out = run_script("validate_tasks.py", FEATURE, "--root", root, "--execute")
        if code == 1 and "never asked" in out:
            print("  ok      validate_tasks.py --execute: an n row left in an approved spec")
        else:
            ok = False
            print(f"  BROKEN  validate_tasks.py --execute: an n row left in an approved spec - got {code}")
            print("          " + out.strip().replace("\n", "\n          "))
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return ok


def run_proofs_tooling():
    """check_proofs.py runs the project's own commands, so it is checked with a fake runner: a
    group runs once, each check reads its line from the group's output, and a line that is not
    there is never a pass."""
    root = tempfile.mkdtemp(prefix="proofs-")
    fdir = os.path.join(root, ".specs", "features", FEATURE)
    os.makedirs(fdir)
    write_artifact(os.path.join(root, "runner.py"), RUNNER)
    r = '"' + sys.executable.replace("\\", "/") + '" runner.py'
    unit = {"unit": f'{r} 0 "PASS billing suspends on a failed charge (3 ms)" "PASS billing keeps a paid account"'}
    cases = [
        ("a group runs once and each check reads its line",
         proofs_md(unit, ["run unit | PASS suspends", "run unit | PASS keeps a paid account"]),
         0, {"C1": "pass", "C2": "pass"}, 1),
        ("a line the group never printed is no test ran",
         proofs_md(unit, ["run unit | PASS renamed test"]), 1, {"C1": "**no test ran**"}, None),
        ("a failed group: its passing line passes, the missing one fails, the group gets a fail row",
         proofs_md({"unit": f'{r} 1 "PASS billing suspends" "FAIL billing keeps a paid account"'},
                   ["run unit | PASS suspends", "run unit | PASS keeps a paid account"]),
         1, {"C1": "pass", "C2": "**fail**", "Run unit": "**fail** - exit 1"}, None),
        ("a proof naming a group no Run line defines",
         proofs_md(unit, ["run unit | PASS suspends", "run e2e | PASS checkout"]),
         1, {"C2": "**no such run**"}, None),
        ("a lone proof is judged by its exit code",
         proofs_md({}, [f"`{r} 0 ok`", f"`{r} 3 boom`"]), 1, {"C1": "pass", "C2": "**fail**"}, None),
        ("a lone proof two checks name runs once",
         proofs_md({}, [f"`{r} 0 ok`", f"`{r} 0 ok`"]), 0, {"C1": "pass", "C2": "pass"}, 1),
        ("a coloured line still matches",
         proofs_md({"unit": f'{r} 0 "{{esc}}[32mPASS{{esc}}[0m billing suspends"'}, ["run unit | PASS billing suspends"]),
         0, {"C1": "pass"}, None),
        ("the expected words must come in order",
         proofs_md(unit, ["run unit | PASS suspends charge", "run unit | charge suspends PASS"]),
         1, {"C1": "pass", "C2": "**no test ran**"}, None),
        ("a POSIX shell proof runs as written, on Windows through Git Bash",
         proofs_md({}, ["`printf a | tr a b | grep -q b`"]), 0, {"C1": "pass"}, None),
        ("a command that fails before a pipe fails the proof (pipefail)",
         proofs_md({}, [f"`{r} 3 boom | cat`"]), 1, {"C1": "**fail**"}, None),
        ("a failing build command is a fail row",
         proofs_md(unit, ["run unit | PASS suspends"], build=f'`{r} 2 "error: 2 offenses"`'),
         1, {"C1": "pass", "Build": "**fail** - error: 2 offenses"}, None),
        ("an old checks.md with a Mutations line still runs",
         proofs_md(unit, ["run unit | PASS suspends"], head="Mutations: 3\n"), 0, {"C1": "pass"}, None),
    ]
    ok = True
    try:
        for desc, checks, want_code, want_rows, want_runs in cases:
            write_artifact(os.path.join(fdir, "checks.md"), checks)
            log = os.path.join(root, "ran.log")
            if os.path.exists(log):
                os.remove(log)
            code, out = run_script("check_proofs.py", FEATURE, "--root", root)
            written = read_artifact(os.path.join(fdir, "proofs.md"))
            rows = result_rows(written)
            runs = len(read_artifact(log).splitlines())
            if (code == want_code and all(rows.get(k, "").startswith(v) for k, v in want_rows.items())
                    and (want_runs is None or runs == want_runs) and "## Output" in written):
                print(f"  ok      check_proofs.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  check_proofs.py: {desc} - expected exit={want_code}, rows {want_rows}"
                      f"{'' if want_runs is None else f', {want_runs} run(s)'}; got exit={code}, {runs} run(s)")
                print("          " + (out + written).strip().replace("\n", "\n          "))
        # With no bash, a pipe is refused - its exit code would be the last command's - and the rest runs.
        if HERE not in sys.path:
            sys.path.insert(0, HERE)
        spec = importlib.util.spec_from_file_location("check_proofs", os.path.join(HERE, "check_proofs.py"))
        cp = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(cp)
        piped = cp.run(root, f"{r} 3 boom | {r} 0 ok", None)
        quoted = cp.run(root, f'{r} 0 "a|b"', None)
        if piped[0] != 0 and "refused" in piped[1] and quoted[0] == 0:
            print("  ok      check_proofs.py: with no bash a pipe is refused, a quoted | runs")
        else:
            ok = False
            print(f"  BROKEN  check_proofs.py: with no bash - got piped={piped}, quoted={quoted}")
        spec_of = lambda ids: ("# Billing Specification\n\n## User Stories\n\n**Acceptance Criteria**:\n\n"
                               + "".join(f"{n}. **{i}** WHEN x THEN the system SHALL y\n" for n, i in enumerate(ids, 1)))
        lone_check = f"\n## Checks\n\n**C1** - the picture of the paid state (BILL-02)\nProof: `{r} 0 ok`\n"
        req_cases = [
            ("a requirement a passing test names passes; one no test names fails",
             ["BILL-01", "BILL-02"], {"unit": f'{r} 0 "PASS BILL-01 suspends on a failed charge"'}, "",
             1, {"BILL-01": "pass", "BILL-02": "**no test names it**"}),
            ("a requirement named only on a skipped line fails",
             ["BILL-01"], {"unit": f'{r} 0 "SKIPPED BILL-01 suspends" "PASS billing keeps a paid account"'}, "",
             1, {"BILL-01": "**no test names it**"}),
            ("BILL-1 is not BILL-10",
             ["BILL-1"], {"unit": f'{r} 0 "PASS BILL-10 suspends"'}, "", 1, {"BILL-1": "**no test names it**"}),
            ("a requirement named only in a red run fails",
             ["BILL-01"], {"unit": f'{r} 1 "FAIL BILL-01 suspends"'}, "", 1, {"BILL-01": "**fail** - its run is red"}),
            ("a check that names a requirement covers it",
             ["BILL-01", "BILL-02"], {"unit": f'{r} 0 "PASS BILL-01 suspends"'}, lone_check,
             0, {"BILL-01": "pass", "BILL-02": "pass", "C1": "pass"}),
        ]
        for desc, ids, runs_, extra, want_code, want_rows in req_cases:
            write_artifact(os.path.join(fdir, "spec.md"), spec_of(ids))
            body = "# Billing tasks\n\nBuild: none - fixture\n" + "".join(f"Run {n}: `{c}`\n" for n, c in runs_.items()) + extra
            write_artifact(os.path.join(fdir, "checks.md"), body)
            code, out = run_script("check_proofs.py", FEATURE, "--root", root)
            rows = result_rows(read_artifact(os.path.join(fdir, "proofs.md")))
            if code == want_code and all(rows.get(k, "").startswith(v) for k, v in want_rows.items()):
                print(f"  ok      check_proofs.py: {desc}")
            else:
                ok = False
                print(f"  BROKEN  check_proofs.py: {desc} - expected exit={want_code}, rows {want_rows}; got exit={code}, {rows}")
        # A screen row that diverges passes only when it quotes the user accepting what differs.
        os.makedirs(os.path.join(fdir, "captures"), exist_ok=True)
        for n in ("a", "b"):
            write_artifact(os.path.join(fdir, "captures", f"{n}.running.png"), "png")
        write_artifact(os.path.join(fdir, "screens.md"),
                       "# Billing screens\n\n**Round**: 2\n\n| Screen | Compared with | Verdict | Finding |\n| --- | --- | --- | --- |\n"
                       '| `captures/a.running.png` | a.png | diverges | button left-aligned - user: "aceito como está" |\n'
                       "| `captures/b.running.png` | b.png | diverges | nav wraps |\n")
        write_artifact(os.path.join(fdir, "checks.md"), "# Billing tasks\n\nBuild: none - fixture\n\n## Checks\n\n"
                       "**C1** - the picture a\nProof: browser captures/a.running.png\n\n"
                       "**C2** - the picture b\nProof: browser captures/b.running.png\n")
        code, out = run_script("check_proofs.py", FEATURE, "--root", root)
        rows = result_rows(read_artifact(os.path.join(fdir, "proofs.md")))
        if code == 1 and rows.get("C1", "").startswith("pass") and not rows.get("C2", "").startswith("pass"):
            print("  ok      check_proofs.py: a diverging screen the user accepted passes; one nobody accepted fails")
        else:
            ok = False
            print(f"  BROKEN  check_proofs.py: a screen the user accepted - got exit={code}, {rows}")
        os.remove(os.path.join(fdir, "spec.md"))
        code, out = run_script("check_proofs.py", FEATURE, "--root", root, "--mutations", "spec.json")
        if code == 2:
            print("  ok      check_proofs.py: --mutations is gone and exits 2")
        else:
            ok = False
            print(f"  BROKEN  check_proofs.py: --mutations - expected exit=2, got {code}: {out.strip()[:200]}")
    finally:
        shutil.rmtree(root, ignore_errors=True)
    return ok


def main(argv=None):
    for stream in (sys.stdout, sys.stderr):  # Windows writes a pipe in the ANSI code page
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8", errors="replace")
    verbose = "-v" in (argv or sys.argv[1:])
    before = bytecode()
    if not os.path.isdir(FIXTURES):
        print(f"selftest: fixtures directory missing: {FIXTURES}", file=sys.stderr)
        return 1

    base = scaffold()
    print("baseline - a clean artifact set must pass every gate")
    baseline_ok = True
    for validator in [v for v in ("validate_plan", "validate_checks", "validate_verification") if shipped(v)]:
        code, out = run(validator, base)
        if code != 0:
            baseline_ok = False
            print(f"  BROKEN  {validator} exit={code}")
            print("          " + out.strip().replace("\n", "\n          "))
        else:
            print(f"  ok      {validator}")
    shutil.rmtree(base)

    print("\ngate mutants - every mutant must be killed")
    killed = survived = 0
    for validator, artifact, desc, mutate, want_code, want_msg in CASES:
        if not shipped(validator):
            continue
        root = scaffold()
        path = os.path.join(root, ".specs", "features", FEATURE, artifact)
        with open(path, encoding="utf-8") as f:
            original = f.read()
        mutated = mutate(original)
        if mutated == original:
            survived += 1
            print(f"  VACUOUS {validator}: {desc} - the mutation did not apply, so the case proves nothing")
            shutil.rmtree(root)
            continue
        with open(path, "w", encoding="utf-8") as f:
            f.write(mutated)
        code, out = run(validator, root)
        if code == want_code and want_msg in out:
            killed += 1
            if verbose:
                print(f"  killed  {validator}: {desc}")
        else:
            survived += 1
            print(f"  SURVIVED {validator}: {desc}")
            print(f"           expected exit={want_code} and {want_msg!r}, got exit={code}")
            print("           " + out.strip().replace("\n", "\n           "))
        shutil.rmtree(root)

    for validator, desc, edits, want_code, want_msg in MULTI_CASES:
        if not shipped(validator):
            continue
        root = scaffold()
        applied = True
        for artifact, edit in edits.items():
            path = os.path.join(root, ".specs", "features", FEATURE, artifact)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            original = read_artifact(path)
            mutated = edit(original)
            if mutated == original:
                applied = False
            write_artifact(path, mutated)
        if not applied:
            survived += 1
            print(f"  VACUOUS {validator}: {desc} - an edit did not apply, so the case proves nothing")
            shutil.rmtree(root)
            continue
        code, out = run(validator, root)
        if code == want_code and want_msg in out:
            killed += 1
            if verbose:
                print(f"  killed  {validator}: {desc}")
        else:
            survived += 1
            print(f"  SURVIVED {validator}: {desc}")
            print(f"           expected exit={want_code} and {want_msg!r}, got exit={code}")
            print("           " + out.strip().replace("\n", "\n           "))
        shutil.rmtree(root)

    if not verbose and survived == 0:
        print(f"  all {killed} killed (-v to list them)")

    print("\nnegative controls - a gate must not fire where nothing is owed")
    controls_ok = True
    for validator, desc, edits, *absent in NEGATIVE_CONTROLS:
        if not shipped(validator):
            continue
        root = scaffold()
        for artifact, edit in edits.items():
            path = os.path.join(root, ".specs", "features", FEATURE, artifact)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            original = read_artifact(path)
            mutated = edit(original)
            if mutated == original:
                controls_ok = False
                print(f"  VACUOUS {validator}: {desc} - the edit to {artifact} did not apply")
            write_artifact(path, mutated)
        code, out = run(validator, root)
        if code == 0 and not any(a in out for a in absent):
            print(f"  ok      {validator}: {desc}")
        else:
            controls_ok = False
            print(f"  FIRED   {validator}: {desc} - expected exit=0 with no {absent!r}, got {code}")
            print("          " + out.strip().replace("\n", "\n          "))
        shutil.rmtree(root)

    tooling = [run_tooling()]
    if shipped("validate_verification"):
        tooling.append(run_proof_reuse())
    if shipped("check_proofs"):
        tooling.append(run_proofs_tooling())
    if shipped("validate_spec"):
        tooling.append(run_spec_tooling())
    if shipped("validate_verification"):
        tooling.append(run_verifier_history())
    tooling.append(bytecode() == before)
    print("  ok      selftest.py: SELF-02 this run leaves no __pycache__ in the skill folder" if tooling[-1] else
          "  BROKEN  selftest.py: SELF-02 this run left bytecode in the skill folder")
    tooling_ok = all(tooling)

    print("\nskipped - cases for scripts other skills ship")
    report_skipped(CASES + MULTI_CASES + NEGATIVE_CONTROLS + TOOLING)

    print(f"\nselftest: {killed} killed, {survived} survived, "
          f"controls {'ok' if controls_ok else 'BROKEN'}, "
          f"tooling {'ok' if tooling_ok else 'BROKEN'}, "
          f"baseline {'clean' if baseline_ok else 'BROKEN'}")
    return 0 if (survived == 0 and baseline_ok and controls_ok and tooling_ok) else 1


if __name__ == "__main__":
    raise SystemExit(main())
