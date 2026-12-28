---
name: skill-writer
description: Use to draft a new skill's SKILL.md, or reformat an existing one, into a fixed structure (Overview, When to use, Instruction, Goal, Verification, Example Case/Situation, and an optional Rule with Red flags / Anti-patterns to Avoid). Trigger on "create a skill", "write a skill", "make a new skill for X", "turn this into a skill", or "reformat this skill".
---

# Skill Writer

## Overview

A skill library only stays usable if every skill is shaped the same way — otherwise each SKILL.md has to be read cold, with no idea where the trigger condition, the steps, or the failure modes live. This skill is the enforcement mechanism for that consistency: every SKILL.md it drafts or reformats follows the same section shape and order, so anyone who has read one skill in the library already knows where to look in the next one — with one deliberate escape hatch, Rule, for the rare skill that has no non-negotiable constraints to state. "Good" here means a skill a stranger could pick up, follow, and verify without asking the author what they meant.

## When to use

Trigger on "create a skill", "write a skill", "make a new skill for X", "turn this into a skill", or "reformat this skill" — for a brand-new skill as well as for bringing an existing SKILL.md that has drifted from the standard shape back into line.

## Instruction

### The 9 sections, and what belongs in each

1. **Overview** — why the skill matters and what "good" looks like. Frames the problem before rules kick in; a reader should understand the stakes before being told what to do.
2. **When to use** — the trigger phrases and the moment in a workflow where this skill applies. Everything about *when* to reach for the skill lives here, not scattered into the Overview or Instruction.
3. **Instruction** — the concrete steps to follow, in order, written for the class of task rather than the one example that prompted the skill.
4. **Goal** — the observable end state that means the skill's job is done. Describe a state, not a recap of the steps just completed.
   - **Verification** — how to actually check the goal was met: a command, a test, a checklist, a script. If there's nothing checkable, say so explicitly rather than omitting the subsection.
5. **Example Case/Situation** — one worked example, applied end to end, concrete enough that a reader could pattern-match their own task against it.
6. **Rule** *(optional)* — the non-negotiable constraints, stated as flat directives. Unlike the other 8 sections, Rule doesn't have to hold constraints specifically — it can carry other cross-cutting topics that don't fit anywhere else (open questions, ownership notes, versioning caveats), and it can be left empty or omitted entirely when the skill genuinely has nothing that rises to that level. Don't stretch for a Rule just to fill the slot.
   - **Red flags** — signs mid-task that something's going wrong, so the drift gets caught before the output is finished rather than after. Can stand on its own even if Rule itself is empty or omitted.
   - **Anti-patterns to Avoid** — specific known failure modes, not restatements of the Rules in negative form. Same as Red flags: doesn't require a populated Rule list above it.

### Step 1 — Gather the raw material

If drafting a new skill: pull from the conversation what the skill should let Claude do, when it should trigger, what "done" looks like, any hard constraints, and at least one concrete example — ask the user for whatever isn't already established.

If reformatting an existing SKILL.md: read the whole file before touching it. Every fact, caveat, and example already in there is material to relocate, not to reinvent.

### Step 2 — Map material to the 9 sections

Go section by section and decide what belongs where. Where two sections could plausibly hold the same fact (e.g., a constraint that could read as either an Instruction step or a Rule), put it where a reader would look for it first, then don't repeat it elsewhere.

Also check whether the content already lives in another skill or reference doc in the library. If it does, point to it instead of copying it in — duplicated instructions across skills are what make the library hard to revise, since a process change now has to be found and fixed in every copy.

Explicitly note which sections have no source material yet. That's a gap, not something to leave blank or fill in from a guess.

### Step 3 — Close gaps with the user, not with invention

For every gap noted in Step 2, ask the user rather than fabricating a plausible-sounding Example, Rule, or Red flag. A confident-looking invented section is worse than an honest "not yet defined" because it looks authoritative and isn't.

### Step 4 — Write the sections in order

