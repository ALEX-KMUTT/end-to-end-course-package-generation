#!/usr/bin/env python
"""Directional stricter/lenient counts between one baseline judge and others.

Kappa is symmetric; this splits each other judge's disagreements with the
baseline (first file) by direction:

  stricter: baseline said "pass", the other judge said "not_pass"
  lenient:  baseline said "not_pass", the other judge said "pass"

Rates are normalized to the baseline's own totals (stricter_rate = stricter /
baseline_pass_total, lenient_rate = lenient / baseline_fail_total) because
pass/not_pass are rarely balanced. Sweeps every dimension in evaluation-all.json
by default; pass --dimension to restrict to one.

Usage:
  python scripts/evaluation/reliability/strictness_vs_baseline.py \\
      evaluation-all--opus.json evaluation-all--openai__gpt-5.6-sol.json \\
      evaluation-all--google__gemini-3.8-flash.json

  python scripts/evaluation/reliability/strictness_vs_baseline.py \\
      evaluation-all--opus.json evaluation-all--openai__gpt-5.6-sol.json \\
      --dimension assessments-item-craft --show-examples 5 -o out.json
"""

import argparse
import io
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)

sys.path.insert(0, str(Path(__file__).resolve().parent))
import checklist_agreement as ca  # noqa: E402

LABEL = "strictness_vs_baseline"
PASS = "pass"
FAIL = "not_pass"


def _evidence_map(checklist_result):
    """{"answers": [{"id":..., "answer":..., "evidence":...}, ...]} -> {id: evidence}."""
    return {a["id"]: a.get("evidence", "") for a in checklist_result.get("answers", []) if "id" in a}


def classify(baseline_answer, other_answer):
    if baseline_answer == other_answer:
        return "agree"
    if baseline_answer == PASS and other_answer == FAIL:
        return "stricter"
    if baseline_answer == FAIL and other_answer == PASS:
        return "lenient"
    return "other"  # only reachable if a judge used a category other than pass/not_pass


def compare_to_baseline(baseline_payload, baseline_path, other_payload, other_path, dimension=None, module=None):
    """One other-judge file vs. the baseline, pooled across every dimension
    (or just `dimension` if given) and every common module. Returns totals
    plus the individual stricter/lenient item examples (with both judges'
    evidence text) for reporting."""
    dimensions = [dimension] if dimension else ca.list_dimensions(baseline_payload)
    if not dimensions:
        raise ValueError("{}: not evaluation-all.json shaped and no --dimension given.".format(baseline_path))

    baseline_pass_total = 0
    baseline_fail_total = 0
    agree = stricter = lenient = mismatched = 0
    examples = {"stricter": [], "lenient": []}

    for dim in dimensions:
        try:
            base_modules = ca.select_modules(baseline_payload, baseline_path, dim, module)
            other_modules = ca.select_modules(other_payload, other_path, dim, module)
        except ValueError:
            continue  # dimension not present/comparable in one of the two files
        common_labels = sorted(set(base_modules) & set(other_modules))
        for label in common_labels:
            base_result, other_result = base_modules[label], other_modules[label]
            base_ans, other_ans = ca.answer_map(base_result), ca.answer_map(other_result)
            base_ev, other_ev = _evidence_map(base_result), _evidence_map(other_result)
            ids, _dropped = ca.common_ids([base_ans, other_ans])
            for item_id in ids:
                b, o = base_ans[item_id], other_ans[item_id]
                if b == PASS:
                    baseline_pass_total += 1
                elif b == FAIL:
                    baseline_fail_total += 1
                verdict = classify(b, o)
                if verdict == "agree":
                    agree += 1
                elif verdict == "stricter":
                    stricter += 1
                    examples["stricter"].append({
                        "dimension": dim, "module": label, "id": item_id,
                        "baseline_evidence": base_ev.get(item_id, ""),
                        "other_evidence": other_ev.get(item_id, ""),
                    })
                elif verdict == "lenient":
                    lenient += 1
                    examples["lenient"].append({
                        "dimension": dim, "module": label, "id": item_id,
                        "baseline_evidence": base_ev.get(item_id, ""),
                        "other_evidence": other_ev.get(item_id, ""),
                    })
                else:
                    mismatched += 1

    n = agree + stricter + lenient + mismatched
    return {
        "baseline": Path(baseline_path).stem,
        "other": Path(other_path).stem,
        "n_items_compared": n,
        "agree": agree,
        "agreement_rate": (agree / n) if n else None,
        "baseline_pass_total": baseline_pass_total,
        "baseline_fail_total": baseline_fail_total,
        "stricter": stricter,
        "stricter_rate": (stricter / baseline_pass_total) if baseline_pass_total else None,
        "lenient": lenient,
        "lenient_rate": (lenient / baseline_fail_total) if baseline_fail_total else None,
        "mismatched_categories": mismatched,
        "examples": examples,
    }


