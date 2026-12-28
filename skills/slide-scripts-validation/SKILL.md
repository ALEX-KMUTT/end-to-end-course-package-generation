---
name: slide-scripts-validation
description: Use to validate a module's `slide-script.json` against the quality bar defined in `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md`. Use once a module's `slide-script.json` is finished, alongside that module's assessment and resource checks.
---

# Slide Scripts Validation

## Overview

Catches a finished module's slide script before it reaches learners, so no gap in alignment, groundedness, or pacing survives to delivery. Three steps in order: gather what a finished `slide-script.json` must be checked against (outline, resources, learner profile, stated duration, instructor style, and `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md`'s Definition and Quality Dimensions); walk every dimension against every slide in order — including Practicality's per-beat judgment of whether each narration beat's content plausibly fits its own `[~Ns]` marker — flagging whatever doesn't pass; report every flagged finding in the standard feedback format (Location, Dimension violated, Why it fails, Severity, Actionable revision). Makes no judgment on what "good" means (that standard lives in `slide-scripts-instruction.md`), never rewrites the flagged script itself, and never validates the module's resources, assessment, or course-level components — those route to resource-validation, assessment-validation, and course-validation.

## When to use

The module-level quality checkpoint on a finished `slide-script.json` — run alongside that module's assessment and resource checks, not on its own.

## Instruction

### Revision mode

Two working modes: **initial/final full review** — walk every quality dimension against every slide and beat, used for the first checkpoint and the final regression pass before release — and **revision review**, which rechecks only what changed. Revision mode only applies when this checkpoint carries `instructional-designer`'s agent-resolved context (a prior round's feedback file, `changed_inputs`, or resolved checkpoint paths) — invoked standalone with none of that, always run the full review.

On a full review, finding a blocking issue isn't a reason to stop — walk every remaining dimension against every slide/beat, report every violation, not just the first. Maximize this round's coverage; a revision round is only as fast as the issues the first pass missed.

On a revision round, "directly affected dependencies" = changed slides/beats plus outline-alignment, resource-grounding, learner-fit, sequencing, transition, timing, demo-variable, and assessment-support dependencies. Recheck module-level pacing totals only when a timing marker, slide order, or beat count changed.

### Step 1 — Gather what you're checking against

Read `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md`'s Definition, Quality Dimensions, and Common Failure Patterns before walking any slide; have the module's outline, resources, learner profile, stated duration, and any instructor `style` preference open alongside `slide-script.json`. Every dimension is checked against those, not the script in isolation. Before reporting findings from any full review (round 1, standalone, or a regression pass), confirm none of Common Failure Patterns' situations are present in the script. A scoped revision round still checks Common Failure Patterns, but only within that round's changed-dependency scope.

### Step 2 — Walk each dimension in `slide-scripts-instruction.md`, in order

For each dimension under Quality Dimensions, check every slide record against it, decide pass or flag — don't move to the next dimension until every slide has an explicit answer.

For Practicality specifically, walk every beat in every slide's narration and judge whether its content could plausibly be delivered in the time its `[~Ns]` marker claims, for this learner profile — a `[~10s]` beat walking through three formulas fails this regardless of the slide's or module's overall length.

**Checking procedure per dimension:**

- **materials-cognitive-load** — Check narration paraphrases on-slide text rather than reciting it, and adds something genuinely new when covering the same point (a reason, example, consequence, or worked step, not a synonym swap); for code/table/diagram slides, confirm narration interprets the content rather than reading it aloud. Flag any reasoning that relies on a term's meaning before that term's own defining slide, and any acronym used before its full form is introduced.
- **materials-groundedness** — Verify each substantive factual claim against its cited source or a targeted search; a well-cited falsehood still fails. Separately confirm the treatment is benchmarked against at least one comparable existing resource, and check each underlying source's currency, credibility, accessibility, and specific relevance to the claim it supports.
- **materials-practicality** — Check each beat's `[~Ns]` marker against how much content it packs, sum the whole module's time against the stated duration and its ±30% tolerance. Compute each beat's words-per-minute and flag anything outside roughly 90–180 wpm. Separately read the script as if delivered with no live instructor commentary, judge whether an attentive learner at the stated profile could reach the objective from the script alone — including whether every assigned task gets a complete model answer in the narration, and whether every value a learner needs for an assigned activity is stated in the narration rather than only shown in a visual. As part of that self-sufficiency read, list every variable name any demo/activity code uses and trace each back to the specific earlier line/slide constructing it — flag any variable used before it's ever defined in the module, and any demo code visibly contradicting a rule the module states elsewhere (e.g. building X/y from the full, unsplit data right after/before teaching not to).
- **materials-engagement** — Read the script as the target learner would; flag any stretch reading as purely mechanical fact-listing with no relevance hook for this audience. When one example threads across many slides, flag it only if each reappearance just recomputes the same thing with nothing new — not for spanning many slides by itself. Separately check that consecutive slides differ in actual instructional action (not just `Slide Type` label), that the module includes at least one worked-example move and one check-for-understanding move, that the opening slide names a concrete topic-specific hook and states the end capability, and that generative prompts recur through the module and demand an active response rather than a rhetorical question.
- **materials-explanation-quality** — Check multi-step/procedure/code slides explain *why* each step works or leads to the next, not just narrate or list actions; a definition slide's script adds causal mechanism beyond the definition. Flag a named misconception left unexplained (labeled wrong with no reasoning), and a misconception-prone topic where the script never states the specific wrong belief before correcting it. Confirm a worked example shows intermediate reasoning steps and lands before any independent-practice or assessment prompt on that same procedure.

