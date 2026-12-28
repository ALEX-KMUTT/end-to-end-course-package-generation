---
name: course-research
description: Finds, vets, and tiers sources to ground a research task in evidence — search methodology, reliability tiers, staying scoped to the instructional domain, and when to stop vs. loop back for a better candidate pool. Locates a core reference course/book to adapt an outline from, plus supporting sources per topic, each tagged by role — or, when the caller hands over a `user_reference`, uses that named link/file/folder as the core reference outright instead of searching for one. Takes a research task, output directory, and optional `user_reference` from whatever skill/agent hands it over; logs every candidate found and the full fetched content of each source actually read into that directory's `research/` folder — summary and intended use go only into the captured set handed back for `course_information.md`, never into the note files themselves.
---

# Course Research

## Overview

Grounds an executor's course-building task in evidence adequate to its stakes, without the executor vetting/tiering/chasing sourcing itself. Five steps in order: find a core reference course/book that already organizes the subject and log every candidate — or, when `user_reference` names one, skip search and log/confirm that instead; find supporting sources for the task's main topics and log those; filter the log down to what's worth fetching and confirm its content; judge whether the confirmed pool is solid enough to stop, or loop back (never applicable to a `user_reference`-forced core reference — a mismatch there gets flagged, not searched around); return the result tagged by role. Makes no judgment on what gets built from the sources or how a flagged premise issue is resolved — executor's call. Never writes the final source set into `course_information.md` or any checklist itself.

## When to use

Whenever an executor hands over a research task needing vetted, tiered sources or domain grounding — a lightweight domain scan, a tiered-citation pass backing specific claims, a search for a reference course/book, or anything in between. Doesn't need to know which build phase called it; the executor defines task scope and hands over the **output directory** (where candidate log and research notes get written) plus `user_reference` when the input JSON set one. References: `${CLAUDE_PLUGIN_ROOT}/reference/research-instruction.md` (result format), `${CLAUDE_PLUGIN_ROOT}/skills/course-research/reference/source-preference.md` (use-case eligibility tiers), `${CLAUDE_PLUGIN_ROOT}/skills/course-research/reference/candidates-template.md` (`candidates.md` format).

## Instruction

Take the research task, **output directory**, and `user_reference` (if any) exactly as handed over — topics, a single claim, a domain scan, a reference-course request, or any mix. Check `institutional_requirement` first: a confidentiality rule, accreditation standard, or similar constraint rules out an otherwise-qualifying source as a hard boundary, not a preference to weigh against source quality. Keep every candidate scoped to the instructional domain the task actually serves — accurate-but-irrelevant is still out of scope.

### Phase 0 — Resolve the research task and destination

Only needed when task, output directory, or `user_reference` arrives unresolved — a clean hand-off skips straight to Phase 1. Exists so a human can also invoke this skill directly.

1. Resolve the task: brief/prompt file → read/extract; clear task already in conversation → use as-is; otherwise unresolved — don't invent one.
2. Resolve the output directory: handed-over value → use as-is; else repo convention (e.g. `CLAUDE.md`) → follow it; else default to `research/` in cwd, creating if needed.
3. Resolve `user_reference`: handed-over value (incl. explicit `null`) → use as-is, no further gating — `null` means genuinely search in Phase 1, not an unresolved gap. Only truly unresolved (neither value nor explicit `null`) falls to Step 4's gate.
4. Gate anything still unresolved on how this run was entered:
   - **Mid-pipeline** (caller names a `full-auto` run) — no one to ask: draft the task/question yourself as an experienced researcher would, log the assumption for Phase 5.
   - **Standalone** (`hitl` run, or no caller/mode — human invoked directly) — ask the user (`AskUserQuestion` if available, plain question otherwise, max 3 options). Don't guess past this gate.
5. Read `source-preference.md`, state which use-case tier(s) apply to this task. Phase 2 re-states this per topic/claim cluster, mapping straight to Tier 1/2/3 — no separate tier scheme.
6. Restate resolved task, output directory, `user_reference` (or none given), and applicable tier(s) before proceeding.

### Phase 1 — Find a core reference course/book

**`user_reference` handed over (non-null) → skip discovery entirely**, go straight to Step 5. No search, no competing candidate to weigh — instructor named the reference; this phase just logs/confirms it, never finds a replacement or second opinion.

Otherwise find one existing course, curriculum, or book whose syllabus/ToC/pedagogy already organizes the task's subject — a structural backbone to adapt, not a from-scratch list defended with citations after the fact.

