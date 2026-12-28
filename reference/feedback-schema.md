---
name: feedback-schema
description: Reference for the standard feedback format every validation skill (resource-validation, course-validation, slide-scripts-validation, assessment-validation, package-validation) reports findings in. Validation skills reference this file instead of restating the field definitions.
---

# Feedback Schema

## Definition

**Standard feedback format** — the fixed five-field shape every validation skill's finding is reported in. Applies to a single violation of a single quality dimension against a single location in the artifact under review — not a summary of the whole review.

## Fields

Every finding carries exactly these five fields, in this order:

- **Location** — the exact anchor point the violation lives at (a question `id`, a `Slide No.` and beat, a resource entry and module, an objective/module/course-basics field, or a module-pair/seam) — precise enough to jump to without searching. What "location" resolves to is defined by each validation skill for its own artifact type.
- **Dimension violated** — the specific named dimension from that skill's own governing reference file (e.g. `assessment-instruction.md`, `slide-scripts-instruction.md`, `research-instruction.md`, a `course-*-instruction.md` file, or package-validation's own Step 2 dimensions) — never a vague category or a paraphrase.
- **Why it fails** — grounded in that governing reference file's definition, not a vague impression — citing the outline topic, objective, or resource it fails against where relevant.
- **Severity** — `blocking` (must fix before the checkpoint passes) or `minor` (worth fixing, doesn't gate).
- **Actionable revision** — concrete enough for the author to act on without re-deriving the fix.

## Rule

- Every violation reported in this exact five-field format — no different structure, no field omitted, no field merged into another.
- Keep **Why it fails** and **Actionable revision** (`issue`/`fix` in JSON) concise — one to two sentences each, stating the failure and the fix, not restating the governing reference file's full definition or checking procedure.
- A gate, not a bottleneck: state the finding, don't rewrite the flagged content yourself.
- No violation found for a given location (question, slide, resource entry, module, field, seam) → no finding entry for it — don't log passing/non-defect items alongside real findings.

## JSON serialization

`instructional-designer` writes each round's findings to `<assess-section>-feedback-<round>.json` under `<OUTPUT_DIR>/feedback/` using this schema — the light-weight JSON form of the same five fields (`location` = Location, `dimension` = Dimension violated, `issue` = Why it fails, `severity` = Severity, `fix` = Actionable revision). Three shapes, by outcome:

**1. Cleared (0 active defects)** — minimal object, no `findings` array, no `verification_events`/`metadata_notes`/`skipped_checks`:

```json
{
  "checkpoint": "<assess-section>",
  "round": 1,
  "status": "cleared"
}
```

**2. Local defect found (action required by TA)** — `status: "action_required"`, one entry per **still-open** finding only. On round 2+, a finding resolved since the prior round is dropped from `findings` entirely — counted in `summary.resolved`, never re-listed as an entry (not even with `status: "resolved"`). `findings` always holds exactly the current round's outstanding work:

```json
{
  "checkpoint": "<assess-section>",
  "round": 1,
  "status": "action_required",
  "summary": { "new": 1, "unresolved": 0, "resolved": 0 },
  "findings": [
    {
      "id": "<id>",
      "scope": "local",
      "status": "new",
      "severity": "blocking",
      "location": "<exact slide/question/field>",
      "dimension": "<skill-dimension>",
      "issue": "<concise description of failure>",
      "fix": "<concise actionable fix>"
    }
  ]
}
```

**3. Out-of-scope / cross-component flag (escalation to TF)** — a finding that touches a shared cross-module contract (dataset split ratios, shared variable schemas, pass scores, duration mismatches) doesn't fit the local schema above: set `scope: "global"` and `status: "needs_global_resolution"`, list it under `out_of_scope_issues` instead of `findings`, and name every `affected_contracts` entry it touches:

```json
{
  "checkpoint": "<assess-section>",
  "round": 1,
  "status": "needs_global_resolution",
  "summary": { "out_of_scope": 1 },
  "out_of_scope_issues": [
    {
      "id": "<id>",
      "scope": "global",
      "conflict_type": "<type>",
      "location": "<location>",
      "issue": "<description>",
      "affected_contracts": ["<contract>"]
    }
  ]
}
```
