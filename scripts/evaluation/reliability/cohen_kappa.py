#!/usr/bin/env python
"""Cohen's kappa between exactly two judges' checklist answers on the same items.

Chance-corrected pairwise agreement (Po from raw matches, Pe from each judge's
own answer distribution). For 3+ judges at once, use fleiss_kappa.py.

Usage:
  python scripts/evaluation/reliability/cohen_kappa.py judge_a.json judge_b.json
"""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checklist_agreement as ca  # noqa: E402

LABEL = "cohen_kappa"


def cohens_kappa_from_counts(counts):
    """`counts` is checklist_agreement.pairwise_counts()'s output. None when
    there are no items to compare, or when both judges gave 100% the same
    single category (perfect agreement, kappa defined as 1.0) vs. genuinely
    undefined (no variance at all in a degenerate 1-item case is still
    reported, since the checklist's item count is always small enough that
    this is worth seeing)."""
    n = counts["n"]
    if n == 0:
        return None
    po = counts["agree"] / n
    cat_a, cat_b = counts["categories_a"], counts["categories_b"]
    categories = set(cat_a) | set(cat_b)
    pe = sum((cat_a.get(c, 0) / n) * (cat_b.get(c, 0) / n) for c in categories)
    if pe >= 1:
        return 1.0 if po >= 1 else 0.0
    return (po - pe) / (1 - pe)


def cohens_kappa(pairs):
    """Same math, taken directly from a list of (judge_a_answer, judge_b_answer)
    tuples instead of pre-built counts. Convenience wrapper kept for callers
    that already have paired answers rather than two separate maps."""
    ids = list(range(len(pairs)))
    map_a = {i: a for i, (a, _) in zip(ids, pairs)}
    map_b = {i: b for i, (_, b) in zip(ids, pairs)}
    return cohens_kappa_from_counts(ca.pairwise_counts(map_a, map_b, ids))


def compare_pair(result_a, result_b, label_a="judge_a", label_b="judge_b"):
    """One checklist result each (a run_llm_judge.py-shaped dict with an
    "answers" list) -> one Cohen's kappa for that judge pair."""
    map_a, map_b = ca.answer_map(result_a), ca.answer_map(result_b)
    ids, dropped = ca.common_ids([map_a, map_b])
    counts = ca.pairwise_counts(map_a, map_b, ids)
    kappa = cohens_kappa_from_counts(counts)
    return {
        "judges": [label_a, label_b],
        "n_items_compared": counts["n"],
        "items_dropped_incomplete": dropped,
        "agreement": counts["agreement_rate"],
        "cohens_kappa": kappa,
        "band": ca.kappa_band(kappa),
    }


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Cohen's kappa between exactly two judges' checklist answers on the same sample.",
    )
    parser.add_argument("judge_a", help="First judge's evaluation JSON.")
    parser.add_argument("judge_b", help="Second judge's evaluation JSON.")
    parser.add_argument("--dimension", "-d", default=None, help="Select this dimension key if a file is evaluation-all.json.")
    parser.add_argument("--module", "-m", default=None, help="Select this one module if the dimension is per_module (default: every common module + pooled total).")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    paths = [args.judge_a, args.judge_b]
    labels = [Path(p).stem for p in paths]
    payloads = [ca.load_result(p) for p in paths]
    try:
        modules = [ca.select_modules(payload, path, args.dimension, args.module) for payload, path in zip(payloads, paths)]
    except ValueError as exc:
        sys.exit("[{}] {}".format(LABEL, exc))

    common_labels = sorted(set(modules[0]) & set(modules[1]))
    if not common_labels:
        sys.exit("[{}] no module/result label is common to both input files.".format(LABEL))

    for module_label in common_labels:
        result = compare_pair(modules[0][module_label], modules[1][module_label], labels[0], labels[1])
        agree = "{:.1%}".format(result["agreement"]) if result["agreement"] is not None else "n/a"
        kappa = "{:.3f}".format(result["cohens_kappa"]) if result["cohens_kappa"] is not None else "n/a"
        print("== {} ==".format(module_label))
        print("  {} vs {}: n={} agreement={} kappa={} [{}]".format(
            labels[0], labels[1], result["n_items_compared"], agree, kappa, result["band"],
        ))
        if result["items_dropped_incomplete"]:
            print("  dropped (not answered by both judges): {}".format(", ".join(result["items_dropped_incomplete"])))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
