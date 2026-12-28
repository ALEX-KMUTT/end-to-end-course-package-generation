---
name: course-design
description: Design the course's structure — the module outline sequenced against already-settled learning objectives, and the course name/description that summarizes it — worked backward from what the learner must be able to do, not forward from a topic list. Use whenever an outline and course basics need designing, once a learner profile and objectives are cleared to sequence against — standalone or as part of a larger build — and again whenever a QA gate sends this content back for revision. Always consult this skill before drafting the outline or course basics, even under time pressure — sequencing modules before objectives are settled, or naming the course before the outline is settled, produces a description that doesn't match what's actually taught.
---

# Course Design

## Overview

Turns a cleared learner profile and objectives into a fully sequenced, duration-earned module outline and an accurate course name/description, so no module development starts against an uninventoried, unsequenced, or misdescribed course. Six steps in order: read instructor/institutional constraints into concrete design limits; inventory every topic/knowledge element the cleared objectives imply (via `course-research`, analyzing and adapting its tagged result — not drafting from a blank page and hunting for support after); select and sequence into modules capped at 4; write the formatted outline with earned durations; write course name/description as a compressed summary of the settled outline; write the result to `course_information.md` and send through instructional-designer's QA gate. Makes no judgment on the learner profile/objectives themselves (already cleared upstream), sourcing methodology (that's `course-research`'s job), or final release sign-off (instructional-designer's QA gate).

## When to use

Whenever a course's module outline and course basics need designing, once a learner profile and objectives exist to sequence against — standalone, part of a larger build, or whenever a QA gate sends the outline, course basics, or a module's resources back for revision.

## Input

- Cleared **learner profile** and **learning objectives** — read from `course_information.md`, produced by **learner-analysis** or equivalent. The outline is sequenced against these; nothing here makes sense without them.
- The five raw input groups — `course_structure`, `learner_profile`, `instructor_preference`, `institutional_requirement`, `user_reference`. `instructor_preference`/`institutional_requirement` matter here as constraints: mandated topics, exclusions, competency frameworks, delivery/time limits. `user_reference`, when non-null, is a hard constraint on Phase 2's research call — the named link/file/folder, not a search result, becomes the core reference.

**Mid-pipeline** (dispatch names profile/objectives already cleared, e.g. a `build-course` brief): read everything above directly from `course_information.md`. If `instructor_preference`/`institutional_requirement` is thin or silent on something, fill the gap as an experienced professor would and log the assumption — no one to ask in an autonomous run.

**Standalone**: check `course_information.md` (create if absent) for an existing cleared profile and objectives. Either missing → stop, report:

- **What's missing** — "learner profile", "learning objectives", or both.
- **Why it's needed** — modules sequence against objectives and depth calibrates against the profile; without them there's nothing concrete to design toward.
- **Options**: run **learner-analysis** first to produce them; or, if a full `course-input.json` exists and an end-to-end build is intended, use **build-course** instead.

Never invent a profile/objectives to keep moving; never silently invoke learner-analysis on the user's behalf — offer it and let them choose. Continue below once there's enough to work from.

## Instruction

### Phase 1 — Read the inputs

**Goal:** Turn `instructor_preference`/`institutional_requirement` into concrete design limits — mandated topics, exclusions, competency frameworks, delivery/time limits — before any topic inventory begins, without re-deriving what Input already settled.

Treat the learner profile and objectives from Input as already cleared — this phase designs against them, doesn't re-derive or re-validate them.

### Phase 2 — Inventory topics

**Goal:** Know the full set of topics/knowledge elements the cleared objectives imply before committing to a module structure — by adapting what `course-research` returns, not drafting from a blank page and defending the result with citations afterward. Search methodology, tiering, sourcing discipline are `course-research`'s job — this phase only calls it, reads its result, adapts it.

