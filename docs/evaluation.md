# 📊 Evaluation (LLM-as-judge)

> 🎓 Part of [Instructional Course Builder](../README.md) · [📈 Reports](reports.md) · [📊 Evaluation](evaluation.md) · [🧪 Experiment runner](experiment-runner.md) · [🗺️ Repo structure](repo-structure.md)

Independent of the pipeline's own QA gates. Each of the 19 dimensions is a YAML spec under `scripts/evaluation/evaluation_dimensions/` (the CLI name is the filename without `.yaml`) carrying a closed checklist of pass / not_pass questions; the score is the pass rate. Dimensions are grouped by the artifact they judge. The checklist protocol follows [CheckEval](https://arxiv.org/abs/2403.18771) (Lee et al., EMNLP 2025): each dimension is decomposed into binary questions the judge answers one by one, instead of a single Likert rating.

## 🧭 Dimensions

| Artifact judged | Dimension | Items | Asks whether… |
|---|---|---:|---|
| Learner profile | `learner-profile-specificity` | 8 | the profile names a specific starting point, barrier and destination for a real learner group, not a generic audience descriptor |
| Learning objectives | `learning-objectives-completeness` | 5 | each objective is one observable performance with the learner as subject, bounded by condition and criterion |
| | `learning-objectives-appropriateness` | 10 | each objective is reachable from what the profiled learner has, pitched above what they can already do, achievable in the time |
| Course outline | `course-outline-congruence` | 10 | every objective is developed by modules given a share of the course matching its demand, and every module earns its place |
| | `course-outline-soundness` | 11 | the sequence is teachable: nothing used before the learner has it, each step up accounted for, modules bounded |
| | `course-outline-resource-fitness` | 4 | each listed resource is identifiable, framed against what the module needs, and given a specific, distinct use |
| | `course-outline-time-management` | 3 | topic durations reflect their content and set aside identifiable practice time |
| Course basics | `course-information-completeness` | 14 | name and description tell a prospective learner what is covered, what is assumed, what is out of scope, and who it is for |
| Slide scripts (per module) | `materials-slide-scripts-content-arrangement` | 7 | nothing is used before it is taught, demonstration precedes practice, the deck changes activity often enough |
| | `materials-slide-scripts-explanation-quality` | 7 | explanations give the causal account behind what is taught rather than naming and restating definitions |
| | `materials-slide-scripts-evidence-and-examples` | 8 | points are made with inspectable evidence and examples drawn from the learner's own tools and artifacts |
| | `materials-slide-scripts-learner-activation` | 8 | the deck asks the learner to do something with what it taught, equips them for it, and opens with why it is worth doing |
| | `materials-slide-scripts-time-management` | 4 | deck size and beat times fit the module's declared duration (`na` where the course states none) |
| Assessments (per module) | `assessments-answer-accuracy` | 3 | each item is correct, exactly one answer is defensible, and it agrees with what the module taught |
| | `assessments-item-craft` | 6 | items are complete enough to administer and cannot be solved from their shape (option length, echoed words, giveaway terms) |
| | `assessments-demand-level-alignment` | 5 | the thinking an item requires matches the thinking its objective demands, not recall in scenario dress |
| | `assessments-objective-coverage` | 6 | the item set reaches every objective at its full range of demand, without piling onto the easiest facet |
| Whole package | `course-package-cross-artifact-consistency` | 2 | a concept keeps one name and one register from outline to slide scripts to assessment |
| | `course-package-delivery-fidelity` | 4 | every topic the outline assigns is taught in that module's deck, and nothing is taught the outline never committed to |

Per-module dimensions run once per `modules/*` directory; the rest run once per course. The judge sees only the artifact named in the *Artifact judged* column plus whatever context the spec declares (e.g. the module's own slide script when judging its assessment). `python scripts/evaluation/preview_prompts.py <dimension> --fixture-dir <course_dir>` prints the exact prompt for a course you have generated.

## ▶️ Running the judge

```bash
# one dimension, Claude Agent SDK judge
python scripts/evaluation/run_llm_judge.py learner-profile-specificity ./output-directory

# every dimension, tagged so it never overwrites another judge's run
python scripts/evaluation/run_llm_judge.py --all ./output-directory --model opus --effort high

# same prompts, other providers via OpenRouter
python scripts/evaluation/run_llm_judge_openrouter.py --all ./output-directory --model openai/gpt-5.6-sol
python scripts/evaluation/run_llm_judge_jev.py --all ./output-directory

# print the exact prompt a dimension would send, without calling any model
python scripts/evaluation/preview_prompts.py learner-profile-specificity --fixture-dir ./output-directory
```

Output:
- `./output-directory/evaluation-<dimension>.json` — single dimension
- `./output-directory/evaluation-all--<tag>.json` — every dimension, one file per judge model (`--tag` is derived from `--model`; `--protocol verdict` appends `--verdict`)
- `./output-directory/evaluation-all.json` — untagged alias of whichever judge ran last
- `./output-directory/judge-usage.jsonl` — judge-side token/cost log

Per-module dimensions run once per `modules/*` directory. `--concurrency` bounds how many dimensions run at once (same prompts, same cost, only wall-clock changes). `--protocol verdict` forces the open-ended pre-checklist protocol for A/B comparison of the two protocols.

## ⚖️ Judge reliability

Two or more `evaluation-all--<tag>.json` files for the same course → how much do the judges agree?

```bash
python scripts/evaluation/reliability/score_agreement.py out/evaluation-all--opus.json out/evaluation-all--openai__gpt-5.6-sol.json -d assessments-item-craft
python scripts/evaluation/reliability/cohen_kappa.py  judge_a.json judge_b.json -d <dimension>
python scripts/evaluation/reliability/fleiss_kappa.py judge_a.json judge_b.json judge_c.json -d <dimension>
python scripts/evaluation/reliability/strictness_vs_baseline.py evaluation-all--opus.json evaluation-all--openai__gpt-5.6-sol.json
```

`strictness_vs_baseline.py` splits every disagreement by direction (the other judge stricter or more lenient than the baseline), normalized against the baseline's own pass/fail totals.

## ✍️ Checklist authoring

`scripts/evaluation/checklist_generation/` — generation, filtering and merging of the checklist items that end up in the dimension YAMLs, following the checklist-generation stage of [CheckEval](https://arxiv.org/abs/2403.18771) (Section 3.2: seed questions → question diversification and elaboration → filtering); `generate_checklist.py` runs the stages against `config.yaml`, `apply_checklist.py` writes the result back into the specs.
