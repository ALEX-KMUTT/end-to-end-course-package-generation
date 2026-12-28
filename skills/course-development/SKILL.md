---
name: course-development
description: Packages a module's scope into a self-contained brief and delegates production of its slide script and assessment to teaching-assistant, tracking each module independently through to a finished, QA'd result. Works one module at a time or many in parallel once a module's outline and resources are ready — standalone against a user-supplied module, or as part of a larger build.
---

# Course Development

## Overview

Turns every ready module's outline and resources into a finished, QA-cleared slide script and assessment without teaching-faculty babysitting each module one at a time. Confirms each module's outline, resources, and learner profile are already cleared (stopping to name what's missing if not), packages the ready ones into self-contained briefs, delegates each to its own **teaching-assistant** instance — all ready modules dispatched in parallel, tracked individually until each reports back cleared. Makes no judgment on module content (outline, objectives, sourcing — already settled) or materials quality (each delegate's own instructional-designer clearance trusted as reported, not re-verified here); a design flag a delegate can't resolve routes back to whatever produced the design, then re-delegates once fixed.

## When to use

Whenever a module's outline and resources are ready and its slide script/assessment need producing — one module, several, or all at once. Standalone against a user-supplied module, or part of a larger build.

## Instruction

### Step 0 — Check prerequisites before packaging any brief

**Mid-pipeline** (dispatch names outline/resources already cleared) — skip this check, go to Step 1.

**Standalone** — check `course_information.md` for a cleared module outline, course basics, resources for the requested module(s), and learner profile. Any missing → stop, report:

- **What's missing** — "module outline", "resources for module <n>", or "learner profile".
- **Why it's needed** — the slide script/assessment are written against the outline, vetted resources, and the calibrated learner; without these there's nothing to package a brief from.
- **Options**: provide outline/resources/profile directly; point to where they already exist elsewhere; or, for a full end-to-end build from scratch, use whichever entry point drives that instead.

Never invent an outline or resources to keep moving.

### Step 1 — Package each module's brief and dispatch prompt

Before delegating, read `COURSE_INFO_PATH` and `INPUT_JSON_PATH` yourself and confirm the module's scope is settled (outline, resources, duration in the module's section). Each dispatch prompt needs:

- **Module name** — e.g., "Module 3: Database Models"
- **Embedded content**, this module's slice only: description, duration, outline; the objective(s) it serves; vetted resources; learner profile; any applicable instructor-preference constraint. Excerpt directly into the prompt, don't point the delegate back at the files.
- **Resolved absolute paths** (`COURSE_INFO_PATH`, `OUTPUT_DIR`, `PLUGIN_ROOT`, `INPUT_JSON_PATH`) — never `${CLAUDE_PLUGIN_ROOT}/...` templates. Needed for the delegate's own skill/reference resolution and output writing, not for re-reading content already embedded.
- **Explicit mid-pipeline statement**: "This is a mid-pipeline dispatch for this module only. Everything before materials production is already cleared — do not re-run earlier design work, do not touch other modules."
- **Output spec**: "Produce slide-script.json and assessment.json in OUTPUT_DIR/modules/<module-name>/."

A module isn't ready to delegate if its outline and resources aren't already in `COURSE_INFO_PATH`.

### Step 2 — Delegate every ready module in parallel, not one at a time

A module is ready the moment its scope is confirmed in `COURSE_INFO_PATH` — hand off without waiting for other modules' scope to confirm, without queuing behind one already running. Each module's scope is settled and distinct from siblings' by this phase — no shared content or cross-module dependency left to coordinate around.

Background each delegation as soon as ready, so modules run concurrently — lead the dispatch with `"teaching-assistant: produce module <n>'s materials"` via the Agent tool, `subagent_type: "instructional-course-builder:teaching-assistant"`, using Step 1's prompt. Once all ready modules are dispatched, immediately stop calling tools and end your turn.

The delegate writes its slide script via **slide-scripts-development**, its assessment via **assessment-development** — script before assessment, always — validates against instructional-designer, revising until cleared, before reporting back. Trust that report as-is; no need to reverify or re-run QA yourself.

A brief comes back ambiguous or internally inconsistent → signal Step 1 wasn't finished for that module — fix the brief yourself, don't ask for a guess, re-delegate just that module.

### Step 3 — Reactive tracking as reports land (no polling) & out-of-scope queue

