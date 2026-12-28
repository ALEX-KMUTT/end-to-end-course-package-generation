#!/usr/bin/env python
"""Checklist-item agreement counting shared by cohen_kappa.py and fleiss_kappa.py.

Turns a checklist judge result (scripts/evaluation/run_llm_judge.py output: a
dict with an "answers" list of {"id":..., "answer":...}) into an {id: answer}
map and counts agreement between judges over the items they all answered --
the Po/Pe/category counts both kappas are built from. Also holds the payload
navigation (evaluation-all.json dimension / per_module / single-result shapes)
used by every CLI in this package. Import it rather than reimplementing.
"""

import argparse
import json
import sys
from collections import Counter
from pathlib import Path

LABEL = "checklist_agreement"

_KAPPA_BANDS = [
    (0.81, "almost perfect"),
    (0.61, "substantial"),
    (0.41, "moderate"),
    (0.21, "fair"),
    (0.00, "slight"),
    (float("-inf"), "poor"),
]


def kappa_band(kappa):
    if kappa is None:
        return "n/a"
    for floor, label in _KAPPA_BANDS:
        if kappa >= floor:
            return label
    return "poor"


def normalize_id(raw_id):
    """Mirrors judge_prompt.py's _normalize_checklist_id(): some judge models echo
    an id back wrapped in the brackets the prompt displays it with ("[mca-1]"),
    which scoring already strips -- so agreement must too, or that judge's items
    never match the others' and silently drop out as incomplete."""
    return str(raw_id or "").strip().strip("[]").strip()


def answer_map(checklist_result):
    """{"answers": [{"id":..., "answer":...}, ...]} -> {id: answer}, ids normalized."""
    return {normalize_id(a["id"]): a["answer"] for a in checklist_result.get("answers", []) if "id" in a and "answer" in a}


def common_ids(answer_maps):
    """Item ids present in every map, and the ones dropped for not being answered
    by all of them. `answer_maps` is a list of {id: answer} dicts, one per judge."""
    id_sets = [set(m) for m in answer_maps]
    if not id_sets:
        return [], []
    common = sorted(set.intersection(*id_sets))
    dropped = sorted(set.union(*id_sets) - set(common))
    return common, dropped


def pairwise_counts(map_a, map_b, ids):
    """Raw agree/disagree counts between two judges over `ids` -- the Po and
    per-rater category counts (for Pe) that Cohen's kappa needs."""
    n = len(ids)
    agree = sum(1 for i in ids if map_a[i] == map_b[i])
    return {
        "n": n,
        "agree": agree,
        "disagree": n - agree,
        "agreement_rate": (agree / n) if n else None,
        "categories_a": Counter(map_a[i] for i in ids),
        "categories_b": Counter(map_b[i] for i in ids),
    }


def item_category_counts(answer_maps, ids):
    """One {category: count} dict per item id, each summing to len(answer_maps) --
    the per-item category counts Fleiss' kappa needs."""
    return [Counter(m[i] for m in answer_maps) for i in ids]


def disagreements(answer_maps, ids, labels):
    """Items where not every judge gave the same answer, keyed by judge label."""
    out = []
    for i in ids:
        answers = [m[i] for m in answer_maps]
        if len(set(answers)) > 1:
            out.append({"id": i, "answers": dict(zip(labels, answers))})
    return out


def _looks_like_checklist_result(node):
    return isinstance(node, dict) and "answers" in node


def _looks_like_per_module(node):
    return isinstance(node, dict) and node and all(_looks_like_checklist_result(v) for v in node.values())


def select_modules(payload, path, dimension=None, module=None):
    """Normalize one loaded result file to {module_label: checklist_result}, where
    module_label is "(single)" for a non-per_module result. Raises with a helpful
    message (available keys) rather than guessing wrong."""
    node = payload
    if dimension is not None:
        if not isinstance(node, dict) or dimension not in node:
            available = sorted(node) if isinstance(node, dict) else []
            raise ValueError("{}: no dimension '{}' -- available: {}".format(path, dimension, ", ".join(available)))
        node = node[dimension]
    if _looks_like_checklist_result(node):
        return {"(single)": node}
    if _looks_like_per_module(node):
        if module is not None:
            if module not in node:
                raise ValueError("{}: no module '{}' -- available: {}".format(path, module, ", ".join(sorted(node))))
            return {module: node[module]}
        return node
    if isinstance(node, dict) and not dimension:
        available = sorted(node)
        raise ValueError(
            "{}: not a checklist result -- looks like evaluation-all.json, pass --dimension. "
            "Available: {}".format(path, ", ".join(available))
        )
    raise ValueError("{}: not a recognizable checklist result (no 'answers').".format(path))


def list_dimensions(payload):
    """Dimension keys in an evaluation-all.json payload -- each one either a
    checklist result or a per_module dict of them. Returns [] if `payload` is
    already a single checklist result (nothing to enumerate)."""
    if not isinstance(payload, dict) or _looks_like_checklist_result(payload):
        return []
    return sorted(k for k, v in payload.items() if _looks_like_checklist_result(v) or _looks_like_per_module(v))


def score_of(checklist_result):
    return checklist_result.get("proportion", checklist_result.get("score"))


def load_result(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Count raw checklist-item agreement/disagreement between two or more judges.",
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
    payloads = [load_result(p) for p in paths]
    try:
        per_file_modules = [select_modules(payload, path, args.dimension, args.module) for payload, path in zip(payloads, paths)]
    except ValueError as exc:
        sys.exit("[{}] {}".format(LABEL, exc))

    common_labels = sorted(set.intersection(*(set(m) for m in per_file_modules)))
    if not common_labels:
        sys.exit("[{}] no module/result label is common to every input file.".format(LABEL))

    for module_label in common_labels:
        maps = [answer_map(m[module_label]) for m in per_file_modules]
        ids, dropped = common_ids(maps)
        print("== {} ==".format(module_label))
        if dropped:
            print("  dropped (not answered by every judge): {}".format(", ".join(dropped)))
        for i in range(len(maps)):
            for j in range(i + 1, len(maps)):
                counts = pairwise_counts(maps[i], maps[j], ids)
                rate = "{:.1%}".format(counts["agreement_rate"]) if counts["agreement_rate"] is not None else "n/a"
                print("  {} vs {}: agree={} disagree={} n={} rate={}".format(
                    labels[i], labels[j], counts["agree"], counts["disagree"], counts["n"], rate,
                ))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
