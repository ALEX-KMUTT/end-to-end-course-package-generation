---
name: slide-scripts-instruction
description: Reference for writing the lecture script / instructor notes accompanying each slide, mapped to the output schema's module.slideScript field.
---

# Slide Scripts Instruction

## Related output schema

- `module.slideScript` — Array (JSON). The slide's own on-screen content plus the lecture script / instructor notes accompanying it. Written as its own file inside the module's directory — the final deliverable for that module's slides, e.g. `modules/<module name>/slide-script.json`.

## Definition

**`module slideScript`** — the module's deck written out, slide by slide, not a speaking script written alongside a separately-designed deck. Each record pairs the slide's own on-screen content — the `Slide Content (เนื้อหาบนสไลด์)` field — with a timed breakdown of how that page's time is spent — the `Slide Script (บทบรรยาย)` field — so the deck and the classroom time are never designed independently of each other. What the slide shows lives in the content field and nowhere else; there is no separate design spec beside it. Written as a transcript log — a sequence of timed beats in delivery order — rather than one continuous paragraph, so pacing and topic sequencing are visible at a glance; see the Examples section below.

## Field-by-field guidance

Everything a slide record puts in front of a learner — `Slide Title`, `Slide Content`, `Slide Script` — is written in the course's own `language` from `course-input.json`. The worked examples below are drawn from courses with languages of their own; copy their structure, never their language.

What belongs in each of the five keys on a slide object:

