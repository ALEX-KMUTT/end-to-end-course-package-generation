---
name: course-outline-instruction
description: Reference for designing the sequence of modules that make up a course — naming and describing each module, sizing its duration, ordering by dependency, and sequencing the topics within it with a per-topic time estimate. Mapped to the output schema's course.modules, module.name, module.description, module.duration, and module.outline fields.
---

# Course Outline Instruction

## Related output schema

- `course.modules` — List. The full sequence of modules that make up the course — an array of module objects.
    - `module.name` — Short text. Name of the sub-module within the course.
    - `module.description` — Long text. Description of the sub-module within the course.
    - `module.duration` — Number / Time. Estimated time needed to complete the module.
    - `module.outline` — List / Structure. Sequence of topics within the module, each topic carrying its own estimated duration, a nested breakdown of the type-labeled knowledge elements it teaches, and a prerequisite note where one applies.

`course modules`, `module name`, `module description`, `module duration`, and `module outline` are all written into `course_information.md`, as each module's entry in the `course.modules` list — not into that module's own directory. (The module's actual materials — slide script, slide file, and assessment — are written separately into `modules/<module name>/`; see `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md` and `${CLAUDE_PLUGIN_ROOT}/reference/assessment-instruction.md`.)

## Definition

**`course modules`** — the ordered list of modules that make up the course; the top-level sequencing decision of what to teach and in what order. Capped at 4 modules per course. If the content genuinely needs more room, consolidate related topics into fewer, broader modules rather than adding a 5th — the cap is on this top-level list, not on how many topics a single module's `module outline` can sequence within it.

**`module name`** — a module's title within that sequence; needs to be recognizable on its own, not just "Module 2."

**`module description`** — a module's overview, telling a learner what it covers and what the learner will learn or practice in this module.

**`module duration`** — the estimated time to complete the module; the natural sum of its own topics' content-driven durations, not a number picked first and filled in after. See Course Timeline Management below.

**`module outline`** — the sequence of topics within the module — the same sequencing move as `course modules`, one level down. Add an estimated duration to each topic; the topics' durations should sum to approximately `module duration`. Each topic nests the **knowledge elements** it's built from underneath it, one level deeper still, and carries a **prerequisite note** where one applies — see Topic Detail below.

## Topic Detail

A bare topic name and a duration tell a material developer *what* to cover and *how long* they have — not *what the topic is actually made of* or *what the learner needs already in place* to receive it. Every `module outline` topic nests two more layers of detail for that reason.

**Knowledge elements** — under each topic, list the fact/concept/principle/rule/procedure/interpersonal-skill/attitude elements it's built from, the same leaf-node tree Topic Analysis uses one level up in a full task analysis:

```
N) Topic name (~duration)
     └── [type] element
     └── [type] element
```

| Type | What it marks |
|---|---|
| `fact` | A discrete, verifiable piece of information (a name, a value, a syntax) |
| `concept` | A category or idea defined by shared characteristics |
| `principle` | A cause-effect or if-then relationship that explains *why* |
| `rule` | A mandatory constraint — must/must not, with no judgement call |
| `procedure` | A sequence of steps performed to reach an outcome |
| `interpersonal skill` | A skill exercised in interaction with other people |
| `attitude` | A disposition or professional stance the learner should adopt |
| `activity` | A workshop or exercise the learner performs to practice or apply the topic's content |

A topic usually nests 2–5 elements — enough to show what it's actually teaching underneath the headline name, not a full step-by-step script (that's still `slide-scripts-development`'s job). A topic that nests only one element is probably too narrow to be its own outline entry; consider folding it into a neighbor.

**Prerequisite note** — add `prereq:` under the topic (not per element) only when the topic depends on something *outside* the topic immediately above it in the same module's list. Sequential dependency on the preceding topic is already implied by list order and doesn't need restating. Flag the two cases task analysis also distinguishes:
- **entry requirement** — assumed present from the learner profile, not taught anywhere in this course (e.g. "prereq: basic spreadsheet navigation — entry requirement")
- **in-program dependency** — taught earlier, but in a *different* module, so the dependency isn't visible from this module's list alone (e.g. "prereq: module 1 topic 2, Cell Reference — in-program dependency")

Leave the note off entirely when the only dependency is the topic directly above it — annotating every topic against its immediate predecessor is noise, not information.

## Course Timeline Management

Duration is earned by content, not assigned by formula. A topic carrying more knowledge elements, or elements that are conceptually heavier, takes longer to teach than a topic that's a single quick fact — estimate each topic's duration from what it actually contains, and let a module's `duration` fall out as the sum of its own topics. Don't reverse the direction: picking a target length first and then dividing or stretching topics to fit it produces topics padded past what they need, or topics starved of time they genuinely require.

**Practical content comes first.** When a topic is genuinely small — one fact, one quick definition — let it stay small; when a topic is genuinely dense — several interacting concepts, a procedure with many steps — let it take the time that actually requires. Never multiply or inflate a topic's duration just to make a module or the course hit a target total; a duration that doesn't track its own content is worse than an honest mismatch against the stated total.

**Activities run 15–30 minutes**, scaled by format: an individual exercise (a quick hands-on task, a worksheet one learner completes alone) sits toward the lower end; a group workshop (discussion, case analysis, anything with a share-back or presentation) needs the coordination and group time to sit toward the higher end. Size it to what the activity actually requires to complete, not to whatever number rounds out a module.

**The course's stated total is a check, not a constraint.** Once every topic and module duration reflects its actual content, compare the modules' summed durations against `course_structure.duration`. A large mismatch is a signal worth surfacing — the objectives may need more time than the course allows, or less — but the fix is a scope conversation (consolidate modules, cut or add a topic, flag the stated duration as unworkable) never a mechanical rescaling of every topic's number until the total lines up.

**When the input is silent** — if `course_structure.duration` isn't given, estimate every duration from content the same way and let the total be whatever it honestly comes to; don't invent a target to hit, and don't leave the total unstated either.

## Quality Dimensions

- **course-outline-soundness** — Checks whether the outline holds together as a teachable sequence: nothing is used before the learner has it, each step up between modules is accounted for, a revisit adds depth rather than repeating, and the modules and topics are bounded at sizes a learner can take in — with every module giving the learner something to practise.
    - Every module containing procedures also contains an activity practicing them; every module includes at least one topic focused on practicing a learned procedure/skill.
    - Module order avoids assuming any terminology, concept, or tool before it's been introduced, unless the learner profile already states the learner has it.
    - Where a topic carries a prerequisite note, that prerequisite has been introduced at an earlier point in the course, or is something the learner profile states the learner already has.
    - Where a later module revisits a topic or knowledge element from an earlier module, its breakdown lists additional depth beyond what the earlier module had.
    - For each pair of adjacent modules, difficulty/depth steps up by an amount the topic breakdowns and prerequisite notes can account for — no unexplained jump, and no later module's knowledge-element mix drops to a lower cognitive level than an earlier module without an accompanying increase in scope.
    - Each module avoids holding so many topics that it loses a single focus; every topic is short enough to be taken in one sitting; modules are comparable enough in size that none dominates.
    - Within each module, where a topic depends on something that same module introduces, the introducing topic comes first.
    - *Good:* Joins taught before subqueries that use join syntax — a logical prerequisite the later topic cannot be understood without — and the module closes with a workshop practicing both.
    - *Bad:* A module packs six topics with no single focus, and one topic assumes a concept two modules later introduces first.

- **course-outline-time-management** — Applies only where the outline displays timing for its topics. Checks whether durations reflect what each topic actually contains, and set aside identifiable time for the learner to practise.
    - Topic or module durations vary with the number of knowledge elements they contain.
    - Procedure topics carry more time than a similar quantity of facts.
    - The outline allocates identifiable and proportionate time to learner practice — stated separately from exposition time rather than folded into it — not exposition throughout.
    - *Good:* A module's normalization topic (principle- and procedure-heavy) gets 60 minutes while an adjacent fact-only topic gets 20, and the module closes with a separately-timed practice workshop.
    - *Bad:* A module packs six principle/procedure-heavy topics into 45 minutes total with no separately-timed practice anywhere.

- **course-outline-congruence** — Checks whether the outline agrees with the two documents it answers to: every objective is reached by modules that genuinely develop it and given a share of the course matching its demand; every module earns its place against a stated objective; and the whole thing starts, paces, and omits according to what the learner profile says the learner already has.
    - Each objective's full scope is covered by the modules that serve it, with no part left unaddressed; no module exists with no objective behind it (scope creep).
    - Each module claiming to serve a given objective is substantiated by that module's own listed topics, not just its description.
    - Every objective with a doing verb has an activity somewhere in the outline where the learner performs it, not only content explaining it.
    - Each module's aggregate knowledge-element count stays teachable within that module's stated duration for a learner starting at the stated level.
    - The first module depends only on what the learner profile says the learner already has.
    - Objectives avoid assuming mastery of any skill the course itself set out to teach (no circular prerequisite).
    - Each gap or barrier the learner profile names has content in the outline that addresses it.
    - The outline avoids teaching content, tools, or terminology the profile says the learner already has, unless it states a reason for revisiting it.
    - The share of the course given to each objective matches its demand — more demanding objectives get more content than simpler ones.
    - *Good:* Every objective has at least one module, no orphan modules, and the module most central to the course's stated gap gets the largest share of time.
    - *Bad:* An objective on "data visualization" has no corresponding module, or a module reteaches a tool the profile says the learner already uses without explaining why.

- **course-outline-resource-fitness** — Applies only where the outline lists resources for its modules. Checks whether each resource is identifiable on its own terms, framed against what this module needs rather than what the source is about, given a use that's specific and distinct from its neighbours, and scoped close to the module it serves.
    - Each resource is identifiable from its own entry — naming a specific work, its author or publisher, and a locator — without consulting another document.
    - Each relevance note says what the resource gives this particular module, not what the resource itself is about.
    - Each resource carries an intended use specific enough to act on, distinct from the uses of the other resources in the same module.
    - Each resource's scope stays close to what the module covers, not a broad work cited for a narrow point without saying which part matters.
    - *Good:* A resource entry names the author, chapter, and page range, and states it's used specifically for the normalization worked example in topic 2.
    - *Bad:* A resource entry names only a website with no locator, or a relevance note that just restates the resource's title.

## Common Failure Patterns

Concrete situations to rule out during a full review, beyond what the Quality Dimensions' own Good/Bad/Partial examples already cover:

- An objective has no module teaching toward it, or a module doesn't trace back to any objective.
- A module assumes a concept no earlier module actually taught.
- An objective's demanded depth isn't matched by its module's planned activities, or the outline never ramps the learner up to a level their starting point doesn't already have.
- Module depth or sequencing has drifted from the learner profile settled at an earlier checkpoint.
- An objective was renumbered, and a module's mapping to it silently broke even though the label looks stable.

## Examples

### Course outline
```
module 1: ปัญหาของการเก็บข้อมูลด้วยไฟล์ และจุดกำเนิดของ DBMS
    module description: ปูพื้นฐานด้วยการชี้ปัญหาของการเก็บข้อมูลแบบไฟล์แยกส่วน แล้วแนะนำ DBMS ในฐานะคำตอบ ตั้งแต่แนวคิด data independence ไปจนถึงภาพรวมสถาปัตยกรรม 3 ระดับ เป็นแรงจูงใจที่โมดูลถัดไปทั้งหมดต่อยอด
    module duration: 1.5 ชั่วโมง
    module outline:
        1) ปัญหาของการเก็บข้อมูลด้วยไฟล์แบบ flat file (~20 นาที)
             └── [fact] ตัวอย่างปัญหา: ข้อมูลซ้ำซ้อน (data redundancy) เมื่อเก็บด้วยไฟล์หลายไฟล์
             └── [concept] Data redundancy และ inconsistency ที่เกิดจากการเก็บข้อมูลเดียวกันหลายที่
             └── [principle] ยิ่งข้อมูลซ้ำมาก ยิ่งเสี่ยงต่อความไม่สอดคล้องกันเมื่อแก้ไขจุดเดียวแต่ไม่ครบทุกจุด
        2) จุดกำเนิดของระบบจัดการฐานข้อมูล (DBMS) (~25 นาที)
             └── [concept] DBMS: ซอฟต์แวร์กลางที่จัดการการเข้าถึง จัดเก็บ และควบคุมความถูกต้องของข้อมูล
             └── [fact] หน้าที่หลักของ DBMS: data definition, data manipulation, data control
        3) ความเป็นอิสระของข้อมูล (Data independence) (~20 นาที)
             └── [concept] Data independence: แยกการออกแบบข้อมูลออกจากโปรแกรมที่ใช้งาน
             └── [principle] เมื่อโครงสร้างข้อมูลเปลี่ยน โปรแกรมที่เรียกใช้ผ่าน DBMS ไม่จำเป็นต้องแก้ไขตาม
        4) ภาพรวมสถาปัตยกรรมฐานข้อมูล 3 ระดับ (~30 นาที)
             └── [concept] สถาปัตยกรรม ANSI/SPARC 3 ระดับ: external, conceptual, internal
             └── [activity] Workshop: เปรียบเทียบระบบเก็บไฟล์เดิมของผู้เรียนกับสถาปัตยกรรม DBMS
module 2: ออกแบบฐานข้อมูลเชิงสัมพันธ์
    module description: สอนการออกแบบฐานข้อมูลเชิงสัมพันธ์ตั้งแต่แบบจำลองข้อมูลพื้นฐาน การทำ normalization ไปจนถึงการเขียน ER diagram และแปลงเป็นคำสั่ง SQL สร้างตารางจริง เพื่อให้ผู้เรียนออกแบบฐานข้อมูลของระบบง่ายๆ ได้เอง
    module duration: 3 ชั่วโมง
    module outline:
        1) แบบจำลองข้อมูลเชิงสัมพันธ์ (Relational model) พื้นฐาน (~30 นาที)
             └── [concept] Relation (ตาราง), tuple (แถว), attribute (คอลัมน์)
             └── [concept] Primary key และ foreign key
             └── [rule] Primary key ต้องไม่ซ้ำและห้ามเป็นค่าว่าง (NULL) เสมอ
        2) การทำ Normalization ถึง 3NF (~60 นาที)
             └── [concept] Functional dependency: attribute หนึ่งกำหนดค่าของอีก attribute ได้อย่างไร
             └── [procedure] แปลงตารางที่ไม่ normalize ให้อยู่ในรูป 1NF, 2NF, 3NF ตามลำดับ
             └── [principle] ตารางที่ไม่ normalize เสี่ยงต่อ update/insert/delete anomaly
        3) แผนภาพ Entity-Relationship (ER Diagram) (~40 นาที)
             └── [concept] Entity, attribute, relationship ในแบบจำลอง ER
             └── [procedure] เขียน ER diagram จากความต้องการของระบบที่กำหนด
        4) เขียนคำสั่ง SQL สร้างตารางจาก ER Diagram (DDL พื้นฐาน) (~50 นาที)
             └── [procedure] เขียน CREATE TABLE กำหนด primary key และ foreign key ตาม ER diagram
             └── [rule] ต้องกำหนด foreign key constraint ให้ตรงกับ primary key ของตารางอ้างอิงเสมอ
module 3: NoSQL ทั้ง 4 ตระกูล และทฤษฎีเบื้องหลัง Trade-off
    module description: พาผู้เรียนออกจากโลก relational ไปรู้จัก NoSQL ทั้ง 4 ตระกูลผ่านสถานการณ์ที่แต่ละแบบเกิดมาแก้ แล้วถอยกลับมามองทฤษฎีที่กำกับการแลกได้-แลกเสีย (ACID/BASE, CAP theorem) เพื่อให้อธิบายได้ว่าทำไมแต่ละ model จึงเหมาะกับงานคนละแบบ
    module duration: 2.5 ชั่วโมง
    module outline:
        1) ทำไม relational อย่างเดียวไม่พอ (~10 นาที)
             prereq: module 2, ออกแบบฐานข้อมูลเชิงสัมพันธ์ — in-program dependency (ต้องเข้าใจ relational ก่อนจึงเห็นข้อจำกัดของมัน)
             └── [fact] ข้อจำกัดของ relational เมื่อข้อมูลมีขนาดใหญ่มากหรือ schema เปลี่ยนบ่อย
             └── [principle] การ scale แนวนอน (horizontal) ทำได้ยากในโมเดล relational แบบดั้งเดิม
        2) Key–value store + เคส session/cache (~15 นาที)
             └── [concept] Key–value store: เก็บและค้นคืนข้อมูลด้วย key เดียว ไม่มี schema ตายตัว
             └── [fact] ตัวอย่างการใช้งานจริง: เก็บ session ผู้ใช้, cache ผลลัพธ์ที่เรียกซ้ำบ่อย
        3) Document store + เคส catalog สินค้า (~20 นาที)
             └── [concept] Document store: เก็บข้อมูลเป็นเอกสาร (เช่น JSON) ที่แต่ละรายการมีโครงสร้างต่างกันได้
             └── [fact] ตัวอย่างการใช้งานจริง: แคตตาล็อกสินค้าที่แต่ละสินค้ามีแอตทริบิวต์ไม่เท่ากัน
        4) Wide-column store + เคส time-series (~15 นาที)
             └── [concept] Wide-column store: จัดเก็บแบบคอลัมน์เพื่อ query และเขียนข้อมูลปริมาณสูงต่อวินาที
             └── [fact] ตัวอย่างการใช้งานจริง: ข้อมูล time-series จากเซนเซอร์หรือ log ระบบ
        5) Graph database + เคส social network (~15 นาที)
             └── [concept] Graph database: จำลองข้อมูลเป็น node และ relationship โดยตรง
             └── [fact] ตัวอย่างการใช้งานจริง: เครือข่ายเพื่อนใน social network, ระบบแนะนำสินค้า
        6) ACID กับ BASE (~20 นาที)
             └── [concept] ACID: Atomicity, Consistency, Isolation, Durability — การรับประกันของ relational database
             └── [concept] BASE: Basically Available, Soft state, Eventual consistency — การรับประกันที่ NoSQL ส่วนใหญ่เลือกแทน
             └── [principle] ระบบที่เลือก BASE แลกความสอดคล้องทันทีเพื่อความพร้อมใช้งานและความเร็วที่สูงกว่า
        7) CAP theorem (~25 นาที)
             └── [principle] CAP theorem: ระบบกระจายศูนย์เลือกได้อย่างมากสองจากสาม — Consistency, Availability, Partition tolerance
             └── [rule] เมื่อเกิด network partition ต้องเลือกระหว่าง Consistency กับ Availability เสมอ ไม่มีทางเลือกที่สาม
        8) Mini-case: จับคู่สถานการณ์เข้ากับตระกูล NoSQL (~30 นาที)
             prereq: หัวข้อ 1–7 ในโมดูลนี้ทั้งหมด — in-program dependency (ต้องใช้ทั้ง 4 ตระกูลและทฤษฎีเพื่อวิเคราะห์สถานการณ์)
             └── [activity] Workshop: แบ่งกลุ่มวิเคราะห์สถานการณ์งานจริง 3 เคส แล้วนำเสนอตระกูล NoSQL ที่เลือกพร้อมเหตุผล
             └── [procedure] วิเคราะห์สถานการณ์งานจริง ระบุลักษณะข้อมูลและความต้องการ (consistency/latency/scale)
             └── [procedure] จับคู่สถานการณ์กับตระกูล NoSQL ที่เหมาะสมพร้อมให้เหตุผลอ้างอิงทฤษฎี
module 4: วิเคราะห์สถานการณ์จริงและเลือก Database Model ที่เหมาะสม
    module description: บทสรุปของหลักสูตรที่ผสานทั้ง relational และ NoSQL เข้าด้วยกัน ผ่านกรอบวิเคราะห์ requirement และกรณีศึกษาระบบจริง ปิดท้ายด้วย workshop ที่ผู้เรียนเลือกและให้เหตุผล database model ของระบบที่ตนเองสนใจเอง
    module duration: 3 ชั่วโมง
    module outline:
        1) กรอบการวิเคราะห์ requirement ของระบบข้อมูล (~30 นาที)
             prereq: module 2 และ module 3 ทั้งหมด — in-program dependency (ต้องใช้ทั้งความรู้ relational และ NoSQL เพื่อวิเคราะห์)
             └── [concept] มิติที่ใช้พิจารณา: ปริมาณข้อมูล, ความถี่ในการอ่าน/เขียน, ความต้องการ consistency, การขยายระบบ (scalability)
             └── [procedure] ตั้งคำถามวิเคราะห์ requirement จากสถานการณ์ทางธุรกิจที่กำหนด
        2) กรณีศึกษา: ระบบสั่งซื้อสินค้าอีคอมเมิร์ซ (~40 นาที)
             └── [fact] ตัวอย่างจริง: ระบบสั่งซื้อใช้ relational (ธุรกรรมต้อง consistency สูง) ร่วมกับ key–value cache (session ผู้ใช้)
             └── [procedure] วิเคราะห์และเลือก database model ผสมสำหรับระบบอีคอมเมิร์ซ
        3) กรณีศึกษา: ระบบแนะนำสินค้าและเครือข่ายผู้ใช้ (~40 นาที)
             └── [fact] ตัวอย่างจริง: ระบบแนะนำสินค้าใช้ graph database จำลองความสัมพันธ์ผู้ใช้-สินค้า
             └── [procedure] วิเคราะห์และเลือก database model จากลักษณะความสัมพันธ์ของข้อมูล
        4) Capstone: นำเสนอการเลือก Database Model สำหรับระบบของตนเอง (~70 นาที)
             └── [activity] Workshop: แต่ละกลุ่มวิเคราะห์ระบบที่ตนเองสนใจ เลือก database model พร้อมเหตุผล แล้วนำเสนอ
             └── [procedure] สรุปเหตุผลการเลือก database model โดยอ้างอิงทฤษฎี ACID/BASE และ CAP theorem จาก module 3
```

Each module's duration here is the sum of its own topics — module 1's 20+25+20+30, module 4's 30+40+40+70 — not a number assigned first and filled in after. The four totals (1.5+3+2.5+3 = 10 hours 5 minutes) happen to land close to a stated `course_structure.duration` of 10 hours; that's a coincidence worth noting, not a target this design worked backward from.

### One module
```
module 3: NoSQL ทั้ง 4 ตระกูล และทฤษฎีเบื้องหลัง Trade-off
    module description: พาผู้เรียนออกจากโลก relational ไปรู้จัก NoSQL ทั้ง 4 ตระกูลผ่านสถานการณ์ที่แต่ละแบบเกิดมาแก้ แล้วถอยกลับมามองทฤษฎีที่กำกับการแลกได้-แลกเสีย (ACID/BASE, CAP theorem) เพื่อให้อธิบายได้ว่าทำไมแต่ละ model จึงเหมาะกับงานคนละแบบ
    module duration: 2.5 ชั่วโมง
    module outline:
        1) ทำไม relational อย่างเดียวไม่พอ (~10 นาที)
             prereq: พื้นฐานตาราง/schema เชิงสัมพันธ์ (SQL, primary key) — entry requirement
             └── [fact] ข้อจำกัดของ relational เมื่อข้อมูลมีขนาดใหญ่มากหรือ schema เปลี่ยนบ่อย
             └── [principle] การ scale แนวนอน (horizontal) ทำได้ยากในโมเดล relational แบบดั้งเดิม
        2) Key–value store + เคส session/cache (~15 นาที)
             └── [concept] Key–value store: เก็บและค้นคืนข้อมูลด้วย key เดียว ไม่มี schema ตายตัว
             └── [fact] ตัวอย่างการใช้งานจริง: เก็บ session ผู้ใช้, cache ผลลัพธ์ที่เรียกซ้ำบ่อย
        3) Document store + เคส catalog สินค้า (~20 นาที)
             └── [concept] Document store: เก็บข้อมูลเป็นเอกสาร (เช่น JSON) ที่แต่ละรายการมีโครงสร้างต่างกันได้
             └── [fact] ตัวอย่างการใช้งานจริง: แคตตาล็อกสินค้าที่แต่ละสินค้ามีแอตทริบิวต์ไม่เท่ากัน
        4) Wide-column store + เคส time-series (~15 นาที)
             └── [concept] Wide-column store: จัดเก็บแบบคอลัมน์เพื่อ query และเขียนข้อมูลปริมาณสูงต่อวินาที
             └── [fact] ตัวอย่างการใช้งานจริง: ข้อมูล time-series จากเซนเซอร์หรือ log ระบบ
        5) Graph database + เคส social network (~15 นาที)
             └── [concept] Graph database: จำลองข้อมูลเป็น node และ relationship โดยตรง
             └── [fact] ตัวอย่างการใช้งานจริง: เครือข่ายเพื่อนใน social network, ระบบแนะนำสินค้า
        6) ACID กับ BASE (~20 นาที)
             └── [concept] ACID: Atomicity, Consistency, Isolation, Durability — การรับประกันของ relational database
             └── [concept] BASE: Basically Available, Soft state, Eventual consistency — การรับประกันที่ NoSQL ส่วนใหญ่เลือกแทน
             └── [principle] ระบบที่เลือก BASE แลกความสอดคล้องทันทีเพื่อความพร้อมใช้งานและความเร็วที่สูงกว่า
        7) CAP theorem (~25 นาที)
             └── [principle] CAP theorem: ระบบกระจายศูนย์เลือกได้อย่างมากสองจากสาม — Consistency, Availability, Partition tolerance
             └── [rule] เมื่อเกิด network partition ต้องเลือกระหว่าง Consistency กับ Availability เสมอ ไม่มีทางเลือกที่สาม
        8) Mini-case: จับคู่สถานการณ์เข้ากับตระกูล NoSQL (~30 นาที)
             prereq: หัวข้อ 1–7 ในโมดูลนี้ทั้งหมด — in-program dependency (ต้องใช้ทั้ง 4 ตระกูลและทฤษฎีเพื่อวิเคราะห์สถานการณ์)
             └── [activity] Workshop: แบ่งกลุ่มวิเคราะห์สถานการณ์งานจริง 3 เคส แล้วนำเสนอตระกูล NoSQL ที่เลือกพร้อมเหตุผล
             └── [procedure] วิเคราะห์สถานการณ์งานจริง ระบุลักษณะข้อมูลและความต้องการ (consistency/latency/scale)
             └── [procedure] จับคู่สถานการณ์กับตระกูล NoSQL ที่เหมาะสมพร้อมให้เหตุผลอ้างอิงทฤษฎี
```

The Mini-case topic's 30-minute estimate sits at the top of the activity band — a group workshop analyzing three cases with a presentation earns that, where an individual exercise covering the same material would earn less.


