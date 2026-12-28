#!/usr/bin/env python
"""Build a judge-agreement report across every checklist dimension, for one
pipeline/condition or pooled across several.

Runs scripts/evaluation/reliability/score_agreement.py's analyze_payloads() per
dimension, then adds two pooled numbers across every dimension and module: one
Fleiss' kappa for all judges at once and one Cohen's kappa per judge pair.

Single-condition mode -- NAME=PATH judge args plus --condition:
  one condition's report, consumed by judge_agreement_to_html.py.

Multi-condition mode -- CONDITION:NAME=PATH judge args (same NAME set under
every CONDITION), no --condition:
  per_condition  each CONDITION's full single-condition report.
  pooled         Fleiss' kappa + per-pair Cohen's kappa / raw agreement over
                 every (condition, dimension, module, item) all judges
                 answered -- one kappa over the combined item set.
  mean           unweighted mean over conditions of per_condition's
                 overall_fleiss_kappa, and per pair of cohens_kappa and
                 agreement. Not the same number as pooled: pooling weights each
                 condition by its item count and takes chance agreement from
                 each judge's pass rate over the combined set.

Inputs:  judge args pointing at each judge's evaluation-all--<tag>.json,
         plus --sample (metadata only).
Output:  a JSON report (-o).

Usage:
  python scripts/report/build_judge_agreement.py \\
      --condition val --sample sample-01 \\
      sonnet=path/to/evaluation-all--sonnet.json \\
      gpt5=path/to/evaluation-all--gpt5.json \\
      gemini=path/to/evaluation-all--gemini.json \\
      -o report/sample-01-val-judge-agreement.json

  python scripts/report/build_judge_agreement.py --sample sample-01 \\
      val:opus=out/val/evaluation-all--opus.json \\
      val:gpt=out/val/evaluation-all--openai__gpt-5.6-sol.json \\
      simpleprompt:opus=out/simpleprompt/evaluation-all--opus.json \\
      simpleprompt:gpt=out/simpleprompt/evaluation-all--openai__gpt-5.6-sol.json \\
      -o report/sample-01-pooled-judge-agreement.json
"""

import argparse
import itertools
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _report_common import sort_dimension_names  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "evaluation" / "reliability"))
import checklist_agreement as ca  # noqa: E402
import cohen_kappa as ck  # noqa: E402
import fleiss_kappa as fk  # noqa: E402
import score_agreement as sa  # noqa: E402

LABEL = "build_judge_agreement"


def _parse_judge_arg(raw):
    """(condition|None, name|None, path) from CONDITION:NAME=PATH, NAME=PATH or
    PATH. The CONDITION prefix is only looked for left of "=", so a Windows
    drive letter in PATH is never mistaken for one."""
    if "=" not in raw:
        return None, None, Path(raw.strip())
    name, path = raw.split("=", 1)
    condition = None
    if ":" in name:
        condition, name = name.split(":", 1)
        condition = condition.strip()
    return condition, name.strip(), Path(path.strip())


def overall_agreement(labels, item_maps):
    """Fleiss' kappa across every judge and Cohen's kappa + raw agreement per
    judge pair, over the item keys every map in `item_maps` (one {item_key:
    answer} dict per judge, in `labels` order) has in common."""
    ids, dropped = ca.common_ids(item_maps)
    item_counts = ca.item_category_counts(item_maps, ids)
    overall_fleiss = fk.fleiss_kappa(item_counts, len(item_maps))

    overall_pairwise = []
    for i, j in itertools.combinations(range(len(labels)), 2):
        counts = ca.pairwise_counts(item_maps[i], item_maps[j], ids)
        kappa = ck.cohens_kappa_from_counts(counts)
        overall_pairwise.append({
            "judges": [labels[i], labels[j]],
            "n_items_compared": counts["n"],
            "agreement": counts["agreement_rate"],
            "cohens_kappa": kappa,
            "band": ca.kappa_band(kappa),
        })

    return {
        "n_items_pooled": len(ids),
        "n_items_dropped_incomplete": len(dropped),
        "overall_fleiss_kappa": overall_fleiss,
        "overall_fleiss_band": ca.kappa_band(overall_fleiss),
        "overall_pairwise": overall_pairwise,
    }


def build_report(condition, sample, labels, payloads, paths):
    """One condition's report."""
    return _build_condition(condition, sample, labels, payloads, paths)[0]


def _build_condition(condition, sample, labels, payloads, paths):
    """(report, item_maps): the single-condition report plus the per-judge
    {"dimension::module::id": answer} maps its overall numbers were built from,
    so a multi-condition run can pool them without re-walking the payloads."""
    dimensions = sort_dimension_names({
        dim for payload in payloads if isinstance(payload, dict) for dim in payload
    })

    per_dimension = {}
    summary = []
    pooled_maps = [dict() for _ in labels]

    for dim in dimensions:
        try:
            report = sa.analyze_payloads(payloads, labels, paths=paths, dimension=dim)
        except ValueError as exc:
            per_dimension[dim] = {"error": str(exc)}
            summary.append({"dimension": dim, "error": str(exc)})
            continue

        per_dimension[dim] = report
        top = report["pooled"] or (report["per_label"][0] if report["per_label"] else None)
        summary.append({
            "dimension": dim,
            "n_modules": len(report["per_label"]),
            "coherence_unanimous_rate": top["coherence_unanimous_rate"] if top else None,
            "fleiss_kappa": top["fleiss_kappa"] if top else None,
            "fleiss_band": top["fleiss_band"] if top else None,
        })

        modules_per_judge = [ca.select_modules(payload, path, dimension=dim) for payload, path in zip(payloads, paths)]
        common_modules = sorted(set.intersection(*(set(m) for m in modules_per_judge)))
        for module_label in common_modules:
            for idx, modules in enumerate(modules_per_judge):
                amap = ca.answer_map(modules[module_label])
                pooled_maps[idx].update({
                    "{}::{}::{}".format(dim, module_label, item_id): answer
                    for item_id, answer in amap.items()
                })

    report = {"sample": sample, "condition": condition, "judges_compared": labels}
    report.update(overall_agreement(labels, pooled_maps))
    report["summary"] = summary
    report["per_dimension"] = per_dimension
    return report, pooled_maps


