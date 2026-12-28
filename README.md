<div align="left">

# 🎓 End-to-End Course-Package Generation with Externalized Skills and an In-Loop Verifier

### Code, skills, prompts and evaluation checklist for the ICAIIC 2027 paper

[![Claude Code Plugin](https://img.shields.io/badge/Claude%20Code-plugin-D97757?style=flat-square)](https://claude.com/claude-code)
[![Python](https://img.shields.io/badge/Python-3.10%2B-3776AB?style=flat-square&logo=python&logoColor=white)](https://www.python.org/downloads/)
[![Claude Agent SDK](https://img.shields.io/badge/Claude%20Agent%20SDK-headless%20runner-0A0A0A?style=flat-square)](https://pypi.org/project/claude-agent-sdk/)

[**🤖 Use via Claude Code**](#-use-via-claude-code) · [**🚀 Quick Start**](#-quick-start-claude-code---recommended) · [**📦 What Is Included**](#-what-is-included) · [**🧪 Experiment Mode**](docs/experiment-runner.md) · [**🧩 Skills**](#-skills) · [**📊 Evaluation**](docs/evaluation.md) · [**❓ FAQ**](#-faq)

</div>

A multi-agent instructional-design system, packaged as a Claude Code plugin (`instructional-course-builder`), that turns a JSON course input into a complete course package — course document, module outline, per-module slide scripts and assessments — with a QA gate after every phase and a learner read-test before the build ships.

This repo is itself the plugin marketplace (`.claude-plugin/marketplace.json`, plugin source `./`). Alongside the plugin it carries the full experiment harness used for the paper: a headless Agent SDK runner with token/cost/trace logging, the single-prompt baselines, a checklist-based LLM-as-judge with three provider backends, cross-judge reliability statistics, and offline HTML reports.

---

## ✨ Features

| Feature | Description |
|---------|-------------|
| 🧑‍🏫 **Multi-agent collaboration** | Four agents with distinct roles — `teaching-faculty` (owns objectives, syllabus, sequencing), `teaching-assistant` (one instance per module, writes slide script + assessment), `instructional-designer` (QA gate), `student` (read-test) |
| 🔁 **Four-phase pipeline** | Analysis (learner profile & objectives) → Design (sources & outline) → Development (per-module slides & assessments) → Implementation & Evaluation (package assembly & learner read-test), each phase closed by a verifier gate. A pre-flight step (`build-course` + optional `input-gathering`) validates the input before Analysis starts |
| 📚 **Evidence-grounded outline** | `course-research` finds, vets and tiers a core reference plus supporting sources per topic before the outline is sequenced |
| 🎛️ **Full-auto or human-in-the-loop** | `--mode=full-auto` runs straight through; `--mode=hitl` pauses after each phase's QA gate for your review |
| 🧩 **Standalone skills** | Every skill (`learner-analysis`, `course-design`, `assessment-development`, …) also runs on its own, outside the full build |
| 📦 **Structured deliverables** | `course_information.md` plus per-module `slide-script.json` / `assessment.json`, validated against `reference/*_schema.json` |
| 🧪 **Headless experiment runner** | Claude Agent SDK driver with per-turn token/cost logging, isolated config dir, and full transcripts of every subagent call |
| 📊 **Offline HTML reports** | Single-file review portal (with human-rater collector modes), pipeline side-by-side comparison, blind A/B/C preference ranking, experiment dashboard, cross-judge agreement report |

### 🎬 How It Works

![Workflow diagram: build-course runs an input pre-flight step, then learner-analysis, course-research, course-design, course-development and read-testing across four phases, each closed by an instructional-designer verifier gate](docs/img/workflow-diagram.png)

`build-course` (entry point) first runs a pre-flight step — locate or gather (`input-gathering`) and validate the course input — then drives the four phases left to right: `learner-analysis` (Analysis) → `course-research` / `course-design` (Design) → `course-development` (Development) → `read-testing` (Implementation & Evaluation). Each phase's artifact must pass a verifier gate (`instructional-designer` running the matching validation skill) before the next phase starts. `course-development` fans out per module to a `teaching-assistant`, which writes `slide-script.json` and `assessment.json` and clears its own slide-script and assessment validation gates.

In `hitl` mode the build pauses after each QA gate; in `full-auto` it runs through. Every build also leaves a hook-driven mechanical trace (see [Logging](docs/experiment-runner.md#-logging)).

---

## 🤖 Use via Claude Code

Install the plugin from this repo's marketplace and run the entry-point skill from an interactive session — no Python needed for this path.

```
/plugin marketplace add ALEX-KMUTT/end-to-end-course-package-generation
/plugin install instructional-course-builder@end-to-end-course-package-generation
```

Restart Claude Code (or run `/plugin` to check status), then:

```
/instructional-course-builder:build-course --mode=hitl
```

`build-course` looks for a `course-input.json` in the current working directory, offers to gather one interactively (`input-gathering`) if none exists, and runs the four-phase pipeline (Analysis → Design → Development → Implementation & Evaluation). `--mode` has no default here — omit it and `build-course` stops and asks. Works the same from the Claude Desktop app; see [Quick Start](#-quick-start-claude-code---recommended) for the Settings-UI install path and the zip variant.

---

## 🚀 Quick Start (Claude Code - Recommended)

Interactive path: you load the plugin and drive the build yourself.

<details>
<summary><b>📥 Step 1: Install the plugin</b></summary>

#### Option A — Claude Code (CLI)

1. Open an interactive Claude Code session.
2. Add this repo as a plugin marketplace:
   ```
   /plugin marketplace add ALEX-KMUTT/end-to-end-course-package-generation
   ```
   Or, from a local clone, add by path instead of the GitHub slug:
   ```bash
   git clone https://github.com/ALEX-KMUTT/end-to-end-course-package-generation.git
   ```
   ```
   /plugin marketplace add /path/to/end-to-end-course-package-generation
   ```
   Prefer a zip? Use **Code > Download ZIP** on GitHub, unzip it and add by path the same way:
   ```
   /plugin marketplace add /path/to/unzipped/end-to-end-course-package-generation
   ```
3. Install the plugin from that marketplace:
   ```
   /plugin install instructional-course-builder@end-to-end-course-package-generation
   ```
4. Restart Claude Code (or run `/plugin` to check status) — `build-course` and the rest of the skills/agents listed under [Repo Structure](docs/repo-structure.md) become available.

#### Option B — Claude Desktop app (Settings UI)

1. Click **Settings**, bottom-left corner.
2. Go to **Customize**.
3. Find the **Plugin** section.
4. Click **Add marketplace**.
5. Choose **Add from repository**.
6. Paste the git repo URL:
   ```
   https://github.com/ALEX-KMUTT/end-to-end-course-package-generation
   ```
7. Confirm. Marketplace added.
8. Install `instructional-course-builder` from that marketplace (listed under Plugin).
9. Restart the session — the plugin's skills/agents are then active.

Prefer a local copy? Use a zip instead:
1. Download the repo with **Code > Download ZIP** and unzip it.
2. Settings > Customize > Plugin > **Add marketplace** > **Add from local directory** (instead of "Add from repository").
3. Point at the unzipped folder.
4. Continue from step 7 above.

</details>

---

<details>
<summary><b>📝 Step 2: Prepare a course input</b></summary>

`build-course` reads a `course-input.json` from the current working directory. Its schema is `reference/input_schema.json`: four groups — `course_structure`, `learner_profile`, `instructor_preference`, `institutional_requirement` — covering the learner's background, the instructor's style and constraints, and any institutional requirements.

Don't have one yet? Either:
- run `/instructional-course-builder:input-gathering` to be interviewed and have the JSON written for you, or
- run `build-course` with `--mode=hitl` — it offers to gather the input first when none is found. (`--mode=full-auto` has no one to ask and stops instead, reporting that no input JSON was found.)

An example input to copy and edit is [`examples/course-input.json`](examples/course-input.json). It was written for this repo and is not one of the paper's ten samples.

</details>

---

<details>
<summary><b>▶️ Step 3: Run the build</b></summary>

```
/instructional-course-builder:build-course [--mode=full-auto|hitl] [--skip-validation]
```

**Options:**
- `--mode=full-auto` — run all four phases straight through with no pauses.
- `--mode=hitl` — stop after each phase's QA gate for you to review before the next phase begins.
- `--skip-validation` — `instructional-designer` and `student` skip their reviews (for experiments only; never the default, never suggested unprompted). The paper does not report results with this option.

`--mode` has no default at this interactive skill: omit it and `build-course` stops and asks you to choose. (The headless runner in [Experiment Mode](docs/experiment-runner.md) does default to `full-auto`.)

Re-invoking `build-course` in a directory that already holds a `course_information.md` resumes at the first missing phase instead of starting over.

</details>

---

<details>
<summary><b>👀 Step 4: View the generated course</b></summary>

`build-course` creates the output directory in the cwd, named after a short slug of the course name once design settles on one:

```
output/
├── course_information.md            # learner profile, objectives, outline, resources, course basics
├── course-build-todolist.md         # the phase checklist the build ticks off as it goes
├── research/                        # every source candidate found and the full text of each one read
├── feedback/                        # QA-gate feedback per phase / per module
└── modules/
    ├── module-1/
    │   ├── slide-script.json        # slide-by-slide content and narration
    │   └── assessment.json          # the module's quiz
    ├── module-2/
    │   ├── slide-script.json
    │   └── assessment.json
    └── ...
```

`slide-script.json` and `assessment.json` are the final per-module deliverables (schemas: `skills/slide-scripts-development/slidescript_schema.json`, `skills/assessment-development/assessment_schema.json`). For a browsable single-page view of the whole package, build the review portal — see [Experiment Mode, step 3](docs/experiment-runner.md#-full-walkthrough).

</details>

---

## 📦 What Is Included

| Included | Where |
|---|---|
| Agents, skills and their quality bars | `agents/`, `skills/`, `reference/` |
| Baseline prompts: SP (JSON) and SP (NL) | [`simple-prompt-v4.md`](scripts/pipeline/prompts/simple-prompt-v4.md) and [`simple-prompt-txt-v1.md`](scripts/pipeline/prompts/simple-prompt-txt-v1.md) |
| The 125-item, 19-dimension checklist | [`scripts/evaluation/evaluation_dimensions/`](scripts/evaluation/evaluation_dimensions/) |
| Runner, LLM judge, agreement statistics and report builders | `scripts/` |
| An example course input | [`examples/course-input.json`](examples/course-input.json) |

**Not included:** the paper's experiment data. The ten course inputs, the generated packages, the judge scores, the run logs and the expert reviews are not part of this repository. To produce a package of your own, follow [Quick Start](#-quick-start-claude-code---recommended) or the [Experiment runner](docs/experiment-runner.md).

---

## 🧪 Experiment Harness

The paper's experiment harness (headless runner, LLM-as-judge, reports) ships in `scripts/`. It is documented under `docs/`:

- [Experiment runner](docs/experiment-runner.md) — headless Agent SDK runner, output-directory layout, token/trace logging, single-prompt baselines
- [Evaluation](docs/evaluation.md) — checklist-based LLM-as-judge across 19 dimensions, judge reliability, checklist authoring
- [Reports](docs/reports.md) — offline HTML review portal, pipeline comparison, blind A/B/C, dashboard, judge agreement
- [Repo structure](docs/repo-structure.md) — what lives where in `agents/`, `skills/`, `reference/`, `scripts/`, `hooks/`

---

## 🧩 Skills

Each skill also works standalone (call directly, outside `build-course`), not just as a pipeline step.

| Skill | Use for |
|---|---|
| `build-course` | Entry point. Locates/gathers course input, validates it, sets run params, bootstraps output dir, then hands off to the four-phase pipeline. |
| `input-gathering` | Interviews the user to fill the input schema (structure, learner profile, preferences, requirements), saves as JSON. |
| `learner-analysis` | Synthesizes learner profile + learning objectives from the four input groups. |
| `course-research` | Finds, vets and tiers a core reference plus supporting sources per topic; logs every candidate and fetched text under `research/`. |
| `course-design` | Designs module outline + course name/description, sequenced against settled objectives. |
| `course-development` | Packages a module's scope into a brief, delegates slide-script + assessment production to `teaching-assistant`, tracks to a QA'd result. |
| `slide-scripts-development` | Writes a module's slide-by-slide content and narration into `slide-script.json`. |
| `assessment-development` | Writes a module's quiz into `assessment.json`, aligned to that module's slice of the objectives. |
| `course-validation` | QA gate: validates course-level components (learner profile, objectives, outline, basics). |
| `resource-validation` | QA gate: validates gathered resources (citations, tiers, relevance, intended use). |
| `slide-scripts-validation` | QA gate: validates a module's `slide-script.json`. |
| `assessment-validation` | QA gate: validates a module's `assessment.json`. |
| `package-validation` | QA gate: whole-package alignment, cross-module coherence, pacing. |
| `read-testing` | Final check: walks the assembled course as the target learner would, catches confusion/pacing/gaps before ship. |

---
## ❓ FAQ

<details>
<summary><b>Which models / API keys does this need?</b></summary>

- **Plugin path (Claude Code / Desktop):** none beyond your Claude Code login — the build runs inside your session.
- **Headless runner and `run_llm_judge.py`:** the Claude Agent SDK rides on the same login (`ANTHROPIC_API_KEY` works as a fallback). Pick the model with `--model sonnet|opus|haiku|<full id>`.
- **`run_llm_judge_openrouter.py` / `run_llm_judge_jev.py`:** `OPENROUTER_API_KEY` in the environment or a repo-root `.env`; `--model` takes any OpenRouter slug.

</details>

<details>
<summary><b>Where does the output go?</b></summary>

- **Interactive `build-course`:** a new directory in the cwd, named after a short slug of the course name once design settles on one.
- **Headless runner:** the `<output-directory>` you pass on the command line.
- Judge results, reports and logs are all written *into* that same directory (see the [output-directory tree](docs/experiment-runner.md#-output-directory-tree)).

</details>

<details>
<summary><b>Can I resume an interrupted build?</b></summary>

Yes. Re-run `build-course` (or the headless runner) against a directory that already holds a `course_information.md` — it resumes at the first missing phase. `--session-id` on the headless runner resumes the exact SDK session instead.

</details>

<details>
<summary><b>Why does the trace hook fire in every Claude Code session while the plugin is enabled?</b></summary>

Claude Code hooks are registered per plugin, not per build. Both collectors check for a `.claude-course-trace-target` pointer file and exit immediately when it's absent, so outside a build they cost one no-op process launch per tool call and write nothing.

</details>

<details>
<summary><b>What's the difference between the pipeline's QA gates and the LLM-as-judge?</b></summary>

QA gates (`*-validation` skills, run by `instructional-designer` during the build) are part of the pipeline and *change* the output — content that fails is sent back for revision. The LLM-as-judge (`scripts/evaluation/`) runs afterwards on the finished directory, never modifies it, and is what the paper's comparison scores. `--skip-validation` turns the gates off; nothing turns the judge on except running it.

</details>

<details>
<summary><b>How do I compare several judge models without overwriting results?</b></summary>

Every judge run writes `evaluation-all--<tag>.json` (tag derived from `--model`, `/` → `__`) in addition to the untagged `evaluation-all.json` alias. Run once per model; the report scripts (`build_portal.py` Scores tab, `build_pipeline_comparison.py`, `aggregate_dimension_scores.py --tag`, `build_judge_agreement.py`) pick tagged files up by name.

</details>

<details>
<summary><b><code>aggregate_dimension_scores.py</code> cost numbers look too low / too high?</b></summary>

Cost is read from the **last** `result` record in `token-usage.jsonl` — that field is already the session's cumulative total. A skill-guided build logs one `result` per agent turn (a dozen or more); summing them would multiply-count the cost. Wall-clock is the span from the file's first to last timestamp.

</details>

---

## 📝 Citation

S. Tatitaisakul, P. Santifuengkul, and W. Chaisangmongkon, "End-to-End Course-Package Generation with Externalized Skills and an In-Loop Verifier," ICAIIC 2027, to appear.

```bibtex
@inproceedings{tatitaisakul2027endtoend,
  title     = {End-to-End Course-Package Generation with Externalized Skills and an In-Loop Verifier},
  author    = {Tatitaisakul, Sorasit and Santifuengkul, Peerawat and Chaisangmongkon, Warasinee},
  booktitle = {ICAIIC},
  year      = {2027},
  note      = {To appear}
}
```

## 📜 License

No license file yet — all rights reserved until one is added.
