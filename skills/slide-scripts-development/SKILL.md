---
name: slide-scripts-development
description: Use when producing a module's slide script — the slide-by-slide content and narration written into `slide-script.json`, the final deliverable for a module's slides. Always consult this skill (and `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md`) before writing `slide-script.json`, even for a module that feels straightforward — a script that gestures at what a slide is about instead of writing out what it says leaves no one able to build the slide from it without guessing.
---

# Slide Scripts Development

## Overview

Turns a module's outline, vetted resources, and learner profile into a slide script that's complete, traceable, and correctly timed, so no module is ever reviewed on content that skips scope, invents claims, or drifts on duration. Four steps in order: gather what the script must teach (outline, vetted resources, learner profile, duration — mid-pipeline already-scoped, or gathered standalone), plan the slide sequence against that outline so every topic gets a slide and none wanders past scope, size each slide's narration against its topic's share of the module's duration, write `slide-script.json` as one object per slide carrying all five schema fields, with the slide's own content as tagged elements and narration in timed beats, run structure/duration checks before treating it as done. Makes no judgment on the module's actual content, scope, resources, or duration — those come from the outline/resources/learner profile handed to it, not invented here.

## When to use

Producing a module's slide script — the content each slide puts on screen and the narration delivered against it, written into `slide-script.json`. Consult this skill and the reference doc before writing it, even for a module that feels straightforward — a script gesturing at a slide's topic instead of writing out what it says leaves no one able to build the slide from it without guessing.

## Instruction

### Step 1 — Gather what the script must teach

Gather the module's outline (topic sequence in order), vetted resources, learner profile, the course's `language`, any instructor `style` preference, and any applicable `institutional_requirement` constraint (e.g. a confidentiality rule can rule out a real-data example the outline would otherwise use). Content must come from these resources, not a fresh search or invented general knowledge.

**Write the file in the course's own `language`.** It is set in `course-input.json` and is not restated in `course_information.md`, so read it from the input rather than inferring it — and never from the language a worked example in this skill or the reference doc happens to be written in. Those examples come from courses of their own; their language carries no instruction. If the input is not to hand, match the language `course_information.md` itself is written in and say in your report which you used and why.

Also pull the module's stated duration, converted to plain minutes if not already (e.g. "2.5 ชั่วโมง" → 150) — `check_duration.py` needs it as a number.

