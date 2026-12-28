#!/usr/bin/env python
"""Build an HTML report of one checklist-generation run (generate_checklist.py),
joining augment.jsonl, merge.jsonl and filter.jsonl by (group, sub-dimension) to
show, per seed question, what was generated, what merge collapsed it into, and
what filtering kept.

Inputs: RUN_DIR/logs/{augment,merge,filter}.jsonl (or explicit
--augment/--merge/--filter paths). merge.jsonl is optional.

Output: a self-contained HTML page (default RUN_DIR/logs/analyze_logs.html) with a
per-group summary table (seed/diversified/elaborated/candidate/merged/kept counts
and retention %) and per-question detail. Candidates that survived verbatim
(case/whitespace-insensitive) into the merge output are tagged "merged"; merged
questions that survived filtering are tagged "kept". --stats-csv also writes the
summary table as CSV; --no-open skips launching a browser.

Usage:
  python scripts/evaluation/checklist_generation/analyze_logs.py RUN_DIR
  python scripts/evaluation/checklist_generation/analyze_logs.py RUN_DIR --group "Assessments / Coherence"
  python scripts/evaluation/checklist_generation/analyze_logs.py RUN_DIR --out report.html
  python scripts/evaluation/checklist_generation/analyze_logs.py RUN_DIR --stats-csv stats.csv
"""

import argparse
import html
import json
import re
import sys
import webbrowser
from pathlib import Path


def _norm(text):
    return re.sub(r"\s+", " ", str(text or "").strip()).casefold()


def load_augment(path):
    """{(group, row_id): {"artifact_level", "dimension", "sub_dimension", "question_en",
    "diversified": [...], "elaborated": [...]}} -- merges the two per-row lines
    (one per phase) that generate_checklist.py writes."""
    rows = {}
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise ValueError("{}:{}: not valid JSON -- {}".format(path, line_number, exc))
            key = (record.get("group"), record.get("row_id"))
            row = rows.setdefault(key, {
                "artifact_level": record.get("artifact_level"),
                "dimension": record.get("dimension"),
                "sub_dimension": record.get("sub_dimension"),
                "question_en": record.get("question_en"),
                "diversified": [],
                "elaborated": [],
            })
            phase = record.get("phase")
            questions = [str(q).strip() for q in (record.get("questions") or []) if str(q).strip()]
            if phase in ("diversification", "elaboration"):
                row["diversified" if phase == "diversification" else "elaborated"] = questions
    return rows


def _load_by_sub_dimension(path, get_entries):
    """Shared shape for merge.jsonl/filter.jsonl: {group: {normalized sub_dimension:
    [questions]}} -- get_entries(record) picks out that line's own
    "[...]_by_sub_dimension" list, since merge.jsonl and filter.jsonl keep it in a
    different spot (see load_merge()/load_filter()). Last occurrence of a group in
    the file wins, matching apply_checklist.py's convention."""
    by_group = {}
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise ValueError("{}:{}: not valid JSON -- {}".format(path, line_number, exc))
            group = record.get("group")
            entries = get_entries(record) or []
            by_sub_dim = {}
            for entry in entries:
                sub_dim = (entry or {}).get("sub_dimension")
                questions = [str(q).strip() for q in (entry or {}).get("questions") or [] if str(q).strip()]
                by_sub_dim[_norm(sub_dim)] = questions
            by_group[group] = by_sub_dim  # last occurrence wins
    return by_group


def load_merge(path):
    """{group: {normalized sub_dimension: [merged/passed-through questions]}} --
    reads generate_checklist.py's code-resolved "resolved_by_sub_dimension" (built
    from the model's raw candidate-number clusters) where present. Falls back to
    "result.merged_by_sub_dimension[].questions" for merge.jsonl from before that
    field existed (pre-cluster-redesign runs, which stored the resolved list
    directly under "questions" instead). See load_merge_clusters() for the raw
    cluster/index data this final list was built from, where available."""
    def get_entries(record):
        return record.get("resolved_by_sub_dimension") or (record.get("result") or {}).get("merged_by_sub_dimension")
    return _load_by_sub_dimension(path, get_entries)


