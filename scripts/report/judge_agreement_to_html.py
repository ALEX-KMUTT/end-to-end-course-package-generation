#!/usr/bin/env python
"""Render one or more judge-agreement JSON reports (from build_judge_agreement.py)
as a single offline HTML page.

Page layout:
  - Overview table: coherence + Fleiss' kappa per dimension, one column-group
    per --result.
  - Per-dimension detail accordion: per-module breakdown, pairwise Cohen's
    kappa, itemized disagreements, proportion-score spread.

Inputs: --result NAME=PATH (or positional NAME=PATH), each a JSON file with
  {"sample", "condition", "judges_compared", "summary": [...],
   "per_dimension": {dimension: <score_agreement.py analyze_files() report>}}
Output: HTML file given by -o.

Usage:
  python scripts/report/judge_agreement_to_html.py \\
      --result val=report/sample-01-val-judge-agreement.json \\
      --result simpleprompt=report/sample-01-simpleprompt-judge-agreement.json \\
      --result simpleprompt_json=report/sample-01-simpleprompt_json-judge-agreement.json \\
      -o report/sample-01-judge-agreement.html

  # or positional NAME=PATH
  python scripts/report/judge_agreement_to_html.py val=path1.json simpleprompt=path2.json
"""

import argparse
import html
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report_common import sort_dimension_names, parse_result_arg  # noqa: E402

# (kappa floor, text color, background) -- same bands as score_agreement.py's
# _KAPPA_BANDS, just paired with a color so the overview table and detail
# accordion read as a heatmap instead of a wall of numbers.
KAPPA_COLORS = [
    (0.81, "#1b7a3d", "#d7f3de"),
    (0.61, "#3f8f4a", "#e3f3d9"),
    (0.41, "#8a6d1a", "#fff2cc"),
    (0.21, "#a1701f", "#ffe6bf"),
    (0.00, "#a12f2a", "#fde2e1"),
    (float("-inf"), "#7a2320", "#f6c9c7"),
]


def _band_colors(kappa):
    if kappa is None:
        return "#555", "#e2e5ea"
    for floor, fg, bg in KAPPA_COLORS:
        if kappa >= floor:
            return fg, bg
    return "#7a2320", "#f6c9c7"


def _pct(value):
    return "{:.0%}".format(value) if value is not None else "n/a"


def _kappa(value):
    return "{:.2f}".format(value) if value is not None else "n/a"


def _badge(text, fg, bg):
    return f'<span class="badge" style="color:{fg};background:{bg}">{html.escape(text)}</span>'


def _short_run_label(raw):
    """"evaluation-all--openai__gpt-5.6-sol" -> "openai/gpt-5.6-sol" (undoes
    run_llm_judge_openrouter.py's filename-safe model-slug encoding); left
    alone for a rerun-style label that carries no model suffix."""
    prefix = "evaluation-all--"
    if raw.startswith(prefix):
        return raw[len(prefix):].replace("__", "/")
    return raw


def load_reports(pairs):
    reports = []
    for i, (name, path) in enumerate(pairs, start=1):
        data = json.loads(path.read_text(encoding="utf-8"))
        reports.append((name or f"result{i}", data))
    return reports


def collect_dimensions(reports):
    names = set()
    for _, data in reports:
        names.update(row["dimension"] for row in data.get("summary", []))
    return sort_dimension_names(names)