**Mid-pipeline** (brief naming what's already settled) → outline/resources/profile guaranteed present, proceed directly.

**Standalone** — outline, resources, or learner profile missing or only gesturing at "see elsewhere" → stop, report:

- **What's missing** — outline, resources, learner profile, or the course's language.
- **Why it's needed** — every slide's content/claims trace back to the module's actual scope and vetted resources; without them there's nothing to script against.
- **Options**: ask for the missing piece directly, or run `course-design` first to produce a properly scoped outline/resources.

Never invent scope or resources to keep moving.

### Step 2 — Plan the slide sequence against the outline

Before laying out the sequence, analyze:

- Per outline topic, what the learner profile implies about depth/pace — familiar ground moves faster, genuinely new ground needs a slower build.
- Which topics need a `Demo`/`Activity`/`Workshop` slide because the module's stated activity or the objective demands a hands-on, demonstrable capability, vs. which stay conceptual.
- How each topic ties to a specific learning objective, so the mapping has something concrete to check against, not just topic labels.

Then lay out how many slides the module needs and each one's `Slide Type` (Title/Intro, Concept, Demo, Activity), mapped one-to-one against the outline's topic sequence. Check explicitly:

- A slide covering something the outline never promised — scope creep the assessment then has nothing to test against.
- An outline topic with no slide teaching it — a gap the assessment will expose later as an untraceable question.

Mark every segment boundary — each point the outline moves from one major topic to the next. Plan one generative-prompt slide/beat (predict, retrieve, self-explain, apply) at each boundary, tied to the topic just closed, before writing any narration in Step 4. A single end-of-module prompt does not cover the boundaries before it.

Catching this now is cheaper than after the deck is built.

### Step 3 — Slide Time Management

A slide's duration is a slice of its topic's duration, not an independent guess. Every content slide traces back to one outline topic; when a topic needs more than one slide, split its stated duration across them by how much of the topic each slide actually carries — a slide walking through a worked example step-by-step earns more time than a one-line recap or transition slide. Don't divide a topic's time evenly by slide count; divide by content, the same way `module duration` is earned by its topics rather than assigned by formula.

**Typical narration budget per `Slide Type`** — a sanity check on what's already written, not a target to hit exactly:

| Slide Type | Typical total narration | Notes |
|---|---|---|
| Title/Intro | ~10–20s | Framing only — module/section name, what's coming. |
| Concept | ~60–120s | Carries the actual teaching; usually earns the largest share of its topic's time. |
| Demo | ~60–120s+ | Beats should track each step being shown, not summarize the whole demo in one beat. |
| Activity/Workshop | ~20–40s instruction + the activity's own duration | The slide stays open on screen for the whole activity, not just the setup — the instructor isn't moving on to a new slide while learners work. Script it as a short instruction beat followed by one beat spanning the activity block itself, in seconds like every other marker, e.g. `[~1200s] Learners work individually on the exercise while this slide stays up: ...` for a 20-minute activity, sized to the 15–30 minute (900–1800s) band from `course-outline-instruction.md`'s Course Timeline Management. |
| Q&A / Break | ~10–20s open/close + the block's own off-slide duration | The slide stays open on screen for the whole Q&A window or break, not just the announcement — script it as a short instruction beat followed by one beat spanning the block itself, in seconds like every other marker, e.g. `[~600s] Break while this slide stays up: ...` for a 10-minute break. Size that block beat to the actual off-slide time the block takes (a stated break length, or a realistic window for questions), not a topic duration pulled from the outline — Q&A/Break has no outline topic behind it. |

**Sizing a beat itself:** a `[~Ns]` marker should match how long its own content actually takes to say at a natural teaching pace, not a round number picked first. Working reference: one clear idea in two to three sentences lands around 20–30 seconds.

**Overflow (slide runs long):** beats sum past the top of its type's band (e.g. a Concept slide past ~120s) because the topic genuinely has that much to say → don't compress to force it back in, don't leave one overloaded slide either. Split in two along a natural content break, give the new slide the next `Slide No.`, reuse the original `Slide Title` with a continuation marker (e.g. "SUMIF vs. SUM (2/2)"). Split `Slide Content` along the same break so each slide carries only the elements its own beats deliver — don't duplicate the whole original verbatim.

**Underflow (slide runs short):** beats fall well under the band because the topic is genuinely small (one-line fact, quick transition) → don't pad with filler restatement. Fold into an adjacent slide as an extra beat (a closing recap on the prior slide, an opening framing beat on the next), drop its own `Slide No.` entirely — don't keep a thin slide alive just because the outline listed it. Keep standalone only when it earns its own screen (e.g. a diagram distinct enough that merging would bury it).

**Cumulative too short:** never pad a `[~Ns]` beat with restatement/filler to hit a number. Priority order: (1) **deepen an existing slide** — find one whose topic can genuinely carry more (a step in more detail, an added resource-grounded example/use case), prefer one the outline already treats as dense/central; (2) **add or extend a `Q&A`/`Break`/`Workshop` slide** — if no slide's content can realistically carry more, add classroom time instead, per the QA/Workshop/Break guidance in `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md` (no Groundedness citation needed, it isn't a content claim).

**Cumulative too long:** never shave every beat proportionally to fit. Priority order: (1) **trim classroom time first** — a `Q&A`/`Break`/`Workshop` block running past its band, or an activity block padded past what the exercise needs, carries no outline content so it's cheapest to cut; (2) **cut the least essential beat on an overloaded slide** — a repeated recap, secondary example, tangent forward-reference, before shortening the beat carrying core teaching; (3) **cut a whole slide before thinning several** — a slide that's scope creep past the outline (a Step 2 gap in the other direction) gets cut entirely, not compensated for by shaving every slide's narration.

### Step 4 — Write `slide-script.json`

Write the file as a plain JSON array of slide objects — nothing but the array, no wrapping markdown — one object per slide, in slide order, each with exactly the five keys defined in `${CLAUDE_PLUGIN_ROOT}/skills/slide-scripts-development/slidescript_schema.json`, in this order:

`Slide No.`, `Slide Title`, `Slide Type`, `Slide Content (เนื้อหาบนสไลด์)`, `Slide Script (บทบรรยาย)`

