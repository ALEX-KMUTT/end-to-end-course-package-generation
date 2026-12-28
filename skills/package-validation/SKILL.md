---
name: package-validation
description: Use to review the fully assembled course package as a whole — course_information.md plus every module's materials, once all of it is on disk — for overall alignment, cross-module coherence, and pacing. Use as the final checkpoint once every module has individually cleared its own slide-script/assessment/resource gates, before read-testing begins.
---

# Package Validation

## Overview

Catches the cross-module failures no single module's own quality gate can ever see — misalignment, incoherence, redundancy, pacing problems that only exist at the seams between already-cleared modules — before the package reaches read-testing. Three steps in order: read the whole assembled package start to finish in actual course order (`course_information.md`, then every module's slide script and assessment); check it against six top-level dimensions that only surface once modules sit side by side (package-level alignment, course-package coherence, course-package readability, cross-module terminology coherence, non-redundancy, pacing consistency); report any violation in the standard feedback format (location, dimension, why it fails, severity, actionable revision). Makes no judgment on any single module or field in isolation — resource-validation, slide-scripts-validation, assessment-validation, and course-validation already own that before this checkpoint runs.

## When to use

Once every module's slide script/assessment has cleared its own per-module gate, and `course_information.md`'s course-level sections (learner profile, objectives, outline, basics) have cleared theirs. The last checkpoint before the package moves to read-testing — don't let an assembled-but-unreviewed package reach that stage.

Don't use in place of resource-validation, slide-scripts-validation, assessment-validation, or course-validation — assume every component/module-level check those skills cover already passed. A problem here scoped to one module or field in isolation is a sign the earlier gate should have caught it, not a reason to redo that gate's job.

## Instruction

Two working modes:

1. **Initial/final full review** — read the complete package, run every package-level dimension. First package validation, and the final regression pass before read-testing/release.
2. **Revision review** — inspect only changed inputs and their directly affected package seams. After a revision to an already reviewed package.

### Revision mode

The full-package procedure below applies to full-review mode. In revision-review mode, recheck only the changed component, affected open findings, and direct package seams — skip unchanged controls and any component-level issue owned by another validator. Revision-review mode only applies when this checkpoint carries `instructional-designer`'s agent-resolved context (a prior round's feedback file, `changed_inputs`, or resolved checkpoint paths) — invoked standalone with none of that, always run the full-package procedure.

On a full review, finding a violation isn't a reason to stop — walk all six dimensions across the whole package, report everything found, not just the first. Maximize this round's coverage; a revision round is only as fast as the issues the first pass missed.

Which seams a given change actually touches:

| Changed input | Required package recheck |
|---|---|
| One module's slides | That module and adjacent module transitions |
| One assessment item | That item, its teaching support, and affected alignment |
| Course outline or objectives | Module mapping and affected sequencing |
| Timing or break fields | Module, course, and package totals |
| Terminology | All occurrences of the changed term |
| Inserted or renumbered slides/modules | Stable references and ordering dependencies |

If the review scope expands beyond this map, record `changed_inputs` and `scope_expansion_reason` in the feedback file.

### Initial review checklist

Before reporting round 1 (or standalone) findings, confirm none of these situations are present in the package just reviewed — each is a concrete failure pattern to rule out, not a restatement of Step 2's procedure:

- [ ] An objective is only delivered end-to-end once every module's contribution is combined, and that combined set has a gap invisible from any single module
- [ ] A topic transition between modules has no real reason for happening where it does
- [ ] The course never tells the learner how a module's activities/assessment connect back to its objective — that link is only inferable
- [ ] A sentence, phrase, or word choice anywhere in the package reads awkward, over-literal, or mechanically synonym-swapped to a native reader
- [ ] A recurring term or concept's name shifts without reason somewhere between course basics, outline, materials, and assessment
- [ ] A term, notation, or running example changes meaning somewhere after it's first introduced
- [ ] A later module's topic or quiz item essentially repeats an earlier one without adding real depth
- [ ] Module durations don't actually sum to the course's stated total, or that total was never generated from a single roll-up source
- [ ] A cross-module policy statement (breaks, timing rules, terminology decisions) is stated differently in two places instead of once
- [ ] A positional/relative reference or slide/module number doesn't resolve correctly somewhere after an insertion or renumber

### Step 1 — Read the whole package in course order

Open `course_information.md` in full, then every module's `slide-script.json` and `assessment.json`, in the sequence a learner would encounter them — module 1 through the last. Don't sample; a seam between module 2 and 3 doesn't surface unless both are actually read in order.

### Step 2 — Check each top-level dimension across the whole package

For each dimension, decide pass or flag before moving to the next — a vague "feels coherent" isn't an answer.

