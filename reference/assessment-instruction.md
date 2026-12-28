---
name: assessment-instruction
description: Quality standard for `assessment.json` — the definition and dimensions any agent or reader uses to judge a finished quiz. The validation procedure and checklist that apply this standard live in `${CLAUDE_PLUGIN_ROOT}/skills/assessment-validation/SKILL.md`.
---

# Assessment Instruction

## Related output schema

- `module.quiz` — Object (JSON). Set of questions assessing learner understanding, stored as JSON. Written as its own file inside the module's directory, e.g. `modules/<module name>/assessment.json`.

`assessment.json` as a whole, and each entry inside its `questions` array, follows the field-by-field structure defined in `${CLAUDE_PLUGIN_ROOT}/skills/assessment-development/assessment_schema.json` — that file is the contract, this file is the quality bar for what fills it in. Check a finished file against the contract with `${CLAUDE_PLUGIN_ROOT}/skills/assessment-development/scripts/validate_assessment.py`; check it against the quality bar using the procedure in `${CLAUDE_PLUGIN_ROOT}/skills/assessment-validation/SKILL.md`.

## Definition

**`module quiz`** — the set of questions, stored as `assessment.json`, that measures whether a learner actually achieved the module's slice of the course's learning objective(s). It is the measurement instrument, not more content.

Every question must trace back to two things at once:

- Knowledge or skill genuinely taught in the module's `outline`/`slideScript` — tested either directly, or applied to a new scenario the slides never presented, as long as what was taught is enough to answer it. A question may put taught knowledge to work in an unfamiliar situation; it may not require knowledge the module never gave the learner.
- The specific assessment target it stands as evidence for.

A question that needs knowledge never taught, or is never checked against an assessment target, isn't doing its job — it's content wearing a question mark, not a measurement.

## Quality Dimensions

- **assessment-well-formedness** — Checks whether every item is complete and administrable in the format it declares, independent of whether its content is any good.
    - Every choice-format item (multiple-choice, matching, etc.) includes a complete options list plus a corresponding answer key.
    - Every true/false item declares a boolean answer key consistent with its stated format.
    - Every constructed-response item includes both a model answer and a marking basis sufficient to grade a learner's response.
    - *Good:* A single-choice item lists four options and a key matching one of them verbatim.
    - *Bad:* A true/false item's answer key is the string `"true"` instead of a real boolean, or a single-choice item has no `options` array at all.

- **assessment-coverage** — Checks whether assessment items collectively address the module's outline topics — a one-directional, topic-level check.
    - Every outline topic for the module has at least two corresponding assessment items.
    - No assessment item tests content absent from the module's outline.
    - Item distribution roughly matches topic emphasis in the outline.
    - *Good:* Every outline topic has a matched item.
    - *Bad:* An assessment item tests a topic never in the outline.

- **assessment-set-level-validity** — Checks whether the item set as a whole, not each item in isolation, adequately samples, weights, and demand-matches the objectives it's meant to measure.
    - The item set doesn't over-represent the easiest or most memorable facet of an objective while leaving its other stated facets untested.
    - Items for a given objective vary their contexts/examples rather than repeating the same scenario reworded.
    - For each objective, removing any single one of its items still leaves at least one item testing that objective (no single point of failure).
    - No one or two objectives dominate the set's item count while other stated objectives get thin or no coverage.
    - Items testing objectives tagged higher-order (apply/analyze/evaluate) actually use question formats capable of exercising that demand, not recall-style phrasing regardless of the objective.
    - Where a single objective spans multiple demand levels, the item set covers its full range, not only its lowest-demand slice.
    - *Good:* A three-facet objective gets one item per facet, each in a different scenario, with the higher-order facet tested by a format that actually requires that reasoning.
    - *Bad:* Five of eight items all test the same easiest facet of one objective, while a second objective gets none.