1. **Run the research.** Hand `course-research` one call: the subject, cleared objectives, learner profile, any Phase 1 constraint bearing on scope, `user_reference` verbatim if set (non-null), and the output directory (for its `candidates.md` log and sources' research notes). When `user_reference` is set, `course-research` skips core-reference discovery and returns it as the core reference outright — take that as given, don't second-guess or search for an alternative. Take back its tagged result: a **core reference (course outline)** and **supporting sources** per topic/claim.
2. **Analyze what's missing.** Check the result against every cleared objective — does the core reference (or, absent one, the supporting sources) cover what each needs? Name two gaps explicitly: an objective nothing speaks to, and a result-topic no objective needs. Real gap remaining → follow-up `course-research` call scoped to just that gap, not a blanket re-request.
3. **Adapt the result to fit this course**, not to what's easiest to keep:
   - Drop what cleared objectives don't need, however central to the core reference.
   - Add what step 2 found missing.
   - Adjust depth, framing, terminology to the learner profile's actual level — recalibrate, don't copy a reference aimed at a different audience.
   - Apply any Phase 1 constraint that overrides a default choice the reference made.
   - No adequate core reference found → adapt directly from cleared objectives using supporting sources (exception path, not default). `user_reference` was set but `course-research` reports it couldn't be fetched/read at all (dead link, missing file/folder) → **stop**, report back rather than silently falling back — that source was supposed to be mandatory.
4. **Draft each topic's knowledge elements**, kept or added, per the type table in `${CLAUDE_PLUGIN_ROOT}/reference/course-outline-instruction.md` — the same leaf-node breakdown required in the final outline. Flag topics serving a performance-verb objective ("apply", "analyze", "design", "compare", "evaluate", "demonstrate", "solve") vs. a recall verb ("identify", "define", "list") — the former need a Phase 3 practice activity; don't draft the activity itself yet, that's decided against the module it lands in.
5. **Leave the inventory unfiltered** — raw material; a redundant/out-of-scope topic gets dropped in Phase 3, not here.
6. **Output the inventory** before Phase 3, noting the core reference adapted from (or fallback path used) and what step 2's gap analysis added/dropped.

> Jumping straight to module boundaries produces an outline that looks sequenced but was never inventoried — gaps/duplicates surface later in QA instead of now while cheap to catch. Drafting a topic list first and searching for sources to back it produces an outline shaped by what's easiest to defend, not how the subject is actually taught — adapting `course-research`'s result is the default; inventing from scratch is the fallback.

### Phase 3 — Select & sequence into modules

**Goal:** Group Phase 2's inventory into modules, design each performance-verb topic's activity against that grouping, order the modules.

1. Group into modules, capped at 4 per course. Content needing more room → consolidate into fewer, broader modules, don't add a 5th.
2. For each topic Phase 2 flagged, draft a relevant exercise/activity/workshop now its module is settled — against the topics it actually sits alongside (e.g. a mini-case spanning several same-module topics), not in isolation per topic.
3. Map every module to the specific objective(s) it serves. Check explicitly: an objective with no module teaching toward it, a module tracing to no objective. Either means the grouping needs adjustment now, not a note-to-self.
4. Order modules by dependency/difficulty — foundational before applied, prerequisite before dependent — respecting any Phase 1 `institutional_requirement` sequencing constraint.
5. Output the filtered, sequenced topics (activities included) and summarize the grouping before Phase 4.

Keep the objective-to-module mapping as a working record, not text inside the module's `description`/`outline` in `course_information.md` — per the "How it reads" rule in `${CLAUDE_PLUGIN_ROOT}/reference/course_information.example.md`, which governs every section of that file, not just this one.

### Phase 4 — Write the outline

**Goal:** Turn Phase 3's grouping into the formatted `module outline` per `${CLAUDE_PLUGIN_ROOT}/reference/course-outline-instruction.md`.

1. Sequence each module's topics in teaching order, give each an estimated duration per Course Timeline Management in that reference.
2. Nest each topic's knowledge elements underneath, type-labeled per the type table — Phase 2's breakdown plus Phase 3's `activity` element where present. Add a `prereq:` note under a topic only when it depends on something outside the topic directly above it in the same list — a learner-profile entry requirement, or an in-program dependency on a topic in a different module.

### Phase 5 — Course basics

**Goal:** Write course name/description as a compressed, accurate summary of the settled outline.

1. Write per `${CLAUDE_PLUGIN_ROOT}/reference/course-basics-instruction.md` — compressed summary of profile, objectives, Phase 4's outline. Description lets a learner deduce what's covered and how they benefit — never introduces new scope.
2. Description surfaces a gap (something claimed the outline doesn't cover) → fix the description to match reality, not vice versa.

### Phase 6 — Write & verify

**Goal:** Land the settled outline, course basics, reference course, and every module's resources on disk, self-checked, ready for instructional-designer's QA gate — no client sign-off, this skill never had one.

1. Check whether Phase 2's `course-research` pass already covers each module now the outline is final; gap remains → invoke `course-research` again for just that gap, not a blanket re-research.
2. Write outline, course basics, reference course, each module's resources into `course_information.md` per `${CLAUDE_PLUGIN_ROOT}/reference/course_information.example.md` (resources nest inside their module's block, per `${CLAUDE_PLUGIN_ROOT}/reference/research-instruction.md`), as each piece settles, not batched.
3. Self-check before done: `course-outline-instruction.md` for the outline, `course-basics-instruction.md` for course basics, `research-instruction.md` for resources. No orphan objectives, no orphan modules. Reference Course section reflects the actual core reference adapted from (or genuinely says none found) — not a leftover placeholder. `user_reference` set → section names that exact source, notes instructor-supplied not discovered.
4. Send to instructional-designer for QA (agent-to-agent, not human approval). Flag comes back → redo Phase 3 for an orphan module/objective, Phase 4 for a duration not tracking actual content, Phase 5 for an overpromising description, `course-research` again for a resource that doesn't hold up — recheck traceability across the whole outline, re-clear.

## Output

Module outline, course name/description, the reference course it was adapted from (or a note none was found), and every module's resources on disk in `course_information.md`, cleared by instructional-designer — every module traces to a cleared objective, every objective has a module teaching toward it, name/description accurately compress the settled outline.

### Verification

- Outline holds against `${CLAUDE_PLUGIN_ROOT}/reference/course-outline-instruction.md`.
- Name/description hold against `${CLAUDE_PLUGIN_ROOT}/reference/course-basics-instruction.md`.
- Each module's resources hold against `${CLAUDE_PLUGIN_ROOT}/reference/research-instruction.md`.
- No orphan objectives (none teaching toward it) and no orphan modules (traces to no objective).
- Reference Course section names the actual core reference — citation, tier, adaptation note — or plainly says none found; never a leftover placeholder or a supporting source mislabeled as core.
- `course_information.md` reflects the current cleared version the moment a revision lands — never a superseded draft.

## Example Case/Situation

Continuing the learner-analysis example — CS undergrads, basic programming, no database background; cleared objectives: 1) compare the 5 major database models against the course's framework, 2) analyze a job scenario and identify its data requirements against that framework, 3) choose an appropriate database model for a given scenario with theoretical justification.