- **`Slide No.`** — sequential, starting at 1, matching the module's planned slide sequence.
- **`Slide Title` / `Slide Type`** — from that plan (e.g. Title/Intro, Concept, Demo, Activity, Q&A, Workshop, Break).
- **`Slide Content`** — the slide as the learner sees it, written out, not a brief for someone else to write it later. One element per line, each line opening with its element tag; an element may run over onto the following lines (a code block, a table's rows). **Select only the tags that slide actually uses and leave the rest out** — there is no required set and nothing to mark unused. Text tags: `[heading]` a heading under `Slide Title`; `[bullet]` one bullet in the words printed on the slide, one tag each; `[code]` the snippet exactly as it appears; `[table]` the table's own `|`-separated rows, header first — a table is content the slide states, not a graphic to be produced. Visual tags: `[diagram]`, `[chart]`, `[screenshot]` — pick the one matching the kind of visual, then **state what it shows in spelled-out detail** so a reader grasps the slide without seeing it (`[diagram] A range of 99 rows funnels into two boxes: SUM totals all of them, SUMIF filters to the two North rows first and totals only those`), never a directive like "insert a diagram of the pipeline". `[image]` is for a photograph or illustration **of the subject itself**, where seeing the real thing is part of understanding it, and it says what to notice: `[image] A bank teller's screen mid-transaction, the customer-risk flag the system raised sitting in the top-right corner`. A generic scene that would fit any slide in any course teaches nothing and only becomes a job for a designer once rendered — leave it out. Vary which elements a slide uses across the module; a deck of identical heading-and-bullets slides is what `materials-engagement` calls templated, and two visual elements on one slide is usually one too many. A visual tag is the only record of that graphic, so it has to carry enough for both a reader and whoever builds the deck: what it depicts, how its parts relate, and what the learner is meant to see in it.
- **`Slide Script`** — a detailed, timed breakdown of how that slide's page time is spent, not a verbatim spoken transcript. Grounded in this module's resources — every beat stating a resource-backed claim includes that resource's `Link/Citation` URL inline in the beat's own text, not left implicit for a reader to cross-reference against `module resources` elsewhere, e.g. `[~30s] Introduce the CAP tradeoff: ... (https://dl.acm.org/doi/10.1145/564585.564601)`. Written as a transcript log of beats, each opening with its approximate duration in brackets, e.g. `[~20s] Recap: ...` followed by `[~30s] Introduce SUMIF: ...`. Size a slide's beats against its topic's per-topic duration from the module outline (`${CLAUDE_PLUGIN_ROOT}/reference/course-outline-instruction.md`), not a fixed slide-count guess — see the slide-scripts-development skill's Step 3, Slide Time Management, for how that sizing works.
- **QA / Workshop / Break slides** — when the outline's topics don't add up to the module's full stated duration on their own, add dedicated slides (`Slide Type` `Q&A`, `Workshop`, or `Break`) with their own timed beats to close the gap, instead of stretching content beats past what's realistically sayable. No Groundedness citation needed — it's classroom time, not a content claim — but the beats still count toward the module's total duration check. Place `Break` right before a module's heaviest sustained-focus segment (a capstone, a long workshop), not wherever the duration gap happens to fall.
- **Workshop / Activity materials** — any material a `Workshop` or `Activity` slide has the learner use must be self-contained on the slide itself, unless it's listed as a downloadable asset in `course_information.md`'s Module Resources — never referenced as if it already exists somewhere it doesn't.

## Quality Dimensions

- **materials-cognitive-load** — Checks whether the narration adds to the on-slide text instead of repeating it, and only reasons with a term's meaning once that term has been formally defined.
    - Narration paraphrases on-slide text rather than reciting it word-for-word.
    - Where narration covers the same point as the slide text, it adds something genuinely new — a causal reason, a concrete example, a consequence, or a worked step — not just a synonym-swapped restatement.
    - For slides carrying code, tables, or diagrams, the narration interprets and walks through that content rather than reading it aloud verbatim.
    - Narration may preview a term as an upcoming topic before its defining slide, but never reasons with or relies on that term's meaning before it's been formally defined.
    - No acronym or shorthand is used for a term before the full term has been introduced earlier in the deck.
    - *Good:* A slide's table lists ACID vs. BASE properties; the narration explains why each BASE property trades off against ACID rather than reading the table's rows aloud.
    - *Bad:* Narration reads a bullet back verbatim with no added reasoning, or uses "CAP" as shorthand two slides before the term is spelled out and defined.

- **materials-groundedness** — Checks whether factual claims in the slide script are correct and traceable to admitted sources, and whether the material itself is grounded in credible, current, accessible references and informed by comparable existing course materials — not just internally plausible.
    - Every factual claim traces to an admitted source or verifiable background knowledge.
    - No well-cited but false claims pass merely because a citation is present.
    - Claims requiring current information are checked, not assumed.
    - The material's treatment of the topic is informed by how comparable, credible existing course materials handle the same topic — not built with no reference point.
    - Underlying resources for factual claims are reliable, up-to-date, and sufficiently credible.
    - Underlying resources are actually accessible — no dead links, no paywall blocking a typical instructor/learner.
    - Each underlying resource clearly and directly supports the specific claim it's attached to, not just the general topic area.
    - *Good:* Formula explanation matches a cited, current, freely accessible tutorial, and its framing is consistent with how comparable course materials treat the topic.
    - *Bad:* Slide states an outdated statistic as current fact, with no comparable-material benchmark consulted.

- **materials-practicality** — Checks whether the material is deliverable within its stated time for the stated learner profile, and whether it's instructionally sufficient on its own — a learner who attentively goes through the script should be able to actually achieve the objective, not merely have been exposed to it, without depending on a skilled instructor to fill the gaps.
    - Per-beat pacing markers are realistic for the content density they carry.
    - Total slide time for the whole module sums to within ±30% of the stated module duration — individual beats/topics may shift freely from the outline's time plan, but the module total should hold to this tolerance.
    - Complexity matches instructor style/learner profile preferences.
    - The script's explanation is self-sufficient enough that an attentive learner going through it alone could achieve the objective — the material should compensate for a mediocre live delivery, not assume a skilled instructor fills the gaps.
    - Each beat's words-per-minute (word count ÷ marked duration in minutes) sits roughly between 90 and 180 — neither cramming more talk than a presenter can comfortably speak, nor stretching a few words over far more time than they need.
    - Where a beat covers non-narration activity (a demo, a code walkthrough, a pause for student work), its marked time accounts for that activity alongside the spoken words, not just the words.
    - A beat paraphrases a slide's table/card/diagram content in full sentences rather than gesturing at it ("read off the numbers here," "these five scenarios") without actually stating it.
    - Every task or question the narration assigns the learner also comes with a complete model answer or worked solution stated in the narration itself, not left implied.
    - Every specific value, scenario, or prompt a learner needs to complete an assigned activity is stated in the narration itself, not only present in the slide's visual table/card/diagram.
    - *Good:* A 45s beat covering one worked example for a beginner audience, and the module's total time is within 30% of plan; the script's explanation alone would get a learner to the objective.
    - *Bad:* A 10s beat covering three formulas and a common mistake, and the script assumes a live instructor will unpack it — reading it alone wouldn't get a learner to the objective.

- **materials-engagement** — Checks whether the slide script's framing, examples, and tone would hold the target learner's attention, independent of live delivery or interactivity.
    - Examples are contextualized to the learner profile's actual work/interests, not generic.
    - Content varies in presentation (not uniformly dry recitation of facts).
    - Framing gives the learner a reason to care about the content, not just a list of facts.
    - Consecutive slides differ in their actual instructional action (defining, demonstrating, questioning, contrasting, summarizing) — judged by what the narration actually does, not by the `Slide Type` label alone.
    - The module includes at least one worked-example move and one check-for-understanding move, distinct from plain explanation, each with its own scripted beats.
    - The opening slide names a concrete, topic-specific reason to care (a problem, scenario, or stake) — not a generic hook swappable to any subject — and states the specific capability the learner walks out with, tied to content the slides actually deliver.
    - Generative prompts (predict, retrieve, self-explain, apply) appear at more than one point across the module, each requiring an active response rather than a passive rhetorical question read aloud.
    - Each major topic transition (segment boundary) carries its own generative prompt tied to the topic just closed — one prompt shared across the whole module doesn't satisfy every boundary.
    - *Good:* SUMIF explained via a payroll scenario for an office-staff learner profile.
    - *Bad:* SUMIF explained via abstract syntax only, no scenario.

- **materials-explanation-quality** — Checks the depth of the explanations themselves: causal reasoning over restatement, misconceptions named and explained rather than just labeled wrong, and worked examples that show their intermediate steps before independent practice.
    - For a multi-step process, the script explains why each step leads to the next, not only lists the steps in sequence.
    - For a procedure or code slide, the script explains why each step works (the underlying mechanism), not just narrates the actions taken.
    - Where slide content states a definition or term, the paired script adds a causal mechanism beyond that definition, not just repeats it in spoken form.
    - Where a misconception is named, the script explains the reasoning for why it's wrong, not just labels it incorrect.
    - For a topic prone to a known learner misconception, some slide's script explicitly states the specific wrong belief a learner might hold before correcting it, rather than skipping straight to the right account.
    - A worked example shows the intermediate reasoning steps taken to reach the result, not only the final answer.
    - A worked example's script lands before any independent-practice or assessment prompt on that same procedure, never after or missing.
    - *Good:* Before teaching the correct join type, the script names the specific wrong assumption learners tend to make (e.g. "INNER JOIN keeps unmatched rows too") and explains why it's wrong.
    - *Bad:* The script labels a common mistake "incorrect" without ever stating what the mistake is or why it's wrong.

## Common Failure Patterns

Concrete situations to rule out during a full review, beyond what the Quality Dimensions' own Good/Bad/Partial examples already cover:

- A factual claim on a slide doesn't hold up against its cited source or a targeted search, even when the citation looks solid.
- The treatment isn't benchmarked against any comparable existing resource, or a cited source is outdated, low-credibility, or not actually specific to the claim it backs.
- A beat's `[~Ns]` marker claims less time than its content plausibly needs for this learner profile.
- The module's total narration time falls outside the stated duration's ±30% tolerance.
- A learner reading only the script, with no live instructor, couldn't reach the objective from the script alone.
- A demo or activity uses a variable before any earlier line/slide defines it, or the demo code contradicts a rule the module states elsewhere.
- A stretch of the script reads as mechanical fact-listing with no relevance hook for this audience, or a recurring example just recomputes the same thing each time it reappears, with nothing new added.
- An outline topic, duration, or policy value referenced in the script is a stale copy of a source that's since changed.
- A reference like "the previous slide" or a slide-number pointer no longer resolves correctly after an insertion or reorder.
- The script was just pacing-compressed, and the compression quietly dropped a grounding/evidence requirement along with the time.
- A Workshop/Activity slide references material as if it's already supplied, but it's neither built on the slide nor listed as a Module Resource asset.
- A module with a capstone or other heavy sustained-focus segment has no `Break` placed right before it, even if the module has a `Break` elsewhere.
- A single generative prompt sits at the end of the module covering all topics, instead of one at each segment boundary.

## Examples

### slide-script.json

A single slide record — one element of the JSON array a module's `slide-script.json` holds.

```json
{
  "Slide No.": 12,
  "Slide Title": "ACID vs. BASE: แลกอะไรเพื่ออะไร",
  "Slide Type": "Concept",
  "Slide Content (เนื้อหาบนสไลด์)": "[heading] ACID กับ BASE: หลักประกันคนละชุด สำหรับเป้าหมายคนละอย่าง\n[bullet] Relational database รับประกันแบบ ACID — ทุกธุรกรรมต้องถูกต้องครบถ้วนทันทีที่จบ\n[bullet] NoSQL ส่วนใหญ่เลือก BASE แทน — ยอมให้ข้อมูลไม่ตรงกันชั่วคราว เพื่อแลกกับความพร้อมใช้และการขยายตัว\n[table] ACID (relational) | BASE (NoSQL ส่วนใหญ่)\nAtomicity — ธุรกรรมสำเร็จทั้งหมดหรือไม่สำเร็จเลย | Basically Available — ระบบตอบได้เสมอ แม้บางส่วนล่ม\nConsistency — ข้อมูลถูกต้องตามกฎทุกจุดเวลา | Soft state — สถานะเปลี่ยนเองได้แม้ไม่มีคำสั่งใหม่\nIsolation — ธุรกรรมพร้อมกันไม่กวนกัน | Eventual consistency — สุดท้ายทุกก๊อปปี้จะตรงกัน แต่ไม่ใช่ทันที\nDurability — จบแล้วข้อมูลไม่หาย แม้ไฟดับ |",
  "Slide Script (บทบรรยาย)": "[~35s] Recap & set up the problem: ทบทวนตระกูล NoSQL ทั้ง 4 แบบที่เพิ่งเรียนไป แล้วเปิดคำถามว่าระบบเหล่านี้แลกอะไรไปเพื่อให้ scale และเร็วขึ้นกว่า relational\n[~40s] Walk the comparison: เดินตามตารางเทียบ ACID (Atomicity, Consistency, Isolation, Durability) ฝั่งซ้ายกับ BASE (Basically Available, Soft state, Eventual consistency) ฝั่งขวาทีละแถว\n[~10s] Forward reference: บอกว่าการแลกนี้จะถูกอธิบายเป็นทฤษฎีทางการในสไลด์ถัดไปด้วย CAP theorem (https://dl.acm.org/doi/10.1145/564585.564601)"
}
```
