---
name: read-testing
description: Use to test reading and learning through the assembled course, exactly as the target learner would experience it start to finish — first checking whether the course actually fits the learner's real need, then working through every module and its assessment. Use once course_information.md and every module's materials are on disk, to catch confusion, pacing problems, and gaps between what's taught and what's assessed before the course ships.
---

# Read Testing

## Overview

Catches, before a course ships, the confusion, pacing problems, and fit-and-assessment gaps that only surface when someone actually learns the course start to finish as its target learner would. Three phases in order: Phase 0 confirms the finished course package — `course_information.md` and every module's materials — is actually on disk; Phase 1 has the agent inhabit the target learner's persona to predict their real need and struggle point, then judges whether the course as described fits that need; Phase 2 is the comprehensive walkthrough — reading `course_information.md` for the overview, then iterating module by module (recapping what each should deliver against `course-package-coherence` before reading its slide script and assessment, so coherence is checked in the moment, not bolted on after), finally stepping back to determine defect vs. improvement — cumulative pacing, whether Phase 1 predictions held up, every finding reported as a concrete traceable note. Makes no judgment on what to do with findings — deciding whether/how to revise a module's script or assessment belongs to whoever owns the course's content.

## When to use

Once `course_information.md` and every module's materials (`slide-script.json`, `assessment.json`) are on disk — fully inhabiting the target learner's perspective throughout. Always the full read-test — don't spot-check a module or two and call it done; the seams this skill catches only surface across the whole course, read in order.

## Instruction

Two working modes:

1. **Initial/final full read-test** — run Phases 0–2, walk the complete course from the learner's perspective. First read-test, and the final release candidate.
2. **Revision read-test** — inspect only changed content and its directly affected learner experience. After a revision to an already tested package.

### Revision mode

Revision mode only applies when this checkpoint carries `instructional-designer`'s agent-resolved context (a prior round's feedback file, `changed_inputs`, or resolved checkpoint paths) — invoked standalone with none of that, always run the full read-test (Phases 0–2 in full). When present, use `changed_inputs` to reread changed modules and affected transitions/assessments.

On a full read-test, finding a friction point isn't a reason to stop — walk every module through Phase 2 in full, report every finding, not just the first. Maximize this pass's coverage; a revision read-test is only as fast as the issues the first pass missed.

- Recheck cumulative pacing only when timing, breaks, order, or assessment-time policy changed.
- Preserve the prior Phase 1 fit judgment unless its inputs changed.
- Regenerate blind assessment records only when the assessment or supporting teaching content changed.

Three phases, in order: Phase 0 confirms there's a finished course to test; Phase 1 decides whether the course is even the right fit for the learner; Phase 2 is the full walkthrough, which only makes sense once Phase 1 has established what the learner actually came for.

### Initial review checklist

Before reporting round 1 (or standalone) findings, confirm none of these situations are present in the read-test just completed — each is a concrete failure pattern to rule out, not a restatement of Phase 2's procedure:

- [ ] The predicted learner need and struggle point were never recorded before the module loop started
- [ ] A module's slide script has genericized, narrowed, or widened its topic away from the specific claim its objective demands
- [ ] The pace through a module runs rushed or padded against what the learner profile would need
- [ ] A confusion a re-read doesn't resolve, or an explanation assumes something no earlier module taught
- [ ] A quiz question's marked answer isn't actually earned by what the slide script taught — undersold, contradicted, or another option just as defensible
- [ ] A question is ambiguous, mis-worded, or admits more than one defensible reading, independent of whether the content was taught
- [ ] A question tests something adjacent to what the module was supposed to cover, not the module's actual topic
- [ ] `assessment.blind.json` was answered from memory instead of being generated fresh and saved with `your_answer` before the real file was opened
- [ ] The course's total duration doesn't feel right once you've actually spent that time in it, even though each module's stated duration sums correctly
- [ ] A Phase 1 struggle prediction didn't happen, or something unpredicted turned out worse — both need reporting, not just confirmed predictions

### Phase 0 — Check the package actually exists

**Mid-pipeline** (dispatch names a finished `output_directory`, past its package-level QA gate) → skip this check, go to Phase 1.

**Standalone** — check `course_information.md` and every module's `slide-script.json`/`assessment.json` are actually on disk in `output_directory`. Anything missing → stop, report:

- **What's missing** — the specific module(s)/file(s) not on disk.
- **Why it's needed** — a read-test simulates a learner going through the finished course start to finish; a partial package can only be spot-checked, which this skill isn't built to do.
- **Options**: run **course-development** to finish the missing module(s); use **build-course** if the course isn't finished yet (detects existing output, resumes from the first incomplete phase); or ask for the correct, complete `output_directory`.

Never skip or fabricate a module's content to complete the walkthrough.

### Phase 1 — Predict the need, check the fit

