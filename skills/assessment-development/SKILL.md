---
name: assessment-development
description: Use when writing a module's quiz — the questions in `assessment.json` that measure whether a learner achieved that module's slice of the course's learning objective(s). Consult before drafting any assessment, even a quick quiz — drafting from memory is the most common reason materials get sent back for revision.
---

# Assessment Development

## Overview

Produces a quiz that genuinely proves whether a learner achieved the module's slice of the course objective(s), not a set of questions that merely look like a quiz. Four steps in order: gather what the quiz must measure (module outline, objective, learner profile, instructor/institutional constraint), derive this module's assessment targets and map coverage against that outline before drafting anything, write each question to `assessment_schema.json`'s field-by-field contract, set `pass_score` deliberately rather than by habit. Makes no judgment on what makes a question *good* — that standard (and the checklist validating a finished file) is defined in `${CLAUDE_PLUGIN_ROOT}/reference/assessment-instruction.md`, whose dimensions (Traceability, Coverage, Appropriateness, Passing Bar) govern each step.

## When to use

Designing a module's quiz — questions measuring whether a learner achieved that module's slice of the course's objective(s). Consult this and the reference standard before writing any assessment, even a quick five-question quiz. Drafting from memory instead of tracing questions to the outline and objectives is the single most common reason materials get sent back for revision.

## Instruction

### Step 1 — Gather what the quiz must measure

Read `${CLAUDE_PLUGIN_ROOT}/reference/assessment-instruction.md` first if you haven't — every step below assumes you know its dimensions (Traceability, Coverage, Appropriateness, Passing Bar). Gather:

- The module's outline.
- The specific course objective(s) it serves.
- The module's slide script, if already written — what was actually taught, as opposed to what was planned.
- The learner profile.
- Any instructor `assessment_focus` or `style` preference.
- Any `institutional_requirement` constraint (e.g. a confidentiality rule can rule out real customer data in a scenario question).

Any of these missing, or only gesturing at "see elsewhere" → module isn't ready for this step — don't guess at scope, that's how a quiz ends up not matching what was actually taught.

