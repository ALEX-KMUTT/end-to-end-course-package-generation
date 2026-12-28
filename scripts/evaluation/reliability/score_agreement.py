#!/usr/bin/env python
"""Test-retest / cross-judge reliability for a checklist-protocol judge run.

Takes two or more evaluation JSON files (scripts/evaluation/run_llm_judge.py
output for the SAME dimension and sample -- reruns of one judge or different
judges) and reports per-question agreement: "coherence" (share of items every
judge answered identically), Cohen's kappa per judge pair, Fleiss' kappa across
all judges, and how much the dimension's "proportion" score moved. Counting and
kappa math live in checklist_agreement.py, cohen_kappa.py and fleiss_kappa.py;
the HTML view is scripts/report/judge_agreement_to_html.py (fed by
scripts/report/build_judge_agreement.py).

Each input file may be:
  - a single checklist result (top-level "answers" list): evaluation-<dimension>.json
    for a non-per_module dimension, or one module of a per_module one.
  - a per_module result ({module_name: {"answers": [...]}, ...}): pass --module
    to pick one, or omit to analyze every module plus a pooled total.
  - evaluation-all.json ({dimension_name: <either>, ...}): pass --dimension.

Usage:
  python scripts/evaluation/reliability/score_agreement.py \\
      run1.json run2.json run3.json
  python scripts/evaluation/reliability/score_agreement.py \\
      evaluation-all--sonnet.json evaluation-all--sonnet-rerun.json \\
      --dimension assessments-coherence --module "Module 1 - ..."
"""

import argparse
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checklist_agreement as ca  # noqa: E402
import cohen_kappa as ck  # noqa: E402
import fleiss_kappa as fk  # noqa: E402

LABEL = "score_agreement"


def analyze_module(label, per_run_answers, run_labels):
    """per_run_answers: list of {id: answer} dicts, one per run, same order as run_labels."""
    common_ids, dropped = ca.common_ids(per_run_answers)
    n_runs = len(per_run_answers)

    item_category_counts = ca.item_category_counts(per_run_answers, common_ids)
    unanimous = sum(1 for counts in item_category_counts if len(counts) == 1)
    coherence = (unanimous / len(common_ids)) if common_ids else None
    disagreements = ca.disagreements(per_run_answers, common_ids, run_labels)

    pairwise = []
    for i in range(n_runs):
        for j in range(i + 1, n_runs):
            counts = ca.pairwise_counts(per_run_answers[i], per_run_answers[j], common_ids)
            kappa = ck.cohens_kappa_from_counts(counts)
            pairwise.append({
                "runs": [run_labels[i], run_labels[j]],
                "agreement": counts["agreement_rate"],
                "cohens_kappa": kappa,
                "band": ca.kappa_band(kappa),
            })

    overall_kappa = fk.fleiss_kappa(item_category_counts, n_runs) if n_runs >= 2 else None

    return {
        "module": label,
        "n_items_compared": len(common_ids),
        "items_dropped_incomplete": dropped,
        "coherence_unanimous_rate": coherence,
        "fleiss_kappa": overall_kappa,
        "fleiss_band": ca.kappa_band(overall_kappa),
        "pairwise": pairwise,
        "disagreements": disagreements,
    }