For what belongs in each field — how `Slide Content` elements are written and how `Slide Script` narration is timed/beat-structured — see Field-by-field guidance in `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md`. Size each slide's beats against Step 3's Slide Time Management guidance, not a fixed slide-count guess.

**`Slide Content` is the slide as the learner sees it, written out** — not a brief for someone else to write it later. Compose it from the element tags below, one element per line, each line opening with its tag. **Select only the tags that slide actually uses and leave the rest out entirely** — there is no required set, and nothing to mark unused. An element may run over onto the following lines when it needs to (a code block, a table's rows); only the line that opens an element carries a tag.

| Tag | What goes after it |
|---|---|
| `[heading]` | a heading shown on the slide body, under `Slide Title` |
| `[bullet]` | one bullet, in the words printed on the slide — one tag per bullet |
| `[code]` | the snippet exactly as it appears, runnable as shown |
| `[table]` | the table's own rows, `\|`-separated, header row first — a table is content the slide states, not a graphic to be produced |
| `[diagram]` `[chart]` `[screenshot]` | **what that visual shows, spelled out** — pick the tag for the kind of visual it is, then state its content directly: `[diagram] A range of 99 rows funnels into two boxes: SUM totals all of them, SUMIF filters to the two North rows first and totals only those`. Never a directive like "insert a diagram of the pipeline" |
| `[image]` | a photograph or illustration **of the subject itself**, where seeing the real thing is part of understanding it, plus what the learner should notice in it: `[image] A bank teller's screen mid-transaction, the customer-risk flag the system raised sitting in the top-right corner`. A generic scene that could sit on any slide in any course — someone at a laptop, a handshake, an abstract network — teaches nothing and is only a job for a designer once rendered; leave it out |

**Vary the shape across the module.** A deck where every slide is a heading and three bullets reads as templated however good the wording is, and that is a `materials-engagement` failure the rubric names. Reach for the element the content actually calls for: a comparison wants `[table]`, a mechanism wants `[diagram]`, a distribution wants `[chart]`, a tool being operated wants `[screenshot]`, a real-world subject worth seeing wants `[image]`. Not every slide needs a `[heading]` either — a slide whose `Slide Title` already says it can open straight on the thing itself. Two visual elements on one slide is usually one too many, and a visual on every consecutive slide stops being a change of pace.

**A visual tag is the only record of that graphic** — there is no separate design field behind it. If a slide shows something, the tag has to say what it shows well enough that both a reader and whoever builds the deck can work from it alone.

## Goal

`modules/<module name>/slide-script.json` (passing both `validate_slidescript.py` and `check_duration.py`) exists, and Step 2's outline mapping has no gaps in either direction. `slide-script.json` is the final deliverable for a module's slides — nothing downstream renders it into a deck.

### Verification

Once written, run both checks — structure first, then timing:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/slide-scripts-development/scripts/validate_slidescript.py" "modules/<module name>/slide-script.json"
```

Catches structural problems before downstream review: missing/extra field, invalid JSON in a slide record, empty value where content required, `Slide No.` not unique/ascending, `Slide Script` narration not written as timed beats (missing leading `[~Ns]` marker, or collapsed into one block instead of a multi-line transcript log), `Slide Content` not opening with an element tag or using a tag outside the vocabulary.

```
python "${CLAUDE_PLUGIN_ROOT}/skills/slide-scripts-development/scripts/check_duration.py" "modules/<module name>/slide-script.json" <module_duration_minutes>
```

Sums every `[~Ns]` beat across every slide, flags anything outside a ±30% band around the module's stated duration; separately checks each slide's own summed beats against its `Slide Type`'s typical band from Step 3's table (e.g. a Title/Intro slide padded to 60s to help hit the module total still fails, even if the total's now in band) — together the deterministic half of the Practicality duration check. It can't tell whether an individual beat's content actually fits its claimed seconds — that's the semantic half, a human reviewer's call.

Fix everything either script flags before treating the module ready for review — the deterministic duration check is this skill's responsibility; downstream review trusts it already passed and never reruns it.

**Revising after review feedback:** treat a flag as a targeted return, not a full rewrite:

- Topic the outline promises but the script skips, or a slide wandering past scope → back to Step 2's mapping, then Step 4 to add/trim slides.
- A claim with no backing resource (Groundedness) → Step 4, cite an existing resource or flag it unsupported rather than inventing a citation.
- Pacing/tone/difficulty mismatched to the learner profile, or a per-beat pacing flag (content doesn't fit its own `[~Ns]` marker) → Step 4, rewrite the affected slide(s).
- A `check_duration.py` slide-type-band flag (e.g. a Title/Intro slide padded past ~20s to close a module-total shortfall) → Step 3's guidance (deepen a slide that can genuinely carry more, or add classroom time), then Step 4 to apply the fix — never pad the flagged slide further. Fix must land the module total in band without pushing any slide back out of its own band.

After any fix, rerun **both** scripts — a beat-level pacing fix changes that slide's timing, which can push the module's total out of band even if it was in band before.

## Example Case/Situation

A single slide record from a module teaching Excel's `SUMIF` function, showing what the Field-by-field guidance in `${CLAUDE_PLUGIN_ROOT}/reference/slide-scripts-instruction.md` produces in practice:

```json
{
  "Slide No.": 4,
  "Slide Title": "SUMIF vs. SUM: เมื่อไหร่ควรใช้อะไร",
  "Slide Type": "Concept",
  "Slide Content (เนื้อหาบนสไลด์)": "[heading] SUM รวมทุกแถว · SUMIF รวมเฉพาะแถวที่ตรงเงื่อนไข\n[bullet] SUM บวกทุกแถวในช่วงที่เลือก ไม่สนใจว่าแถวนั้นเป็นภาคไหน\n[bullet] SUMIF บวกเฉพาะแถวที่ตรงเงื่อนไขที่กำหนดไว้\n[code] =SUM(C2:C100)\n=SUMIF(A2:A100,\"เหนือ\",C2:C100)\n[screenshot] ตารางยอดขายใน Excel 3 คอลัมน์ โดยแถวที่ภาคเป็น \"เหนือ\" ถูกล้อมกรอบไฮไลต์สีเหลืองไว้ ให้เห็นว่า SUMIF หยิบเฉพาะแถวเหล่านี้ไปบวก\n[table] ภาค | พนักงาน | ยอดขาย\nเหนือ | อารีย์ | 1,200\nใต้ | บุญมี | 900\nเหนือ | จันทร์ | 1,500",
  "Slide Script (บทบรรยาย)": "[~35s] Recap & set up the problem: ทบทวน SUM ที่ใช้รวมยอดขายทั้งหมดในสไลด์ก่อนหน้า แล้วเปิดปัญหาว่าถ้าอยากรู้เฉพาะยอดขายภาคเหนือต้องทำอย่างไร นำเข้าสู่ SUMIF ในฐานะ SUM ที่มีเงื่อนไขกำกับ\n[~35s] Walk the formula: เดินตามตัวอย่างสูตร =SUMIF(A2:A100,\"เหนือ\",C2:C100) ทางขวาทีละส่วน จนผู้เรียนอ่านโครงสร้างสูตรออก\n[~10s] Forward reference: บอกว่าโครงสร้างนี้จะกลับมาอีกครั้งในโมดูลถัดไปตอนทำ dashboard สรุปยอดขายรายภาค"
}
```

## Rule

- Every slide object has exactly the five keys defined in `slidescript_schema.json`, in the specified order — no missing, extra, or reordered fields — with `Slide Script` narration written as a transcript log of timed beats (`[~Ns] ...` per line), never one continuous paragraph, and `Slide Content` written as tagged elements (`[bullet] ...` per line) drawn only from the tag list above.
- Every claim in the narration traces back to a resource gathered in Step 1 — never a fresh search or invented content (Groundedness). Every outline topic has a slide teaching it, and every slide traces back to an outline topic — no gaps, no scope creep.
- `slide-script.json` must pass both `validate_slidescript.py` (structure) and `check_duration.py` (total narration within ±30% of the module's stated duration, each slide's own narration within ±30% of its `Slide Type`'s typical band) before the module is sent for review. Per-beat pacing (does each beat's content actually fit its claimed seconds) is a human reviewer's semantic call, not checked mechanically here.
- `slide-script.json` is the final deliverable for a module's slides — nothing renders it into a deck.
- Verification means running `validate_slidescript.py` and `check_duration.py` exactly as shown, nothing else — never write/generate/run any other Bash/PowerShell/Python script to check it, no ad-hoc beat-summing or one-off JSON checks. If the two scripts' output isn't enough, read the file and check it by eye.
