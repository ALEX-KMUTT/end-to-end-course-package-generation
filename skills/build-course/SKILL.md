---
name: build-course
description: Pre-flight entry point for the course-build pipeline, run once before design work starts — validates the course input, fixes run parameters, detects fresh vs. resume, bootstraps the output directory, then hands off to teaching-faculty to run the build. See Overview for the full procedure. Invoke as /instructional-course-builder:build-course [--mode=full-auto|hitl] [--skip-validation].
argument-hint: "[--mode=full-auto|hitl] [--skip-validation]"
disable-model-invocation: true
---

# Build Course — intake validation and entry-point detection

## Overview

Single entry point wrapping the whole course-build pipeline. Guarantees a build never starts on unvalidated input, undecided run parameters, or an ambiguous fresh-vs-resume state. Order: (1) locate/gather and validate the input JSON, (2) fix run parameters, detect fresh vs. resume and entry phase, bootstrap the output directory, (3) load `agents/teaching-faculty.md` — this same session then adopts its instructions and runs the build. Makes no judgment about the course itself (module count, tone, objectives, sequencing, working mode) — that's teaching-faculty's call once loaded.

## When to use

Invoked as `/instructional-course-builder:build-course [--mode=full-auto|hitl] [--skip-validation]`. `disable-model-invocation: true` — runs only on explicit slash-command invocation, never auto-triggered. Run exactly once, before any design work: fresh course, input JSON still ungathered, or resuming a run with content already on disk.

Wherever this skill says "ask the user," use `AskUserQuestion` if available, else a plain question.

## Instruction

### Step 1 — Fix run mode and locate the course input JSON

Invocation takes no positional file argument, just flags.

1. **Fix run mode.** No default — if `--mode` omitted, ask the user which mode, then fix it before proceeding. Carry the value forward as-is to teaching-faculty; don't interpret it here.
2. **Look for an existing input JSON** in the cwd: `course-input.json`, or any `*.json` under `output/` (where **input-gathering** saves). Exactly one candidate → treat as input, go to Step 2.
3. **Nothing found — branch on mode:**
   - **hitl** — ask the user whether they already have an input JSON file or want one gathered now.
     - Have one → get its path → Step 2.
     - Don't → invoke **input-gathering**; once it writes `output/<slug>.json`, use that → Step 2.
   - **full-auto** — no one to ask; don't gather interactively. **Stop**, report no input JSON found — user must place one where this run can find it, or re-invoke with `--mode=hitl`.

> **`--skip-validation`:** if present, carry it forward — Step 6 writes a marker file telling instructional-designer and student to skip their own review everywhere they'd otherwise run. Never infer or suggest this unprompted.

### Step 2 — Validate the input schema

Run the schema-check script against the resolved path — script is source of truth, don't eyeball the JSON:

```
python "${CLAUDE_PLUGIN_ROOT}/skills/build-course/scripts/validate_input.py" "<resolved input JSON path>"
```

Checks against `${CLAUDE_PLUGIN_ROOT}/reference/input_schema.json`: required groups/fields present and non-empty, enum/fixed-value fields matching, nullable `instructor_preference` fields (`emphasis_and_intent`, `style`, `assessment_focus`) allowed null. Prints `OK`/exit 0 when usable; `FAIL` + one line per bad/missing field + non-zero exit otherwise.