Draft Overview → When to use → Instruction → Goal (+ Verification) → Example Case/Situation → Rule (+ Red flags + Anti-patterns) if it applies. Rule is the one section that flexes: populate it with non-negotiable constraints when the skill has them, repurpose it for other cross-cutting notes when it doesn't, or leave it empty/drop it entirely — Red flags and Anti-patterns can still appear on their own either way. Keep text concise — no padding, and never restate a heading as its own opening sentence (e.g. don't open "Verification" with "This section covers how to verify..."). Write the Instruction for the class of task the skill covers, not as a transcript of the one request that prompted it.

If a section is naturally long (many steps, several worked examples, a large reference table), don't let it bloat the SKILL.md — split the overflow into a `references/` file and point to it from the section with guidance on when to read it. The SKILL.md itself should stay scannable.

### Step 5 — Re-read fresh before calling it done

Read the whole draft as if seeing it for the first time: Does every section hold only what belongs there? Does Instruction generalize past the single example that inspired it? Are Rule items flat, checkable directives rather than vague advice? Is anything padded or repeated across sections?

### Step 6 — Reformat only: diff against the original

Confirm every fact, caveat, and example from the original file survived somewhere in the new structure. Reorganizing must never silently drop or reword content — if a sentence's meaning changed, that's a rewrite, not a reformat, and it needs the user's sign-off.

## Goal

A SKILL.md that contains all 9 sections in the fixed order, correctly nested (Verification under Goal; Red flags and Anti-patterns to Avoid under Rule or standing alone) — with no section skipped, merged, or reordered, no fabricated content standing in for a real gap, and (for a reformat) nothing from the original lost. Rule is the one exception: it may be empty, hold other cross-cutting topics, or be omitted outright when the skill has no non-negotiable constraints.

### Verification

Before handing the file back, check:

- All sections are present, in order, with Verification/Red flags/Anti-patterns correctly nested as subsections rather than promoted to top-level headings — except Rule, which may be empty or omitted if the skill has no non-negotiable constraints or other cross-cutting notes worth keeping there.
- No section was invented to fill a gap the user hadn't actually confirmed.
- The frontmatter `description` states both what the skill does and when to use it — a reader shouldn't need to open the body to know whether the skill applies.
- Reformat only: a side-by-side check against the original shows every fact, caveat, and example is still present somewhere, and no sentence's meaning shifted in the move.
- Nothing in the file duplicates instruction that already lives elsewhere in the skill library.

## Rule

- Follow the 9-section order exactly — never skip, merge, or reorder sections, even when a section ends up a single line. Rule is the one exception: it may be left empty, dropped entirely, or used for cross-cutting topics other than non-negotiable constraints.
- Nest Verification under Goal, and Red flags / Anti-patterns to Avoid under Rule when Rule is populated — otherwise they can stand as their own subsections rather than being dropped along with an empty or omitted Rule.
- Preserve all content when reformatting an existing SKILL.md; only reorganize it — never delete or invent.
- When material for a section is missing, ask the user; never fabricate content to fill the gap.
- Keep text concise: no padding, no restating a heading as a sentence.
- Generalize the Instruction to the class of task, not just the one example in front of you.
- Don't duplicate instruction that already lives in another skill or reference doc in the library — point to it instead, so a process change only needs to be fixed in one place.
- The frontmatter `description` must state both what the skill does and when to use it.

### Red flags

- You're paraphrasing a heading as its own opening sentence ("This section covers...") — delete it.
- You're about to write a Rule, Example, or Red flag from imagination because the source material didn't have one — stop and ask the user instead.
- The Instruction section reads like a transcript of one specific request rather than a repeatable procedure.
- A reformat pass changes what a sentence means, not just where it sits in the file.
- The same instruction is showing up in this skill and in another skill in the library, word for word.

### Anti-patterns to Avoid

- Letting "when to use" content leak into the Overview, or vice versa.
- Writing a Goal that just recaps the Instruction steps completed, instead of describing an observable end state.
- Treating Verification as optional when the skill has anything checkable — a script, a test, a schema, a diff.
- Skipping the gap-check step and shipping placeholders like "[add example here]."

