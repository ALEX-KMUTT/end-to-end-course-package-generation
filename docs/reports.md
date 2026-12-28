# 📈 Reports

> 🎓 Part of [Instructional Course Builder](../README.md) · [📈 Reports](reports.md) · [📊 Evaluation](evaluation.md) · [🧪 Experiment runner](experiment-runner.md) · [🗺️ Repo structure](repo-structure.md)

All reports are self-contained offline HTML (no external JS/CSS).

| Script | Renders |
|--------|---------|
| [`build_portal.py`](#-course-review-portal) | One course: input, outline, research, every module's script + assessment, Scores tab across judges. `--collect` / `--judge-collect` for human-rater forms |
| [`build_pipeline_comparison.py`](#-pipeline-comparison) | One sample's pipeline arms side by side: per-dimension score table with section subtotals, checklist-level detail, judge-model toggle |
| [`build_blind_compare.py`](#-blind-abc-compare) | Blind A/B/C preference ranking of one sample's pipeline outputs; reveal key written separately |
| [`build_exp_result_dashboard.py`](#-experiment-result-dashboard) | Generation and evaluation progress across every sample × pipeline in the data folder |
| [`aggregate_dimension_scores.py`](#-aggregate-dimension-scores) | Per-pipeline mean / min / max / variance of judge score, cost (USD) and wall-clock (minutes) across all samples, as JSON |
| `build_judge_agreement.py` → `judge_agreement_to_html.py` | Cross-judge kappa per dimension plus pooled overall, one page across pipelines — see [Evaluation › Judge reliability](evaluation.md#-judge-reliability) |

In the commands, `<repo>` is any directory with the [layout below](#-experiment-result-repo-layout). The paper's own experiment data is not shipped, so these reports need results you have generated yourself.

## 🗂️ Experiment-result repo layout

`build_portal.py` works on any single course directory. The other reports read a **data repo** — any directory laid out as below. Every multi-sample script defaults `--repo` to `data/` in this repository, which is git-ignored and starts out missing; `scripts/report/_exp_repo.py` encodes the layout. Build it by running the headless runner once per sample × pipeline arm into `<repo>/output/<sample>/<pipeline>/` and dropping each `course-input.json` under `<repo>/input/json/`, then pass `--repo <repo>`.

```
data/                                     # your results; pass --repo for another folder with the same layout
├── input/
│   ├── json/
│   │   └── <sample>.json                 # course-input.json per sample, e.g. my-course.json
│   └── simple_prompt/
│       └── <sample>.txt                  # short brief (target learner, tools, pain point) for the simpleprompt arm
└── output/
    └── <sample>/                         # one directory per input, same slug as the input file
        ├── val/                          # pipeline arm: full skill-guided build (QA gates on)
        ├── simpleprompt/                 # pipeline arm: single prompt, .txt input
        ├── simpleprompt_json/            # pipeline arm: single prompt, .json input
        ├── pipeline-comparison.html      # written by build_pipeline_comparison.py
        └── blind-compare.html            # written by build_blind_compare.py
```

Repo-wide report outputs (`build_exp_result_dashboard.py`, `aggregate_dimension_scores.py -o`) go wherever `-o` points; `build_blind_compare.py` writes reveal keys to `<repo>/.blind-compare-keys/` by default — keep that directory private.

Each pipeline-arm directory (`val/`, `simpleprompt/`, `simpleprompt_json/`) is one **course directory** — what the headless runner writes plus what the judge and reports add later:

```
<repo>/output/<sample>/<pipeline>/
├── course_information.md                 # course document (profile, objectives, outline)
├── course-build-todolist.md              # build checklist (val only)
├── research/                             # source notes (val only)
├── feedback/                             # QA-gate feedback rounds (val only)
├── modules/
│   └── <module-dir>/
│       ├── slide-script.json
│       └── assessment.json
├── pipeline-trace.jsonl                  # hook trace (val only)
├── token-usage.jsonl                     # per-turn cost log; last `result` record = run total
├── evaluation-all--<tag>.json            # one per judge model, e.g. evaluation-all--opus.json
├── evaluation-all.json                   # untagged alias of the last judge run
├── judge-usage.jsonl                     # judge-side cost log
└── course-review*.html                   # build_portal.py outputs
```

The dashboard derives a sample-run's status from this: **complete** when `course_information.md` and every module's two JSON files exist, **scored** by a judge when its `evaluation-all--<tag>.json` exists. Cost and wall-clock come from `token-usage.jsonl`. See [Experiment runner › Output-directory tree](experiment-runner.md#-output-directory-tree) for the same layout from the runner's side.

## 🖥️ Course review portal

`scripts/report/build_portal.py` — one finished course as tabs: Input, Outline, Research, Materials (per-module slide script), Quiz (per-module assessment), Scores (every `evaluation-all*.json` in the directory side by side). Outline, Materials and Quiz carry a right-hand judge panel showing each dimension's checklist verdicts for the selected judge.

```bash
python scripts/report/build_portal.py <course_dir> <course-input.json>

# human-rater form (no judge output) / calibration form (judge verdicts inline)
python scripts/report/build_portal.py <course_dir> <course-input.json> --collect
python scripts/report/build_portal.py <course_dir> <course-input.json> --judge-collect
```

`<course_dir>` is any directory holding `course_information.md` and `modules/`. No model call is needed. Writes `<course_dir>/course-review.html` (`course-review-data-collector.html` / `course-review-judge-collector.html` for the two forms; `--output` to redirect).

**Input** — the four input groups from `course-input.json`.

**Outline** — learner profile, objectives and module outline from `course_information.md`, judge panel on the right.

**Materials** — one module's `slide-script.json`, slide by slide with on-slide content and narration.

**Quiz** — one module's `assessment.json` with keyed answers.

**Scores** — every judge's per-dimension average with section subtotals.

## ⚖️ Pipeline comparison

`scripts/report/build_pipeline_comparison.py` — one sample's three pipeline arms side by side. Reads `evaluation-all--<tag>.json` from each arm's directory; the judge-model toggle switches every table, and per-arm module dropdowns pick which module's checklist detail is shown.

```bash
python scripts/report/build_pipeline_comparison.py --repo <repo>
python scripts/report/build_pipeline_comparison.py --repo <repo> --sample my-course
```

Writes `<repo>/output/<sample>/pipeline-comparison.html` for every sample (or only `--sample`).

## 🙈 Blind A/B/C compare

`scripts/report/build_blind_compare.py` — the same sample's pipeline arms relabeled Sample A/B/C in random order, for preference ranking without knowing which arm produced which. No path or pipeline name appears in the page; the reveal key is written separately.

```bash
python scripts/report/build_blind_compare.py --repo <repo> --sample my-course

# one-off outside the repo layout
python scripts/report/build_blind_compare.py --dir val=/path/val --dir simpleprompt=/path/sp --dir simpleprompt_json=/path/spj -o blind-compare.html
```

Writes `<repo>/output/<sample>/blind-compare.html`; the reveal key goes to `<repo>/.blind-compare-keys/<sample>--<build_id>--<timestamp>.key.json`. Hand out only the HTML.

**Outline** — the three arms' learner profile and objectives.

**Materials** — the same module across arms, slide by slide.

**Quiz** — the same module's assessment across arms.

**Rank** — rater orders the samples and exports the ranking as JSON.

## 📋 Experiment result dashboard

`scripts/report/build_exp_result_dashboard.py` — every sample × pipeline arm in the repo: generation status, module count, cost / tokens / wall-clock from `token-usage.jsonl`, and each judge's overall average with an expandable per-dimension list.

```bash
python scripts/report/build_exp_result_dashboard.py --repo <repo>
```

Writes `<repo>/report/dashboard.html` (`-o` to redirect).

## 🧮 Aggregate dimension scores

`scripts/report/aggregate_dimension_scores.py` — JSON, not HTML. Per pipeline arm, the mean / min / max / variance of each dimension's judge score plus cost (USD) and wall-clock (minutes) across all samples. Cost is read from the last `result` record of each run's `token-usage.jsonl` (already cumulative).

```bash
python scripts/report/aggregate_dimension_scores.py data/output --tag opus -o report/opus-dimension-averages.json
```

Prints JSON to stdout, or writes it to `-o`. `--tag` picks which `evaluation-all--<tag>.json` to read.