def render_overall_summary(reports):
    """One row per condition: the pipeline-wide Fleiss' kappa and per-judge-pair
    Cohen's kappa pooled across every dimension and module (build_judge_agreement.py's
    "overall_fleiss_kappa"/"overall_pairwise"). Falls back to nothing for an older
    report file that predates those fields."""
    rows = []
    for name, data in reports:
        fleiss = data.get("overall_fleiss_kappa")
        pairwise = data.get("overall_pairwise")
        if fleiss is None and not pairwise:
            continue
        fg, bg = _band_colors(fleiss)
        fleiss_html = _badge(f'{_kappa(fleiss)} ({data.get("overall_fleiss_band", "n/a")})', fg, bg)
        pair_chips = "".join(
            '<span class="pair-chip">{} vs {}: {}</span>'.format(
                html.escape(_short_run_label(pw["judges"][0])), html.escape(_short_run_label(pw["judges"][1])),
                _badge(f'{_kappa(pw["cohens_kappa"])} ({_pct(pw["agreement"])} raw)', *_band_colors(pw["cohens_kappa"])),
            )
            for pw in (pairwise or [])
        ) or '<span class="empty-note">n/a</span>'
        rows.append(
            f'<div class="overall-row"><span class="overall-condition">{html.escape(name)}</span>'
            f'<span class="overall-metric">Fleiss &kappa; (all judges): {fleiss_html}</span>'
            f'<span class="overall-metric">pairwise Cohen&rsquo;s &kappa;: {pair_chips}</span></div>'
        )
    if not rows:
        return ""
    return (
        '<h2>Overall (pooled across every dimension &amp; module)</h2>'
        f'<div class="overall-summary">{"".join(rows)}</div>'
    )


def render_overview_table(reports, dimensions):
    header_groups = "".join(
        f'<th colspan="2" class="group-head">{html.escape(name)}</th>' for name, _ in reports
    )
    sub_header = "".join("<th>coherence</th><th>Fleiss &kappa;</th>" for _ in reports)
    rows = []
    for dim in dimensions:
        cells = []
        for _, data in reports:
            row = next((r for r in data.get("summary", []) if r["dimension"] == dim), None)
            if row is None:
                cells.append('<td colspan="2" class="empty-note">no data</td>')
            elif row.get("error"):
                cells.append(f'<td colspan="2" class="empty-note">{html.escape(row["error"])}</td>')
            else:
                fg, bg = _band_colors(row["fleiss_kappa"])
                kappa_text = f'{_kappa(row["fleiss_kappa"])} ({row["fleiss_band"]})'
                cells.append(f'<td>{_pct(row["coherence_unanimous_rate"])}</td>')
                cells.append(f"<td>{_badge(kappa_text, fg, bg)}</td>")
        rows.append(
            f'<tr><td class="dim-name"><a href="#detail-{html.escape(dim)}">{html.escape(dim)}</a></td>'
            f'{"".join(cells)}</tr>'
        )
    return (
        '<table class="overview">'
        f"<thead><tr><th rowspan=\"2\">Dimension</th>{header_groups}</tr><tr>{sub_header}</tr></thead>"
        f'<tbody>{"".join(rows)}</tbody>'
        "</table>"
    )


def render_module_section(section):
    fg, bg = _band_colors(section["fleiss_kappa"])
    pairwise_rows = "".join(
        "<tr><td>{}</td><td>{}</td><td>{}</td></tr>".format(
            html.escape(f'{_short_run_label(pw["runs"][0])} vs {_short_run_label(pw["runs"][1])}'),
            _pct(pw["agreement"]),
            html.escape(f'{_kappa(pw["cohens_kappa"])} ({pw["band"]})'),
        )
        for pw in section["pairwise"]
    )
    dropped_html = (
        '<p class="dropped-note">dropped (not answered by every judge): {}</p>'.format(
            html.escape(", ".join(section["items_dropped_incomplete"]))
        )
        if section["items_dropped_incomplete"]
        else ""
    )
    disagreement_html = ""
    if section["disagreements"]:
        items = "".join(
            "<li><span class=\"item-id\">{}</span> {}</li>".format(
                html.escape(str(d["id"])),
                ", ".join(
                    f"{html.escape(_short_run_label(run))}={html.escape(str(answer))}"
                    for run, answer in d["answers"].items()
                ),
            )
            for d in section["disagreements"]
        )
        disagreement_html = (
            f'<details class="disagreements"><summary>{len(section["disagreements"])} disagreement(s)</summary>'
            f"<ul>{items}</ul></details>"
        )
    kappa_badge = _badge("{} ({})".format(_kappa(section["fleiss_kappa"]), section["fleiss_band"]), fg, bg)
    return (
        '<div class="module-section">'
        f'<div class="module-head"><strong>{html.escape(section["module"])}</strong>'
        f' &middot; items compared: {section["n_items_compared"]}'
        f' &middot; coherence: {_pct(section["coherence_unanimous_rate"])}'
        f' &middot; Fleiss &kappa;: {kappa_badge}'
        "</div>"
        f"{dropped_html}"
        '<table class="pairwise"><thead><tr><th>Pair</th><th>Agreement</th><th>Cohen&rsquo;s &kappa;</th></tr></thead>'
        f"<tbody>{pairwise_rows}</tbody></table>"
        f"{disagreement_html}"
        "</div>"
    )


