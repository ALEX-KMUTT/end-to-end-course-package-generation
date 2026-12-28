---
name: resource-validation
description: Use to validate a set of gathered resources — citations, tiers, relevance notes, and intended use — against the quality bar defined in `${CLAUDE_PLUGIN_ROOT}/reference/research-instruction.md`. Trigger whenever resources have been gathered and need checking before anything gets built on them — independently callable wherever that need arises, not tied to one specific workflow phase.
---

# Resource Validation

## Overview

Keeps every downstream build resting only on resources that actually meet the quality bar, so no module gets built on a citation that's mis-tiered, ungrounded, or unverified. Three steps in order: gather what a module's resources should be checked against (outline, objectives, any institutional requirements, alongside the resource entries themselves); walk every quality dimension in `research-instruction.md` against each entry in scope (full first pass, or on a recheck only entries previously flagged or changed); report every violation in the standard feedback format. Makes no judgment on what "good" means for a resource — that standard is entirely `research-instruction.md`'s Definition and Quality Dimensions — and no judgment on course-level components (learner profile, objectives, outline) at all; those route to course-validation.

## When to use

Whenever a set of resources has been gathered for a module and needs checking before anything downstream relies on them — resources written to a module's `resources` field in `course_information.md`, or any other gathered resource list needing the same reliability-tier and grounding bar.

## Instruction

### Step 1 — Gather what you're checking against

Have the module's outline, objectives, and any `institutional_requirement` constraints from the course input open alongside that module's `resources` entries in `course_information.md`. Every dimension below is checked against those, not the resource list in isolation.

### Step 2 — Walk each dimension in `research-instruction.md`, in order

Read `research-instruction.md`'s Definition and Quality Dimensions sections first if you haven't — every check below assumes you know what's listed there, this file never restates it.

**First pass:** for each dimension under Quality Dimensions, check every resource entry in scope against it, decide pass or flag — don't move to the next dimension until every entry has an explicit answer. Where a dimension turns on whether a link actually resolves rather than what the URL string claims, verify directly with `WebFetch` instead of assuming.

**Recheck (round 2+):** only re-verify entries named in the prior round's feedback plus any entry the revision actually added or changed. Don't re-fetch or re-walk every dimension for an entry that already passed and wasn't touched — trust last round's clearance. Do re-verify a flagged entry against the specific dimension it failed, using the same check that found the problem (e.g. `WebFetch` for Accessibility), not just a re-read of the citation.

Any dimension that doesn't pass for a given entry is feedback-worthy.

### Step 3 — Report the findings

Report each finding with five fields:

- **Location** — exact resource entry and module.
- **Dimension violated** — the specific `research-instruction.md` dimension, never a paraphrase.
- **Why it fails** — grounded in that dimension's definition, one to two sentences.
- **Severity** — `blocking` or `minor`.
- **Actionable revision** — concrete fix, one to two sentences; prefer the fix with smallest footprint, and name any other entry/module reusing this resource so the fix doesn't quietly break a seam it never mentioned.

No passing entries logged alongside findings.

A gate, not a bottleneck: report the issue, don't source a replacement yourself.

## Goal

Every resource entry across every module checked against every Quality Dimension in `research-instruction.md`, every violation reported in the five-field format above. A finding that names a problem without citing the exact resource entry and module isn't done.

### Verification

- Every module's resource list actually compared against `research-instruction.md`'s dimensions in Step 2 on the first pass — not skipped because it "looked fine." On a recheck, only previously-flagged or changed entries needed re-comparing.
- Every link/citation in scope for this round checked with `WebFetch`, not assumed to resolve from its URL string.
- Every finding cites the exact resource entry and module, the specific dimension violated, and the `research-instruction.md` definition it's grounded in.

## Example Case/Situation

Continuing the database-course example: module 3 teaches NoSQL's four families and the ACID/BASE and CAP-theorem trade-offs, with two resources — the Gilbert & Lynch CAP paper (Tier 1) and an O'Reilly chapter covering the four families (Tier 2).

1. **Step 1** — pull module 3's outline (four families, ACID vs. BASE, CAP theorem) and its two resource entries.
2. **Step 2** — walk the dimensions against both entries: required fields present; both relevance notes tie to a specific outline topic, no topic uncovered; `WebFetch` confirms both links resolve to claimed content; CAP theorem (a claim central to the module) rests on a Tier 1 source. All pass. (Had the CAP citation instead been a Tier 3 conference talk with no Tier 1/2 backup, tier-justification would fail.)
3. **Step 3** — no violations, module 3's resources clear without a finding. (Had link-resolution failed on a dead link instead: **Location** — Module 3, "Gilbert & Lynch (2002)" entry; **Dimension violated** — Accessibility; **Why it fails** — link returns 404, no working alternative on record; **Severity** — blocking; **Actionable revision** — re-source via `course-research` Phase 2, or locate a currently-hosted mirror/DOI link.)

## Rule

- Never validate course-level components (learner profile, objectives, course outline, course basics) here — route to course-validation.
- Every finding follows the five-field format above — Location = exact resource entry and module, Dimension violated grounded in `research-instruction.md`'s definitions.
- Report findings back; never source a replacement resource yourself.
- On a recheck round, scope re-verification to previously-flagged or changed entries — don't re-fetch or re-walk entries that already cleared.