def load_merge_clusters(path):
    """{group: {normalized sub_dimension: [cluster, ...]}} -- cluster is
    {"source_indices": [...], "merged_question": ...}, straight from merge.jsonl's
    raw "result" field (the model's own candidate-number partition of that
    sub-dimension's numbered pool: [seed] + diversified + elaborated, 1-indexed,
    same order generate_checklist.py's _render_numbered_candidate_pool() used).
    Lets the report show an explicit before/after diff of what merge actually
    consolidated, not just a boolean "survived verbatim" tag.

    A sub-dimension missing from the return value means this run's merge.jsonl
    predates the cluster-based merge redesign (it stored a "questions" list
    directly, no per-candidate clustering) -- the report falls back to plain
    survival tagging for it."""
    by_group = {}
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise ValueError("{}:{}: not valid JSON -- {}".format(path, line_number, exc))
            group = record.get("group")
            entries = ((record.get("result") or {}).get("merged_by_sub_dimension")) or []
            by_sub_dim = {}
            for entry in entries:
                sub_dim = (entry or {}).get("sub_dimension")
                clusters = (entry or {}).get("clusters")
                if clusters is not None:
                    by_sub_dim[_norm(sub_dim)] = clusters
            by_group[group] = by_sub_dim  # last occurrence wins
    return by_group


def _cluster_indices(cluster, pool_len):
    return sorted({
        i for i in (cluster or {}).get("source_indices") or []
        if isinstance(i, int) and 1 <= i <= pool_len
    })


def _approx_merge_diff(pool, merged):
    """Best-effort merge diff for a run whose merge.jsonl predates cluster output
    (no source_indices to resolve exactly): a raw candidate missing from the final
    merged list was presumably consolidated away; a final-list entry not found in
    the raw pool is presumably a merge rewrite. Unlike the cluster-based diff, this
    can't say *which* dropped originals fed *which* new question when a
    sub-dimension had more than one merge -- it only separates "gone" from "new"."""
    pool_norm = {_norm(p) for p in pool}
    merged_norm = {_norm(m) for m in merged}
    dropped = [p for p in pool if _norm(p) not in merged_norm]
    new_entries = [m for m in merged if _norm(m) not in pool_norm]
    return dropped, new_entries


def load_filter(path):
    """{group: {normalized sub_dimension: [kept questions]}}."""
    return _load_by_sub_dimension(
        path, lambda record: (record.get("result") or {}).get("filtered_by_sub_dimension"))


def _e(text):
    return html.escape(str(text if text is not None else ""), quote=True)


def _candidate_li(question, stage_sets, idx=None, idx_to_ordinal=None):
    """stage_sets: [(badge_label, normalized_set), ...] -- renders one badge per
    stage the question's exact text survived into. If idx is one of a multi-member
    merge cluster (idx_to_ordinal), that takes over instead -- the question's own
    text won't verbatim-match anything post-merge (it got consolidated into a
    rewrite), so string-matching stage_sets couldn't tell this case apart from a
    dropped candidate; the explicit cluster ordinal can. idx_to_ordinal's value is
    either an int (exact cluster ordinal) or the string "approx" (heuristic-only
    diff -- see _approx_merge_diff() -- for runs with no cluster data to resolve)."""
    ordinal = (idx_to_ordinal or {}).get(idx) if idx is not None else None
    if ordinal == "approx":
        badge = '<span class="badge badge-merge-approx">merged (approx.)</span>'
        return '<li class="cand merged-away">{}{}</li>'.format(badge, _e(question))
    if ordinal is not None:
        badge = '<span class="badge badge-merge">merged #{}</span>'.format(ordinal)
        return '<li class="cand merged-away">{}{}</li>'.format(badge, _e(question))
    norm_q = _norm(question)
    labels = [label for label, norm_set in stage_sets if norm_q in norm_set]
    cls = "cand kept" if labels else "cand"
    badges = "".join('<span class="badge">{}</span>'.format(_e(label)) for label in labels)
    return '<li class="{}">{}{}</li>'.format(cls, badges, _e(question))


