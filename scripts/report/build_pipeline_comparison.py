#!/usr/bin/env python
"""For every sample in the experiment data folder, render one
offline HTML report comparing its three pipelines (val, simpleprompt,
simpleprompt_json) side by side.

Each report has:
  - A per-dimension score table with per-section and overall-average subtotal
    rows, one column per pipeline.
  - A checklist-level detail table (one row per question, one column per
    pipeline). Per-module checks follow each pipeline's own module-select
    dropdown; the pick is shared across judges.
  - A sticky top bar with the judge-model toggle (one radio per tagged
    evaluation-all--<tag>.json; the untagged alias is dropped once a tagged
    judge exists) and the per-pipeline module pickers.

Output: <output_dir>/<sample>/pipeline-comparison.html, a sibling of that
sample's val/, simpleprompt/, simpleprompt_json/ directories.
Shared loading/scoring helpers come from _report_common.py and _exp_repo.py.

Usage:
  python scripts/report/build_pipeline_comparison.py
  python scripts/report/build_pipeline_comparison.py --repo /path/to/results
  python scripts/report/build_pipeline_comparison.py --sample <sample>
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _exp_repo import (  # noqa: E402
    PIPELINES,
    PIPELINE_LABELS,
    discover_sample_slugs,
    analyze_generation,
    active_trace_target,
    judge_key_from_filename,
    judge_label,
)
from _report_common import (  # noqa: E402
    sort_dimension_names,
    load_modules,
    load_dimension_specs,
    collect_metrics,
    render_metrics_summary_section,
)


# ---------------------------------------------------------------------------
# Data loading
# ---------------------------------------------------------------------------

def _read_json(path):
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def discover_judge_keys(sample_dir):
    """Every judge key (per judge_key_from_filename) found across this
    sample's pipeline directories, default-first then alphabetical.

    The untagged "" key (evaluation-all.json) is a latest-run alias that
    _write_result() (run_llm_judge.py) overwrites on every run alongside
    whichever tagged evaluation-all--<tag>.json file "survives" -- so it's
    dropped from the toggle whenever at least one tagged judge exists, to
    avoid a duplicate entry that's really just a mirror of one of the real
    judges. Kept only as a fallback when a sample has ONLY the untagged file
    (a run made before judge tagging existed) so that data isn't hidden."""
    keys = []
    for pipeline in PIPELINES:
        pipeline_dir = sample_dir / pipeline
        if not pipeline_dir.is_dir():
            continue
        for f in sorted(pipeline_dir.glob("evaluation-all*.json")):
            key = judge_key_from_filename(f.name)
            if key is not None and key not in keys:
                keys.append(key)
    if any(k != "" for k in keys):
        keys = [k for k in keys if k != ""]
    keys.sort(key=lambda k: (k != "", k))
    return keys


def judge_eval_filename(key):
    return "evaluation-all.json" if key == "" else "evaluation-all--{}.json".format(key)


def build_results_for_judge(sample_dir, judge_key, modules_by_pipeline):
    """[{"name", "eval_data", "modules"}, ...] -- one per pipeline, in
    PIPELINES order -- shaped exactly like _report_common.collect_metrics()
    expects. A pipeline missing this judge's file (not yet run, or the
    pipeline itself hasn't produced output) just contributes an empty
    eval_data, which collect_metrics/render_metrics_summary_section already
    render as "-" rather than erroring."""
    results = []
    for pipeline in PIPELINES:
        pipeline_dir = sample_dir / pipeline
        eval_data = _read_json(pipeline_dir / judge_eval_filename(judge_key)) or {}
        results.append({
            "name": pipeline,
            "eval_data": eval_data,
            "modules": modules_by_pipeline.get(pipeline, {}),
        })
    return results


# ---------------------------------------------------------------------------
# Checklist-level detail: course-level dimensions (one subject, "course")
# ---------------------------------------------------------------------------

def _norm_id(raw):
    return re.sub(r"^\[+|\]+$", "", str(raw or "").strip()).strip()


def _find_answer(subjects, subject_key, label, item_id):
    """(ok, evidence_text) for this subject/label/item, or None if absent."""
    entry = subjects.get(subject_key, {}).get(label)
    if not entry or "answers" not in entry:
        return None
    for a in entry["answers"]:
        if _norm_id(a.get("id")) == item_id:
            return (a.get("answer") == "pass", a.get("evidence", ""))
    return None


