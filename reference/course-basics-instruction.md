---
name: course-basics-instruction
description: Reference for drafting the course-level basics — name and description — mapped to the output schema's course.name and course.description fields.
---

# Course Basics Instruction

## Related output schema

- `course.name` — Short text. Course name that clearly conveys the content and the target audience.
- `course.description` — Long text. Overview of what the course covers and how learners will benefit.

Both fields are written into `course_information.md` — the single course-level document — not into a separate file.

## Definition

**`course name`** — the course's title, the very first identity marker a prospective learner sees; it needs to convey both the content and the target audience in a few words.

**`course description`** — the course's overview, expanding on the name with what's covered and how the learner will benefit; the first (and sometimes only) piece of copy a learner reads before deciding whether to enroll.

## Quality Dimensions

- **course-information-completeness** — Checks whether the course name and description together tell a prospective learner everything they need in order to decide: what the course covers and how it's put together, what they must already know, what falls outside it, who it's not for, and what it will not claim to deliver — and whether every one of those claims holds up against the objectives, the outline, and the learner profile behind them.
    - Description states what the course covers, what the learner gains from it, and how it's structured, in terms a newcomer could follow.
    - Description states what a learner needs to know before starting, specifically enough for a reader to judge whether they qualify, separating what's required from what merely helps.
    - Description names at least one specific thing the course does not cover, not a general disclaimer.
    - Description keeps its promised outcome within what the course can deliver — not claiming mastery, completeness, or an outcome the stated time can't support.
    - Course name stays within what the description delivers — neither claiming a breadth the description then narrows, nor naming a subject the course doesn't cover.
    - Stated level is consistent with stated prerequisites, not contradicting them.
    - Description names the tools, software, or access a learner needs in order to take part.
    - Every capability, topic, or application the description promises appears in a module that delivers it.
    - Where the description implies mastery or depth, the outline gives time and practice enough to support that claim, not only exposure.
    - A reader of the description alone would be unsurprised by every module in the outline, with no substantial part of the course left unsignalled.
    - The level the name and description claim matches the demand the objectives actually set.
    - Description names the audience the learner profile describes.
    - Stated exclusions match content genuinely absent from the outline.
    - *Good:* All required fields populated with specific, jargon-free content — e.g., "This course teaches SQL joins and subqueries for analysts with basic SELECT experience. You'll need to be comfortable navigating a spreadsheet application; no prior coding or database experience required. This course does not cover database administration or performance tuning."
    - *Bad:* Prerequisites left as "TBD," or the description reads "advanced data paradigms for the modern practitioner" with no stated exclusions and no audience named.

## Common Failure Patterns

Concrete situations to rule out during a full review, beyond what course-information-completeness's own Good/Bad/Partial examples already cover:

- The course basics read confusingly to a first-time prospective learner with no other context.
- The course basics' framing has drifted from the learner profile settled at an earlier checkpoint.

## Examples

### Course name
```
"ฐานข้อมูลเบื้องต้นสำหรับนักศึกษาสายคอมพิวเตอร์: จาก Relational ถึง NoSQL"
```

### Course description
```
"หลักสูตรระยะสั้น 10 ชั่วโมงสำหรับนักศึกษาสายคอมพิวเตอร์ที่เขียนโปรแกรมเป็นแต่ยังไม่เคยเรียนฐานข้อมูล พาผู้เรียนจากปัญหาของการเก็บข้อมูลด้วยไฟล์ ไปจนถึงการออกแบบฐานข้อมูลเชิงสัมพันธ์และการรู้จัก NoSQL ทั้ง 4 ตระกูล ผ่านกรณีศึกษาในทุกโมดูล จบหลักสูตรแล้วผู้เรียนวิเคราะห์สถานการณ์งานจริงและเลือก database model ที่เหมาะสมได้ด้วยตนเอง"
```