- **Package-level Alignment** — For each objective, list every module's script and assessment that touches it across the whole package, not just the one it was originally mapped to. Check whether that combined set delivers the objective end to end. Flag any gap only visible once every module is read side by side.
- **Course-package Coherence** — Pick one objective, write its specific claim in one sentence, check at each downstream artifact whether that same sentence — not a broadened/narrowed paraphrase — is what's actually taught/tested. Separately walk the finished course start-to-finish as the stated learner profile would, and for every topic transition ask "why here?" — "no particular reason" fails. Flag any point pace feels rushed or padded relative to the profile. Also check whether the course ever tells the learner how a module's activities/assessment connect back to its objective, vs. leaving that link only inferable.
- **Course-package Readability** — Read every target section start to finish as a native reader fresh — don't translate back to check accuracy, judge only how it reads on its own terms. Flag any sentence/phrase/word choice a fluent reader would find awkward, over-literal, mechanically synonym-swapped, or cringe-inducing. Separately track how each recurring concept/term is named from course basics through outline, materials, assessment — flag any unexplained name shift.
- **Cross-module Coherence** — List every term, notation, running example/case study introduced in an earlier module. Track each forward through every later reappearance, check it still carries the same meaning. Flag any shift in meaning or usage.
- **Non-redundancy** — For each topic taught/assessed in a module, check every later module for a topic/quiz item essentially repeating it. Flag any repeat that doesn't deliberately add depth beyond what was already taught.
- **Pacing Consistency** — Sum every module's stated duration, check against the course's stated overall time. Flag any mismatch. (Qualitative pace-vs-learner-profile is Course-package Coherence's check — don't re-walk the difficulty curve here.)

### Step 3 — Report the findings

Report each finding with five fields:

- **Location** — exact modules or seam involved (e.g. "module 2 ↔ module 4").
- **Dimension violated** — the specific Step 2 dimension, never a paraphrase.
- **Why it fails** — grounded in that dimension's definition, one to two sentences.
- **Severity** — `blocking` or `minor`.
- **Actionable revision** — concrete fix, one to two sentences; prefer the fix with smallest footprint, and name every other module/seam reusing the flawed content so the fix doesn't quietly break a seam it never mentioned.

No passing dimensions logged alongside findings.

A gate, not a bottleneck: report the issue, don't rewrite content or resequence modules yourself.

## Goal

The assembled package read once, start to finish, in course order; every Step 2 dimension has an explicit pass/flag decision against the whole package, not any single module; Step 3's presence check complete; every violation reported in the five-field format above.

### Verification

- Full review: the whole package read in actual course order in Step 1 — not sampled or reordered. Revision review: the changed component and its directly affected package seams (per the impact map) read the same way — an unchanged module outside that scope correctly left unread, not silently missed.
- Every Step 2 dimension checked against the full package (full review) or this round's determined scope (revision review) — never against one module in isolation without checking its named seams.
- Every finding names the exact module(s)/seam, the dimension violated, and the reasoning — never a vague overall impression.
- No finding re-litigates something already scoped to a single component another gate (resource-validation, slide-scripts-validation, assessment-validation, course-validation) already owns.

## Example Case/Situation

Continuing the database-course example: four modules (relational fundamentals through NoSQL families, trade-off theory, a final case study), each already cleared its own per-module gate; objective 3: "learner can choose an appropriate NoSQL family for a given workload."

1. **Step 1** — read `course_information.md`, then modules 1–4's slide scripts and assessments, in order.
2. **Step 2** — Package-level Alignment turns up a gap: module 3 covers all four NoSQL families individually, each module's own assessment tests recall of one family at a time, but no assessment ever asks the learner to choose between families given a scenario — the actual verb objective 3 requires. Cross-module Coherence, Non-redundancy, Pacing Consistency all pass — terminology consistent, no topic repeated, difficulty curve rises smoothly.
3. **Step 3** — reported: **Location** — Package-level (objective 3, spanning modules 3–4); **Dimension violated** — Package-level Alignment; **Why it fails** — objective 3 requires choosing a NoSQL family for a given workload, but every module's assessment only tests recall of one family at a time; **Severity** — blocking; **Actionable revision** — add a scenario-based question to module 3 or 4's assessment requiring picking a family and justifying the choice.

## Rule

- Assume every component- and module-level quality bar already passed — this skill checks the seams between already-cleared parts, not the parts themselves. Never re-run resource-validation, slide-scripts-validation, assessment-validation, or course-validation's own checks — a finding scoped to one module or field belongs to that skill's gate.
- Report findings back; never rewrite content, merge modules, or resequence the outline yourself.