def analyze_payloads(payloads, labels, paths=None, dimension=None, module=None):
    """Same as analyze_files(), but takes already-loaded JSON payloads instead of
    file paths -- lets a caller comparing many dimensions load each judge file
    once instead of re-reading it per dimension. `paths` is only used for error
    messages; defaults to `labels`."""
    paths = paths or labels
    per_file_modules = [ca.select_modules(payload, path, dimension, module) for payload, path in zip(payloads, paths)]

    common_module_labels = sorted(set.intersection(*(set(m) for m in per_file_modules)))
    if not common_module_labels:
        raise ValueError("No module/result label is common to every input file.")

    results = []
    pooled_answers = [dict() for _ in payloads]
    for label in common_module_labels:
        per_run_answers = [ca.answer_map(m[label]) for m in per_file_modules]
        results.append(analyze_module(label, per_run_answers, labels))
        for pooled, ans in zip(pooled_answers, per_run_answers):
            pooled.update({"{}::{}".format(label, k): v for k, v in ans.items()})

    scores_by_module = {
        label: [ca.score_of(m[label]) for m in per_file_modules]
        for label in common_module_labels
    }
    score_spread = {}
    for label, scores in scores_by_module.items():
        present = [s for s in scores if isinstance(s, (int, float))]
        score_spread[label] = {
            "scores": dict(zip(labels, scores)),
            "range": (max(present) - min(present)) if len(present) >= 2 else None,
            "stdev": statistics.pstdev(present) if len(present) >= 2 else None,
        }

    pooled = None
    if len(common_module_labels) > 1:
        pooled = analyze_module("(pooled all modules)", pooled_answers, labels)

    return {
        "runs": labels,
        "per_label": results,
        "pooled": pooled,
        "score_spread": score_spread,
    }


def analyze_files(paths, dimension=None, module=None):
    payloads = [ca.load_result(p) for p in paths]
    run_labels = [Path(p).stem for p in paths]
    return analyze_payloads(payloads, run_labels, paths=paths, dimension=dimension, module=module)


def _print_report(report):
    print("Runs compared: {}".format(", ".join(report["runs"])))
    print()
    sections = report["per_label"] + ([report["pooled"]] if report["pooled"] else [])
    for section in sections:
        print("== {} ==".format(section["module"]))
        print("  items compared: {}{}".format(
            section["n_items_compared"],
            " (dropped, not answered by every run: {})".format(", ".join(section["items_dropped_incomplete"]))
            if section["items_dropped_incomplete"] else "",
        ))
        coherence = section["coherence_unanimous_rate"]
        print("  coherence (unanimous across all runs): {}".format(
            "{:.1%}".format(coherence) if coherence is not None else "n/a"
        ))
        fkv = section["fleiss_kappa"]
        print("  Fleiss' kappa (all runs at once): {} [{}]".format(
            "{:.3f}".format(fkv) if fkv is not None else "n/a", section["fleiss_band"]
        ))
        print("  pairwise Cohen's kappa:")
        for pw in section["pairwise"]:
            k = pw["cohens_kappa"]
            print("    {} vs {}: agreement={}, kappa={} [{}]".format(
                pw["runs"][0], pw["runs"][1],
                "{:.1%}".format(pw["agreement"]) if pw["agreement"] is not None else "n/a",
                "{:.3f}".format(k) if k is not None else "n/a", pw["band"],
            ))
        if section["disagreements"]:
            print("  disagreements ({}):".format(len(section["disagreements"])))
            for d in section["disagreements"]:
                print("    [{}] {}".format(d["id"], d["answers"]))
        print()

    print("== score (proportion) spread per module ==")
    for label, spread in report["score_spread"].items():
        print("  {}: {} range={} stdev={}".format(
            label, spread["scores"],
            "{:.3f}".format(spread["range"]) if spread["range"] is not None else "n/a",
            "{:.3f}".format(spread["stdev"]) if spread["stdev"] is not None else "n/a",
        ))


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Measure agreement between two or more reruns/judges on the same checklist "
        "dimension and sample.",
    )
    parser.add_argument("results", nargs="+", help="Two or more evaluation JSON files to compare (reruns or judges).")
    parser.add_argument("--dimension", "-d", default=None, help="Select this dimension key if a file is evaluation-all.json.")
    parser.add_argument("--module", "-m", default=None, help="Select this one module if the dimension is per_module (default: every common module + pooled total).")
    parser.add_argument("-o", "--output", default=None, help="Also write the full numeric report as JSON here.")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    if len(args.results) < 2:
        parser.error("need at least two result files to compare.")
    try:
        report = analyze_files(args.results, dimension=args.dimension, module=args.module)
    except ValueError as exc:
        print("[{}] {}".format(LABEL, exc), file=sys.stderr)
        return 1
    _print_report(report)
    if args.output:
        Path(args.output).write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
        print("\n[{}] wrote {}".format(LABEL, args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
