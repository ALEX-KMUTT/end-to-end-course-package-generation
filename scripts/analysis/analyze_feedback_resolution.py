#!/usr/bin/env python3
"""
Count blocking/minor feedback issues, their resolution rate, and how many
revision rounds each one took (or has so far spent open).

Each "<target>-feedback-<round>.json" is one review round for one target
(e.g. "module-2-materials"). Findings keep a stable `id` across rounds; a
resolved finding is simply absent from the next round (per
reference/feedback-schema.md), so resolution is detected by absence.
Reports, per severity and overall: unique issues raised, % resolved by the
final round, and average rounds spent open.

Input:  <output_dir>/feedback/*-feedback-*.json
Output: text report, or JSON with --json

Usage:
    python scripts/analysis/analyze_feedback_resolution.py <output_dir> [--json]
"""

import argparse
import json
import re
from collections import defaultdict
from pathlib import Path

FILENAME_RE = re.compile(r"^(?P<target>.+)-feedback-(?P<round>\d+)\.json$")


def load_rounds(feedback_dir):
    """Group feedback files by target, sorted by round number."""
    targets = defaultdict(list)
    for path in feedback_dir.glob("*-feedback-*.json"):
        m = FILENAME_RE.match(path.name)
        if not m:
            continue
        targets[m.group("target")].append((int(m.group("round")), path))
    for target in targets:
        targets[target].sort(key=lambda t: t[0])
    return targets


def final_issue_states(rounds):
    """Walk a target's rounds in order, keeping each id's full history:
    first round raised, latest status/severity, and (if reached) the round
    it was first marked resolved.

    Per reference/feedback-schema.md, a resolved finding is dropped from
    `findings` entirely on the next round and never re-listed -- it does NOT
    carry `status: "resolved"` forward. So resolution is detected by absence:
    an id present in round N's findings but missing from round N+1's is
    resolved as of round N+1. An explicit `status == "resolved"` is also
    honored where present (some existing output carries this from schema
    drift), so either signal marks an issue resolved.

    Some pipeline output omits `severity` on findings in later rounds
    (schema drift) — severity doesn't actually change across rounds, so fall
    back to the last known value for that id when it's missing.

    "Turn" (rounds_open) is the count of revision rounds an issue has cost:
    resolved_round - first_round for a resolved issue (>=1 -- it can only be
    confirmed fixed in a round after the one that raised it); last_round
    (the target's own last available round) - first_round for one still open,
    i.e. "as of the newest data we have, how many rounds has this been
    sitting unresolved."
    """
    issues = {}
    last_round_num = rounds[-1][0] if rounds else None
    round_findings = []
    for round_num, path in rounds:
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        by_id = {f["id"]: f for f in data.get("findings", [])}
        round_findings.append((round_num, by_id))

    for idx, (round_num, by_id) in enumerate(round_findings):
        has_next = idx + 1 < len(round_findings)
        next_round_num, next_by_id = round_findings[idx + 1] if has_next else (None, {})
        for fid, finding in by_id.items():
            entry = issues.setdefault(fid, {"first_round": round_num, "resolved_round": None})
            entry["severity"] = finding.get("severity") or entry.get("severity")
            entry["status"] = finding["status"]
            entry["last_round"] = round_num
            if entry["resolved_round"] is not None:
                continue
            if finding["status"] == "resolved":
                entry["resolved_round"] = round_num
            elif has_next and fid not in next_by_id:
                entry["resolved_round"] = next_round_num

    for entry in issues.values():
        if entry["resolved_round"] is not None:
            entry["still_open"] = False
            entry["rounds_open"] = entry["resolved_round"] - entry["first_round"]
        else:
            entry["still_open"] = True
            entry["rounds_open"] = last_round_num - entry["first_round"]
    return issues


def _avg(values):
    return round(sum(values) / len(values), 2) if values else None


