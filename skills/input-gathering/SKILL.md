---
name: input-gathering
description: Interviews a user to fill out the SapienWRITE course input schema — course structure, learner profile, instructor preferences, institutional requirements, assessment format — and saves it as JSON. Invoke when the user explicitly runs /input-gathering or clearly asks to gather/fill out the SapienWRITE input schema for a new course; don't trigger proactively just because a course topic comes up elsewhere in conversation.
---

# Input Gathering

## Overview

The purpose of this skill is to turn whatever a user says about a course idea into a complete, scope-checked input schema that downstream course-building can trust without re-interviewing the instructor. This skill covers four things, in order: settle what language to run the interview in before anything else, open with an unstructured info-dump so the user can describe the course however's easiest, close every remaining gap through targeted clarifying questions — checked along the way against a scope-alignment pass that flags mismatches between the stated content and the learner's actual level — then assemble the answers into the schema's shape and write them out as one JSON file. It makes no judgment about how the resulting course actually gets built — module count, phase sequencing, orchestration mode — that's what `build-course`'s teaching-faculty instructions govern once this file is handed off downstream.

## When to use

Whenever a new course needs its input schema filled out from scratch — invoked explicitly via `/input-gathering` or an equivalent clear request. Not triggered just because a course topic comes up elsewhere in conversation.

## Input

Whatever the user has already said in conversation — a domain, an audience, a duration, an existing outline. Check for this before asking anything; confirm your reading of it briefly rather than making the user repeat it.

## Instruction

The interview runs in three stages, not a field-by-field quiz.

### Stage 1: Language setup

Ask what language to conduct the interview in before anything else — the banner, the info-dump invitation, and every question that follows should be asked in the right language from the first message onward. Never infer it from the user's first message — ask explicitly every time. Use `AskUserQuestion` if available (offer a couple of likely languages plus "Other"), a plain question otherwise.

This is independent of `course_structure.language` (the language the finished course is delivered in), asked about normally in Stage 2 — an instructor may want to be interviewed in Thai while building an English course. The chosen interview language is never written to the output file.

### Stage 2: Info dump

Open with a short banner naming the four sections you'll need — Course Structure, Learner Profile, Instructor Preference (optional), Institutional Requirement. Then invite the user to describe the course however's easiest — stream-of-consciousness, a pasted outline — in no particular order.