1. **Phase 1–2, read + inventory:** four input groups plus cleared profile/objectives read directly, no interview. `course-research` handed one call — subject + three objectives + learner profile + Phase 1 constraints — returns: a well-known textbook's ToC as **core reference**, sequenced relational fundamentals → normalization → transactions → NoSQL families → CAP/consistency trade-offs, plus a Tier 1 paper and Tier 2 chapter as **supporting sources** for CAP theorem and the four NoSQL families. Gap check vs. the three objectives: objective 3's performance verb ("choose ... with theoretical justification") needs a practice activity the result doesn't supply — noted for Phase 3. Core reference adapted, not copied: normalization-heavy middle section compressed (none of the three objectives need it in depth); for objective 3, kept/elaborated "why relational alone doesn't scale" (principle), each of the 4 NoSQL families with a real-world case (concepts + facts), "ACID vs. BASE, CAP theorem" (concepts + rule) — knowledge elements drafted, no activity yet. Unfiltered, unsequenced topic list output in message, noting the ToC source and which topics still need an activity.
2. **Phase 3, select & sequence:** inventory grouped into one of four modules, mapped to objective 3. Mini-case activity flagged in Phase 2 designed against its actual neighbors — a workshop spanning all seven module-3 topics, not drafted topic-by-topic — then modules ordered against each other. Filtered, sequenced topic list (activities included) output in message: module 3 carries the four NoSQL families, their trade-off theory, and closing mini-case, traced to objective 3.
3. **Phase 4, write the outline:** that grouping becomes the formatted module entry:
   ```
   module 3: NoSQL ทั้ง 4 ตระกูล และทฤษฎีเบื้องหลัง Trade-off
       module description: พาผู้เรียนออกจากโลก relational ไปรู้จัก NoSQL ทั้ง 4 ตระกูลผ่านสถานการณ์ที่แต่ละแบบเกิดมาแก้ แล้วถอยกลับมามองทฤษฎีที่กำกับการแลกได้-แลกเสีย (ACID/BASE, CAP theorem) เพื่อให้อธิบายได้ว่าทำไมแต่ละ model จึงเหมาะกับงานคนละแบบ
       module duration: 2.5 ชั่วโมง
       module outline:
           1) ทำไม relational อย่างเดียวไม่พอ (~10 นาที)
                └── [fact] ข้อจำกัดของ relational เมื่อข้อมูลมีขนาดใหญ่มากหรือ schema เปลี่ยนบ่อย
                └── [principle] การ scale แนวนอน (horizontal) ทำได้ยากในโมเดล relational แบบดั้งเดิม
           2) Key–value store + เคส session/cache (~15 นาที)
                └── [concept] Key–value store: เก็บและค้นคืนข้อมูลด้วย key เดียว ไม่มี schema ตายตัว
                └── [fact] ตัวอย่างการใช้งานจริง: เก็บ session ผู้ใช้, cache ผลลัพธ์ที่เรียกซ้ำบ่อย
           3) Document store + เคส catalog สินค้า (~20 นาที)
                └── [concept] Document store: เก็บข้อมูลเป็นเอกสารที่แต่ละรายการมีโครงสร้างต่างกันได้
                └── [fact] ตัวอย่างการใช้งานจริง: แคตตาล็อกสินค้าที่แต่ละสินค้ามีแอตทริบิวต์ไม่เท่ากัน
           4) Wide-column store + เคส time-series (~15 นาที)
                └── [concept] Wide-column store: จัดเก็บแบบคอลัมน์เพื่อ query และเขียนข้อมูลปริมาณสูงต่อวินาที
                └── [fact] ตัวอย่างการใช้งานจริง: ข้อมูล time-series จากเซนเซอร์หรือ log ระบบ
           5) Graph database + เคส social network (~15 นาที)
                └── [concept] Graph database: จำลองข้อมูลเป็น node และ relationship โดยตรง
                └── [fact] ตัวอย่างการใช้งานจริง: เครือข่ายเพื่อนใน social network, ระบบแนะนำสินค้า
           6) ACID กับ BASE (~20 นาที)
                └── [concept] ACID: Atomicity, Consistency, Isolation, Durability
                └── [concept] BASE: Basically Available, Soft state, Eventual consistency
                └── [principle] ระบบที่เลือก BASE แลกความสอดคล้องทันทีเพื่อความพร้อมใช้งานและความเร็วที่สูงกว่า
           7) CAP theorem (~25 นาที)
                └── [principle] CAP theorem: ระบบกระจายศูนย์เลือกได้อย่างมากสองจากสาม — Consistency, Availability, Partition tolerance
                └── [rule] เมื่อเกิด network partition ต้องเลือกระหว่าง Consistency กับ Availability เสมอ
           8) Mini-case: จับคู่สถานการณ์เข้ากับตระกูล NoSQL (~30 นาที)
                prereq: หัวข้อ 1–7 ในโมดูลนี้ทั้งหมด — in-program dependency
                └── [activity] Workshop: แบ่งกลุ่มวิเคราะห์สถานการณ์งานจริง 3 เคส แล้วนำเสนอตระกูล NoSQL ที่เลือกพร้อมเหตุผล
                └── [procedure] วิเคราะห์สถานการณ์งานจริง ระบุลักษณะข้อมูลและความต้องการ (consistency/latency/scale)
                └── [procedure] จับคู่สถานการณ์กับตระกูล NoSQL ที่เหมาะสมพร้อมให้เหตุผลอ้างอิงทฤษฎี
   ```
   Objective-to-module mapping (module 3 → objective 3) kept as a working record, not written into the module's `description`/`outline` above. Module's 2.5-hour duration is its eight topics' estimates summed (10+15+20+15+15+20+25+30 = 150 minutes), incl. Mini-case at 30 minutes (top of the activity band, earned by group-workshop format covering three cases with a presentation). That total happens to land at a quarter of the course's stated 10-hour length; nothing here was picked to hit that fraction.