1. Search structural terms ("syllabus," "course outline," "curriculum," "table of contents," "module sequence," "pedagogy") with the subject name; prefer a university course page, well-known textbook ToC, or recognized MOOC outline.
2. Explicitly check major platforms by name — Coursera, edX, Udemy, MIT OpenCourseWare, Khan Academy — don't assume the open web already covers them.
3. Log every plausible candidate to `<output_directory>/research/candidates.md` per `candidates-template.md` (title, URL, tier guessed from metadata, one-line why, status `logged`) — no fetch, no winner yet.
4. Note any platform/catalog worth a deeper look later, and any nothing-adequate result. Don't force a candidate.
5. **`user_reference` path:** log it as sole row in Core Reference Candidates, status `logged`, "Why plausible" = `instructor-supplied — mandatory, no discovery run`. Tier still guessed from what it actually is (published textbook vs. internal slide deck) — `user_reference` overrides *which* source is core, never the tier-integrity bar a Tier 3 source still has to clear in Phase 4. Go straight to Phase 3 Step 5 (fetch) — Phase 2 still runs normally regardless of path taken.

### Phase 2 — Find supporting sources for the task's main topics

Search per unit of work the task defines, not per sub-claim; log the same way as Phase 1.

1. One query per cluster of related topics/claims; split a separate query only for a claim distinct enough to need its own primary source (e.g. a named theorem/standard).
2. Re-read `source-preference.md`, state which use-case tier(s) apply to this cluster — can differ from another cluster's or Phase 0's task-level statement.
3. Add tier-signaling terms (proper name, "peer-reviewed," `site:` filter, publisher name) so higher-class sources surface first; narrow/rephrase before concluding no better class exists.
4. Log the highest tier actually covering each topic, per Step 2's applicable tier(s) — **Tier 1** = First-class, **Tier 2** = Second-class, **Tier 3** = Third-class (only with source-preference.md's required explicit justification). Below Third-class for the use case: don't log.
5. Append to the same `candidates.md`, under the topic/claim cluster it supports, status `logged`. No fetch, no selection yet.

### Phase 3 — Filter, select, and fetch

From everything logged in Phases 1–2, select only what's worth fetching, then confirm it.

1. **Pick the core reference candidate.** `user_reference` handed over → no-op, its Phase 1 row is already core — mark `selected`, no comparison. Otherwise pick **one** from Phase 1's log — best content fit (sequencing, depth, match to course_structure's goal/duration and learner profile; tier is a floor, not tiebreaker). Note why it beat the runner-up(s); mark `selected`.
2. **Recheck that pick once** — *only when not `user_reference`-forced.* Search competing syllabi at the same subject/level, compare on content fit, swap only if genuinely better, log the comparison in `candidates.md`'s Recheck Log either way. One pass, don't loop. `user_reference`-forced → skip entirely, write `Recheck Log: user-provided reference (user_reference) — mandatory, no recheck performed` — never search for or swap in a competing candidate.
3. Pick **one candidate per topic/claim cluster** clearing the tier bar — favor most-direct coverage, not highest tier. A handful is usually enough — don't fetch eight for eight sub-topics if two or three cover the ground. Reach for Tier 3 only to fill a gap Tier 1/2 doesn't cover. Mark each picked row `selected`.
4. Leave out-of-scope candidates logged as `out of scope`, never fetched.
5. **Fetch each selected candidate's actual content** — metadata alone can't confirm fit. `WebFetch` (or equivalent) for a URL. `user_reference` local file path → `Read` directly; folder path → `Glob` to enumerate, `Read` each file, treat the whole set as one core-reference bundle, not separate candidates. Fetch/read fails outright (dead link, missing file/folder, empty folder) → don't fall back to searching a substitute — stop, report the failure to the executor per Phase 5 (`user_reference` was mandatory, not a suggestion to route around).
6. The moment a fetch confirms a source, write its full content verbatim to its own file in `<output_directory>/research/` (slug of title; `user_reference` folder bundle → one file concatenating all contents under per-file headers), headed by a title/URL-or-path/tier/date-accessed block, update its `candidates.md` row to `fetched`.

### Phase 4 — Stop, or loop back to improve the pool

After fetching, judge whether confirmed is enough, then stop or return to Phase 1.