Non-zero exit → **stop**, report findings verbatim (don't soften). hitl: may loop back to Step 1 to re-run **input-gathering** (a user-supplied file can also be malformed). full-auto: hard stop.

### Step 3 — Determine remaining operating parameters

1. **Output directory** — no explicit argument; always create one in the cwd, named after a short slug of the course name once design settles on one.
2. **Authoring language** — `course_structure.language`; every learner-facing artifact uses it.
3. **Any other user-supplied args** beyond recognized flags — carry forward, don't drop.

### Step 4 — Load teaching-faculty's instructions

Read `${CLAUDE_PLUGIN_ROOT}/agents/teaching-faculty.md` in full, here, before the resume check — its four phases and each one's required output define what that check walks against. Not a dispatch: this same session adopts its instructions and, from Step 6 on, runs the pipeline.

### Step 5 — Detect fresh build vs. resume

Presence check only, not a quality re-review — confirms required fields/files exist and are non-empty, not that they'd clear instructional-designer's bar. A thin/wrong phase surfaces later, when something downstream depends on it.

Check `<output_directory>/course_information.md`:

- **Missing or empty** → fresh build. Entry phase = teaching-faculty's phase 1. Go to Step 6.
- **Exists, non-empty** → resume (stopped prior build, or hand-authored content). Walk teaching-faculty's four phases in order, checking each phase's required output against what's on disk. Stop at the first phase not fully present — later presence never implies an earlier phase is settled. A phase counts present only if true for **every** module/section it covers.

Review the whole `output_directory` (every `modules/` subfolder, not just `course_information.md`), plus `<output_directory>/course-build-todolist.md` if present — a prior run's checklist can record the fresh/stale split more precisely than a raw disk scan, so read and trust it rather than overwrite.

Entry phase for Step 6 = first phase found not-present.

### Step 6 — Bootstrap the output directory, then carry on as the build

- **Create output directory** (Step 3 path) if missing — a resume's dir already exists.
- **Write or repair the checklist.** If `course-build-todolist.md` missing, copy from `${CLAUDE_PLUGIN_ROOT}/reference/course-build-todolist.md` (created once). **Never overwrite an existing one** — repair/extend instead, since it may hold finer-grained status than Step 5's scan. If resuming, check off every item for phases Step 5 found present (incl. that phase's instructional-designer review/revise lines), preserving existing detail. Add to Assumptions Log: `[Resume] — output_directory already had content on disk — phases up to "<last phase found present>" checked off on a presence check only (fields/files exist and are non-empty), not re-validated against instructional-designer's quality bar.`
- **Write the trace pointer.** Write resolved `output_directory` (absolute path) as sole contents of `.claude-course-trace-target` in cwd (not inside `output_directory` — routing state, not a deliverable). Hooks (`hooks/hooks.json`) read it on every tool call/subagent event to append to `<output_directory>/pipeline-trace.jsonl`.
- **Resolve five delegation paths**, once, for reuse downstream: `COURSE_INFO_PATH`, `CHECKLIST_PATH`, `OUTPUT_DIR`, `PLUGIN_ROOT` (actual resolved path, e.g. `C:/.../paper-instructional-skill`, never the `${CLAUDE_PLUGIN_ROOT}` placeholder), `INPUT_JSON_PATH` (absolute path from Step 1).

> **`--skip-validation` marker:** if set in Step 1, write `<output_directory>/.skip-validation` with content `SKIP_VALIDATION` (not empty — some clients read an empty file as a warning, not confirmable content). Create if missing; never delete an existing one just because the flag is absent this run. instructional-designer/student check via `Glob`, not `Read`. File exists but flag wasn't set → report as a surprising finding, don't silently delete.

Pre-flight ends here. teaching-faculty's instructions (Step 4) take over: this session runs its four phases from the Step 5 entry phase, under the Step 1 run mode, carrying the five resolved paths.

## Rules

- Never check off a phase whose required fields/files aren't present and non-empty for every module/section it covers.
- Never treat a presence check as a quality check — the Assumptions Log entry must say so.
- Never skip a phase because a later one has content — walk in order, stop at the first gap.
- Never overwrite an existing `course-build-todolist.md` — repair/extend; copy the template only when none exists.
- Don't call `ScheduleWakeup` or `ListAgents` in a loop when subagents run in background — yield immediately after dispatch and wait for notifications.

## Goal

Validated input JSON; every operating parameter fixed (output directory, authoring language, run mode, extra flags); teaching-faculty's instructions loaded; correct entry phase identified; output directory bootstrapped (created, checklist written/repaired, trace pointer written, paths resolved). That's the whole go signal — no confirmation pause, straight into the build under teaching-faculty's instructions, which own the pipeline (including hitl pauses and QA gates) from hand-off on.
