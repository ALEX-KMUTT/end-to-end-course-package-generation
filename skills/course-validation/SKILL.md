---
name: course-validation
description: Use to validate the course-level components of course_information.md — learner profile, learning objective, course outline, and course basics — against the quality bar defined in each component's own reference file. Trigger whenever one of those components has just been written and needs checking before anything builds on it — independently callable wherever that need arises. Module resources, slide script & slide file, and assessment are out of scope — those are validated by resource-validation, slide-scripts-validation, and assessment-validation, each built around that component's own validation workflow.
---

# Course Validation

## Overview

Keeps every course-level component gated on its own quality bar before anything downstream — module drafting, resources, assessment — builds on a flawed foundation. Four steps in order: determine which section(s) this round validates and read only that section's own reference file; compare the current `course_information.md` against that reference file's dimensions one at a time; check the cross-component seams within this checkpoint's scope (objective ↔ outline, profile ↔ objectives, profile ↔ outline/basics); report every violation in the standard feedback format. Makes no judgment on module resources, slide script & slide file, or assessment — resource-validation, slide-scripts-validation, and assessment-validation govern those.

## When to use

Whenever the learner profile and learning objectives, or the course outline and course basics, have just been written and need checking before anything downstream builds on them — right after either pair is drafted, or independently wherever the need arises.

Don't trigger against module-level materials. Module resources, slide script & slide file, and assessment each have their own dedicated skill (resource-validation, slide-scripts-validation, assessment-validation) — running this skill against them applies the wrong checklist to a component it wasn't built to judge.

## Instruction

### Step 1 — Determine which section(s) this round validates, read only that reference file

Each checkpoint validates a narrower scope than "check everything settled so far" — don't wait for a later checkpoint to review a section already on the table, don't re-open one that already cleared:

- **Profile/objectives checkpoint** — Learner profile and Learning objective only. Course outline and course basics don't exist yet.
- **Outline/basics checkpoint** — Course outline and Course basics only. Profile and objectives already cleared at the previous checkpoint; re-open them only if Step 3's cross-component check surfaces a mismatch.

Read only the matching row(s) below — every course-level section has a "Quality Dimensions" definition plus a "Common Failure Patterns" section in its own `${CLAUDE_PLUGIN_ROOT}/reference/` file, and that's what this round checks against, not memory or general taste. Before reporting round 1 (or standalone) findings, confirm none of that file's Common Failure Patterns situations are present in the section(s) just reviewed.

| Section | Reference file | Dimensions to check |
|---|---|---|
| Learner profile | `${CLAUDE_PLUGIN_ROOT}/reference/learner-profile-instruction.md` | learner-profile-specificity |
| Learning objective | `${CLAUDE_PLUGIN_ROOT}/reference/objective-instruction.md` | learning-objectives-completeness, learning-objectives-appropriateness |
| Course outline (modules) | `${CLAUDE_PLUGIN_ROOT}/reference/course-outline-instruction.md` | course-outline-soundness, course-outline-time-management, course-outline-congruence, course-outline-resource-fitness |
| Course basics (name & description) | `${CLAUDE_PLUGIN_ROOT}/reference/course-basics-instruction.md` | course-information-completeness |

### Revision mode