As they talk, silently track against `${CLAUDE_PLUGIN_ROOT}/reference/input_schema.json` what now has a real answer and what's still a gap. Don't interrupt mid-dump; move to Stage 3 once it tapers off (they say they're done, or a turn passes with nothing new).

Two fields are always fixed, never asked about: `learner_profile.education_level` is `"non-degree"`, `instructor_preference.assessment_format` is `"quiz"`.

### Stage 3: Clarifying questions

Cover every remaining gap through `AskUserQuestion` — no numbered list. Ask about the course, never about the schema: never let question text, header chips, or options reveal the underlying field or section name.

Options are a starting point, not a constraint — every question's built-in "Other" is a genuine free-text field; nothing stops the user from typing their own answer instead of picking one.

- Work through gaps in rounds of up to 4 (the tool's limit); a gap that only becomes visible once an earlier round resolves (e.g. `emphasis_and_intent`/`style`/`assessment_focus` only matter once the user opts into recording an instructor preference) gets folded into the next round.
- `domain_expertise` and "record an instructor preference at all?" are genuinely single-pick (Beginner/Intermediate/Advanced; Yes/No). Everything else is open-ended — offer ~4 concrete options grounded in what's already on the table (a specific guess from the info dump, "None" for fields that commonly resolve there, a spread across a typical range) plus "Other", never a single guess with a token alternative.
- Set `multiSelect: true` wherever more than one thing can be true at once (`need_and_barriers`, `institutional_requirement`, the instructor-preference fields) — merge checked options into one coherent sentence afterward, the way the user would actually phrase it. `learning_goal` is the exception: it's multi-select but each checked/typed entry stays its own list item, phrased as a goal statement, never merged into a sentence.
- If "Other" on `domain_expertise` doesn't map cleanly onto `beginner`/`intermediate`/`advanced`, ask one short follow-up rather than guessing.
- Treat "I don't know" as a request for help, not a stop sign — rephrase, offer examples, or explain what the answer feeds into. Only the three optional instructor-preference fields, `user_reference`, and `institutional_requirement` may resolve to `null`; every other field needs a real answer (though "none" is a real answer for `additional_context`).
- Ask once, plainly, whether the instructor has a specific existing course/curriculum/book they want the outline adapted from — a link, a file, or a folder of material — offered as its own yes/no-style question (`AskUserQuestion` single-pick: "Yes, I'll point to it" / "No, find one yourself"), never bundled as an option under another field. A "yes" needs the actual link/path before it resolves — don't accept "yes" alone as the answer.
- If `AskUserQuestion` isn't available, fall back to plain questions a couple at a time, same spirit.

**Exit condition:** every required field has a real, specific answer — no placeholders, and none invented to move faster than the user's actual answers. `learning_goal` has at least one entry; `emphasis_and_intent`/`style`/`assessment_focus`/`institutional_requirement` are the only fields allowed to be `null` (alongside `user_reference`, gated separately below).

### Stage 3.5: Scope alignment check

Before writing anything, check the content side of the schema (`domain`, `learning_goal`, `additional_context`, `instructor_preference.*`) against the learner side (`domain_expertise`, `background_knowledge`, `role`, `need_and_barriers`, `duration`, `institutional_requirement`) from 5 angles — every check below pairs a content field against a learner field, nothing external.

1. **Content depth vs. learner level.** 
    - Classify each `learning_goal`'s Bloom level and prerequisite density (unstated jargon/tooling/theory assumed).
        - Low: define/list/describe
        - Mid: apply/analyze/troubleshoot
        - High: design/optimize/synthesize/evaluate

    - Estimate an age bracket (K-12/university/early-career/senior) from `role`/`background_knowledge`/`need_and_barriers`/`institutional_requirement` 
    - Flag the issue if the following signals exist:
        - beginner + K-12 learner + high-level goal + short duration
        - beginner + dense prerequisites regardless of duration
        - advanced + low-level goal
        - Any other combination that makes the course too easy or too difficult for the learner

2. **Content scope vs. stated goals.** Every `learning_goal` entry should trace back to `domain`; flag one that reads outside the stated domain (content teaching more than the learner asked for). Flag the reverse too — a topic named in `additional_context` with no matching `learning_goal` (learner expecting content that isn't planned).
3. **Content volume vs. available time.** Weigh total goal count and Bloom level (from check 1) against `duration` — too many goals, or goals too advanced, for the learner's stated time is an overload flag distinct from the single-goal mismatch in check 1.
4. **Content tone vs. learner background.** Check `instructor_preference.style`/`emphasis_and_intent` against `domain_expertise`/`role`/`background_knowledge` — flag a requested tone/vocabulary pitched above or below the learner (e.g. academic style requested for a beginner with no domain background).
5. **Assessment difficulty vs. learner level.** Check `instructor_preference.assessment_focus` against `domain_expertise` and goal level — flag a requested assessment style/difficulty that doesn't match the learner (e.g. open-ended case-study focus for a beginner on a short duration).

**On any flag**, don't silently accept or refuse outright. Raise it with `AskUserQuestion`, framed around the course (never say "Bloom level", "age bracket", or "mismatch"), offering concrete resolutions:
   - Narrow the goal to fundamentals now, save the advanced part for a follow-on course.
   - Confirm the learner actually has more background than first stated (revise `domain_expertise`/`background_knowledge`).
   - Extend `duration`, trim goal count, or record a prerequisite assumption in `additional_context`.
   - Age flag: confirm who the learner actually is (revise `role`/`background_knowledge`/`need_and_barriers`), or confirm the content's assumed audience instead (revise `additional_context`).
   - Style/assessment flag: revise `instructor_preference.style`/`assessment_focus` to match the learner, or confirm the learner's level is actually higher/lower than first stated.
   - Proceed as-is on the user's explicit call — log that decision in `additional_context`.
   Never resolve by guessing — the user's answer decides which field changes.

   **Hard-infeasibility exception:** some flags aren't a soft tone/depth mismatch but mean the stated `learning_goal`s genuinely cannot be taught within `duration` to a learner at this `domain_expertise`/`background_knowledge` in a real classroom (e.g. synthesis-level mastery goals, near-zero background, a duration measured in single hours). For these, drop "proceed as-is" from the options offered — it isn't a valid resolution here. Force one of: narrow the goal, extend the duration, or revise the learner's stated level. Keep raising it (with `AskUserQuestion`) until the user picks a real revision; don't move to Stage 4 with it still unresolved.

### Stage 4: Write the output

1. Assemble the final JSON per the shape in Output below.
2. Derive a filename slug from `course_structure.domain` — lowercase, kebab-case (e.g. "Data Science Fundamentals" → `data-science-fundamentals.json`).
3. Create `output/` in the current working directory if needed, and write to `output/<slug>.json`.
4. Show the user the final JSON inline and confirm the saved path.

## Output

```json
{
  "course_structure": {
    "domain": "",
    "language": "",
    "learning_goal": [],
    "additional_context": "",
    "duration": ""
  },
  "learner_profile": {
    "background_knowledge": "",
    "education_level": "non-degree",
    "role": "",
    "need_and_barriers": "",
    "domain_expertise": "beginner | intermediate | advanced"
  },
  "instructor_preference": {
    "emphasis_and_intent": null,
    "style": null,
    "assessment_focus": null,
    "assessment_format": "quiz"
  },
  "institutional_requirement": null,
  "user_reference": null
}
```

`instructor_preference` is always an object — never the whole thing `null` — because `assessment_format` lives inside it and is fixed. `emphasis_and_intent`, `style`, and `assessment_focus` are what's actually optional, each resolving to `null` individually.

`institutional_requirement` resolves to `null` when the instructor names no institutional policy, constraint, or requirement at all — don't write the string `"none"`/`"None"` into it just to have something there; `null` is the real answer in that case. Only fill it with text when a genuine policy/constraint/standard was actually named (a confidentiality rule, an accreditation standard, a delivery-mode mandate).

`user_reference` resolves to `null` unless the instructor names an actual existing course, curriculum, or book they want used as the core reference — a link, a file path, or a folder path. Don't treat "there's plenty out there on this topic" or a vague "something like a standard intro course" as a reference — that's not a specific, locatable resource. When set, downstream research treats it as mandatory, so only fill it from a real, specific answer, never a guess at what the instructor might mean.

### Verification

- `output/<slug>.json` exists and matches the shape above.
- Every field in `${CLAUDE_PLUGIN_ROOT}/reference/input_schema.json` has a real answer, except `emphasis_and_intent`/`style`/`assessment_focus`/`institutional_requirement`/`user_reference`, which may be `null`.
- `user_reference` is either `null` or a real, specific, locatable link/file/folder the instructor actually named — never a vague topic gesture treated as a reference.
- `learning_goal` is a non-empty list of separate goal statements, not one merged sentence.
- No question shown to the user ever exposed a schema field or section name.
- Every `learning_goal` entry cleared the Stage 3.5 scope alignment check — flagged mismatches were resolved by the user's explicit choice, not guessed past.
- No unresolved hard-infeasibility flag remains at write time.

## Example Case/Situation

A user runs `/input-gathering` for a new course. Stage 1 asks interview language; they pick English. Stage 2's banner invites a dump; they describe a data-literacy course for retail managers, mention "8 hours" and "no prior stats background" but say nothing about instructor preference or institutional requirements. Stage 3 sends one `AskUserQuestion` round covering the real gaps — domain expertise (Beginner/Intermediate/Advanced/Other), whether to record an instructor preference (Yes/No), institutional requirements (multi-select: None / Accreditation standard / Data privacy policy / Other) — phrased as plain questions about the course, not the schema. They answer "No" to instructor preference, so `emphasis_and_intent`/`style`/`assessment_focus` resolve to `null` while `assessment_format` is silently set to `"quiz"`; they check only "None" on institutional requirements, so `institutional_requirement` resolves to `null` too, not the string `"None"`. Stage 4 writes `output/retail-data-literacy.json` and shows it inline.

## Rule

- Never skip Stage 1 or infer the interview language from message text.
- Never expose a schema field/section name in a question, header, or option.
- Never write a placeholder ("TBD") into a required field — keep working the gap until it's real.
- Never merge `learning_goal`'s selected/typed entries into one sentence — each stays a separate list item.
- Never skip the Stage 3.5 scope alignment check or write the file past an unresolved flag.
- Never resolve a flagged mismatch by guessing — the user's explicit answer decides which field changes.
- Never write output when a Stage 3.5 flag is hard-infeasible and unresolved — "proceed as-is" only valid for soft mismatches, never for hard-infeasibility.