Before touching any module's materials, simulate the learner: fully inhabit the persona in `course_information.md`'s learner profile — background, role, expertise level, no more and no less. In that persona, predict two things:

- **The question or need query** that would actually bring this learner to search for a course like this — what they'd type into a search bar or ask a colleague, in their own words, not the course's marketing language.
- **Where this learner would expect to struggle** — a topic that looks like it skips a prerequisite, an objective ambitious for the stated duration, anything reading as a mismatch before seeing a single module's content.

Then read `course_information.md` in full — profile, objectives, outline — and answer, still in persona: does this course actually address the predicted need, or not? Record that fit judgment; not a rubber stamp — a well-built course answering a different question than this learner has is itself a finding. Both predictions carry into Phase 2 step 3, so state them concretely enough to be checked against what the course actually delivers.

### Phase 2 — Comprehensive learning pipeline

The comprehensive core of read-testing — the step a component-by-component review can't substitute for.

1. **Read `course_information.md` for the course overview.** Profile, objectives, outline in full — the same document Phase 1 read for fit, reread here as the map of what each module should deliver, so step 2.1 has something concrete to summarize per module.

2. **Iterate learning each module, start to finish, in actual course order.** Module 1 through the last, letting fatigue, accumulated context, and pacing carry over between modules like a real learner — not resetting fresh at each one. For every module, in order:

   - **2.1 — Summarize the topic to check**, from what step 1 already read:
     - **The specific claim** this module should deliver, in one sentence tied to its objective(s) — not a broadened/narrowed paraphrase, not just the general topic area.
     - **Why it sits here** — a logical prerequisite for what follows, or a deliberate learning-effectiveness choice (e.g. a motivating case before theory). "No particular reason" is already a finding.
     - **The pace you'd expect**, given the learner profile, so 2.2 can tell later if it actually ran rushed or padded.

   - **2.2 — Read the slide script.** Open `modules/<module name>/slide-script.json`, read in full as the narration is meant to be delivered, check against the 2.1 summary: does it still teach the specific claim expected, or has it genericized/drifted/narrowed/widened into something adjacent? Does pace match what's expected, or run rushed/padded? Does it ever tell the learner how its activities/assessment connect back to the objective, or is that link only inferable? Separately: any confusion a re-read doesn't resolve, or an explanation assuming something no earlier module taught?

   - **2.3 — Attempt the assessment blind, then grade and judge it.** Before opening the real file, generate an answer-free copy:

     ```
     python "${CLAUDE_PLUGIN_ROOT}/skills/read-testing/scripts/strip_answers.py" "modules/<module name>/assessment.json"
     ```

     Writes `modules/<module name>/assessment.blind.json` with every question's `answer` field removed.

     - Open `assessment.blind.json` only. For every question, decide your own answer using nothing but the slide script (2.2) and the 2.1 summary. Write it into the question's entry (`"your_answer"` field).
     - Only once every question has a saved `your_answer`, open the real `assessment.json`, grade against `pass_score`, comparing each `your_answer` to the marked `answer` question by question. Keep `assessment.blind.json` on disk afterward, `your_answer` fields and all — it's the record of the blind attempt, not something to clean up.
     - Independent of whether you personally got it right: is the marked `answer` actually correct and clearly earned by the slide script — or does the material undersell it, contradict it, or leave another option just as defensible? Is the question itself ambiguous, mis-worded, or admitting more than one defensible reading, independent of whether the content was taught? Check against the 2.1 summary — testing this module's actual topic, or something merely adjacent?
     - Flag any question failing these checks — including one answered "correctly" if the marked answer isn't well-earned, and one answered "incorrectly" only because the blind attempt genuinely couldn't be earned from the material as written.

   Note the exact location (module, slide, question) for anything flagged across 2.1–2.3 — a vague "this felt off around the middle" is not something anyone downstream can act on.

3. **Determine what is the defect and what needs improvement.** Once every module is walked through, step back and compile findings — a few things are only visible across the whole course:
   - **Cumulative pacing** — does the total duration feel right once you've actually spent that time in it, not just as a sum of stated durations?
   - **Your Phase 1 predictions** — did the fit judgment hold up, did predicted friction points actually happen, did anything unpredicted turn out worse? All three are signal; a prediction that didn't pan out is still worth noting as a false alarm, not silently dropped.

   Then **report — flag it, don't fix it.** Job ends at reporting, not revising. Hand every finding back as a concrete, traceable note — which module, which slide/question, what happened, why it matters to a learner with this profile — like describing it to a colleague, not a generic "needs improvement." Report friction even when minor — a finding quietly talked out of reporting is exactly what reaches an actual learner; leave the call on what's worth revising to whoever owns the content. Resist editing the slide script or assessment yourself, even when the fix looks obvious — that decision belongs to them.

## Goal