4. **Phase 5, course basics**, written only after the outline settled:
   ```
   course name: "Excel เพื่อการวิเคราะห์ข้อมูลธุรกิจสำหรับพนักงานออฟฟิศ"
   course description: "หลักสูตรระยะสั้น 10 ชั่วโมงสำหรับนักศึกษาสายคอมพิวเตอร์ที่เขียนโปรแกรมเป็นแต่ยังไม่เคยเรียนฐานข้อมูล พาผู้เรียนจากปัญหาของการเก็บข้อมูลด้วยไฟล์ ไปจนถึงการออกแบบฐานข้อมูลเชิงสัมพันธ์และการรู้จัก NoSQL ทั้ง 4 ตระกูล ผ่านกรณีศึกษาในทุกโมดูล จบหลักสูตรแล้วผู้เรียนวิเคราะห์สถานการณ์งานจริงและเลือก database model ที่เหมาะสมได้ด้วยตนเอง"
   ```
5. **Phase 6, write & verify:** module 3's Phase 2 `course-research` pass already covers it, no re-research needed. Outline, course basics, Reference Course section (textbook citation/tier + adaptation note: normalization-heavy middle compressed, NoSQL-families/CAP material kept and elaborated), and module 3's resources (CAP-theorem paper + NoSQL-families chapter, each with citation/tier/relevance note/intended use) written to `course_information.md`; set sent to instructional-designer together — no client sign-off.

## Rule

- Design in dependency order — outline, then course basics — never output-schema order, never reversed.
- Modules' summed durations don't match `course_structure.duration` → surface as a scope question (consolidate modules, cut/add a topic, flag the input) — never rescale every topic's number uniformly to force the fit.
- `course-research` only finds and hands back sources — this skill writes them, and the core reference, into `course_information.md`.