def _reason_details(ok, text, mark_class=None, mark_text=None):
    """A PASS/FAIL badge with its evidence tucked behind a native <details>
    toggle -- the "reasoning toggle" -- rather than shown inline, so a table
    of many rows stays scannable and the judge's reasoning is one click away."""
    cls = mark_class or ("ok" if ok else "bad")
    label = mark_text or ("PASS" if ok else "FAIL")
    return (
        '<details><summary><span class="chk-mark {cls}">{label}</span>'
        '<span class="chk-reason-hint"></span></summary>'
        '<div class="chk-ev-text">{text}</div></details>'
    ).format(cls=cls, label=label, text=html.escape(text or "").replace("\n", "<br>"))


def _course_level_cell(subjects, label, item_id):
    answer = _find_answer(subjects, "course", label, item_id)
    if answer is None:
        return '<td class="chk-td chk-empty">-</td>'
    ok, text = answer
    return '<td class="chk-td">{}</td>'.format(_reason_details(ok, text))


def render_course_checklist_group(dims, metrics, labels, dimension_specs):
    if not dims:
        return ""
    header = "".join("<th>{}</th>".format(html.escape(PIPELINE_LABELS.get(l, l))) for l in labels)
    blocks = []
    for dim in dims:
        spec = dimension_specs[dim]
        subjects = metrics.get(dim, {})
        item_rows = []
        for item in spec["checklist"]:
            item_id = _norm_id(item.get("id"))
            cells = "".join(_course_level_cell(subjects, label, item_id) for label in labels)
            critical_badge = '<span class="chk-critical">critical</span>' if item.get("critical") else ""
            item_rows.append(
                '<tr><td class="chk-q"><span class="chk-id">{id}</span>{crit} '
                '<span class="chk-text">{question}</span></td>{cells}</tr>'.format(
                    id=html.escape(item_id), crit=critical_badge,
                    question=html.escape(item.get("question", "")), cells=cells,
                )
            )
        blocks.append(
            '<div class="chk-dim">'
            '<h3 class="chk-dim-title">{title}</h3>'
            '<table class="chk-table"><thead><tr><th>Check</th>{header}</tr></thead>'
            '<tbody>{rows}</tbody></table>'
            '</div>'.format(title=html.escape(dim.replace("-", " ").title()), header=header, rows="".join(item_rows))
        )
    return "".join(blocks)


# ---------------------------------------------------------------------------
# Checklist-level detail: per-module dimensions (materials-slide-scripts-*,
# assessments-*) -- one module-select dropdown per pipeline column, cells
# switch to the selected module (client-side, see MODULE_SELECT_SCRIPT).
# ---------------------------------------------------------------------------

def _module_variant_html(module_name, answer, visible):
    hidden_attr = "" if visible else " hidden"
    if answer is None:
        body = '<span class="chk-mark none">no data</span>'
    else:
        ok, text = answer
        body = _reason_details(ok, text)
    return '<div class="chk-module-variant" data-module="{m}"{hidden}>{body}</div>'.format(
        m=html.escape(module_name), hidden=hidden_attr, body=body,
    )


def _module_level_cell(pipeline_label, module_names, subjects, label, item_id):
    if not module_names:
        return '<td class="chk-td chk-empty" data-pipeline="{pl}">-</td>'.format(pl=pipeline_label)
    variants = "".join(
        _module_variant_html(m, _find_answer(subjects, m, label, item_id), visible=(i == 0))
        for i, m in enumerate(module_names)
    )
    return '<td class="chk-td chk-module-cell" data-pipeline="{pl}">{variants}</td>'.format(
        pl=pipeline_label, variants=variants,
    )