def build_summary_rows(rows, merge_by_group, filter_by_group, groups, has_merge):
    summary_rows = []
    for group in groups:
        group_rows = [v for k, v in rows.items() if k[0] == group]
        merged_by_sub = merge_by_group.get(group, {})
        kept_by_sub = filter_by_group.get(group, {})

        seed_count = len(group_rows)
        diversified_total = sum(len(r["diversified"]) for r in group_rows)
        elaborated_total = sum(len(r["elaborated"]) for r in group_rows)
        candidate_total = seed_count + diversified_total + elaborated_total
        merged_total = sum(len(v) for v in merged_by_sub.values()) if has_merge else None
        kept_total = sum(len(v) for v in kept_by_sub.values())
        retention = (100.0 * kept_total / candidate_total) if candidate_total else 0.0
        summary_rows.append((group, seed_count, diversified_total, elaborated_total,
                              candidate_total, merged_total, kept_total, retention))
    return summary_rows


PAGE_CSS = """
body { font-family: -apple-system, Segoe UI, Arial, sans-serif; margin: 2rem; color: #1a1a1a; background: #fff; }
h1 { font-size: 1.4rem; }
h2 { font-size: 1.1rem; margin-top: 2.5rem; border-bottom: 2px solid #333; padding-bottom: .25rem; }
table { border-collapse: collapse; margin: 1rem 0; }
th, td { border: 1px solid #ccc; padding: .35rem .6rem; text-align: right; font-variant-numeric: tabular-nums; }
th:first-child, td:first-child { text-align: left; }
th { background: #f0f0f0; }
tr:nth-child(even) td { background: #fafafa; }
.question-block { border: 1px solid #ddd; border-radius: 6px; padding: .75rem 1rem; margin: .75rem 0; }
.question-block h3 { margin: 0 0 .4rem 0; font-size: .95rem; }
.dim-tag { color: #666; font-weight: normal; }
.seed { font-weight: 600; margin-bottom: .5rem; }
.col-label { font-size: .8rem; text-transform: uppercase; letter-spacing: .03em; color: #555; margin: .5rem 0 .15rem 0; }
ul.cand-list { margin: 0 0 .25rem 0; padding-left: 1.3rem; }
li.cand { margin: .1rem 0; }
li.cand.kept { font-weight: 600; }
.badge { display: inline-block; background: #1a7f37; color: #fff; font-size: .7rem; font-weight: 700;
         border-radius: 3px; padding: .05rem .35rem; margin-right: .4rem; vertical-align: middle; }
.badge-merge { background: #8250df; }
.badge-merge-approx { background: #a371f7; }
.merge-cluster.approx { border-style: dotted; }
.kept-list li { color: #1a7f37; }
li.cand.merged-away { color: #8250df; text-decoration: line-through; text-decoration-color: #c9a6ff; }
.no-filter { color: #999; font-style: italic; }
.merge-cluster { border: 1px dashed #c9a6ff; border-radius: 6px; padding: .5rem .75rem; margin: .4rem 0; background: #faf5ff; }
.merge-cluster-label { font-size: .8rem; font-weight: 700; color: #6639b6; margin-bottom: .3rem; }
ul.merge-originals li { color: #6639b6; }
.merge-arrow { text-align: center; font-size: 1.1rem; color: #8250df; margin: .15rem 0; }
.merge-result { font-weight: 600; padding: .3rem .5rem; background: #fff; border: 1px solid #c9a6ff; border-radius: 4px; }
.controls { margin: 1rem 0; }
.controls input[type=text] { padding: .3rem .5rem; width: 20rem; }
"""

PAGE_JS = """
function filterBlocks() {
  var q = document.getElementById('search').value.toLowerCase();
  document.querySelectorAll('.question-block').forEach(function (block) {
    var show = !q || block.textContent.toLowerCase().indexOf(q) !== -1;
    block.style.display = show ? '' : 'none';
  });
}
"""


