---
name: learner-profile-instruction
description: Reference for drafting the course's learner profile, mapped to the output schema's course.learnerProfile field.
---

# Learner Profile Instruction

## Related output schema

- `course.learnerProfile` — long text / List. Description of the target learners — job role, prior knowledge, and expectations.

Written into `course_information.md` as part of the course-level document, not into a separate file.

## Definition

**`Learner profile`** — a description of the target learner: their job role, prior knowledge, and what they need or expect from the course. It's written from an outside, descriptive view of who the learner *is* coming in — not a goal statement and not the learner's own voice. Every other design decision (how objectives are calibrated, how deep a module goes, what tone the course takes) is set against this profile, so it needs to describe a specific person, not a generic adult learner.

## Quality Dimensions

- **learner-profile-specificity** — Checks whether the profile names a specific starting point, a specific barrier, and a specific destination for a real learner group, rather than a generic audience descriptor that would fit any technical learner — and keeps what the learner already has separate from what the course will provide.
    - The profile states a specific destination/capability the learner reaches by course end, not a vague aspirational goal.
    - The profile identifies a specific, real, concrete learner group (job, role, context, situation) — enough that a reader could tell whether a given learner fits, not a generic "anyone interested in X" audience.
    - The starting point names a concrete role, skill level, or current tool the learner already uses — not a vague label like "beginners" or "some experience".
    - The stated barrier names a specific tool, workflow step, or skill gap — not a general obstacle interchangeable across unrelated fields.
    - Prior learning is stated as what the learner can already do with the named group's actual current tool, workflow, or role — not as courses taken, degrees held, or years served.
    - The boundary between what the learner already brings coming in and what the course newly teaches is clear enough that a reader can tell which is which, without reading the outline.
    - The profile states what motivates these learners to take the course, or describes the setting in which learners will apply what they learn.
    - *Good:* "นักวิเคราะห์ข้อมูลระดับจูเนียร์ที่เขียน SQL SELECT ดึงรายงานประจำวันได้คล่องอยู่แล้ว แต่ยังแปลงเป็นโครงสร้างตารางที่ไม่ซ้ำซ้อนเองไม่เป็น" — names the real role, the exact tool/skill they already have, and the specific thing that trips them up.
    - *Bad:* "ผู้ที่สนใจเรื่องฐานข้อมูลและอยากเรียนรู้เพิ่มเติม" — no real learner group, no named barrier, nothing specific to calibrate against.

## Examples

### Learner profile
```
"นักศึกษาปริญญาตรีสายคอมพิวเตอร์ เขียนโปรแกรมพื้นฐานได้แต่ไม่เคยเรียนฐานข้อมูลมาก่อน — มือใหม่ในโดเมนนี้โดยเฉพาะ ต้องการเชื่อมทฤษฎีฐานข้อมูลเข้ากับสถานการณ์งานจริง อุปสรรคหลักคือยังไม่เคยวิเคราะห์ requirement ของระบบจริง จึงมองทฤษฎีเป็นเรื่องนามธรรมที่ไม่รู้จะใช้เมื่อไร"
```
