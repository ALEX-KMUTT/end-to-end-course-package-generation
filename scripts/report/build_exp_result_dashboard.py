#!/usr/bin/env python
"""Scan the experiment data folder and render one offline HTML
dashboard of generation and evaluation progress.

Shows:
  - Generation progress: which of the inputs x 3 pipelines (val, simpleprompt,
    simpleprompt_json) sample-runs are not started / in progress / complete.
  - Evaluation progress + score: per sample-run, which judges
    (evaluation-all--<tag>.json) have scored it and each judge's overall average
    (mean of every dimension's score, flattened across modules).

Inputs: only files pipeline runs already produce -- input/json/*.json,
course_information.md, modules/*/{slide-script,assessment}.json,
course-build-todolist.md, pipeline-trace.jsonl, evaluation-all*.json.
Output: a self-contained HTML file (no external JS/CSS), written to -o or
<repo>/report/dashboard.html by default.

Usage:
  python scripts/report/build_exp_result_dashboard.py
  python scripts/report/build_exp_result_dashboard.py --repo /path/to/results -o dashboard.html
"""

import argparse
import html
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _exp_repo import (  # noqa: E402
    PIPELINES,
    PIPELINE_LABELS,
    POINTER_FILENAME,
    discover_sample_slugs,
    module_is_populated,
    checklist_progress,
    active_trace_target,
    latest_mtime,
    analyze_generation,
    judge_key_from_filename,
    judge_label,
)

def flatten_scores(eval_json):
    """[(dimension, subject_or_None, score), ...] for every leaf score in an
    evaluation-all*.json: a dimension dict with its own
    "score" key is one course-level leaf; otherwise each of its values that is
    itself a {"score": ...} dict is one per-module leaf."""
    leaves = []
    for dimension, value in eval_json.items():
        if not isinstance(value, dict):
            continue
        if "score" in value:
            leaves.append((dimension, None, value.get("score")))
            continue
        for subject, sub_value in value.items():
            if isinstance(sub_value, dict) and "score" in sub_value:
                leaves.append((dimension, subject, sub_value.get("score")))
    return leaves


def analyze_evaluations(pipeline_dir):
    """judge_key -> {"label", "avg", "n_scored", "n_total", "per_dimension": {dim: avg}}.

    The untagged evaluation-all.json is not an independent judge -- run_llm_judge.py
    and run_llm_judge_openrouter.py's _write_result() both overwrite it on every run
    as a "latest-run alias" alongside the tagged evaluation-all--<tag>.json (the one
    that "survives", per that function's own docstring). Counting it as a separate
    judge would silently double-weight whichever judge happened to run most recently
    in a given pipeline dir, so it's only used as a fallback when no tagged file
    exists at all."""
    files = sorted(pipeline_dir.glob("evaluation-all*.json")) if pipeline_dir.is_dir() else []
    tagged_names = {f.name for f in files if judge_key_from_filename(f.name)}
    out = {}
    for f in files:
        key = judge_key_from_filename(f.name)
        if key is None:
            continue
        if key == "" and tagged_names:
            continue  # untagged file is a mirror of one of the tagged files above
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            continue
        leaves = flatten_scores(data)
        scored = [s for _, _, s in leaves if isinstance(s, (int, float))]
        per_dim = {}
        for dim, _subject, score in leaves:
            if not isinstance(score, (int, float)):
                continue
            per_dim.setdefault(dim, []).append(score)
        per_dim_avg = {d: sum(v) / len(v) for d, v in per_dim.items()}
        # "Overall average" = mean of each dimension's own average, not a flat
        # mean of every leaf score -- otherwise a per-module dimension (3+
        # leaves) would outweigh a course-level dimension (1 leaf) in the
        # total. Matches render_metrics_summary_section's "Overall average"
        # row in _report_common.py, the existing comparison reports' convention.
        out[key] = {
            "label": judge_label(key),
            "avg": (sum(per_dim_avg.values()) / len(per_dim_avg)) if per_dim_avg else None,
            "n_scored": len(scored),
            "n_total": len(leaves),
            "per_dimension": per_dim_avg,
        }
    return out


