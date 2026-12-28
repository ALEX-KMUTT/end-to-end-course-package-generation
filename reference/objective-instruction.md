---
name: objective-instruction
description: Reference for drafting learning objectives, mapped to the output schema's course.learningObjective field.
---

# Objective Instruction

## Related output schema

- `course.learningObjective` — Long Text / List. What the course sets out to make learners able to do, stated as measurable, observable learner actions.

Written into `course_information.md` as part of the course-level document, not into a separate file.

## Definition

**`Learning objective`** — what the course sets out to make the learner able to do, stated from the learner's side as an action that can be observed and assessed after the course. It is not a statement of what will be covered, and not an internal state ("understand", "know", "appreciate").

Two things have to be true of every objective at once: it names the change the course is making (the gap it closes), and it operationalizes that change into a concrete, observable action or procedure — specific enough that an assessment item could check whether it happened.

## Bloom's Taxonomy Verb Selection

Every objective verb is picked from Bloom's taxonomy (revised: Anderson & Krathwohl), not habit or the nearest synonym for "understand." Six cognitive levels, low to high, each with its own verb bank:

- **Remember** — recall facts/terms: define, list, recall, identify, label.
- **Understand** — explain in own words: explain, summarize, describe, classify, compare.
- **Apply** — use in a new situation: apply, execute, implement, solve, calculate.
- **Analyze** — break into parts, find relationships: differentiate, organize, deconstruct, compare.
- **Evaluate** — justify a decision or stand: judge, critique, justify, defend, select (with rationale).
- **Create** — produce something new: design, construct, develop, formulate, compose.

Selection rule:
- Pick the level from the size of the gap between the learner's current state and the target state, not by default — a gap that's really just missing facts gets a Remember/Understand verb; a gap that's a real skill (the learner can already recall but can't yet act) needs Apply or higher. If every objective in a course lands on Remember/Understand, the course is probably underselling what it's actually teaching.
- Never use a non-Bloom, unmeasurable verb (know, understand, appreciate, learn about, be familiar with) as the operative verb — replace it with the Bloom verb bank entry that matches what's actually meant.

## Quality Dimensions

- **learning-objectives-completeness** — Checks whether each objective is a complete statement of one performance: an observable act the learner performs, written with the learner as its subject, bounded by the condition under which it's done and the criterion by which it's judged.
    - Uses an observable verb (write, calculate, classify) specific enough that two reviewers would look for the same behaviour — not "understand"/"know"/"be familiar with", and not a bare topic label.
    - Written with a single action verb, as one bulleted/standalone statement — not multiple verbs strung together (e.g. "identify and apply") or multiple outcomes joined by commas/semicolons/"and" in one paragraph.
    - A subordinate verb is fine, and still counts as one performance, when its whole job is to extend or elaborate the main verb's required output — explaining, justifying, describing, or naming detail of that same act (e.g. "select..., justifying the choice against X") — even when its own object names more than one thing joined by "and"/"or"/comma (e.g. "diagnose... by explaining what is wrong and why it misleads a reader" is one explaining act with a compound object, not two acts). Fail only when the subordinate verb performs a cognitive operation genuinely separate from the main verb — something the learner must additionally do beyond the main performance, not just more to name within the same explanation.
    - States a criterion for adequate performance a reader could apply to judge the result — not leaving "well enough" to the reader.
    - States what the learner will be able to do after the course, with the learner as the subject — not what the course or instructor will cover.
    - Specifies the condition under which the learner performs the action — the situation or input they start from, the tools or references available, or what they may not use.
    - *Good:* Write a normalized schema for a given dataset.
    - *Bad:* Understand database theory.

- **learning-objectives-appropriateness** — Checks whether each objective is appropriate for the learner the profile describes: reachable from what that learner already has, declared wherever it reaches beyond it, pitched above what they can already do, achievable in the time and starting experience stated, and — taken together — enough to close the gap the profile names.
    - Each objective is reachable from the prior knowledge the profile establishes, free of assumptions the profile contradicts.
    - Where an objective assumes knowledge beyond the profile's stated baseline, that gap is named in the objective's own wording (an explicit prerequisite or scaffolding step) — never silently assumed away.
    - Number/scope of objectives is realistic for the learner's stated starting experience and achievable within the course's stated duration — not demanding the learner first close a prerequisite gap on their own to keep pace.
    - If a learner fully met every stated objective, the learner profile's stated gap would count as closed, not just partially closed.
    - Where the profile's gap involves applying a skill under complex or unpredictable real-world conditions, the objectives demand that same complexity, not a simplified or textbook-clean version of it.
    - For content the profile says the learner already knows, the objective demands application or analysis, not recall.
    - At least one objective is a performance the learner would carry out in the setting the profile describes, not one defined only by how the course's own assessment happens to check it.
    - Each objective is something the profile says the learner cannot yet do.
    - *Good:* Profile's gap is "can't yet design a schema for a real system" → objective demands designing a schema for a given real-world dataset with stated constraints, at apply-level, and assumes no prior coding experience, matching a "complete beginner" profile.
    - *Bad:* Same profile, objective only asks the learner to "list normalization forms" (recall-level, doesn't close the design gap), or requires prior SQL knowledge the profile states the learner lacks.

## Common Failure Patterns

Concrete situations to rule out during a full review, beyond what the Quality Dimensions' own Good/Bad/Partial examples already cover:

- An objective's wording can't be turned into an unambiguous test item, or it's stated only inside module descriptions, never surfaced where a learner would look for it.
- An objective assumes prerequisite knowledge the learner profile doesn't have, or undersells what this learner already brings.
- Objectives read as calibrated to a generic learner rather than this profile's specific background, need, and level.

## Examples

```
1) เลือกรูปแบบฐานข้อมูลที่เหมาะสมสำหรับความต้องการของงานจริงที่กำหนดให้ พร้อมเหตุผลเชิงทฤษฎีประกอบ
2) เปรียบเทียบ database model หลัก 5 รูปแบบ (relational และ NoSQL 4 ตระกูล) ตามกรอบ 5 มิติของหลักสูตรได้
```

From a different course, written in its own language:

```
1) Select the database model best suited to a given real-world workload, with theoretical rationale.
2) Compare the five major database models (relational and the four NoSQL families) against the course's five-dimension framework.
```

Each is one sentence a learner reads as a promise about themselves. Neither cites another
section's numbering, and neither describes how the course was designed — see the "How it
reads" rule in `course_information.example.md`.