def _fmt_pct(x):
    return "{:.1%}".format(x) if x is not None else "n/a"


def _print_report(results, show_examples=0):
    for r in results:
        print("== {} vs baseline {} ==".format(r["other"], r["baseline"]))
        print("  n={}  agree={} ({})".format(r["n_items_compared"], r["agree"], _fmt_pct(r["agreement_rate"])))
        print("  baseline pass_total={}  fail_total={}".format(r["baseline_pass_total"], r["baseline_fail_total"]))
        print("  stricter (baseline=pass, {}=not_pass): {} ({} of baseline passes)".format(
            r["other"], r["stricter"], _fmt_pct(r["stricter_rate"])))
        print("  lenient  (baseline=not_pass, {}=pass): {} ({} of baseline fails)".format(
            r["other"], r["lenient"], _fmt_pct(r["lenient_rate"])))
        if r["mismatched_categories"]:
            print("  mismatched categories (not pass/not_pass on either side): {}".format(r["mismatched_categories"]))
        for direction in ("stricter", "lenient"):
            items = r["examples"][direction][:show_examples]
            if not items:
                continue
            print("  {} examples:".format(direction))
            for ex in items:
                loc = "{}/{}".format(ex["dimension"], ex["module"]) if ex["module"] != "(single)" else ex["dimension"]
                print("    [{}] id={}".format(loc, ex["id"]))
                print("      baseline: {}".format(ex["baseline_evidence"][:200]))
                print("      other:    {}".format(ex["other_evidence"][:200]))
        print()


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Count stricter/lenient checklist disagreements of one or more judges against a baseline judge.",
    )
    parser.add_argument("baseline", help="Evaluation JSON to treat as ground truth (e.g. evaluation-all--opus.json).")
    parser.add_argument("others", nargs="+", help="One or more other judges' evaluation JSON files to compare against the baseline.")
    parser.add_argument("--dimension", "-d", default=None, help="Restrict to this one dimension key instead of every dimension in the baseline file.")
    parser.add_argument("--module", "-m", default=None, help="Restrict to this one module (default: every common module, pooled).")
    parser.add_argument("--show-examples", type=int, default=0, metavar="N", help="Print up to N stricter and N lenient example items per judge, with both judges' evidence text.")
    parser.add_argument("--json", action="store_true", help="Print the full report as JSON to stdout instead of the human-readable report.")
    parser.add_argument("-o", "--output", default=None, help="Write the full report as JSON here (in addition to stdout).")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    baseline_payload = ca.load_result(args.baseline)
    results = []
    for other_path in args.others:
        other_payload = ca.load_result(other_path)
        try:
            results.append(compare_to_baseline(
                baseline_payload, args.baseline, other_payload, other_path,
                dimension=args.dimension, module=args.module,
            ))
        except ValueError as exc:
            sys.exit("[{}] {}".format(LABEL, exc))

    if args.json:
        print(json.dumps(results, indent=2, ensure_ascii=False))
    else:
        _print_report(results, show_examples=args.show_examples)
    if args.output:
        Path(args.output).write_text(json.dumps(results, indent=2, ensure_ascii=False), encoding="utf-8")
        if not args.json:
            print("[{}] wrote {}".format(LABEL, args.output))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
