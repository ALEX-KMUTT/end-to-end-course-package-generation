#!/usr/bin/env python
"""Fleiss' kappa across N>=2 judges' checklist answers on the same items: one
chance-corrected agreement number for all judges at once (cohen_kappa.py gives
the per-pair number).

Usage:
  python scripts/evaluation/reliability/fleiss_kappa.py judge1.json judge2.json judge3.json
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checklist_agreement as ca  # noqa: E402

LABEL = "fleiss_kappa"


def fleiss_kappa(item_category_counts, n_raters):
    """Chance-corrected agreement across N>=2 raters judging the same fixed set of
    items, each rater answering every item exactly once. `item_category_counts`
    is one {category: count} dict per item; every dict's counts must sum to
    `n_raters`."""
    items = list(item_category_counts)
    n_items = len(items)
    if n_items == 0 or n_raters < 2:
        return None
    categories = sorted({c for d in items for c in d})
    p_i = []
    totals = {c: 0 for c in categories}
    for d in items:
        counts = [d.get(c, 0) for c in categories]
        p_i.append((sum(c * c for c in counts) - n_raters) / (n_raters * (n_raters - 1)))
        for c in categories:
            totals[c] += d.get(c, 0)
    p_bar = sum(p_i) / n_items
    p_e = sum((totals[c] / (n_items * n_raters)) ** 2 for c in categories)
    if p_e >= 1:
        return 1.0 if p_bar >= 1 else 0.0
    return (p_bar - p_e) / (1 - p_e)


def compare_judges(results, labels=None):
    """One checklist result per judge (run_llm_judge.py-shaped dicts with an
    "answers" list) -> one Fleiss' kappa across all of them."""
    maps = [ca.answer_map(r) for r in results]
    ids, dropped = ca.common_ids(maps)
    counts = ca.item_category_counts(maps, ids)
    kappa = fleiss_kappa(counts, len(maps))
    return {
        "judges": labels or ["judge_{}".format(i) for i in range(len(results))],
        "n_items_compared": len(ids),
        "items_dropped_incomplete": dropped,
        "fleiss_kappa": kappa,
        "band": ca.kappa_band(kappa),
    }


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Fleiss' kappa across two or more judges' checklist answers on the same sample.",
    )
    parser.add_argument("results", nargs="+", help="Two or more evaluation JSON files to compare (one per judge).")
    parser.add_argument("--dimension", "-d", default=None, help="Select this dimension key if a file is evaluation-all.json.")
    parser.add_argument("--module", "-m", default=None, help="Select this one module if the dimension is per_module (default: every common module + pooled total).")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    if len(args.results) < 2:
        sys.exit("[{}] need at least two result files to compare.".format(LABEL))

    paths = args.results
    labels = [Path(p).stem for p in paths]
    payloads = [ca.load_result(p) for p in paths]
    try:
        per_file_modules = [ca.select_modules(payload, path, args.dimension, args.module) for payload, path in zip(payloads, paths)]
    except ValueError as exc:
        sys.exit("[{}] {}".format(LABEL, exc))

    common_labels = sorted(set.intersection(*(set(m) for m in per_file_modules)))
    if not common_labels:
        sys.exit("[{}] no module/result label is common to every input file.".format(LABEL))

    for module_label in common_labels:
        results = [m[module_label] for m in per_file_modules]
        result = compare_judges(results, labels)
        kappa = "{:.3f}".format(result["fleiss_kappa"]) if result["fleiss_kappa"] is not None else "n/a"
        print("== {} ==".format(module_label))
        print("  {} judges, n={}: Fleiss kappa={} [{}]".format(
            len(labels), result["n_items_compared"], kappa, result["band"],
        ))
        if result["items_dropped_incomplete"]:
            print("  dropped (not answered by every judge): {}".format(", ".join(result["items_dropped_incomplete"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