def render_score_spread(score_spread):
    if not score_spread:
        return '<p class="empty-note">n/a</p>'
    rows = []
    for module, spread in score_spread.items():
        scores_text = ", ".join(
            f"{html.escape(_short_run_label(run))}={html.escape(str(value))}"
            for run, value in spread["scores"].items()
        )
        range_text = "{:.3f}".format(spread["range"]) if spread["range"] is not None else "n/a"
        stdev_text = "{:.3f}".format(spread["stdev"]) if spread["stdev"] is not None else "n/a"
        rows.append(
            f"<tr><td>{html.escape(module)}</td><td>{scores_text}</td>"
            f"<td>{range_text}</td><td>{stdev_text}</td></tr>"
        )
    return (
        '<table class="spread"><thead><tr><th>Module</th><th>Scores</th><th>Range</th><th>Stdev</th></tr></thead>'
        f'<tbody>{"".join(rows)}</tbody></table>'
    )


def render_dimension_detail(dim, reports):
    blocks = []
    for name, data in reports:
        report = (data.get("per_dimension") or {}).get(dim)
        if not report or report.get("error"):
            note = report["error"] if report and report.get("error") else "no data"
            blocks.append(
                f'<div class="cond-block"><h4>{html.escape(name)}</h4>'
                f'<p class="empty-note">{html.escape(note)}</p></div>'
            )
            continue
        sections = report["per_label"] + ([report["pooled"]] if report.get("pooled") else [])
        modules_html = "".join(render_module_section(s) for s in sections)
        spread_html = render_score_spread(report.get("score_spread") or {})
        blocks.append(
            f'<div class="cond-block"><h4>{html.escape(name)}</h4>{modules_html}'
            f'<div class="score-spread"><h5>Score (proportion) spread</h5>{spread_html}</div></div>'
        )
    return (
        f'<details class="dim-detail" id="detail-{html.escape(dim)}">'
        f"<summary>{html.escape(dim)}</summary>"
        f'<div class="cond-grid">{"".join(blocks)}</div>'
        "</details>"
    )


def build_html(reports):
    dimensions = collect_dimensions(reports)
    overall = render_overall_summary(reports)
    overview = render_overview_table(reports, dimensions)
    detail = "".join(render_dimension_detail(dim, reports) for dim in dimensions)
    judges_lines = "".join(
        f'<li><strong>{html.escape(name)}</strong>: {html.escape(", ".join(data.get("judges_compared") or []))}</li>'
        for name, data in reports
    )
    return PAGE_TEMPLATE.format(overall=overall, overview=overview, detail=detail, judges_lines=judges_lines)