A complete read-test on record: a Phase 1 fit judgment against a predicted learner need, the course overview read once more as the module-loop map, every module walked through with its topic summarized (2.1) before its slide script (2.2) and assessment (2.3) were checked against that summary, each module's `assessment.blind.json` kept on disk as the record of that blind attempt, a full set of findings — fit, friction, coherence, seams — reported as concrete, traceable notes.

### Verification

- `course_information.md` read for the overview before the module loop began, not skipped in favor of Phase 1 memory.
- Full read-test: every module walked through in actual course order, not sampled/reordered, with 2.1's summary written *before* that module's slide script/assessment were opened — not backfilled. Revision read-test: every changed module and its affected transitions/assessments (per `changed_inputs`) walked the same way — an unchanged module outside scope correctly left unread, not silently missed.
- An `assessment.blind.json` generated and a `your_answer` written into every question, saved before the real `assessment.json` was opened, for every module in this round's scope (all modules on a full read-test; only changed-assessment modules on a revision read-test) — not just decided silently — kept on disk afterward as the record.
- Every module's assessment this round also judged question by question against what the slide script actually taught, independent of whether the blind attempt got it right.
- Every logged finding names a specific location (module, slide, question) — no vague overall impression.
- Phase 1 fit judgment and struggle predictions stated concretely enough for step 3 to confirm/refute them; on a revision read-test, the prior Phase 1 judgment preserved unless its inputs changed, and step 3 confirmed/refuted whatever carried forward or was newly stated.
- Findings reported as-is, no self-editing of slide scripts or assessments along the way.

## Example Case/Situation

1. **Phase 1** — predicted need matches the outline directly → fit judgment positive. Predicted struggle: a mid-course module cramming several sub-topics with no prior exposure looks rushed.
2. **Phase 2, step 1** — re-read `course_information.md`, hold the outline/objectives as the loop's map.
3. **Phase 2, that module** — 2.1: names the sub-topics it should teach. 2.2: pace does feel rushed, matching the prediction, but content still matches the summary (no drift). 2.3: blind attempt misses a question contrasting two sub-topics; judging the question shows why — script names both but never contrasts them, so the marked answer isn't earned — corroborating the pacing finding.
4. **Phase 2, a later module** — 2.1/2.2/2.3 all clear: assessment targets the same specific claim as the summary, no drift into a vaguer restatement.
5. **Step 3** — cumulative pacing otherwise fine; the struggle prediction confirmed, not a false alarm. Reported: the pacing finding with exact location, the fit judgment, the confirmed prediction — handed to whoever owns the content to decide on a split or slowdown.

## Rule

- Run Phase 0 before Phase 1 (standalone) — never predict fit against a package not actually complete on disk. Run Phase 1 before Phase 2 — never start the module loop before the fit judgment/struggle predictions are recorded, since step 3 depends on having something concrete to check against.
- Read `course_information.md` for the overview (step 1) before the module loop (step 2); summarize a module's expected topic/objective (2.1) before opening its slide script (2.2) or assessment (2.3) — `course-package-coherence` is checked in the moment against that summary, never bolted on at the end.
- Generate and read the blind (`assessment.blind.json`) copy before ever opening the real `assessment.json` — seeing the answer key first invalidates the blind attempt. Write the answer into `assessment.blind.json` (`your_answer` per question) and save it before opening the real file — an answer only decided "in your head" proves nothing to anyone checking afterward. Keep `assessment.blind.json` on disk once graded — it's the record, not something to delete.
- After grading, judge every question directly against what the slide script actually taught, regardless of whether the blind guess matched — a lucky guess doesn't clear a badly-earned or ambiguous question, a wrong guess doesn't by itself convict a well-earned one; check correctness, ambiguity, and topic-fit on their own terms.
- Learn every module in actual course order, letting fatigue and pacing carry over — don't reset fresh at the start of each one.
- Report findings as-is; never edit a slide script or assessment yourself, even when the fix looks obvious.
- Do NOT invoke `ScheduleWakeup` or `ListAgents` in a loop when running in background; yield turn immediately after dispatching tasks and wait for system notifications.

### Red flags

- Opening a module's real `assessment.json` before answering its blind copy — even "just to see the format" defeats the point. Deciding an answer without writing it into `assessment.blind.json` before moving on — never touched disk, proves nothing.
- Opening a module's slide script or assessment before summarizing (2.1) what it's supposed to cover — that's how drift slips past unnoticed.
- Waving a question through just because the blind guess matched the marked `answer`, without separately checking whether it's actually earned or the wording could confuse a learner.
- Skipping straight to Phase 2 without a recorded Phase 1 fit judgment or struggle prediction.
- A finding logged without a specific module, slide, or question — "this felt off" instead of a traceable location.
- Reordering or sampling modules instead of reading the whole course start to finish, in sequence.
