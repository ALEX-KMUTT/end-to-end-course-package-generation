---
name: learner-analysis
description: Synthesizes a learner profile and learning objectives from four input groups — course_structure, learner_profile, instructor_preference, institutional_requirement. Everything a course designs afterward calibrates against this output. Use when designing or revising the learner profile or learning objectives.
---

# Learner Analysis

## Overview

Gives every downstream design/QA decision a single cleared calibration target — a concrete learner profile and a set of checkable learning objectives — so nothing gets sequenced, written, or assessed against a guess. Two phases: Phase 1 pins the learner's as-is state and the course's to-be state; Phase 2 designs the learning objectives that close that gap, each stated concretely enough to be checked. Written to `course_information.md`, sent to instructional-designer for clearing, revisions redo only the flagged phase. Makes no judgment on module sequencing, depth, or tone — that's downstream design's call once cleared.

## When to use

Whenever a course's learner or learning objectives need developing or shaping — standalone, part of a larger build, or whenever a QA gate sends this back for revision.

## Input

- **`course_structure`** — domain, teaching language, stated learning goal(s), duration, additional context.
- **`learner_profile`** — learner's background knowledge, role, domain expertise, needs/barriers.
- **`instructor_preference`** *(optional)* — emphasis, style, assessment focus; null valid.
- **`institutional_requirement`** *(optional)* — policies/constraints; null valid.

**Mid-pipeline** (dispatch names input already cleared via a schema-validated `course-input.json`): read all four groups directly, including ones not obviously "about the learner." Where input is silent on something needed, fill the gap as an experienced professor would and log the assumption — no one to ask in an autonomous run.

**Standalone**: if a load-bearing field is genuinely absent (not just thin), stop and report:

- **What's missing** — name the field(s), e.g. "what the learner already knows coming in."
- **Why it's needed** — the profile/objectives everything downstream calibrates against can't be written without it.
- **Options**: provide it now in conversation; point to an existing `course-input.json` to validate and use; or use **build-course** for a full end-to-end build.

Never invent a domain, audience, or goal to keep moving. Continue below once there's enough to work from.

## Instruction

### Phase 1 — As-is to to-be

Pin who the learner is now and who the course needs them to become — Phase 2's baseline.

