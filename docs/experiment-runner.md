# 🧪 Experiment Mode (Headless Agent SDK)

> 🎓 Part of [Instructional Course Builder](../README.md) · [📈 Reports](reports.md) · [📊 Evaluation](evaluation.md) · [🧪 Experiment runner](experiment-runner.md) · [🗺️ Repo structure](repo-structure.md)

Unattended: `scripts/pipeline/run_with_sdk_token_logging.py` drives the same pipeline headlessly via the Claude Agent SDK, with automatic token/cost logging. This is the path the paper's experiments used.

## 📥 Installation

1. Install Python 3.10+.
2. Install the Claude Agent SDK, and PyYAML for the judge and the comparison reports:
   ```bash
   pip install claude-agent-sdk pyyaml
   ```
3. Have this repo on disk (the runner lives at `scripts/pipeline/run_with_sdk_token_logging.py`):
   ```bash
   git clone https://github.com/ALEX-KMUTT/end-to-end-course-package-generation.git
   cd end-to-end-course-package-generation
   ```
   Or use **Code > Download ZIP** on GitHub, unzip and `cd` in.
4. For the OpenRouter / Jev judge backends only: `pip install requests python-dotenv` and put `OPENROUTER_API_KEY` in the environment or a repo-root `.env`.

## 🚶 Full walkthrough

Generation through post-run reporting:

1. **Run the generation pipeline headlessly:**
   ```bash
   python scripts/pipeline/run_with_sdk_token_logging.py course-input.json ./output-directory [--dangerously-skip-permissions]
   ```
   Writes the course package under `./output-directory` and logs token/cost usage automatically. Always passes `--mode=full-auto`; resumes a partial build if `course_information.md` already exists there.

   **Additional options:**
   - `--dangerously-skip-permissions` — skip permission prompts; credentials are isolated per build and cleaned up afterward.
   - `--model`, `--effort`, `--max-minutes`, `--session-id` (resume the exact SDK session), `--skip-validation` — see the script's docstring.

   Output:
   - `./output-directory/course_information.md` — course document
   - `./output-directory/modules/module-*/slide-script.json` — per-module slide script
   - `./output-directory/modules/module-*/assessment.json` — per-module assessment
   - `./output-directory/pipeline-trace.jsonl` — mechanical tool/subagent lifecycle trace
   - `./output-directory/token-usage.jsonl` — per-turn token/cost log

2. **Postprocess logs into reports:**
   ```bash
   python scripts/analysis/postprocess_sdk_logs.py ./output-directory
   ```
   Turns `pipeline-trace.jsonl` / `token-usage.jsonl` into reports, compacts the trace, and (if [`claude-code-log`](https://github.com/daaain/claude-code-log) is installed via `pip install claude-code-log`) builds a browsable HTML transcript archive (`--skip-transcript-html` to skip).

   Output:
   - `./output-directory/token-usage-summary.md` — per-session cost/model totals, per-agent step breakdown
   - `./output-directory/format-trace.jsonl` — compacted `pipeline-trace.jsonl`
   - `./output-directory/transcript-html/index.html` — browsable HTML transcript archive

3. **Build a single-file HTML review portal of the finished course:**
   ```bash
   python scripts/report/build_portal.py ./output-directory course-input.json
   ```
   Renders the course input, outline, research notes, every module's slide script and assessment as tabs in one offline page, plus a Scores tab listing every LLM-judge result already in the directory (step 4) side by side. `slide-script.json` / `assessment.json` remain the final deliverables — the portal is a review aid, not another output format.

   **Additional options:**
   - `--collect` — scoring form for a human rater: rubric checklist beside the content it judges, no judge output, no file paths. Exports scores as JSON.
   - `--judge-collect` — same form with each judge's pass/fail and evidence shown inline, for calibration against the judge's read.

   Output (`--output` to redirect):
   - `./output-directory/course-review.html` — read-only portal
   - `./output-directory/course-review-data-collector.html` — with `--collect`
   - `./output-directory/course-review-judge-collector.html` — with `--judge-collect`

4. **(Optional) LLM-as-judge scoring** of the finished course, separate from the pipeline's own QA — see [Evaluation](evaluation.md):
   ```bash
   python scripts/evaluation/run_llm_judge.py learner-profile-specificity ./output-directory
   python scripts/evaluation/run_llm_judge.py --all ./output-directory --model opus
   ```

## 🗂️ Output-directory tree

What a finished run looks like (the paper's own runs are not shipped):

```
output-directory/
├── course_information.md
├── course-build-todolist.md
├── research/
├── feedback/
├── modules/
│   ├── module-1/
│   │   ├── slide-script.json
│   │   └── assessment.json
│   └── ...
├── pipeline-trace.jsonl                # mechanical tool/subagent lifecycle trace
├── token-usage.jsonl                   # per-turn token/cost log
└── .claude/
    └── projects/                       # full transcripts of the main session and every subagent call
```

Steps 2–4 above (`postprocess_sdk_logs.py`, `build_portal.py`, `run_llm_judge*.py`) each add their own files into this same directory; their outputs are listed under each step.

## 🪵 Logging

Every build gets an automatic, mechanical trace of what actually ran, independent of anything the agents self-report to `course-build-todolist.md`:

- **`<output_directory>/pipeline-trace.jsonl`** — one JSON object per tool call and subagent lifecycle event (`instructional-designer`, `student`, per-module `teaching-assistant` instances starting/stopping). Driven by `hooks/hooks.json`, which fires `scripts/pipeline/trace_collector.py` on `PreToolUse`, `PostToolUse`, `PostToolUseFailure`, `SubagentStart`, `SubagentStop`, `Stop`, `StopFailure`, and `scripts/pipeline/content_snapshot_collector.py` on `PostToolUse` (snapshots each artifact before a QA-feedback write, so revision rounds can be diffed later). These hooks fire for every Claude Code session while the plugin's enabled, so both collectors no-op unless a `.claude-course-trace-target` pointer file is present — `build-course` writes it (with the resolved `output_directory`) during bootstrap, `teaching-faculty` deletes it at the end of Course package assembly, scoping logging to exactly one build.

Running via the Experiment runner additionally produces:

- **`<output_directory>/token-usage.jsonl`** — one line per SDK message (`session_init`, per-turn `step` tagged with `agent_type`, `result` with cumulative cost/usage, `timeout` / `pipeline_complete`), flushed immediately so a killed run keeps everything up to its last step. A `result` record's totals are cumulative, so only the last one counts toward a run's cost.
- **`<output_directory>/.claude/`** — the run's isolated config dir (`CLAUDE_CONFIG_DIR`), holding full transcripts of the main session and every subagent call under `.claude/projects/`.

## 🎯 Single-prompt baselines

One ordinary prompt through the Agent SDK — no plugin, no skills, no sub-agents, no QA. These are the simple-prompt (SP) baselines in the paper's comparison. SP (JSON):

```bash
python scripts/pipeline/run_simple_prompt_experiment.py \
    --input course-input.json \
    --prompt scripts/pipeline/prompts/simple-prompt-v4.md \
    --out ./output-simpleprompt --model sonnet --dangerously-skip-permissions
```

For SP (NL), pass a `.txt` brief and `--prompt scripts/pipeline/prompts/simple-prompt-txt-v1.md`. The brief is shorter than the JSON input: it states only the target learner, tools and pain point, not the learning goals or duration.

The script writes the same `token-usage.jsonl` / `.claude/` transcripts as the full pipeline so the baselines and the pipeline are directly comparable on cost and wall-clock.