- **assessment-groundedness** — Checks whether the factual content of quiz items is correct and grounded in a realistic, real-world scenario relevant to the domain, whether the correct-answer key is actually correct, and whether the item is consistent with what the module's materials actually taught.
    - Item content and the correct-answer key are factually accurate — the labeled correct answer is genuinely correct, not merely the intended one.
    - No item's premise rests on a well-cited but false claim.
    - The scenario/context the item is built on reflects a realistic, real-world situation relevant to the domain — not a contrived or fanciful setup manufactured just to test the concept.
    - Every question/answer either traces to a fact taught in the slide script, or is independently, verifiably correct.
    - No question/answer contradicts what the slide script taught.
    - Content not covered by the slide script is acceptable as long as it's factually correct — it's only a defect if it's wrong or unverifiable, not merely because it goes beyond what was taught.
    - Where more than one option could defensibly be correct, the item accounts for that (accepting multiple keys, or rewording the option to remove the ambiguity) rather than marking a defensible answer wrong.
    - Every distractor is itself factually false — none could be argued as also-correct alongside the keyed answer.
    - *Good:* Item and answer key both factually verified, set in a scenario a working analyst would plausibly face, and consistent with what the module's materials taught.
    - *Bad:* The "correct" answer key is actually wrong, or the item contradicts a fact the materials explicitly taught.

- **assessment-item-craft** — Checks the technical construction of each item beyond demand-level matching: whether it can be answered without engaging the target skill at all.
    - The central concept being tested is named in the stem itself, not only inferable from the option set.
    - The item doesn't require outside background knowledge beyond what the module's own content teaches to answer correctly.
    - The scenario/context detail in the stem stays necessary for applying the target skill, not decorative complexity that only adds reading load unrelated to the objective.
    - The keyed answer can't be reached by memorized recall of a specific line or phrase from the slide script alone, without actually applying the target skill or reasoning through the scenario.
    - For each item, name the slide script's own worked example for this topic and the item's stem scenario — they must be different instances of the same underlying principle or fact (different numbers/context/situation), not the same instance reworded with the question mark added. Raise a finding whenever they're the same instance.
    - The stem itself carries no keyword, name, or detail that directly names or hints the keyed answer — a learner shouldn't be able to guess it from the stem's wording alone.
    - *Good:* A scenario names only the details needed to apply the target skill, and reaching the keyed answer requires working through it, not recalling a slide's wording verbatim.
    - *Bad:* The stem itself contains the term that gives away the answer, or the keyed answer can be reached by pattern-matching a phrase straight from the slide script.

- **assessment-practicality** — Checks whether the assessment is feasible to administer and complete given realistic classroom constraints.
    - Time required to complete matches available class/assignment time.
    - Required tools/materials for the assessment are ones the learner profile has access to.
    - Grading effort implied is reasonable for the stated instructional context.
    - Item difficulty matches the stated learner profile's level, independent of whether it also matches the objective's demand level — a well-aligned item can still be too hard or too easy in absolute terms for this learner population.
    - *Good:* A 15-minute quiz fits a stated 20-minute assessment slot.
    - *Bad:* A take-home project requires software the learner profile doesn't have.