def analyze(feedback_dir):
    targets = load_rounds(feedback_dir)
    per_sev = defaultdict(lambda: {
        "total": 0, "resolved": 0, "rounds_open_resolved": [], "rounds_open_all": [],
    })
    rows = []
    for target, rounds in sorted(targets.items()):
        issues = final_issue_states(rounds)
        for issue_id, info in issues.items():
            sev = info["severity"] or "unknown"
            bucket = per_sev[sev]
            bucket["total"] += 1
            bucket["rounds_open_all"].append(info["rounds_open"])
            if not info["still_open"]:
                bucket["resolved"] += 1
                bucket["rounds_open_resolved"].append(info["rounds_open"])
            rows.append({
                "target": target,
                "id": issue_id,
                "severity": sev,
                "status": "resolved" if not info["still_open"] else info["status"],
                "first_round": info["first_round"],
                "resolved_round": info["resolved_round"],
                "rounds_open": info["rounds_open"],
                "still_open": info["still_open"],
            })

    by_severity = {}
    all_rounds_open_all, all_rounds_open_resolved = [], []
    all_total = all_resolved = 0
    for sev, c in per_sev.items():
        pct = (c["resolved"] / c["total"] * 100) if c["total"] else 0.0
        by_severity[sev] = {
            "total": c["total"],
            "resolved": c["resolved"],
            "resolved_pct": round(pct, 1),
            "avg_rounds_to_resolve": _avg(c["rounds_open_resolved"]),
            "avg_rounds_open": _avg(c["rounds_open_all"]),
        }
        all_rounds_open_all.extend(c["rounds_open_all"])
        all_rounds_open_resolved.extend(c["rounds_open_resolved"])
        all_total += c["total"]
        all_resolved += c["resolved"]

    overall = {
        "total": all_total,
        "resolved": all_resolved,
        "resolved_pct": round(all_resolved / all_total * 100, 1) if all_total else 0.0,
        "avg_rounds_to_resolve": _avg(all_rounds_open_resolved),
        "avg_rounds_open": _avg(all_rounds_open_all),
    }
    summary = {"by_severity": by_severity, "overall": overall}
    return rows, summary


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output_dir", type=Path, help="Path to a course-build output directory (contains feedback/)")
    parser.add_argument("--json", action="store_true", help="Emit machine-readable JSON instead of a table")
    args = parser.parse_args()

    feedback_dir = args.output_dir / "feedback"
    rows, summary = analyze(feedback_dir)

    if not rows:
        print(f"No *-feedback-*.json files found in {feedback_dir}")
        return

    if args.json:
        print(json.dumps({"issues": rows, "summary": summary}, indent=2, ensure_ascii=False))
        return

    print(f"{'Target':<28} {'ID':<12} {'Severity':<10} {'Final status':<14} {'Rounds open'}")
    print("-" * 80)
    for row in rows:
        rounds_open = row["rounds_open"]
        suffix = "" if not row["still_open"] else " (still open)"
        print(f"{row['target']:<28} {row['id']:<12} {row['severity']:<10} {row['status']:<14} {rounds_open}{suffix}")

    print()
    print(f"{'Severity':<10} {'Total':<8} {'Resolved':<10} {'Resolved %':<12} {'Avg rounds to resolve':<24} {'Avg rounds open (all)'}")
    print("-" * 96)
    by_severity = summary["by_severity"]
    for sev in sorted(by_severity):
        s = by_severity[sev]
        print(
            f"{sev:<10} {s['total']:<8} {s['resolved']:<10} {str(s['resolved_pct']) + '%':<12} "
            f"{str(s['avg_rounds_to_resolve']):<24} {s['avg_rounds_open']}"
        )
    o = summary["overall"]
    print("-" * 96)
    print(
        f"{'ALL':<10} {o['total']:<8} {o['resolved']:<10} {str(o['resolved_pct']) + '%':<12} "
        f"{str(o['avg_rounds_to_resolve']):<24} {o['avg_rounds_open']}"
    )


if __name__ == "__main__":
    main()
