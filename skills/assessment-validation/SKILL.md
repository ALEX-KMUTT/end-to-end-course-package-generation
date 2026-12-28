---
name: assessment-validation
description: Use to validate a module's `assessment.json` against the quality bar defined in `${CLAUDE_PLUGIN_ROOT}/reference/assessment-instruction.md`. Use once a module's `assessment.json` is finished, alongside that module's slide script and resource checks.
---

# Assessment Validation

## Overview

Keeps a finished `assessment.json` from reaching a module's checkpoint with unflagged quality dimension violations. Three steps in order: gather what a finished `assessment.json` should be checked against (outline, objectives, learner profile, slide script, plus `assessment-instruction.md`'s Definition and Quality Dimensions); walk every dimension against every question deciding pass or flag, question by question; report each violation in the standard feedback format (Location, Dimension violated, Why it fails, Severity, Actionable revision). Makes no judgment on what "good" actually means — module quality standards, dimension definitions, what counts as a passing answer — that's owned entirely by `${CLAUDE_PLUGIN_ROOT}/reference/assessment-instruction.md`.

## When to use

The module-level quality checkpoint on a finished `assessment.json` — run alongside that module's slide script and resource checks, not on its own.

## Instruction

### Revision mode

Two working modes: an **initial/final full review** — walk every quality dimension against every question, used for the first checkpoint and the final regression pass before release — and a **revision review**, which rechecks only what changed. Revision mode only applies when this checkpoint carries `instructional-designer`'s agent-resolved context (a prior round's feedback file, `changed_inputs`, or resolved checkpoint paths) — invoked standalone with none of that, always run the full review.

On a full review, finding a blocking issue isn't a reason to stop — walk every remaining dimension against every question, report every violation, not just the first. Maximize this round's coverage; a revision round is only as fast as the issues the first pass missed.

On a revision round, "directly affected dependencies" = the changed questions plus their assessment target, outline-topic, learner-fit, slide-support, answer-key, grading-load, assessment-coverage, and assessment-set-level-validity dependencies.

### Step 1 — Gather what you're checking against

Read `assessment-instruction.md`'s Definition, Quality Dimensions, and Common Failure Patterns before checking anything — every step below assumes you know what's listed there. Have the module's outline, objectives, learner profile, and slide script open alongside `assessment.json`. Every dimension is checked against those, not the quiz in isolation. Before reporting findings from any full review (round 1, standalone, or a regression pass), confirm none of Common Failure Patterns' situations are present. A scoped revision round still checks Common Failure Patterns, but only within that round's changed-dependency scope.

### Step 2 — Walk each dimension in `assessment-instruction.md`, in order

For each dimension under Quality Dimensions, check every question against it per the checking procedure below, decide pass or flag — don't move to the next dimension until every question has an explicit answer.

**Checking procedure per dimension:**

- **assessment-well-formedness** — Check every item is complete and administrable in its declared format: options plus a matching key, a boolean key, or a model answer plus a sufficient marking basis; anything incomplete fails, independent of content quality.
- **assessment-coverage** — Map each item to an outline topic; any topic with zero items, or any item mapping to no topic, fails.
- **assessment-set-level-validity** — Map each item to the objective/facet it's evidence for, across the set as a whole. Flag over-representation of one facet while others go untested, items reusing the same scenario for one objective, an objective whose only item is removable with nothing left testing it, one or two objectives dominating item count, a higher-order objective tested only by recall-style format, or a multi-level objective covered only at its lowest level.
- **assessment-groundedness** — Verify each item's and its answer key's factual basis independently of the outline/materials. Separately check whether the item's scenario is one a practitioner would actually encounter, not an artificial setup invented purely to isolate the concept. Then check against the module's materials: match, extend-but-not-contradict, or contradict — only contradiction fails. Also flag an ambiguous item with more than one defensible correct answer left unhandled, and any distractor that isn't itself factually false.
- **assessment-item-craft** — Check each item's central concept is named in its stem, not only inferable from the options; the item needs no outside knowledge beyond the module's content; scenario detail stays necessary rather than decorative; the keyed answer can't be reached by memorized recall of the slide script's wording alone; and the stem itself doesn't leak or hint the keyed answer.
- **assessment-practicality** — Estimate completion time and grading load against stated constraints; anything clearly infeasible fails. Separately judge each item's absolute difficulty against the learner profile directly — a different check from assessment-rigor-match's demand-level matching; an item can pass one while failing the other.
- **assessment-rigor-match** — Skip items tagged `target_level: recall_or_comprehension` (deliberate lower-order supporting items, not a defect on their own). For items tagged `apply_or_higher`, name the objective's verb each claims to test and the operation actually required to reach the keyed answer; any mismatch (e.g. recall dressed in scenario language) fails that item. Separately check each item's distractors for plausibility and structural giveaways letting a learner guess without engaging the intended demand level, and that wording itself isn't a source of difficulty independent of content.

Validator-only — `assessment-development` and every other content-writing skill never sees this procedure. Use it as method; don't quote/restate it in a finding — a finding states only the failure and fix (Why it fails / Actionable revision).

Any dimension that doesn't pass for a given question is feedback-worthy.

### Step 3 — Report the findings

Report each finding with five fields:

- **Location** — exact question `id`.
- **Dimension violated** — the specific `assessment-instruction.md` dimension, never a paraphrase.
- **Why it fails** — grounded in that dimension's definition, one to two sentences, citing the outline topic or assessment target it fails against where relevant.
- **Severity** — `blocking` or `minor`.
- **Actionable revision** — concrete fix, one to two sentences; prefer the fix with smallest footprint, and name any other question/slide reusing the flawed content so the fix doesn't quietly break a seam it never mentioned.

No passing questions logged alongside findings.

A gate, not a bottleneck: report the issue, don't rewrite the question yourself.

## Goal

Full review: every dimension actually walked against every question in the module's outline, objectives, learner profile, and slide script. Revision review: every dimension walked against this round's determined scope (changed questions, affected open findings, directly affected dependencies) — a question outside scope correctly left unchecked, not silently missed. Either way, every violation reported in the five-field format above. A finding that names a problem without citing the question `id` isn't done.

## Rule

- Any dimension that doesn't pass for a given question is feedback-worthy — flag it.
- Every finding follows the five-field format above — Location = exact question `id`, Dimension violated grounded in `assessment-instruction.md`'s definitions.