Validator-only — `slide-scripts-development` and every other content-writing skill never sees this procedure. Use it as method; don't quote/restate it in a finding — a finding states only the failure and fix (Why it fails / Actionable revision).

Any dimension that doesn't pass for a given slide is feedback-worthy.

### Step 3 — Report the findings

Report each finding with five fields:

- **Location** — exact `Slide No.` (and specific beat, for a per-beat pacing flag).
- **Dimension violated** — the specific `slide-scripts-instruction.md` dimension, never a paraphrase.
- **Why it fails** — grounded in that dimension's definition, one to two sentences, citing the outline topic or resource it fails against where relevant.
- **Severity** — `blocking` or `minor`.
- **Actionable revision** — concrete enough to act on without re-deriving the fix (e.g. "extend the beat to `[~45s]`," not "pacing feels off"); prefer the fix with smallest footprint, and name any other slide/beat reusing the flawed content or timing budget so the fix doesn't quietly break a seam it never mentioned.

No passing slides logged alongside findings.

A gate, not a bottleneck: report the issue, don't rewrite the script yourself.

## Goal

Every dimension in `slide-scripts-instruction.md`'s Quality Dimensions walked against every slide — including the per-beat Practicality pacing judgment — every violation reported in the five-field format above. A finding that names a problem without citing the exact `Slide No.` isn't done.

### Verification

- Full review: every slide compared against Quality Dimensions in Step 2 — not skipped because it "looked fine." Revision review: every slide/beat within this round's scope compared the same way — a slide outside scope correctly left unchecked, not silently missed.
- Every beat's narration within scope checked against its own `[~Ns]` marker for content-to-time plausibility; module-level pacing totals rechecked only when a duration input changed, per Revision mode.
- Every finding cites the exact `Slide No.` (and beat, where relevant), the specific dimension violated, and the `slide-scripts-instruction.md` definition it's grounded in — following the standard feedback format, ready for the author to act on without re-deriving the fix.

## Example Case/Situation

Continuing the Excel course example: module 2 ("สูตรที่ใช้บ่อยในงานธุรกิจ"), 45-minute stated duration, six slides. Slide 4 teaches when to use SUMIF over SUM, sequenced against outline topic 5 ("เมื่อไหร่ควรใช้ SUMIF"), grounded in a vetted internal Excel tutorial; learner profile: office staff, basic Excel literacy, no formula background.

1. **Step 1** — pull module 2's outline (topic 5), resource list (vetted tutorial), learner profile, instructor style preference (visual, example-driven), stated duration (45 min), alongside all six slides.
2. **Step 2** — walk the three dimensions against slide 4: **materials-groundedness** pass (formula and claim trace to the vetted tutorial); **materials-practicality** — slide sums to 75s across beats (15+20+30+10), proportionate to its share of the module, but its `[~30s] Walk the formula` beat covers syntax + argument meaning + a common off-by-one mistake — more than a no-formula-background learner absorbs in 30s → flag; **materials-engagement** pass (SUMIF-vs-SUM framing tied to a payroll-style example relevant to office-staff learners).
3. **Step 3** — reported: **Location** — Module 2, Slide No. 4, `[~30s] Walk the formula` beat; **Dimension violated** — materials-practicality (beat pacing); **Why it fails** — the beat packs three distinct ideas into 30 seconds for a no-formula-background profile; **Severity** — minor; **Actionable revision** — extend the beat to `[~45s]` and rebalance the module's other beats to stay within the 45-minute total, or split the common-mistake point into its own `[~15s]` beat.

## Rule

- Any dimension that doesn't pass for a given slide is feedback-worthy — flag it. Every finding follows the five-field format above — Location = exact `Slide No.` (and beat, where relevant), Dimension violated grounded in `slide-scripts-instruction.md`'s definitions.
- Never validate module resources, assessment, or course-level components here — route to resource-validation, assessment-validation, course-validation respectively.
- Report findings back; never rewrite the flagged content yourself.