def render_module_select_row(labels, modules_by_pipeline):
    """One module-select dropdown per pipeline, global to the whole page (not
    per judge panel) -- every judge scores the same modules/, so the selected
    module survives a judge switch instead of resetting. Rendered inside the
    same sticky bar as the judge toggle -- "same level" -- so it's reachable
    while scrolling exactly like the judge selector."""
    blocks = []
    for label in labels:
        module_names = list(modules_by_pipeline.get(label, {}).keys())
        if module_names:
            options = "".join(
                '<option value="{v}"{sel}>{v}</option>'.format(v=html.escape(m), sel=" selected" if i == 0 else "")
                for i, m in enumerate(module_names)
            )
            select_html = '<select class="module-select" data-pipeline="{pl}">{opts}</select>'.format(
                pl=label, opts=options,
            )
        else:
            select_html = (
                '<select class="module-select" data-pipeline="{pl}" disabled><option>no modules</option></select>'
            ).format(pl=label)
        blocks.append(
            '<div class="module-select-block"><div class="module-select-label">{name}</div>{select}</div>'.format(
                name=html.escape(PIPELINE_LABELS.get(label, label)), select=select_html,
            )
        )
    return '<div class="module-select-row">{}</div>'.format("".join(blocks))


def render_module_checklist_group(dims, metrics, labels, dimension_specs, modules_by_pipeline):
    if not dims:
        return ""
    header = "".join("<th>{}</th>".format(html.escape(PIPELINE_LABELS.get(l, l))) for l in labels)
    module_names_by_label = {label: list(modules_by_pipeline.get(label, {}).keys()) for label in labels}
    tables = []
    for dim in dims:
        spec = dimension_specs[dim]
        subjects = metrics.get(dim, {})
        item_rows = []
        for item in spec["checklist"]:
            item_id = _norm_id(item.get("id"))
            cells = "".join(
                _module_level_cell(label, module_names_by_label[label], subjects, label, item_id)
                for label in labels
            )
            critical_badge = '<span class="chk-critical">critical</span>' if item.get("critical") else ""
            item_rows.append(
                '<tr><td class="chk-q"><span class="chk-id">{id}</span>{crit} '
                '<span class="chk-text">{question}</span></td>{cells}</tr>'.format(
                    id=html.escape(item_id), crit=critical_badge,
                    question=html.escape(item.get("question", "")), cells=cells,
                )
            )
        tables.append(
            '<div class="chk-dim">'
            '<h3 class="chk-dim-title">{title}</h3>'
            '<table class="chk-table"><thead><tr><th>Check</th>{header}</tr></thead>'
            '<tbody>{rows}</tbody></table>'
            '</div>'.format(title=html.escape(dim.replace("-", " ").title()), header=header, rows="".join(item_rows))
        )
    return (
        '<div class="materials-group">'
        '<h3 class="materials-group-title">Materials &amp; Assessments <span class="materials-group-hint">'
        '(per-module -- pick each pipeline\'s module in the toggle bar above)</span></h3>'
        '{tables}'
        '</div>'
    ).format(tables="".join(tables))


def render_checklist_table(metrics, labels, dimension_specs, modules_by_pipeline):
    dims = [d for d in sort_dimension_names(metrics.keys()) if (dimension_specs.get(d) or {}).get("checklist")]
    if not dims:
        return '<p class="empty-note">No checklist-based dimensions scored yet for this judge.</p>'
    course_dims = [d for d in dims if (dimension_specs.get(d) or {}).get("scope") != "module"]
    module_dims = [d for d in dims if (dimension_specs.get(d) or {}).get("scope") == "module"]
    return (
        render_course_checklist_group(course_dims, metrics, labels, dimension_specs)
        + render_module_checklist_group(module_dims, metrics, labels, dimension_specs, modules_by_pipeline)
    )


# ---------------------------------------------------------------------------
# Pipeline generation-status strip
# ---------------------------------------------------------------------------

STATUS_LABEL = {"complete": "Complete", "in_progress": "In progress", "not_started": "Not started"}
STATUS_CLASS = {"complete": "st-complete", "in_progress": "st-progress", "not_started": "st-none"}


def render_status_strip(sample_dir, active_target):
    cards = []
    for pipeline in PIPELINES:
        gen = analyze_generation(sample_dir / pipeline, active_target)
        detail = "{}/{} modules".format(gen["n_populated_modules"], gen["n_modules"]) if gen["n_modules"] else "0 modules"
        cards.append(
            '<div class="status-card {cls}"><div class="status-name">{name}</div>'
            '<span class="status-pill">{label}</span><div class="status-detail">{detail}</div></div>'.format(
                cls=STATUS_CLASS[gen["status"]],
                name=html.escape(PIPELINE_LABELS.get(pipeline, pipeline)),
                label=STATUS_LABEL[gen["status"]],
                detail=html.escape(detail),
            )
        )
    return '<div class="status-strip">{}</div>'.format("".join(cards))