PAGE_TEMPLATE = """<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<title>Judge Agreement Report</title>
<style>
  body {{ font-family: -apple-system, Segoe UI, Roboto, sans-serif; margin: 0; padding: 20px 28px 60px;
          color: #1a1a1a; background: #fafbfc; }}
  h1 {{ font-size: 18px; margin: 0 0 4px; }}
  h2 {{ font-size: 15px; margin: 28px 0 10px; }}
  h4 {{ font-size: 13px; margin: 0 0 8px; }}
  h5 {{ font-size: 11.5px; text-transform: uppercase; letter-spacing: .04em; opacity: .65; margin: 12px 0 6px; }}
  .judges-note {{ font-size: 12.5px; color: #444; }}
  .judges-note ul {{ margin: 4px 0 0; padding-left: 18px; }}
  table {{ border-collapse: collapse; font-size: 12.5px; background: #fff; }}
  table.overview {{ width: 100%; margin-top: 6px; }}
  table.overview th, table.overview td {{ border: 1px solid #e2e5ea; padding: 6px 9px; text-align: left; }}
  th.group-head {{ text-align: center; background: #f2f4f8; }}
  .dim-name a {{ color: #1a1a1a; text-decoration: none; }}
  .dim-name a:hover {{ text-decoration: underline; }}
  .badge {{ display: inline-block; padding: 2px 8px; border-radius: 999px; font-weight: 600; white-space: nowrap; }}
  .empty-note {{ color: #888; font-style: italic; }}
  details.dim-detail {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 8px; margin-bottom: 10px; padding: 10px 14px; }}
  details.dim-detail > summary {{ cursor: pointer; font-weight: 600; font-size: 13px; }}
  .cond-grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 16px; margin-top: 10px; }}
  .cond-block {{ border-left: 3px solid #e2e5ea; padding-left: 12px; }}
  .module-section {{ margin-bottom: 12px; }}
  .module-head {{ font-size: 12.5px; margin-bottom: 4px; }}
  table.pairwise, table.spread {{ width: 100%; margin-bottom: 4px; }}
  table.pairwise th, table.pairwise td, table.spread th, table.spread td {{
    border: 1px solid #e2e5ea; padding: 4px 7px; text-align: left;
  }}
  .dropped-note {{ font-size: 11.5px; color: #a1701f; margin: 2px 0 6px; }}
  details.disagreements {{ margin-top: 4px; font-size: 12px; }}
  details.disagreements summary {{ cursor: pointer; color: #a12f2a; }}
  details.disagreements ul {{ margin: 6px 0 0; padding-left: 18px; }}
  .item-id {{ font-weight: 600; }}
  .overall-summary {{ background: #fff; border: 1px solid #e2e5ea; border-radius: 8px; padding: 10px 14px; margin-bottom: 4px; }}
  .overall-row {{ display: flex; align-items: center; flex-wrap: wrap; gap: 14px; font-size: 12.5px; padding: 4px 0; border-top: 1px dashed #e2e5ea; }}
  .overall-row:first-child {{ border-top: none; }}
  .overall-condition {{ font-weight: 700; min-width: 110px; }}
  .overall-metric {{ display: flex; align-items: center; gap: 6px; }}
  .pair-chip {{ display: inline-flex; align-items: center; gap: 5px; margin-right: 6px; }}
</style>
</head>
<body>
<h1>Judge Agreement Report</h1>
<div class="judges-note">Judges compared:<ul>{judges_lines}</ul></div>

{overall}

<h2>Overview (coherence &amp; Fleiss' &kappa; per dimension)</h2>
{overview}

<h2>Detail per dimension</h2>
{detail}
</body>
</html>
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "results", nargs="*", type=parse_result_arg,
        help="NAME=PATH pairs, e.g. val=report/sample-01-val-judge-agreement.json",
    )
    parser.add_argument(
        "--result", dest="result_opt", action="append", type=parse_result_arg, default=[],
        help="Same as positional NAME=PATH, repeatable.",
    )
    parser.add_argument("-o", "--output", type=Path, default=Path("judge-agreement.html"))
    args = parser.parse_args()

    pairs = args.results + args.result_opt
    if not pairs:
        parser.error("provide at least one NAME=PATH judge-agreement JSON to render")

    reports = load_reports(pairs)
    out_html = build_html(reports)
    args.output.write_text(out_html, encoding="utf-8")
    print(f"[judge_agreement_to_html] wrote {args.output} ({len(reports)} result set(s))")


if __name__ == "__main__":
    sys.exit(main())