def analyze_usage(pipeline_dir):
    """{"cost_usd", "tokens", "duration_seconds"} for a sample-run, read from
    token-usage.jsonl (written by the Experiment run scripts, see README.md's
    Logging section). All three are None when the file is missing/unparsable
    or a run hasn't produced a `result` record yet.

    Cost and per-model token totals both come from the last `result` record
    (`session_id`-scoped, cumulative -- records arrive ts-ascending and each
    later one already includes everything before it, so the last one wins;
    see summarize_sdk_tokens() in postprocess_sdk_logs.py, same convention).
    `total_cost_usd` is the run's actual total. The record's own top-level
    `usage` block is only the *last turn's* incremental usage, not the
    session total, so tokens are summed from `model_usage` instead (each
    model's own cumulative input/output/cache counters) -- that's what
    actually lines up with `total_cost_usd`'s magnitude.

    Wall clock is simply the last timestamp in the file minus the first --
    every event (`run_start` through `pipeline_complete`/`turn_complete`)
    shares one clock, so this holds regardless of which pipeline wrote it."""
    path = pipeline_dir / "token-usage.jsonl"
    if not path.is_file():
        return {"cost_usd": None, "tokens": None, "duration_seconds": None}

    last_result = None
    first_ts = None
    last_ts = None
    for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        ts_raw = obj.get("ts")
        ts = None
        if ts_raw:
            try:
                ts = datetime.fromisoformat(ts_raw)
            except ValueError:
                ts = None
        if ts is not None:
            if first_ts is None:
                first_ts = ts
            last_ts = ts
        if obj.get("event") == "result":
            last_result = obj

    cost_usd = last_result.get("total_cost_usd") if last_result else None
    tokens = None
    if last_result:
        model_usage = last_result.get("model_usage") or {}
        total = 0
        counted = False
        for stats in model_usage.values():
            if not isinstance(stats, dict):
                continue
            counted = True
            for field in ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens"):
                total += stats.get(field) or 0
        tokens = total if counted else None

    duration_seconds = (last_ts - first_ts).total_seconds() if first_ts and last_ts else None

    return {"cost_usd": cost_usd, "tokens": tokens, "duration_seconds": duration_seconds}


def build_matrix(repo):
    slugs = discover_sample_slugs(repo)
    output_dir = repo / "output"
    plugin_repo_root = Path(__file__).resolve().parents[2]
    active_target = active_trace_target(plugin_repo_root)
    matrix = {}
    all_judge_keys = []
    for slug in slugs:
        matrix[slug] = {}
        for pipeline in PIPELINES:
            pipeline_dir = output_dir / slug / pipeline
            gen = analyze_generation(pipeline_dir, active_target)
            evals = analyze_evaluations(pipeline_dir)
            usage = analyze_usage(pipeline_dir)
            for key in evals:
                if key not in all_judge_keys:
                    all_judge_keys.append(key)
            matrix[slug][pipeline] = {"gen": gen, "evals": evals, "usage": usage}
    # Stable, readable column order: default first, then alphabetical.
    all_judge_keys.sort(key=lambda k: (k != "", k))
    return slugs, matrix, all_judge_keys


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------

STATUS_META = {
    "complete": {"label": "Complete", "class": "st-complete"},
    "in_progress": {"label": "In progress", "class": "st-progress"},
    "not_started": {"label": "Not started", "class": "st-none"},
}


def esc(s):
    return html.escape(str(s))


def fmt_time(ts):
    if ts is None:
        return "-"
    return datetime.fromtimestamp(ts, tz=timezone.utc).strftime("%Y-%m-%d %H:%M UTC")


def score_class(avg):
    if avg is None:
        return "sc-none"
    if avg >= 0.8:
        return "sc-good"
    if avg >= 0.5:
        return "sc-mid"
    return "sc-bad"


def fmt_cost(cost_usd):
    return f"${cost_usd:,.2f}" if cost_usd is not None else "-"


def fmt_tokens(tokens):
    if tokens is None:
        return "-"
    if tokens >= 1_000_000:
        return f"{tokens / 1_000_000:.1f}M"
    if tokens >= 1_000:
        return f"{tokens / 1_000:.1f}K"
    return str(tokens)


def fmt_duration(seconds):
    if seconds is None:
        return "-"
    total_minutes = round(seconds / 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours}h {minutes:02d}m" if hours else f"{minutes}m"


def mean_or_none(values):
    values = [v for v in values if v is not None]
    return (sum(values) / len(values)) if values else None