# ---------------------------------------------------------------------------
# Page assembly
# ---------------------------------------------------------------------------

MODULE_SELECT_SCRIPT = """
function initMaterialModuleSelects() {
  // One module-select per pipeline, shared across every judge panel (they all
  // score the same modules/) -- switching it updates that pipeline's cells in
  // every panel at once, so the picked module survives a judge switch too.
  document.querySelectorAll('.module-select').forEach(function (sel) {
    sel.addEventListener('change', function () {
      var pipeline = sel.getAttribute('data-pipeline');
      var value = sel.value;
      document.querySelectorAll(
        '.chk-module-cell[data-pipeline="' + pipeline + '"] .chk-module-variant'
      ).forEach(function (v) {
        v.hidden = v.getAttribute('data-module') !== value;
      });
    });
  });
}
document.addEventListener('DOMContentLoaded', initMaterialModuleSelects);
"""

PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>{sample} -- Pipeline Comparison</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 0 28px 48px; color: #1a1a1a; background: #fafbfc; }}
  h1 {{ font-size: 19px; margin: 0 0 4px; padding-top: 20px; }}
  h2 {{ font-size: 15px; margin: 22px 0 10px; }}
  .meta {{ font-size: 12.5px; color: #666; margin-bottom: 16px; }}

  .status-strip {{ display: flex; gap: 10px; flex-wrap: wrap; margin-bottom: 18px; }}
  .status-card {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 8px; padding: 8px 14px; min-width: 180px; }}
  .status-name {{ font-size: 12px; font-weight: 700; color: #333; margin-bottom: 4px; }}
  .status-pill {{ display: inline-block; font-size: 11px; font-weight: 700; border-radius: 999px; padding: 2px 9px; }}
  .status-card.st-complete .status-pill {{ background: #d7f3de; color: #1b7a3d; }}
  .status-card.st-progress .status-pill {{ background: #fff2cc; color: #8a6d1a; }}
  .status-card.st-none .status-pill {{ background: #e2e5ea; color: #666; }}
  .status-detail {{ font-size: 11px; color: #666; margin-top: 4px; }}

  /* Sticky so the judge toggle AND the per-pipeline module pickers stay
     reachable while the tables below scroll -- both live in the same bar,
     pinned to the top of the viewport, above everything else on the page. */
  .judge-toggle-bar {{ position: sticky; top: 0; z-index: 30; background: #fafbfc; padding: 10px 0 12px; margin-bottom: 18px;
    border-bottom: 1px solid #e2e5ea; display: flex; flex-direction: column; gap: 8px; }}
  .judge-toggle-row {{ display: flex; align-items: center; gap: 8px; flex-wrap: wrap; }}
  .judge-toggle-label {{ font-size: 11.5px; font-weight: 700; text-transform: uppercase; letter-spacing: .04em; color: #888; margin-right: 8px; }}
  .judge-toggle {{ display: inline-flex; gap: 6px; flex-wrap: wrap; vertical-align: middle; }}
  input[name="judge"] {{ display: none; }}
  .judge-toggle label {{ padding: 6px 14px; font-size: 12.5px; font-weight: 600; color: #555; cursor: pointer;
    background: #fff; border: 1px solid #e2e5ea; border-radius: 999px; }}
  .judge-toggle label:hover {{ color: #222; border-color: #c8d6ec; }}
  .judge-panel {{ display: none; }}
{judge_toggle_css}

  table.summary {{ border-collapse: collapse; width: 100%; max-width: 900px; font-size: 13px; background: #fff; margin-bottom: 8px; }}
  table.summary th, table.summary td {{ border: 1px solid #e2e5ea; padding: 6px 10px; text-align: left; }}
  table.summary th {{ background: #f2f4f8; }}
  table.summary tr.section-avg-row td {{ background: #eef3fb; font-weight: 700; border-top: 2px solid #c8d6ec; }}
  table.summary tr.overall-avg-row td {{ background: #dbe7fb; font-weight: 700; border-top: 2px solid #4f8ff7; }}

  table.chk-table {{ border-collapse: collapse; width: 100%; font-size: 12.5px; background: #fff; margin-bottom: 4px; }}
  table.chk-table th, table.chk-table td {{ border: 1px solid #e2e5ea; padding: 6px 9px; text-align: left; vertical-align: top; }}
  table.chk-table th {{ background: #f2f4f8; font-size: 12px; }}
  td.chk-q {{ width: 40%; }}
  .chk-id {{ font-weight: 700; color: #555; font-family: ui-monospace, Consolas, monospace; font-size: 11px; }}
  .chk-critical {{ background: #fde68a; color: #92400e; border-radius: 999px; padding: 0 6px; font-size: 10px; font-weight: 700; text-transform: uppercase; margin: 0 4px; }}
  .chk-text {{ color: #222; }}
  td.chk-empty {{ color: #999; font-style: italic; }}
  .chk-mark {{ font: 700 11px ui-monospace, Consolas, monospace; padding: 1px 6px; border-radius: 4px; }}
  .chk-mark.ok {{ background: #d7f3de; color: #1b7a3d; }}
  .chk-mark.bad {{ background: #fde2e1; color: #a12f2a; }}
  .chk-mark.partial {{ background: #fff2cc; color: #8a6d1a; }}
  .chk-mark.none {{ background: #e2e5ea; color: #777; }}
  td.chk-td details summary {{ cursor: pointer; list-style: none; display: flex; align-items: center; gap: 4px; }}
  td.chk-td details summary::-webkit-details-marker {{ display: none; }}
  /* Explicit reasoning-toggle affordance: a small triangle + label next to the
     PASS/FAIL badge, its own text swapping on <details open> so it's obvious
     the row expands rather than looking like a static badge. */
  .chk-reason-hint {{ font-size: 10.5px; color: #4f8ff7; }}
  .chk-reason-hint::after {{ content: "\\25B8 reason"; }}
  details[open] > summary .chk-reason-hint::after {{ content: "\\25BE reason"; }}
  .chk-ev-text {{ margin-top: 6px; font-size: 11.5px; color: #444; }}
  .chk-dim {{ margin-bottom: 22px; }}
  .chk-dim-title {{ font-size: 13.5px; margin: 0 0 6px; color: #333; }}
  .empty-note {{ color: #888; font-size: 12.5px; font-style: italic; }}

  .materials-group {{ margin-top: 26px; }}
  .materials-group-title {{ font-size: 14px; margin: 0 0 10px; color: #333; }}
  .materials-group-hint {{ font-size: 11.5px; font-weight: 400; color: #888; }}
  /* Lives inside .judge-toggle-bar now -- same sticky row as the judge toggle,
     not a separate card further down the page. */
  .module-select-row {{ display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }}
  .module-select-block {{ display: flex; align-items: center; gap: 6px; }}
  .module-select-label {{ font-size: 11.5px; font-weight: 700; color: #555; }}
  .module-select {{ padding: 4px 6px; font-size: 12px; max-width: 220px; }}
  .chk-module-variant[hidden] {{ display: none; }}
</style>
</head>
<body>
<h1>{sample} &mdash; Pipeline Comparison</h1>
<div class="meta">{n_judges} judge model(s) available &middot; pipelines: {pipeline_names}</div>
{status_strip}
{judge_toggle}
{judge_panels}
<script>{module_select_script}</script>
</body>
</html>
"""


def build_sample_html(sample_dir, sample_slug, active_target):
    judge_keys = discover_judge_keys(sample_dir)
    modules_by_pipeline = {
        pipeline: load_modules(sample_dir / pipeline)
        for pipeline in PIPELINES
        if (sample_dir / pipeline).is_dir()
    }
    dimension_specs = load_dimension_specs()
    labels = PIPELINES

    if not judge_keys:
        judge_toggle_html = ""
        judge_panels_html = '<p class="empty-note">No evaluation-all*.json found yet for this sample.</p>'
        judge_toggle_css = ""
    else:
        radios = []
        toggle_labels = []
        panels = []
        css_rules = []
        for i, key in enumerate(judge_keys):
            input_id = "judge-{}".format(i)
            radios.append(
                '<input type="radio" name="judge" id="{id}"{checked}>'.format(
                    id=input_id, checked=" checked" if i == 0 else ""
                )
            )
            toggle_labels.append(
                '<label for="{id}">{label}</label>'.format(id=input_id, label=html.escape(judge_label(key)))
            )
            results = build_results_for_judge(sample_dir, key, modules_by_pipeline)
            metrics = collect_metrics(results)
            panels.append(
                '<div class="judge-panel" id="panel-{id}">'
                '<h2>Average score by section &amp; dimension</h2>'
                '{section_table}'
                '<h2>Checklist detail</h2>'
                '{checklist_table}'
                '</div>'.format(
                    id=input_id,
                    section_table=render_metrics_summary_section(metrics, labels),
                    checklist_table=render_checklist_table(metrics, labels, dimension_specs, modules_by_pipeline),
                )
            )
            # Selected judge is both what's shown (panel display) and visibly
            # highlighted in the toggle itself (label background), so there's
            # never a moment where it's ambiguous which judge is active.
            css_rules.append("#{rid}:checked ~ #panel-{rid} {{ display: block; }}".format(rid=input_id))
            css_rules.append(
                '#{rid}:checked ~ .judge-toggle-bar label[for="{rid}"] '
                '{{ background: #4f8ff7; color: #fff; border-color: #4f8ff7; }}'.format(rid=input_id)
            )
        module_select_row_html = render_module_select_row(labels, modules_by_pipeline)
        judge_toggle_html = (
            "".join(radios)
            + '<div class="judge-toggle-bar">'
            + '<div class="judge-toggle-row"><span class="judge-toggle-label">Judge model</span>'
            + '<div class="judge-toggle">' + "".join(toggle_labels) + "</div></div>"
            + '<div class="judge-toggle-row"><span class="judge-toggle-label">Module</span>'
            + module_select_row_html + "</div>"
            + "</div>"
        )
        judge_panels_html = "".join(panels)
        judge_toggle_css = "\n".join(css_rules)

    return PAGE_TEMPLATE.format(
        sample=html.escape(sample_slug),
        n_judges=len(judge_keys),
        pipeline_names=html.escape(", ".join(PIPELINE_LABELS.get(p, p) for p in PIPELINES)),
        status_strip=render_status_strip(sample_dir, active_target),
        judge_toggle=judge_toggle_html,
        judge_panels=judge_panels_html,
        judge_toggle_css=judge_toggle_css,
        module_select_script=MODULE_SELECT_SCRIPT,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    default_repo = Path(__file__).resolve().parents[2] / "data"
    parser.add_argument(
        "--repo", type=Path, default=default_repo,
        help="Path to the experiment data folder (default: {}).".format(default_repo),
    )
    parser.add_argument("--sample", action="append", default=None, help="Only build for this sample slug (repeatable). Default: all.")
    parser.add_argument("--filename", default="pipeline-comparison.html", help="Output filename written inside each sample directory.")
    args = parser.parse_args()

    repo = args.repo.resolve()
    if not repo.is_dir():
        parser.error("repo not found: {}".format(repo))
    output_dir = repo / "output"
    if not output_dir.is_dir():
        parser.error("no output/ directory under {}".format(repo))

    plugin_repo_root = Path(__file__).resolve().parents[2]
    active_target = active_trace_target(plugin_repo_root)

    slugs = args.sample if args.sample else discover_sample_slugs(repo)
    written, skipped = 0, 0
    for slug in slugs:
        sample_dir = output_dir / slug
        if not sample_dir.is_dir():
            print("[build_pipeline_comparison] skip {}: no such directory".format(sample_dir))
            skipped += 1
            continue
        out_html = build_sample_html(sample_dir, slug, active_target)
        out_path = sample_dir / args.filename
        out_path.write_text(out_html, encoding="utf-8")
        print("[build_pipeline_comparison] wrote {}".format(out_path))
        written += 1

    print("[build_pipeline_comparison] done: {} written, {} skipped".format(written, skipped))


if __name__ == "__main__":
    sys.exit(main())