1. Check stop signals: core reference genuinely adaptable, fits learner profile's level and stated duration/goal (or none was needed and a genuine search found none); every cluster has a fetched source clearing the tier bar; nothing fetched contradicts the task's premises.
2. All hold → **stop** — a cleared floor ends the search, not a ceiling to chase a "better" source.
3. Not all hold (reference unadaptable, mismatched to level/duration, a cluster's only candidate failed, pool too thin) **and core reference wasn't `user_reference`-forced** → return to Phase 1 with a narrowed/rephrased query, log new candidates the same way, rerun Phase 3's filter. Don't loop on a tangent already ruled out of scope.
4. **Core reference *was* `user_reference`-forced and mismatched to level/duration/goal (or thin on a cluster)** → never loop back to search a replacement, it's mandatory. Log the mismatch in `candidates.md`'s Premise Flags, carry it forward in Phase 5 as a flag to the executor so `course-design` can adapt around the gap (narrow scope, extend duration, lean harder on supporting sources) without this skill silently overriding the instructor's choice.
5. Check premise contradictions (scope outruns sourcing, consensus shifted, a central claim doesn't hold up) — confirm with a second source before treating as real, log in `candidates.md`'s Premise Flags, flag to the executor before finishing.

### Phase 5 — Return the result, tagged by role

Hand back the captured set once Phase 4 clears — never write it into `course_information.md` or any checklist, that's the executor's job.

1. For each entry: citation, tier, one-line relevance note, intended use (categories in `research-instruction.md`).
2. Tag by role: **Core reference (course outline)** — the Phase 1 pick; **Supporting source** — each Phase 2 pick, naming which topic it backs. Core reference from `user_reference` → tag **Core reference (course outline) — instructor-supplied** so `course-design` records it as such, not as discovered.
3. Leave the core-reference tag genuinely empty when none was adequate — never fill it with a mislabeled supporting source. (N/A when `user_reference` was set — always resolves to a filled tag or hard stop.)
4. Re-verify every link resolves and nothing cited has been superseded/deprecated/retracted. `user_reference` file/folder → re-verify still readable at hand-off.
5. Include any Phase 4 premise issue alongside the tagged set — including a forced-reference mismatch flag, so the executor sees it even though this skill didn't act on it.

## Goal

An adequately grounded, role-tagged source set handed back for the research task — citation, tier, relevance note, intended use per entry, tagged core reference vs. supporting source — every considered candidate logged in `candidates.md`, a full-content research note on disk for every fetched source, any premise issue already flagged to the executor.

### Verification

- Task and output directory resolved before Phase 1 starts — cleanly handed over, or resolved in Phase 0 with a logged assumption (Mid-pipeline) or explicit ask (Standalone), never silently guessed.
- Applicable source-preference tier(s) stated before searching — task-level in Phase 0, per-cluster in Phase 2.
- Every candidate from Phases 1–2 logged in `<output_directory>/research/candidates.md` per `candidates-template.md`, not just selected ones, status kept current (`logged`/`selected`/`fetched`/`out of scope`).
- Every selected, fetched source has a note file in `<output_directory>/research/` holding full fetched content, not a summary.
- Every returned entry has citation, tier, one-line relevance note, intended use per `research-instruction.md`, tagged core reference or supporting source (naming which topic).
- Core-reference tag left genuinely empty when nothing adequate found — never filled with a mislabeled supporting source. (N/A when `user_reference` set — see next bullet.)
- `user_reference` handed over → used as core reference outright — no discovery search, no recheck comparison, never swapped out; mismatch or fetch failure flagged to the executor (Phase 4/5), never silently routed around.
- No claim central to the task rests on Tier 3 sourcing alone.
- All links resolve, nothing cited since superseded/deprecated/retracted.
- Every source stays inside the instructional domain the task needed — no accurate-but-irrelevant tangents selected, even if logged.
- Looped back to Phase 1 only when Phase 4 found the pool genuinely thin/unsound and core reference wasn't `user_reference`-forced — not indefinitely, not to chase a "better" source once cleared.
- Any premise issue flagged to the executor before the tagged set was handed off.

## Example Case/Situation

Task: "ground a NoSQL-and-relational-databases course for CS undergraduates: find a reference outline to adapt, and back module 3's topics (key-value/document/wide-column/graph stores, ACID vs. BASE, CAP theorem)."

0. **Phase 0** — cleanly handed over, no-op. Tier: **General Scientific**.
1. **Phase 1** — search `"database systems" syllabus site:.edu` + textbook ToCs + Coursera/edX check. Logged: state-university page (Tier 2, adaptable sequence), textbook ToC (Tier 2, broader but well-organized), Coursera syllabus (Tier 3, thin). edX MicroMasters not fully checked — noted for later. No fetch.
2. **Phase 2** — NoSQL-families cluster: **General Scientific** → O'Reilly chapter (Tier 2, covers all four). CAP theorem: also **First-class** peer-reviewed → Gilbert & Lynch paper (Tier 1, ACM). Off-task tangent (conflict-resolution algorithms) not logged.
3. **Phase 3** — state-university page selected as core reference; textbook ToC/Coursera syllabus stay unfetched. O'Reilly chapter + CAP paper selected as supporting (cover the whole cluster). All three `WebFetch`ed, confirmed, written to `research/state-univ-db-syllabus.md`, `research/oreilly-nosql-families.md`, `research/gilbert-lynch-cap-theorem.md`.
4. **Phase 4** — syllabus sequence genuinely adaptable; supporting pair covers all six sub-topics; no premise contradictions. Clears, no loop back.
5. **Phase 5** — tagged set: **Core reference** — state-university syllabus (`adapt outline`); **Supporting, CAP theorem** — Gilbert & Lynch (`cite directly`); **Supporting, NoSQL families** — O'Reilly chapter (`visual reference`). Links re-checked.

**Lightweight domain scan**, pre-outline — task: "what standard topics does this domain cover beyond our three cleared objectives, what competency frameworks exist, and is there a reference outline worth adapting?" Phase 1 finds no adequate core reference (niche combination) — log stays empty. Phase 2 finds wide-column stores are commonly taught as a document-store variant, not a distinct family (premise signal, flagged in Phase 4), plus a widely-cited data-modeling competency framework. Phase 3 selects the framework as supporting source. Phase 5 hands back: framework citation (supporting), core-reference tag empty, wide-column/document-store premise flag — before any module exists to write resources against.

## Rule

- Research starts from the task the executor actually handed over, never from what's easiest to find; when task or output directory isn't cleanly handed over, resolve in Phase 0 rather than guessing — Mid-pipeline (full-auto) drafts it and logs the assumption, Standalone (hitl, or no caller) asks the user directly.
- Search for a core reference course/book first and aggressively, before/alongside supporting-source search — an existing adaptable structure beats a from-scratch design defended with citations after the fact — explicitly checking major platforms (Coursera, edX, Udemy, MIT OpenCourseWare, Khan Academy, etc.) and naming which were checked. Exception: `user_reference` non-null *is* the core reference outright — no discovery search, recheck-driven swap, or second opinion; log, confirm by fetch/read, use it; a fetch/read failure is stop-and-report, never a silent fallback to searching a substitute.
- State applicable source-preference tier(s) before searching — task-level in Phase 0, per-cluster in Phase 2, Tier 1/2/3 read straight off it (First/Second/Third-class) — then log every candidate from Phases 1–2 to `<output_directory>/research/candidates.md` per `candidates-template.md` before filtering; Phase 3 decides what gets fetched, not the search itself. Never let a claim central to the task rest on Tier 3 sourcing alone.
- Stop once the confirmed pool is solid; loop back to Phase 1 only when it genuinely isn't — not to chase a "better" source once cleared, not indefinitely on an already-ruled-out tangent.
- Write a research note to `<output_directory>/research/` for every fetched source, holding full content, not a summary — summary/relevance note/intended use belong only in the captured set handed back, written in the course document's main language regardless of the source's own publication language.
- Tag every returned entry core reference or supporting source; leave the core-reference tag genuinely empty rather than mislabeling a supporting source to fill it.
- A premise issue surfaced gets flagged back to the executor — this skill doesn't decide how it's fixed.

### Red flags

- Writing a source into `course_information.md` or any checklist yourself instead of handing it back.
- Fetching a candidate's full content before Phase 3 filters the log, fetching every logged candidate instead of just selected ones, or citing eight sources for an eight-topic task instead of checking whether two or three already cover the ground.
- Looping back to Phase 1 after the pool already cleared the bar, chasing a "better" source instead of stopping.
- Deciding a scope/sequencing issue is real off one source's idiosyncratic take instead of confirming a second source agrees.
- Starting Phase 1 on a guessed task/output directory instead of resolving it in Phase 0 first.
- Running a discovery search, recheck, or "just to be safe" comparison against a handed-over `user_reference`, or silently searching for a replacement after it failed/was a poor fit instead of stopping (fetch failure) or flagging it (content mismatch) — it's mandatory, not a candidate to re-litigate.