def render_gen_cell(gen):
    meta = STATUS_META[gen["status"]]
    detail_bits = []
    if gen["status"] != "not_started":
        detail_bits.append(f'{gen["n_populated_modules"]}/{gen["n_modules"]} modules' if gen["n_modules"] else "0 modules")
    if gen["checklist"]:
        checked, total = gen["checklist"]
        detail_bits.append(f"checklist {checked}/{total}")
    detail = " &middot; ".join(detail_bits)
    activity_html = ""
    if gen["status"] != "not_started":
        activity_html = f'<div class="gen-activity">last activity: {esc(fmt_time(gen["last_activity"]))}</div>'
    return (
        f'<div class="gen-cell {meta["class"]}">'
        f'<span class="status-pill">{esc(meta["label"])}</span>'
        f'<div class="gen-detail">{detail}</div>'
        f'{activity_html}'
        f'</div>'
    )


def render_eval_cell(evals, judge_keys):
    if not evals:
        return '<div class="eval-cell empty-note">no evaluation yet</div>'
    rows = []
    for key in judge_keys:
        entry = evals.get(key)
        if entry is None:
            rows.append(
                f'<div class="eval-row eval-missing"><span class="judge-name">{esc(judge_label(key))}</span>'
                f'<span class="judge-score">-</span></div>'
            )
            continue
        avg = entry["avg"]
        avg_text = f"{avg:.2f}" if avg is not None else "n/a"
        dims = "".join(
            f'<div class="dim-row"><span class="dim-name">{esc(d)}</span><span class="dim-score">{v:.2f}</span></div>'
            for d, v in sorted(entry["per_dimension"].items())
        )
        rows.append(
            f'<div class="eval-row">'
            f'<span class="judge-name">{esc(entry["label"])}</span>'
            f'<span class="judge-score {score_class(avg)}">{avg_text}</span>'
            f'<details class="dim-details"><summary>{entry["n_scored"]} dims</summary>{dims}</details>'
            f'</div>'
        )
    return f'<div class="eval-cell">{"".join(rows)}</div>'


def render_usage_cell(usage):
    if usage["cost_usd"] is None and usage["tokens"] is None and usage["duration_seconds"] is None:
        return '<div class="usage-cell empty-note">no usage data</div>'
    return (
        '<div class="usage-cell">'
        f'<div class="usage-row"><span class="usage-label">Cost</span>'
        f'<span class="usage-value">{esc(fmt_cost(usage["cost_usd"]))}</span></div>'
        f'<div class="usage-row"><span class="usage-label">Tokens</span>'
        f'<span class="usage-value">{esc(fmt_tokens(usage["tokens"]))}</span></div>'
        f'<div class="usage-row"><span class="usage-label">Wall clock</span>'
        f'<span class="usage-value">{esc(fmt_duration(usage["duration_seconds"]))}</span></div>'
        '</div>'
    )


def render_average_row(slugs, matrix, judge_keys):
    cells = []
    for pipeline in PIPELINES:
        entries = [matrix[slug][pipeline] for slug in slugs]
        avg_cost = mean_or_none(e["usage"]["cost_usd"] for e in entries)
        avg_tokens = mean_or_none(e["usage"]["tokens"] for e in entries)
        avg_duration = mean_or_none(e["usage"]["duration_seconds"] for e in entries)
        avg_usage_html = (
            '<div class="usage-cell">'
            f'<div class="usage-row"><span class="usage-label">Avg cost</span>'
            f'<span class="usage-value">{esc(fmt_cost(avg_cost))}</span></div>'
            f'<div class="usage-row"><span class="usage-label">Avg tokens</span>'
            f'<span class="usage-value">{esc(fmt_tokens(avg_tokens))}</span></div>'
            f'<div class="usage-row"><span class="usage-label">Avg wall clock</span>'
            f'<span class="usage-value">{esc(fmt_duration(avg_duration))}</span></div>'
            '</div>'
        )
        score_rows = []
        for key in judge_keys:
            avg_score = mean_or_none(
                e["evals"][key]["avg"] for e in entries if e["evals"].get(key) is not None
            )
            score_rows.append(
                f'<div class="eval-row"><span class="judge-name">{esc(judge_label(key))}</span>'
                f'<span class="judge-score {score_class(avg_score)}">'
                f'{f"{avg_score:.2f}" if avg_score is not None else "-"}</span></div>'
            )
        avg_eval_html = f'<div class="eval-cell">{"".join(score_rows)}</div>' if score_rows else ""
        cells.append(f'<td class="sample-cell avg-cell">{avg_usage_html}{avg_eval_html}</td>')
    return f'<tr class="avg-row"><th class="row-head">Average</th>{"".join(cells)}</tr>'