**Mid-pipeline** (brief naming what's already settled, something still missing) → scope wasn't actually finished for this module — flag it back rather than guessing.

**Standalone** (no such brief) → stop, report:

- **What's missing** — outline, objective, learner profile, or resources.
- **Why it's needed** — every question traces to what the module actually taught and to a specific assessment target derived from its objective; without this there's nothing to write against.
- **Options**: ask for the missing piece directly, or run `course-design` first to produce a properly scoped outline/resources to write against.

### Step 2 — Derive this module's assessment targets, then map coverage

Objectives are stated at course level, so a module serves a slice of one rather than all of it. Before mapping anything, break the objective(s) this module serves into the specific checkable actions *this module's content* actually teaches toward — its assessment targets. This is the same operationalizing move `learner-analysis` makes when it writes an objective, applied one level down against a single module's outline and slide script.

- One target per checkable action, worded so a question could be written straight against it. If you can't picture the question, the target is still too vague.
- Carry the objective's own verb into the target's wording — don't paraphrase it into a weaker one (rigor-match bar in `assessment-instruction.md`).
- Targets come from what the module actually teaches, not from the whole objective — an objective spanning three modules yields different targets in each.
- Assessment targets are working material for this step and the coverage map below. They are not written to `course_information.md` or to `assessment.json`, and nothing downstream reads them.

**Design each target's demand level now, before drafting questions:**

- **Cognitive-operation match:** decide the actual action a question must require to reach the keyed answer, and make it the same operation as the target's verb — not a lower substitute dressed in scenario language (target "diagnose" isn't satisfied by an item that only needs recognizing the mistake's name). Plan this per target, not as an afterthought once the item's written.
- **Recall-shortcut proofing:** for any target above recall/comprehension (apply, analyze, or higher), plan the question so it can't be reached by memorized recall of a specific slide-script line/example verbatim, without applying the target skill. If a straight recall shortcut would reliably land on the keyed answer, the question isn't testing this target — design a new instance or reasoning step around the underlying fact/principle instead.
- **Tag each target's level:** mark every assessment target `recall_or_comprehension` or `apply_or_higher` right here, before drafting its questions. Carry this tag onto every question written against it as `target_level` in Step 3 — it's what scopes the demand-level checks at review time.
- **Recall items get their own target, never a borrowed one:** a procedural, logistics, or meta-framing fact (e.g. the order of a framework's steps, a share-back format, what a module's closing message said) is legitimate as its own `recall_or_comprehension` target with its own question(s). It must never be folded into an `apply_or_higher` target's coverage count — don't let a step-order or logistics question stand in as one of the two-plus questions a higher-order target needs. And if a question meant as evidence for an `apply_or_higher` target turns out to only require recall, that's not a lower-tier item to relabel down — it's a design failure at that target; fix the question against Recall-shortcut proofing above, don't retag it to dodge the check.

Then list the module outline's topics. Plan which topic(s) each question targets and which assessment target each is evidence for — a coverage map, not the questions themselves. Plan at least two questions per outline topic AND at least two questions per assessment target — a topic meeting its quota can still leave a target thin if its questions split across different targets, so check both counts, not just the topic one.

This map is what Coverage and Traceability get checked against later. A topic or assessment target with fewer than two planned questions, or a question with no named assessment target, is a gap to close now, not at review time.

**Per-target removal check:** each assessment target needs 2+ questions surviving removal of any one — a target resting on a single question is a gap, even if its topic's quota is already met by other-target questions. Add another before Step 3.

**Difficulty spread:** tag each planned question easy/medium/challenge, spread all three across the set — don't cluster on one level.

**Question count:** at minimum two questions per outline topic, then size the total to the map's matters-topic count, round to the nearest of 5, 10, 15, 20 (avoid 11, 13, 17) — divisible by 5 keeps each question worth a clean percentage, so `pass_score` lands on a proper cutoff instead of a repeating-decimal point count.

**Units:** `pass_score` is always a percentage (0-100), never a raw point total — even when `questions[].score` values aren't uniform.

### Step 3 — Write each question against `assessment_schema.json`

`${CLAUDE_PLUGIN_ROOT}/skills/assessment-development/assessment_schema.json` is the field-by-field contract for `assessment.json`:

- `quiz_id`, `module`, `pass_score`.
- A `questions` array where each item has `id`, `type`, `question`, `options` (required for `single_choice`, omitted for `true_false`), `answer`, `score`, `target_level` (`recall_or_comprehension` or `apply_or_higher`, carried straight from the assessment target it was planned against in Step 2).

Follow it exactly: `answer` for `single_choice` must match one listed `options` entry verbatim; `answer` for `true_false` must be a real boolean, not the string `"true"`/`"false"`.

**Choosing `type` per question:** pick by what the topic actually tests, not habit or alternating for variety.

- `true_false` — topic hinges on one binary distinction (common misconception stated as fact, a yes/no rule, a "does X apply here" check). Guessing accuracy is 50%, so don't lean on it alone for a module's highest-stakes topic — pair it with other questions covering the same assessment target.
- `single_choice` — topic requires discriminating the correct option from multiple plausible-but-wrong ones (application, comparison, identifying the best/correct approach among real alternatives). Use whenever a topic has more than one realistic misconception worth testing.

**Designing `options` for `single_choice`:**

- Base each distractor on a real misconception this module's content would produce, not a random or throwaway wrong answer.
- Adapt each stem's scenario/dataset away from the slide script's own worked example, same fact/principle, new instance (item-craft bar in `assessment-instruction.md`; re-verified in the per-item gate below).
- Keep all options parallel — same structural depth, sentence form, and length: count words/characters, keep each distractor within 30% of the keyed answer (a 15–20 word full-sentence answer gets 3 equally full-sentence 15–20 word distractors, not fragments). Also strip any qualifier/hedge/caveat (e.g. "typically," "in most cases," "under normal conditions") from the keyed answer that distractors don't carry — that's a giveaway independent of length.
- Check the keyed answer's main-answer text for a distinctive word or word-root echoed from the stem that no distractor shares, and for a grammatical form (number/article/tense) that uniquely agrees with the stem while the distractors don't — either one is a giveaway. Reword so all options either share the echoed term/agreement or none do.
- Make options mutually exclusive — no overlap, no "all/none of the above" filler.
- Randomize the correct answer's position across questions — don't let it fall in the same slot (e.g. always first or always last) by habit.

**Per-item gate, before finalizing each question — confirm the Step 2 design actually held, don't just eyeball it:**

- Verb match holds (cognitive-operation match, Step 2).
- Recall-shortcut proofing holds (Step 2).
- Scenario originality holds — stem is a new instance of the slide script's worked example, not the same instance reworded.

Any one failing → rewrite the item against that Step 2 design point, not just the label. All three are independent; passing two and skipping one still fails the question.

**Draft each question against every quality dimension in `assessment-instruction.md`**, not just the options-focused ones above — phrasing, assumed background, and difficulty calibrate to the learner profile and any instructor `assessment_focus`/`style`, not generic quiz-writing habit.

### Step 4 — Set `pass_score` deliberately

Decide the passing threshold the way an instructor would, not a round number out of habit. Weigh against the Passing Bar dimension in `assessment-instruction.md`: a foundational module a later module depends on warrants a stricter bar than an optional-enrichment one. Note the reasoning if not obvious.

Always express `pass_score` as a percentage (0-100) of total possible score, not a raw point cutoff — holds even if `questions[].score` values aren't uniform.

## Goal

`modules/<module name>/assessment.json`: exists, passes `validate_assessment.py`, and satisfies every dimension in `${CLAUDE_PLUGIN_ROOT}/skills/assessment-validation/SKILL.md`'s Validation Checklist — Traceability, Coverage, Appropriateness, Passing Bar (defined in `assessment-instruction.md`).

Structurally valid but failing any of those dimensions isn't done. The validator checks the schema contract only; checking the dimensions is still on you before handoff.

### Verification

Once `assessment.json` is written, run:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/assessment-development/scripts/validate_assessment.py" "modules/<module name>/assessment.json"
```

Catches structural mistakes easy to introduce by hand and tedious to spot by re-reading: a missing field, a `single_choice` answer not matching any listed option, a `true_false` answer that isn't a real boolean, a duplicate question `id`, a `pass_score` outside a sane range.

Fix everything flagged, then walk the Validation Checklist in `${CLAUDE_PLUGIN_ROOT}/skills/assessment-validation/SKILL.md` yourself before sending for review.

**Revising after review feedback:** feedback names a dimension; return to the step that owns it, not a rewrite of the whole quiz — Traceability/Coverage gap → Step 2's map then Step 3 for the missing question(s); Appropriateness miss → redo that item in Step 3; Passing Bar miss → redo Step 4.

After any fix, rerun `validate_assessment.py` and re-check Step 2's coverage map — an edit fixing one item routinely leaves a gap or duplicate `id` behind, and catching that yourself is cheaper than a second round trip through QA.

## Rule

- Every question and the overall `pass_score` must satisfy Traceability, Coverage, Appropriateness, Passing Bar (`assessment-instruction.md`) — no exceptions.
- Follow `assessment_schema.json` exactly: `single_choice` `answer` matches a listed `options` entry verbatim; `true_false` `answer` is a real JSON boolean (`true`/`false`), never the string form.
- `assessment.json` must pass `validate_assessment.py` before being sent for review.
- Verification means running `validate_assessment.py` exactly as shown, nothing else — never write/generate/run any other Bash/PowerShell/Python script to check `assessment.json`, no ad-hoc JSON checks or one-off parsing snippets. If the script's output isn't enough, read the file and check it by eye against the schema.