def render_html(rows, merge_by_group, merge_clusters_by_group, filter_by_group,
                group_filter, missing_groups, has_merge, has_cluster_detail):
    groups = sorted(set(g for g, _ in rows.keys()))
    if group_filter:
        groups = [g for g in groups if g in group_filter]

    summary_rows = build_summary_rows(rows, merge_by_group, filter_by_group, groups, has_merge)

    parts = []
    parts.append("<!doctype html><html><head><meta charset='utf-8'>")
    parts.append("<title>Checklist generation log analysis</title>")
    parts.append("<style>{}</style>".format(PAGE_CSS))
    parts.append("</head><body>")
    parts.append("<h1>Checklist generation log analysis</h1>")

    if missing_groups:
        parts.append("<p style='color:#b00'>Unknown group(s): {}</p>".format(
            _e(", ".join(missing_groups))))
    if not has_merge:
        parts.append("<p class='no-filter'>No merge.jsonl found for this run -- "
                      "\"Merged\" columns/sections omitted.</p>")
    elif not has_cluster_detail:
        parts.append("<p class='no-filter'>merge.jsonl predates the cluster-based merge redesign -- "
                      "showing the final merged list only, not which original candidates were "
                      "consolidated into each merged question.</p>")

    parts.append("<div class='controls'><input type='text' id='search' "
                  "placeholder='Filter questions...' oninput='filterBlocks()'></div>")

    parts.append("<h2>Summary</h2>")
    merged_th = "<th>Merged</th>" if has_merge else ""
    parts.append("<table><thead><tr><th>Group</th><th>Seed</th><th>Diversified</th>"
                  "<th>Elaborated</th><th>Candidates</th>{}<th>Kept</th><th>Retention</th></tr></thead><tbody>".format(merged_th))
    for group, seed_count, div, elab, cand, merged, kept, retention in summary_rows:
        merged_td = "<td>{}</td>".format(merged) if has_merge else ""
        parts.append(
            "<tr><td>{}</td><td>{}</td><td>{}</td><td>{}</td><td>{}</td>{}<td>{}</td><td>{:.1f}%</td></tr>".format(
                _e(group), seed_count, div, elab, cand, merged_td, kept, retention))
    parts.append("</tbody></table>")

    for group in groups:
        group_rows = sorted(
            (v for k, v in rows.items() if k[0] == group),
            key=lambda v: (v.get("sub_dimension") or ""),
        )
        merged_by_sub = merge_by_group.get(group, {})
        merge_clusters_by_sub = merge_clusters_by_group.get(group, {})
        kept_by_sub = filter_by_group.get(group, {})

        parts.append("<h2>{}</h2>".format(_e(group)))

        for row in group_rows:
            sub_dim = row.get("sub_dimension") or "(unnamed)"
            merged = merged_by_sub.get(_norm(sub_dim)) if has_merge else None
            merged_norm_set = set(_norm(q) for q in merged) if merged is not None else set()
            kept = kept_by_sub.get(_norm(sub_dim))
            kept_norm_set = set(_norm(q) for q in kept) if kept is not None else set()

            # Numbered pool, same order/1-indexing generate_checklist.py's
            # _render_numbered_candidate_pool() used to render this sub-dimension's
            # pool for the merge call -- lets cluster source_indices resolve back
            # to the exact candidate text they refer to.
            pool = [row["question_en"]] + row["diversified"] + row["elaborated"]
            clusters = merge_clusters_by_sub.get(_norm(sub_dim))
            approx_diff = None
            if clusters is not None:
                multi_clusters = [
                    (indices, c) for c in clusters
                    for indices in [_cluster_indices(c, len(pool))]
                    if len(indices) > 1
                ]
                idx_to_ordinal = {
                    i: ordinal
                    for ordinal, (indices, _c) in enumerate(multi_clusters, start=1)
                    for i in indices
                }
            else:
                # No cluster/source_indices data for this sub-dimension (merge.jsonl
                # predates the cluster redesign) -- fall back to a heuristic diff
                # computed purely from what's on disk (see _approx_merge_diff()).
                multi_clusters = []
                idx_to_ordinal = {}
                if merged is not None:
                    dropped, new_entries = _approx_merge_diff(pool, merged)
                    idx_to_ordinal = {
                        i: "approx" for i, q in enumerate(pool, start=1) if q in dropped
                    }
                    if dropped or new_entries:
                        approx_diff = (dropped, new_entries)

            # Pre-merge candidates (diversified/elaborated) are tagged against the
            # merge stage's output where one ran, else fall straight through to
            # what filtering kept -- so the report still reads sensibly against
            # older runs that predate the merge stage. A candidate that's part of a
            # multi-member cluster (idx_to_ordinal) is tagged from that instead --
            # see _candidate_li().
            cand_stage_sets = [("merged", merged_norm_set)] if has_merge else [("kept", kept_norm_set)]

            parts.append("<div class='question-block'>")
            parts.append("<h3>{} <span class='dim-tag'>[{}]</span></h3>".format(
                _e(sub_dim), _e(row.get("dimension") or "")))
            seed_badge = ""
            if 1 in idx_to_ordinal:
                seed_badge = '<span class="badge badge-merge">merged #{}</span>'.format(idx_to_ordinal[1])
            parts.append("<div class='seed'>{}Seed: {}</div>".format(seed_badge, _e(row["question_en"])))

            parts.append("<div class='col-label'>Diversified ({})</div>".format(len(row["diversified"])))
            parts.append("<ul class='cand-list'>{}</ul>".format(
                "".join(_candidate_li(q, cand_stage_sets, idx=2 + i, idx_to_ordinal=idx_to_ordinal)
                        for i, q in enumerate(row["diversified"]))) or "<p>(none)</p>")

            elab_start = 2 + len(row["diversified"])
            parts.append("<div class='col-label'>Elaborated ({})</div>".format(len(row["elaborated"])))
            parts.append("<ul class='cand-list'>{}</ul>".format(
                "".join(_candidate_li(q, cand_stage_sets, idx=elab_start + i, idx_to_ordinal=idx_to_ordinal)
                        for i, q in enumerate(row["elaborated"]))) or "<p>(none)</p>")

            if multi_clusters:
                parts.append("<div class='col-label'>Merge changes ({})</div>".format(len(multi_clusters)))
                for ordinal, (indices, cluster) in enumerate(multi_clusters, start=1):
                    originals = [pool[i - 1] for i in indices]
                    merged_question = str((cluster or {}).get("merged_question") or "").strip() \
                        or "(no rewrite given -- every original kept as-is)"
                    parts.append("<div class='merge-cluster'>")
                    parts.append("<div class='merge-cluster-label'>Merge #{} -- {} candidates combined</div>".format(
                        ordinal, len(originals)))
                    parts.append("<ul class='cand-list merge-originals'>{}</ul>".format(
                        "".join("<li>{}</li>".format(_e(q)) for q in originals)))
                    parts.append("<div class='merge-arrow'>&#8595;</div>")
                    parts.append("<div class='merge-result'>{}</div>".format(_e(merged_question)))
                    parts.append("</div>")

            if approx_diff is not None:
                dropped, new_entries = approx_diff
                parts.append("<div class='col-label'>Merge changes -- approximate</div>")
                parts.append("<div class='merge-cluster approx'>")
                parts.append("<div class='merge-cluster-label'>{} original(s) gone, {} new/rewritten "
                              "question(s) -- exact original&#8594;merged mapping not recorded in this "
                              "run's merge.jsonl, so groupings above may not be 1:1</div>".format(
                                  len(dropped), len(new_entries)))
                parts.append("<ul class='cand-list merge-originals'>{}</ul>".format(
                    "".join("<li>{}</li>".format(_e(q)) for q in dropped)) or "<p>(none)</p>")
                parts.append("<div class='merge-arrow'>&#8595;</div>")
                parts.append("<ul class='cand-list'>{}</ul>".format(
                    "".join("<li>{}</li>".format(_e(q)) for q in new_entries)) or "<p>(none)</p>")
                parts.append("</div>")

            if has_merge:
                if merged is None:
                    parts.append("<div class='col-label'>Merged</div>")
                    parts.append("<p class='no-filter'>(no merge.jsonl entry for this sub-dimension)</p>")
                else:
                    parts.append("<div class='col-label'>Merged ({})</div>".format(len(merged)))
                    parts.append("<ul class='cand-list'>{}</ul>".format(
                        "".join(_candidate_li(q, [("kept", kept_norm_set)]) for q in merged)))

            if kept is None:
                parts.append("<div class='col-label'>Kept</div>")
                parts.append("<p class='no-filter'>(no filter.jsonl entry for this sub-dimension)</p>")
            else:
                parts.append("<div class='col-label'>Kept ({})</div>".format(len(kept)))
                parts.append("<ul class='cand-list kept-list'>{}</ul>".format(
                    "".join("<li>{}</li>".format(_e(q)) for q in kept)))
            parts.append("</div>")

    parts.append("<script>{}</script>".format(PAGE_JS))
    parts.append("</body></html>")
    return "\n".join(parts), summary_rows