def render_matrix_table(slugs, matrix, judge_keys):
    header = "".join(f'<th>{esc(PIPELINE_LABELS[p])}</th>' for p in PIPELINES)
    rows = []
    for slug in slugs:
        cells = []
        for pipeline in PIPELINES:
            cell = matrix[slug][pipeline]
            cells.append(
                '<td class="sample-cell">'
                f'{render_gen_cell(cell["gen"])}'
                f'{render_usage_cell(cell["usage"])}'
                f'{render_eval_cell(cell["evals"], judge_keys)}'
                '</td>'
            )
        rows.append(f'<tr><th class="row-head">{esc(slug)}</th>{"".join(cells)}</tr>')
    rows.append(render_average_row(slugs, matrix, judge_keys))
    return (
        '<table class="matrix">'
        f'<thead><tr><th>Sample (input)</th>{header}</tr></thead>'
        f'<tbody>{"".join(rows)}</tbody>'
        '</table>'
    )


def compute_summary(slugs, matrix, judge_keys):
    total = len(slugs) * len(PIPELINES)
    counts = {"complete": 0, "in_progress": 0, "not_started": 0}
    for slug in slugs:
        for pipeline in PIPELINES:
            counts[matrix[slug][pipeline]["gen"]["status"]] += 1

    judge_summary = {}
    for key in judge_keys:
        scores = []
        n_pipelines_scored = 0
        for slug in slugs:
            for pipeline in PIPELINES:
                entry = matrix[slug][pipeline]["evals"].get(key)
                if entry and entry["avg"] is not None:
                    scores.append(entry["avg"])
                    n_pipelines_scored += 1
        judge_summary[key] = {
            "label": judge_label(key),
            "n_scored": n_pipelines_scored,
            "avg": (sum(scores) / len(scores)) if scores else None,
        }
    return total, counts, judge_summary


def render_summary(total, counts, judge_summary):
    gen_cards = "".join(
        f'<div class="stat-card {STATUS_META[s]["class"]}"><div class="stat-value">{counts[s]}</div>'
        f'<div class="stat-label">{esc(STATUS_META[s]["label"])}</div></div>'
        for s in ("complete", "in_progress", "not_started")
    )
    def judge_card(js):
        avg_text = f"{js['avg']:.2f}" if js["avg"] is not None else "-"
        return (
            f'<div class="stat-card"><div class="stat-value {score_class(js["avg"])}">{avg_text}</div>'
            f'<div class="stat-label">{esc(js["label"])}</div>'
            f'<div class="stat-sub">{js["n_scored"]}/{total} sample-runs scored</div></div>'
        )

    judge_cards = "".join(judge_card(js) for js in judge_summary.values()) or (
        '<div class="empty-note">no evaluation-all*.json files found yet</div>'
    )
    return (
        '<div class="summary-block">'
        '<section class="summary-section">'
        f'<h2>Generation progress &mdash; {counts["complete"]}/{total} sample-runs complete</h2>'
        f'<div class="stat-row">{gen_cards}</div>'
        '</section>'
        '<section class="summary-section">'
        '<h2>Evaluation progress &mdash; average score per judge</h2>'
        f'<div class="stat-row">{judge_cards}</div>'
        '</section>'
        '</div>'
    )


PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Experiment Result Dashboard</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 20px 28px 40px; color: #1a1a1a; background: #fafbfc; }}
  h1 {{ font-size: 19px; margin: 0 0 4px; }}
  .meta {{ font-size: 12.5px; color: #666; margin-bottom: 20px; }}
  h2 {{ font-size: 14px; margin: 0 0 10px; }}
  .summary-block {{ display: flex; gap: 20px; flex-wrap: wrap; margin-bottom: 26px; }}
  .summary-section {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 8px; padding: 14px 18px; flex: 1 1 360px; }}
  .stat-row {{ display: flex; gap: 10px; flex-wrap: wrap; }}
  .stat-card {{ background: #f7f8fa; border: 1px solid #e2e5ea; border-radius: 8px; padding: 8px 14px; min-width: 110px; }}
  .stat-value {{ font-size: 20px; font-weight: 700; }}
  .stat-label {{ font-size: 11.5px; color: #555; margin-top: 2px; }}
  .stat-sub {{ font-size: 10.5px; color: #888; margin-top: 2px; }}
  .stat-card.st-complete .stat-value {{ color: #1b7a3d; }}
  .stat-card.st-progress .stat-value {{ color: #8a6d1a; }}
  .stat-card.st-none .stat-value {{ color: #888; }}

  table.matrix {{ border-collapse: collapse; width: 100%; background: #fff; font-size: 12.5px; }}
  table.matrix th, table.matrix td {{ border: 1px solid #e2e5ea; padding: 8px 10px; text-align: left; vertical-align: top; }}
  table.matrix thead th {{ background: #f2f4f8; font-size: 12px; }}
  th.row-head {{ background: #f7f8fa; font-weight: 600; white-space: nowrap; }}
  td.sample-cell {{ min-width: 210px; }}

  .status-pill {{ display: inline-block; font-size: 11px; font-weight: 700; border-radius: 999px; padding: 2px 9px; }}
  .gen-cell.st-complete .status-pill {{ background: #d7f3de; color: #1b7a3d; }}
  .gen-cell.st-progress .status-pill {{ background: #fff2cc; color: #8a6d1a; }}
  .gen-cell.st-none .status-pill {{ background: #e2e5ea; color: #666; }}
  .gen-detail {{ font-size: 11.5px; color: #444; margin-top: 4px; }}
  .gen-activity {{ font-size: 10.5px; color: #888; margin-top: 2px; }}

  .usage-cell {{ margin-top: 8px; padding-top: 8px; border-top: 1px dashed #e2e5ea; display: flex; flex-direction: column; gap: 2px; }}
  .usage-row {{ display: flex; justify-content: space-between; gap: 8px; font-size: 11.5px; }}
  .usage-label {{ color: #666; }}
  .usage-value {{ font-weight: 600; color: #333; }}

  tr.avg-row th.row-head, tr.avg-row td.sample-cell {{ background: #f2f4f8; font-weight: 600; }}
  tr.avg-row .usage-value {{ color: #1a1a1a; }}

  .eval-cell {{ margin-top: 8px; padding-top: 8px; border-top: 1px dashed #e2e5ea; display: flex; flex-direction: column; gap: 4px; }}
  .eval-row {{ display: flex; align-items: center; gap: 6px; flex-wrap: wrap; }}
  .eval-row.eval-missing {{ opacity: .55; }}
  .judge-name {{ font-size: 11.5px; color: #444; flex: 1 1 auto; min-width: 90px; }}
  .judge-score {{ font-size: 12px; font-weight: 700; border-radius: 999px; padding: 1px 8px; }}
  .sc-good {{ background: #d7f3de; color: #1b7a3d; }}
  .sc-mid {{ background: #fff2cc; color: #8a6d1a; }}
  .sc-bad {{ background: #fde2e1; color: #a12f2a; }}
  .sc-none {{ background: #e2e5ea; color: #666; }}
  .dim-details {{ flex: 0 0 100%; }}
  .dim-details summary {{ cursor: pointer; font-size: 10.5px; color: #4f8ff7; user-select: none; }}
  .dim-row {{ display: flex; justify-content: space-between; gap: 8px; font-size: 10.5px; padding: 1px 0; color: #555; }}
  .dim-name {{ word-break: break-word; }}
  .empty-note {{ color: #888; font-size: 12.5px; font-style: italic; }}
</style>
</head>
<body>
<h1>Experiment Result Dashboard</h1>
<div class="meta">Scanned <code>{repo_path}</code> on {generated_at}</div>
{summary}
{matrix}
</body>
</html>
"""


def build_html(repo):
    slugs, matrix, judge_keys = build_matrix(repo)
    total, counts, judge_summary = compute_summary(slugs, matrix, judge_keys)
    return PAGE_TEMPLATE.format(
        repo_path=esc(str(repo)),
        generated_at=esc(datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")),
        summary=render_summary(total, counts, judge_summary),
        matrix=render_matrix_table(slugs, matrix, judge_keys),
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    default_repo = Path(__file__).resolve().parents[2] / "data"
    parser.add_argument(
        "--repo", type=Path, default=default_repo,
        help=f"Path to the experiment data folder (default: {default_repo}).",
    )
    parser.add_argument("-o", "--output", type=Path, default=None, help="Output HTML path (default: <repo>/report/dashboard.html).")
    args = parser.parse_args()

    repo = args.repo.resolve()
    if not repo.is_dir():
        parser.error(f"repo not found: {repo}")

    out_html = build_html(repo)
    output = args.output or (repo / "report" / "dashboard.html")
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(out_html, encoding="utf-8")
    print(f"[build_exp_result_dashboard] wrote {output}")


if __name__ == "__main__":
    sys.exit(main())