- **assessment-rigor-match** — Checks whether the cognitive demand of assessment items matches the demand level the corresponding objective calls for, and whether the item's construction actually requires that demand — not merely claims to. Applies only to items tagged `target_level: apply_or_higher`; a `recall_or_comprehension`-tagged item is a deliberate lower-order supporting item, not a defect on its own — it's only a problem if it got folded into an `apply_or_higher` target's coverage count instead of standing on its own target (an assessment-coverage/traceability issue, not a rigor-match one).
    - For each `apply_or_higher` item, name the objective's own verb and the action actually required to reach the keyed answer — the two must be the same operation, not a same-level substitute (an objective verb "diagnose" needs an item requiring diagnosis, not recall of the mistake's name; "justify" needs an item requiring justification, not just "explain"). Raise a finding whenever they differ.
    - Items testing an "analyze"/"apply"-level objective require more than recall/definition.
    - No objective promising a higher-order skill is assessed exclusively by lower-order items.
    - Where an objective specifies multiple demand levels, items sample across them, not just the easiest.
    - Distractors are plausible and not accidentally also correct — a wrong choice should take real engagement to rule out, not just a glance.
    - No structural or formatting cue reveals the correct choice independent of content (e.g. correct answer is the only full sentence while distractors are 1-word fragments, or correct answer has a unique grammatical pattern absent in distractors). Note: minor character length variations among complete, parallel sentences of comparable detail do NOT constitute a structural giveaway defect; flag only when the correct option is systematically more than twice as long as all distractors across multiple items and distractors are superficial throwaways.
    - A learner shouldn't be able to identify the correct choice through test-taking heuristics alone; they have to engage the content at the demand level the objective calls for.
    - Question wording is unambiguous — an item's difficulty should come from its cognitive demand, not from parsing the question itself.
    - *Good:* Objective "analyze a dataset for trends," item requires identifying a trend from provided data, with three equally plausible, similarly detailed distractors of comparable length and structure.
    - *Bad:* Same objective, item only asks "define trend," or distractors are 3-word fragments while the correct choice is a 40-word detailed paragraph.

## Common Failure Patterns

Concrete situations to rule out during a full review, beyond what the Quality Dimensions' own Good/Bad/Partial examples already cover:

- An outline topic has fewer than two assessment items testing it, or an item maps to no outline topic at all.
- A question's answer key doesn't actually hold up when checked independently of the outline/materials — a well-cited claim that's still wrong.
- A question's scenario reads as an artificial setup invented just to isolate the concept, not something a practitioner in this domain would actually encounter.
- A question tests something the slide script never taught, or contradicts what the script actually says.
- A question's scenario/dataset is the slide script's own worked example lifted verbatim (or barely reworded), so answering it is recalling that specific instance rather than applying the underlying principle to a new one.
- The assessment's total completion time or grading load looks infeasible against the stated constraints.
- An item's absolute difficulty is out of step with the learner profile, independent of whether its demand level matches the objective.
- An item tests recall when its objective demands apply/analyze — or the reverse, a systematic downward mismatch across the objective's items.
- An item's correct answer can be reached by a verb weaker than the objective's own (e.g. objective says "diagnose," item only requires recognizing the mistake's name) even when the item's stated demand level looks right on paper.
- A distractor is implausible, or its wording gives the answer away through structure rather than testing understanding.
- A question references a duration, term, or policy value that's stale against the *current* slide script — the script moved on after the assessment was drafted.

## Examples

### assessment.json

```json
{
  "quiz_id": "M2-Q1",
  "module": "ออกแบบฐานข้อมูลเชิงสัมพันธ์",
  "pass_score": 70,
  "questions": [
    {
      "id": 1,
      "type": "single_choice",
      "question": "คีย์ชนิดใดที่ใช้อ้างอิงไปยังตารางอื่น เพื่อสร้างความสัมพันธ์ระหว่างสองตาราง?",
      "options": [
        "Primary key",
        "Foreign key",
        "Composite key",
        "Candidate key"
      ],
      "answer": "Foreign key",
      "score": 1,
      "target_level": "recall_or_comprehension"
    },
    {
      "id": 2,
      "type": "single_choice",
      "question": "ตารางที่ยังไม่ได้ทำ normalization เสี่ยงต่อปัญหาใดมากที่สุด?",
      "options": [
        "Update/Insert/Delete anomaly",
        "ไม่สามารถเขียน ER diagram ได้",
        "SQL ไม่รองรับการ query",
        "ไม่สามารถกำหนด primary key ได้"
      ],
      "answer": "Update/Insert/Delete anomaly",
      "score": 1,
      "target_level": "apply_or_higher"
    },
    {
      "id": 3,
      "type": "true_false",
      "question": "Primary key ของตารางสามารถเป็นค่าว่าง (NULL) ได้ ตราบใดที่ไม่มีแถวอื่นซ้ำกัน",
      "answer": false,
      "score": 1,
      "target_level": "recall_or_comprehension"
    }
  ]
}
```