def write_stats_csv(path, summary_rows):
    import csv as csv_module
    with Path(path).open("w", encoding="utf-8", newline="") as handle:
        writer = csv_module.writer(handle)
        writer.writerow(["group", "seed", "diversified", "elaborated", "candidates", "merged", "kept", "retention_pct"])
        for row in summary_rows:
            group, seed_count, div, elab, cand, merged, kept, retention = row
            writer.writerow([group, seed_count, div, elab, cand,
                              merged if merged is not None else "", kept, "{:.1f}".format(retention)])


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("run_dir", nargs="?", default=None,
                         help="output/<run> directory holding logs/augment.jsonl and logs/filter.jsonl.")
    parser.add_argument("--augment", default=None, help="Explicit path to augment.jsonl (overrides run_dir).")
    parser.add_argument("--merge", default=None, dest="merge_path",
                         help="Explicit path to merge.jsonl (overrides run_dir). Optional -- "
                         "omit for runs that predate the merge stage.")
    parser.add_argument("--filter", default=None, dest="filter_path",
                         help="Explicit path to filter.jsonl (overrides run_dir).")
    parser.add_argument("--group", action="append", default=None,
                         help="Only report this group (repeatable). Default: every group found.")
    parser.add_argument("--out", default=None, help="Output HTML path (default: RUN_DIR/logs/analyze_logs.html).")
    parser.add_argument("--stats-csv", default=None, help="Also write the summary table to this CSV path.")
    parser.add_argument("--no-open", action="store_true", help="Don't open the report in a browser.")
    args = parser.parse_args(argv)

    augment_path = args.augment or (Path(args.run_dir) / "logs" / "augment.jsonl" if args.run_dir else None)
    merge_path = args.merge_path or (Path(args.run_dir) / "logs" / "merge.jsonl" if args.run_dir else None)
    filter_path = args.filter_path or (Path(args.run_dir) / "logs" / "filter.jsonl" if args.run_dir else None)
    if not augment_path or not filter_path:
        parser.error("provide RUN_DIR, or both --augment and --filter.")

    if args.out:
        out_path = Path(args.out)
    elif args.run_dir:
        out_path = Path(args.run_dir) / "logs" / "analyze_logs.html"
    else:
        out_path = Path("analyze_logs.html")

    rows = load_augment(augment_path)
    has_merge = merge_path is not None and Path(merge_path).is_file()
    merge_by_group = load_merge(merge_path) if has_merge else {}
    merge_clusters_by_group = load_merge_clusters(merge_path) if has_merge else {}
    has_cluster_detail = any(merge_clusters_by_group.values())
    filter_by_group = load_filter(filter_path)

    all_groups = sorted(set(g for g, _ in rows.keys()))
    missing_groups = [g for g in (args.group or []) if g not in all_groups]
    if missing_groups:
        print("Unknown group(s): {}. Available: {}".format(", ".join(missing_groups), ", ".join(all_groups)),
              file=sys.stderr)

    page, summary_rows = render_html(rows, merge_by_group, merge_clusters_by_group, filter_by_group,
                                      args.group, missing_groups, has_merge, has_cluster_detail)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text(page, encoding="utf-8")
    print("Wrote {}".format(out_path))

    if args.stats_csv:
        write_stats_csv(args.stats_csv, summary_rows)
        print("Wrote {}".format(args.stats_csv))

    if not args.no_open:
        webbrowser.open(out_path.resolve().as_uri())

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
