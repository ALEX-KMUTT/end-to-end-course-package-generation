# Course Build Checklist

This is the one checklist for the whole build. build-course copies it to `<output_directory>/course-build-todolist.md` as the first action of the build. When instructional-designer's QA gate finds issues:

- **full-auto mode:** add a new checklist item naming what's being redone (e.g., `[ ] Revise Learner profile — round 2 of instructional-designer feedback`), then re-invoke the phase skill automatically. The build continues without pausing for user confirmation.
- **hitl mode:** report the findings to the user and wait for instructions before proceeding. Once the user confirms a revision should happen, add a new checklist item and re-invoke.

In either mode, don't re-check a box that's already checked — add a new item for the revision cycle instead.

## Assumptions Log
Append one line per assumption here, the moment you make it — this is the only place a documented assumption lives. `course_information.md` stays finished course content for a reader; this log is where the record of what you had to decide yourself lives instead.
- Format: `[Phase] — [gap the input left] — [what you decided, and why]`

## Analyze
- [ ] Course intake and analysis — course brief built (domain, audience, scope); every gap filled in the input is written down as a documented assumption, not silently guessed
- [ ] Step 1 — Learner profile — written to `course_information.md`
- [ ] Step 2 — Learning objectives — written to `course_information.md`
- [ ] Instructional-designer review — learner profile and objectives, read from `course_information.md` as it stands on disk, not from a draft held in working memory. if anything comes back flagged, add a new item for the specific step being redone and re-run this review before moving on.
- [ ] Revise the Learner profile and objectives following the designer feedback (if the designer flagged some issue or improvement) — revision written back to `course_information.md`

## Design
- [ ] Step 1 — Course outline — checked for orphan modules — module name/description/duration/outline written to `course_information.md`
- [ ] Step 2 — Course basics — name/description written to `course_information.md`
- [ ] Step 3 — Module resources — sources gathered and tiered for every module's content, written to `course_information.md`
- [ ] Instructional-designer review — Course outline, Course basics, and Module resources together, read from `course_information.md` as it stands on disk; runs both course-validation (outline, basics) and resource-validation (resources); if anything comes back flagged, add a new item for the specific step being redone and re-run this review before moving on
- [ ] Revise the Course outline, Course basics, and/or Module resources following the designer feedback (if the designer flagged some issue or improvement) — revision written back to `course_information.md`


## Develop
- [ ] Learning materials development — every module delegated to a teaching-assistant sub-agent instance, running concurrently (not module-by-module; script always before its own assessment)
- [ ] Instructional-designer review — run per module, inside that module's own delegated instance, right after its materials and assessment are written; log each module's status as its report lands

## Implement & Evaluate
- [ ] Course package assembly — every `modules/<module name>/` directory written to disk; `course_information.md` (already complete from the Design section above) verified against `output_schema.json` for the full package, not authored for the first time here
- [ ] Instructional-designer review — full assembled package, once every module has cleared its own gate; checks alignment, coherence, and pacing across modules, not any single module in isolation; if anything comes back flagged, revise and re-run this review before delegating to student
- [ ] Student read-test — delegated only once the full package is assembled and has cleared the instructional-designer package review; log exactly what a real learner would hit (confusion, pacing, assessment/content gaps) with location, and revise before calling the build done