def _mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None


def build_multi_report(sample, labels, conditions):
    """`conditions` is [(condition, payloads, paths)], payloads/paths in
    `labels` order. Returns per_condition + pooled + mean (see module doc)."""
    per_condition = {}
    pooled_maps = [dict() for _ in labels]
    for condition, payloads, paths in conditions:
        report, item_maps = _build_condition(condition, sample, labels, payloads, paths)
        per_condition[condition] = report
        for merged, item_map in zip(pooled_maps, item_maps):
            merged.update({"{}::{}".format(condition, key): answer for key, answer in item_map.items()})

    reports = list(per_condition.values())
    mean_pairwise = []
    for idx, pair in enumerate(reports[0]["overall_pairwise"]):
        rows = [r["overall_pairwise"][idx] for r in reports]
        kappa = _mean(row["cohens_kappa"] for row in rows)
        mean_pairwise.append({
            "judges": pair["judges"],
            "n_conditions": len(rows),
            "agreement": _mean(row["agreement"] for row in rows),
            "cohens_kappa": kappa,
            "band": ca.kappa_band(kappa),
        })
    mean_fleiss = _mean(r["overall_fleiss_kappa"] for r in reports)

    return {
        "sample": sample,
        "conditions": list(per_condition),
        "judges_compared": labels,
        "pooled": overall_agreement(labels, pooled_maps),
        "mean": {
            "overall_fleiss_kappa": mean_fleiss,
            "overall_fleiss_band": ca.kappa_band(mean_fleiss),
            "overall_pairwise": mean_pairwise,
        },
        "per_condition": per_condition,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "judges", nargs="+", type=_parse_judge_arg,
        help="NAME=PATH pairs, each PATH one judge's evaluation-all.json for this pipeline/condition; "
        "or CONDITION:NAME=PATH to pool several conditions into one report.",
    )
    parser.add_argument("--condition", "-c", default=None,
                        help="Pipeline/condition name, e.g. val, simpleprompt, simpleprompt_json. "
                        "Required with NAME=PATH judge args; not used with CONDITION:NAME=PATH.")
    parser.add_argument("--sample", "-s", default=None, help="Sample id this report is for (metadata only).")
    parser.add_argument("-o", "--output", type=Path, required=True)
    return parser


def _load(path):
    if not path.exists():
        sys.exit("[{}] file not found: {}".format(LABEL, path))
    return json.loads(path.read_text(encoding="utf-8"))


def _multi_conditions(judge_args):
    """(labels, [(condition, payloads, paths)]) from CONDITION:NAME=PATH args,
    judges in first-seen NAME order. Every condition must name the same judges."""
    by_condition = {}
    for condition, name, path in judge_args:
        if not condition or not name:
            sys.exit("[{}] every judge arg must be CONDITION:NAME=PATH once any is: {}".format(LABEL, path))
        judges = by_condition.setdefault(condition, {})
        if name in judges:
            sys.exit("[{}] judge '{}' given twice for condition '{}'".format(LABEL, name, condition))
        judges[name] = path
    labels = list(next(iter(by_condition.values())))
    conditions = []
    for condition, judges in by_condition.items():
        if set(judges) != set(labels):
            sys.exit("[{}] condition '{}' has judges {}, expected {}".format(
                LABEL, condition, sorted(judges), sorted(labels)))
        paths = [judges[name] for name in labels]
        conditions.append((condition, [_load(p) for p in paths], paths))
    return labels, conditions


def main(argv=None):
    args = _build_parser().parse_args(argv)
    multi = any(condition for condition, _, _ in args.judges)

    if multi:
        if args.condition:
            sys.exit("[{}] --condition is not used with CONDITION:NAME=PATH judge args.".format(LABEL))
        labels, conditions = _multi_conditions(args.judges)
        if len(labels) < 2:
            sys.exit("[{}] need at least two judges to compare.".format(LABEL))
        report = build_multi_report(args.sample, labels, conditions)
        summary = "{} judges, {} conditions, {} pooled items".format(
            len(labels), len(conditions), report["pooled"]["n_items_pooled"])
    else:
        if not args.condition:
            sys.exit("[{}] --condition is required with NAME=PATH judge args.".format(LABEL))
        if len(args.judges) < 2:
            sys.exit("[{}] need at least two judges to compare.".format(LABEL))
        labels, paths = [], []
        for _, name, path in args.judges:
            labels.append(name or path.stem)
            paths.append(path)
        payloads = [_load(p) for p in paths]
        report = build_report(args.condition, args.sample, labels, payloads, paths)
        summary = "{} judges, {} dimensions".format(len(labels), len(report["summary"]))

    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False), encoding="utf-8")
    print("[{}] wrote {} ({})".format(LABEL, args.output, summary))
    return 0


if __name__ == "__main__":
    sys.exit(main())