- **As-is:** pull role/context, prior knowledge ("has X, lacks Y", not a maturity label), needs/barriers from `learner_profile`, plus only the `course_structure` context that sharpens the picture. Synthesize per `${CLAUDE_PLUGIN_ROOT}/reference/learner-profile-instruction.md` — a specific, describable person, not a stand-in like "professionals interested in the topic."
- **To-be:** break the stated goal into discrete capabilities it implies, independent of the learner — what could this person do/know/decide that they can't now?
- **Diff:** mark each to-be capability against as-is — already in reach (drop), fully new (Phase 2's gap), or partial (Phase 2 builds on it).
- Only the as-is profile is written down; the to-be capability list carries into Phase 2, not a separate `course_information.md` field.

### Phase 2 — Learning objectives

Write what the course will make the learner able to do, for each Phase 1 gap.

- Flag gaps needing more than one objective, and ones that are duplicates, before drafting.
- Pick each objective's cognitive level from gap size, via Bloom's taxonomy — recall-only gap → Remember/Understand verb; real skill gap → Apply or higher. Verb bank and selection rule: `${CLAUDE_PLUGIN_ROOT}/reference/objective-instruction.md`. Never default to a low verb out of habit.
- Operationalize that verb into a concrete, observable action or procedure — specific enough that an assessment item could check whether it happened. If you can't picture the quiz question, it's still too vague to be a measurement.
- When the criterion needs an explanatory/justifying verb (explain, justify, describe, name) for the main verb's output, split it into its own separate objective rather than folding it in as a subordinate clause — keeps every objective single-verb on its face instead of counting on a reviewer to tell elaboration apart from a second act. Write the split-off objective as its own gap-closing performance, not a leftover fragment (e.g. instead of "diagnose a misleading claim by explaining what is wrong and why it misleads a reader," write two: "diagnose a misleading claim" and "explain why a claim misleads a reader").

### Phase 3 — Write and clear

Write profile and objectives to `course_information.md` per `${CLAUDE_PLUGIN_ROOT}/reference/course_information.example.md`, send to instructional-designer. On a flag: redo Phase 1 for a profile-level (as-is/to-be) issue, Phase 2 for an objective targeting the wrong gap or worded too vaguely to check — never more than the flagged phase — then re-clear.

## Output

Learner profile and learning objectives on disk in `course_information.md`, cleared by instructional-designer — specific enough that module-outline design can sequence against them without a clarifying question.

### Verification

- Profile holds against `${CLAUDE_PLUGIN_ROOT}/reference/learner-profile-instruction.md`.
- Objectives hold against `${CLAUDE_PLUGIN_ROOT}/reference/objective-instruction.md`.
- `course_information.md` reflects the current cleared version the moment a revision lands — never a superseded draft.

## Example Case/Situation

**Mid-pipeline, input already cleared.** `course-input.json` passed schema validation; `course_structure` goal: "learners should be able to choose the right database model for a real system"; `learner_profile`: undergraduate CS students, basic programming, no database background.

1. **Learner profile written:** "นักศึกษาปริญญาตรีสายคอมพิวเตอร์ เขียนโปรแกรมพื้นฐานได้แต่ไม่เคยเรียนฐานข้อมูลมาก่อน — มือใหม่ในโดเมนนี้โดยเฉพาะ ต้องการเชื่อมทฤษฎีฐานข้อมูลเข้ากับสถานการณ์งานจริง อุปสรรคหลักคือยังไม่เคยวิเคราะห์ requirement ของระบบจริง จึงมองทฤษฎีเป็นเรื่องนามธรรมที่ไม่รู้จะใช้เมื่อไร"
2. **Learning objectives**, calibrated against that profile and concrete enough to test:
   1) เปรียบเทียบ database model หลัก 5 รูปแบบตามกรอบ 5 มิติของหลักสูตรได้
   2) ระบุความต้องการเชิงข้อมูลของ scenario งานจริงที่กำหนดให้ ตามกรอบเดียวกันได้
   3) เลือก database model ที่เหมาะสมกับ scenario ที่กำหนด พร้อมเหตุผลอ้างอิงทฤษฎีประกอบ
3. Both written to `course_information.md`, sent to instructional-designer. Only once cleared does downstream work start sequencing modules against these three objectives.
4. If a revision round flags a phase (e.g. an objective as unmeasurable), fix only that phase and re-send for clearing.

**Standalone, input missing.** User asks, no `course-input.json`, no prior context: "write learning objectives for a course on database design." No learner background/role/need given anywhere. `learner_profile`'s load-bearing fields absent → skill stops, reports:

- **What's missing** — "the learner's background, role, and what they need to walk away able to do."
- **Why it's needed** — objectives can't calibrate to an undescribed learner.
- **Options** — provide it now, point to an existing `course-input.json`, or use `build-course` for a full build.

No profile or objectives invented to close the gap.

## Rule

- Resolve Phase 1 (as-is, then to-be) before Phase 2 — never reorder.
- Every objective closes a gap Phase 1 actually identified — never one carried in from the domain generally.
- On revision, redo only the flagged phase — profile-level (as-is/to-be) issue → Phase 1, wrong-gap or unmeasurable objective → Phase 2 — never a full rewrite of both.
- Standalone: verify input is actually present before synthesizing — stop and report what's missing rather than inventing a domain, audience, or goal.
- Inside a full build: fill gaps as an experienced professor would and log the assumption — no one to ask there.
- Write to `course_information.md` the moment each phase settles, not batched at the end.
- Hold the QA gate before releasing output — don't let downstream design begin against an uncleared profile/objectives pair.