Hold a running status per module, not just "delegated" = "done": not started → delegated → returned, cleared (or returned, `[Needs-Global-Resolution]`).
- Delegates resolve local module flags themselves. A delegate hitting an out-of-scope or cross-component flag (cross-module dataset schema drift, variable name discrepancies, duration mismatches, pass-score inconsistencies) logs it to `<OUTPUT_DIR>/feedback/out-of-scope-queue.json` and reports back as `[Needs-Global-Resolution]`.
- Record each module's status as reports arrive. Do NOT invoke `ScheduleWakeup` or `ListAgents` to check on running delegates — the framework wakes you automatically via `<task-notification>` when one finishes.

### Step 4 — Barrier synchronization & master resolution pass for out-of-scope issues

Once all module delegates have completed their initial pass and reported back:
1. **Check the central queue**: read `<OUTPUT_DIR>/feedback/out-of-scope-queue.json`.
2. **Master resolution pass**: out-of-scope/cross-component issues in the queue → teaching-faculty evaluates all queued flags together in one pass, updates `course_information.md` (and global contracts, schemas, dataset rules, duration breakdowns, pass scores) to resolve all cross-module conflicts simultaneously.
3. **Direct re-dispatch**: send the updated, clarified global contracts directly to the affected module TAs so they complete final clearance without further cross-module ambiguity. Never ask a delegate to paper over a structural/cross-module issue locally.

## Goal

Every module has `slide-script.json` and `assessment.json` on disk, and has cleared instructional-designer's QA gate. Mostly done (most cleared, a couple mid-revision) is not done — package assembly next shouldn't chase down what this step left unfinished.

### Verification

- Every "returned, cleared" module reflects the delegate's own report of clearing instructional-designer — trusted as-is, not re-verified by you.
- Every module's brief carried the explicit "mid-pipeline, this one module only" statement — without it, a delegate can mistake the brief for a fresh course and re-run earlier design work or touch other modules.
- Each module's real status recorded as it finishes, not batched at the end, and recorded only by you — never by a delegate.
- Every structural/design flag surfaced during production was routed back to whatever produced the design and re-cleared, not absorbed into the module's materials as a workaround.

## Example Case/Situation

Continuing the database-course example: all four modules already have cleared outlines mapped to objectives and vetted resources from design — module 3 (NoSQL's four families, ACID/BASE/CAP trade-offs) grounded in the CAP-theorem paper (Tier 1) and an O'Reilly NoSQL chapter (Tier 2), mapped to objective 3 ("choose an appropriate database model for a given scenario with theoretical justification").

1. **Step 1** — module 3's brief bundles name/description/duration/outline, objective 3, the two vetted sources, the learner profile (CS undergrads, programming experience, no database background), no `institutional_requirement` constraint, resolved paths, and the explicit mid-pipeline/module-3-only note.
2. **Step 2** — all four briefs ready → dispatched in one message, each to its own teaching-assistant instance, backgrounded to run concurrently. Module 3's instance writes `slide-script.json` (slide-scripts-development), `assessment.json` (assessment-development) against it, self-validates through instructional-designer. A minor Practicality flag on slide 4's pacing comes back, gets fixed and re-validated, reports "module 3: cleared." (Had the flag instead been objective 3 too vague to write a discriminating question against, it would report "module 3: blocked — objective 3 needs sharpening" rather than fixing a design problem itself.)
3. **Step 3** — module 3's report arrives first; status flips "delegated" → "returned, cleared" immediately, without waiting on modules 1/2/4. Others update the same way as their reports arrive.

Once all four read "returned, cleared" — each with `slide-script.json`/`assessment.json` on disk — this step is done, package assembly can begin.

## Rule

- Never delegate a module before its outline and resources have cleared their own QA gate; every brief states the resolved paths and explicitly that the delegate owns exactly this one module, mid-pipeline — never leave that implicit.
- Every delegate produces its slide script via **slide-scripts-development** then its assessment via **assessment-development** (script before assessment always, since assessment measures what the script actually teaches) and runs its own instructional-designer QA gate before reporting back — production without QA isn't done.
- Only you record each module's status, the moment its report lands — never batched, never recorded by the delegate itself.
- Route a structural/design flag back to whatever produced the design and re-clear it — never ask a delegate to paper over it inside its module materials.
