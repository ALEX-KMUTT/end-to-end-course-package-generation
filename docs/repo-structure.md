# 🗺️ Repo Structure

> 🎓 Part of [Instructional Course Builder](../README.md) · [📈 Reports](reports.md) · [📊 Evaluation](evaluation.md) · [🧪 Experiment runner](experiment-runner.md) · [🗺️ Repo structure](repo-structure.md)

- `.claude-plugin/plugin.json` — plugin manifest; `.claude-plugin/marketplace.json` — this repo as a marketplace
- `agents/` — `teaching-faculty` (main; owns objectives, syllabus structure, and sequencing), `teaching-assistant` (produces each module's slide script and assessment, one instance per module, delegated via `course-development`), `instructional-designer` (QA gate), `student` (read-test)
- `skills/` — grouped by the pipeline phase each fires in (the pre-flight step plus the four phases of the [workflow diagram](img/workflow-diagram.png); `agents/teaching-faculty.md` holds the run procedure):
  - Pre-flight (before Analysis): `build-course` (entry point; detects a fresh build vs. resuming an existing `output_directory`); `input-gathering` (interviews a user to produce `course-input.json` when none exists yet)
  - Analysis phase: `learner-analysis`
  - Design phase: `course-research`, `course-design`
  - Development phase: `course-development` (orchestrates per-module delegation, in parallel), `slide-scripts-development`, `assessment-development`
  - Implementation & Evaluation phase: assembles the package, dispatches `package-validation`, then runs `read-testing` (invoked by `student`) before the build is done
  - Verifier gates (dispatched by `teaching-faculty` to `instructional-designer` after each phase): `course-validation`, `resource-validation`, `slide-scripts-validation`, `assessment-validation`, `package-validation`
- `reference/` — one instruction/schema file per component, read at run time by the skills and QA gates (agent-facing, not user docs)
- `scripts/` — grouped by use case:
  - `pipeline/` — the Agent SDK runner and its shared engine (`run_with_sdk_token_logging.py`, `_sdk_pipeline_runner.py`); `run_simple_prompt_experiment.py` with `prompts/` (the single-prompt baselines, no skills or sub-agents); `trace_collector.py` and `content_snapshot_collector.py` (the hook collectors, see [Logging](experiment-runner.md#-logging))
  - `evaluation/` — `run_llm_judge.py` (Claude Agent SDK), `run_llm_judge_openrouter.py`, `run_llm_judge_jev.py` (same judge over other model providers), all built on `judge_prompt.py` and the dimension specs in `evaluation_dimensions/*.yaml`; `preview_prompts.py` (print a judge prompt without calling a model); `round_diff/` (LLM judge over the QA feedback rounds that `analysis/diff_validator_rounds.py` extracts); `reliability/` (Cohen/Fleiss kappa and cross-judge agreement); `checklist_generation/` (CheckEval-style authoring of the checklist items in the dimension specs)
  - `analysis/` — `postprocess_sdk_logs.py`, `tool_error_rate.py`, `flow_conformance.py` (with `flow_examples/*.json`) read the run logs; `analyze_feedback_resolution.py`, `diff_validator_rounds.py` read the QA feedback; `count_module_resources.py` reads `course_information.md`; `_log_common.py` holds the shared log loaders
  - `report/` — `build_portal.py`, `build_pipeline_comparison.py`, `build_blind_compare.py`, `build_exp_result_dashboard.py`, `aggregate_dimension_scores.py`, `build_judge_agreement.py` / `judge_agreement_to_html.py` (see [Reports](reports.md)); `_exp_repo.py` (layout of an experiment data folder) and `_report_common.py` (dimension order, score normalization, summary table) are the shared libraries behind them
- `docs/` — user-facing docs (`experiment-runner.md`, `evaluation.md`, `reports.md`, this file) and the workflow diagram in `img/`
- `examples/course-input.json` — an example course input, written for this repo (not one of the paper's ten samples)
- `data/` — not shipped. The paper's experiment data is not part of this repository. The multi-sample report scripts look for your own results here by default (layout in [Reports](reports.md)); the folder is git-ignored
- `hooks/hooks.json` — registers `trace_collector.py` and `content_snapshot_collector.py` against the tool/subagent lifecycle events
