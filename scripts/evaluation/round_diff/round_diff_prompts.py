"""Judge prompt templates for scoring one validator finding from
scripts/analysis/diff_validator_rounds.py's round-diff output.

Two templates, each scored 0 / 1 (not pass / pass) with a one-line reason,
derived mechanically from a numbered checklist. Placeholder strings that
build_*_prompt() substitutes for missing data ("(none given)", "(no matching
prior content found)", "(no matching edit found)") are an explicit score-0 case.
  suggestion_actionability -- is the validator's `fix` specific and correct?
  revision_fidelity        -- did the actual edit do what `fix` said?

Fields, from one per_finding entry in
<OUTPUT_DIR>/feedback/round-diffs/<checkpoint>-round<N>.diff.json:
  dimension        -- finding["dimension"]
  issue            -- finding["issue"]            why the round-N content failed
  fix              -- finding["fix"]              the validator's suggested fix
  previous_content -- finding["previous_content"] the flagged passage before the fix
  edited_content   -- finding["edited_content"]   the revised passage in round N+1

The concern-match check lets the judge Glob/Read
scripts/evaluation/evaluation_dimensions/*.yaml itself (score_round_diffs.py
grants Read + Glob and add_dirs) instead of relying on a hardcoded mapping from
the finding's free-text dimension label to a yaml file.
"""

from pathlib import Path  # noqa: E402

EVAL_DIM_DIR = Path(__file__).resolve().parents[1] / "evaluation_dimensions"

SUGGESTION_ACTIONABILITY_PROMPT = """\
Score this validator finding's suggested fix -- not whether it was ever applied.
Binary pass/not-pass, no partial credit.
{dimension_block}
<why_it_failed>
{issue}
</why_it_failed>

<suggested_fix>
{fix}
</suggested_fix>

Check, in this order -- any single failure means score: 0 (not pass):
1. Data -- is either field above a placeholder like "(none given)"? If so there is nothing
   to check -- stop here, score 0.
2. Concern match -- does <why_it_failed> actually describe a problem within that dimension's own stated concern,
   not a different, unrelated concern riding under its name? The label alone is often enough --
   but if you need the fuller, literal-checkable definition, Glob "{eval_dim_dir}/*.yaml" and
   Read whichever file's `dimension`/`description_en` best matches this label (filenames are
   content-area slugs, e.g. materials-slide-scripts-*, assessments-*, course-outline-*). Not
   every label has a matching file -- if none fits, judge from the label text alone.
3. Location -- does the fix name a specific target (a slide/question/section/phrase), not a
   vague "improve X"?
4. Correctness -- would applying it actually resolve the failure in <why_it_failed>, not a
   different or unrelated problem?
5. Action -- does it say what to change that target TO (replacement text/value/structure), not
   just restate what's wrong with it?

Output:
- score: 1 (pass -- clears every check above)
- score: 0 (not pass -- fails any one check)
- reason: one short sentence naming the check number (1-5) that set the score, or "all" if
  score is 1
"""

REVISION_FIDELITY_PROMPT = """\
Score whether the edited content correctly applied this suggested fix.
Binary pass/not-pass, no partial credit.

<previous_content>
{previous_content}
</previous_content>

<why_it_failed>
{issue}
</why_it_failed>

<suggested_fix>
{fix}
</suggested_fix>

<edited_content>
{edited_content}
</edited_content>

Check, in this order -- any single failure means score: 0 (not pass):
1. Evidence -- are previous_content and edited_content both real content, not a
   "(no matching prior content found)" / "(no matching edit found)" placeholder? If either is
   a placeholder there is no edit to judge -- stop here, score 0.
2. Applied -- does edited_content contain the specific change suggested_fix asked for (not an
   unrelated edit elsewhere in the same content)?
3. Resolved -- judging edited_content on its own terms, does the failure described in
   why_it_failed still hold against it? (still holding = not pass)
4. No regression -- does edited_content avoid introducing a new, different defect at the same
   location?

Output:
- score: 1 (pass -- clears every check above)
- score: 0 (not pass -- fails any one check)
- reason: one short sentence naming the check number (1-4) that set the score, or "all" if
  score is 1
"""


def build_suggestion_actionability_prompt(finding):
    # Omit the <dimension> block entirely when the finding carries none --
    # read-testing's own schema has no dimension field at all (it judges the
    # whole learner experience, not a named quality dimension from a
    # governing reference file), so "(none given)" there would misread as a
    # data gap rather than an expected absence.
    dimension = finding.get("dimension")
    dimension_block = "\n<dimension>\n{}\n</dimension>\n".format(dimension) if dimension else ""
    return SUGGESTION_ACTIONABILITY_PROMPT.format(
        dimension_block=dimension_block,
        eval_dim_dir=EVAL_DIM_DIR.as_posix(),
        issue=finding.get("issue") or "(none given)",
        fix=finding.get("fix") or "(none given)",
    )


def build_revision_fidelity_prompt(finding):
    return REVISION_FIDELITY_PROMPT.format(
        fix=finding.get("fix") or "(none given)",
        previous_content=finding.get("previous_content") or "(no matching prior content found)",
        edited_content=finding.get("edited_content") or "(no matching edit found)",
        issue=finding.get("issue") or "(none given)",
    )