Round 1 (or a final regression sweep): full validation of the sections named in Step 1. Later rounds: recheck only the changed section, affected open findings, and directly affected Step 3 seams — don't reopen a cleared section or rerun an unrelated dimension. Revision mode only applies when this checkpoint carries `instructional-designer`'s agent-resolved context (a prior round's feedback file, `changed_inputs`, or resolved checkpoint paths) — invoked standalone with none of that, always run the round-1 full validation.

On round 1 (or standalone), finding a violation isn't a reason to stop — walk every dimension for every section in scope, plus every applicable Step 3 seam, report everything found, not just the first. Maximize this round's coverage; a revision round is only as fast as the issues the first pass missed.

### Step 2 — Compare that section of course_information.md against its reference file

For each section determined in Step 1:

- **Read the section as it currently stands** in `course_information.md` — not from memory of an earlier draft.
- **Check against every dimension** listed in that section's reference file, one at a time, per the checking procedure below.
- **Decide pass or area of improvement per dimension** — don't move to the next until this one has an explicit answer.

**Checking procedure per dimension** (Learner profile has no separate procedure — check it directly against `learner-profile-instruction.md`'s Quality Dimensions):

- **learner-profile-specificity** — Check against `learner-profile-instruction.md`'s Quality Dimensions directly: a specific destination, a specific real learner group, a specific starting point and barrier, and a clear boundary between what the learner already has and what the course provides.
- **learning-objectives-completeness** — For each objective, ask "could I write a test item that unambiguously checks this?" — fails if not. Check it's one atomic result with the learner as subject, and states its condition and criterion, not just a bare verb.
- **learning-objectives-appropriateness** — Compare each objective's implicit prerequisite knowledge against the profile's stated background; flag any mismatch either direction (too easy or too hard). Separately check whether meeting every stated objective would fully close the learner profile's stated gap, at the same real-world complexity that gap involves; flag any objective whose verb/demand level undersells the gap, or where none of the objectives is phrased as a transferable outcome beyond the course.
- **course-outline-soundness** — Check module order for anything used before it's introduced (unless the profile already grants it), every procedure-carrying module has a practicing activity, revisits add depth rather than repeat, difficulty steps up accountably between adjacent modules, and no module or topic is oversized relative to its neighbors.
- **course-outline-time-management** — Where the outline shows timings: check each module's knowledge-element load and practice time against its stated duration; flag a module whose heavier topics don't get proportionally more minutes, or that carries no separately-timed practice.
- **course-outline-congruence** — Build an objective → module coverage map; any objective with zero mapped modules, or any module mapping to no objective, fails. Confirm each doing-verb objective has a matching activity, the first module depends only on what the profile grants, no objective circularly assumes the course's own content, and content share roughly tracks each objective's demand.
- **course-outline-resource-fitness** — Where the outline lists resources: check each is identifiable on its own (work, author/publisher, locator), its relevance note says what it gives this module rather than restating the source, and its intended use is specific and distinct from neighboring resources.
- **course-information-completeness** — Cross-check every claim the name and description make (coverage, prerequisites, exclusions, promised outcome, audience, level) against what the objectives, outline, and learner profile actually deliver. Separately, read as a first-time prospective learner with no other context, flag any sentence needing a second read to parse.

Validator-only — `course-design`, `learner-analysis`, and every other content-writing skill never sees this procedure. Use it as method; don't quote/restate it in a finding — a finding states only the failure and fix (Why it fails / Actionable revision).

This comparison is Step 4's raw material — a vague impression ("the outline feels off") isn't a finding; an unmeasurable verb in objective 2, or a module description not naming what the learner practices, is.

### Step 3 — Check the cross-component seams within scope

A reference file's dimensions judge a component against itself; the gaps that matter most are the seams between components — check these explicitly whenever the relevant components are both in scope for this checkpoint:

- **Objective ↔ course outline** (outline/basics checkpoint) — every objective has ≥1 module in `course modules` teaching toward it, every module traces back to a specific objective. No orphans either direction.
- **Learner profile ↔ objectives** (profile/objectives checkpoint) — objectives calibrated to this specific profile's background, need, level, not a generic learner.
- **Learner profile ↔ course outline/course basics** (outline/basics checkpoint) — module depth, sequencing, and course basics' framing still match the profile settled earlier. A flag here usually means re-checking the outline as a whole, not just the one module noticed.

These check the draft, not a shape `course_information.md` itself must display — flag an orphan by name ("Module 3 doesn't serve any objective"), don't ask the document to start citing objective numbers inline as proof.

### Step 4 — Report the findings

Report each finding with five fields:

- **Location** — exact objective, module, or course-basics field that fails.
- **Dimension violated** — the specific dimension from that component's own reference file, never a paraphrase.
- **Why it fails** — grounded in that dimension's definition, one to two sentences.
- **Severity** — `blocking` or `minor`.
- **Actionable revision** — concrete fix, one to two sentences; prefer the fix with smallest footprint, and name any other objective/module/section reusing the flawed content so the fix doesn't quietly break a seam it never mentioned.

No passing entries logged alongside findings.

A gate, not a bottleneck: report the issue, don't rewrite the content yourself.

## Goal

Every course-level component in scope for the checkpoint that just finished checked against its own reference file's dimensions, relevant cross-component seams re-verified, every violation reported in the five-field format above.

### Verification

- Round 1 (or final regression sweep): every section listed for this checkpoint in Step 1 actually compared against `course_information.md` and its dimensions in Step 2 — not skipped because it "looked fine." Round 2+ (revision mode): every section within this round's scope compared the same way — a section outside scope correctly left unchecked, not silently missed.
- Every applicable cross-component seam checked, not assumed.
- Every finding names the exact objective/module/course-basics field, the specific dimension violated, and the reference-file definition it's grounded in.

## Example Case/Situation

Continuing the database-course example: CS-undergraduate learner profile, three cleared objectives, and — once drafted — a four-module outline plus course basics.

1. **Step 1** — outline/basics checkpoint, so this round covers Course outline and Course basics only; pull `course-outline-instruction.md` and `course-basics-instruction.md`, not the profile/objectives files.
2. **Step 2** — read the four-module outline and course basics as currently written, compare against the dimensions. course-outline-congruence turns up a gap: objective 2 ("analyze a job scenario and identify its data requirements") has no module exercising it. course-information-completeness passes clean.
3. **Step 3** — Objective ↔ course outline confirms the same gap from outside: modules 1/3/4 map to objectives 1 and 3, nothing maps to objective 2. Learner profile ↔ course outline confirms module 3's NoSQL depth still matches "basic programming, no database background."
4. **Step 4** — reported: **Location** — Course outline, `course modules` (no module maps to objective 2); **Dimension violated** — course-outline-congruence; **Why it fails** — objective 2 needs the learner to analyze a job scenario for data requirements, but no module's outline exercises that skill independent of choosing a model (objective 3); **Severity** — blocking; **Actionable revision** — add a requirement-analysis exercise to an existing module, or a short module between modules 2 and 3 teaching it explicitly.
5. Course basics passes unflagged; only the outline finding goes back for revision.

## Rule

- Never validate module resources, slide script & slide file, or assessment here — route to resource-validation, slide-scripts-validation, assessment-validation respectively. Scope strictly to the checkpoint that just finished (Step 1) — don't get ahead of an undrafted section, don't re-litigate one already cleared.
- Revision rounds follow the specific protocol above, overriding round-1's full sweep: inspect changed inputs, affected open findings, direct seams only.
- Every finding follows the five-field format above — Location = exact objective/module/course-basics field, Dimension violated grounded in that component's own reference file. A passing check results in `status: "cleared"` — don't log non-defect entries or verbose passing arrays in `findings`.
- Report findings back; never rewrite the flagged content yourself.
- Do NOT invoke `ScheduleWakeup` or `ListAgents` in a loop when running in background; yield turn immediately after dispatching tasks and wait for system notifications.

### Red flags

- Checking a module's resources, slide script, or assessment.json "while you're in there" — stop, that's a different skill's checkpoint.
- Judging a component against general taste instead of the dimensions actually listed in its reference file.
- Flagging the learner profile or objectives again at the outline/basics checkpoint without a Step 3 cross-component mismatch surfacing the issue — that component already cleared.
