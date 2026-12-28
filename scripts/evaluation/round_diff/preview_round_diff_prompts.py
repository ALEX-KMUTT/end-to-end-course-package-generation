#!/usr/bin/env python
"""Print the two round-diff judge prompts (suggestion_actionability and
revision_fidelity, from round_diff_prompts.py) without calling any LLM --
exactly what score_round_diffs.py would send.

Usage:
  python scripts/evaluation/round_diff/preview_round_diff_prompts.py
      # built-in sample finding, no files needed

  python scripts/evaluation/round_diff/preview_round_diff_prompts.py <OUTPUT_DIR>
      # every finding in every <OUTPUT_DIR>/feedback/round-diffs/*.diff.json
      # (run scripts/analysis/diff_validator_rounds.py first if that's empty)

  python scripts/evaluation/round_diff/preview_round_diff_prompts.py <OUTPUT_DIR> --checkpoint module1-materials --round 1
  python scripts/evaluation/round_diff/preview_round_diff_prompts.py <OUTPUT_DIR> --id M1-SS-1
"""

import argparse
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from round_diff_prompts import build_suggestion_actionability_prompt, build_revision_fidelity_prompt  # noqa: E402

SAMPLE_FINDING = {
    "id": "F1",
    "location": "Slide No. 5 narration",
    "dimension": "Groundedness (slide-scripts-instruction.md)",
    "issue": "Photosynthesis is claimed to happen in the mitochondria, which is factually wrong -- it happens in the chloroplast.",
    "fix": "Change 'mitochondria' to 'chloroplast' in slide 5's narration.",
    "previous_content": '{"slides": [{"no": 5, "narration": "Photosynthesis happens in the mitochondria."}]}',
    "edited_content": '{"slides": [{"no": 5, "narration": "Photosynthesis happens in the chloroplasm."}]}',
}


def preview_one(finding, label):
    print("=" * 88)
    print("FINDING: {}".format(label))
    print("=" * 88)
    print("--- suggestion_actionability prompt ---")
    print(build_suggestion_actionability_prompt(finding))
    print()
    if finding.get("edited_content"):
        print("--- revision_fidelity prompt ---")
        print(build_revision_fidelity_prompt(finding))
        print()
    else:
        print("--- revision_fidelity prompt: skipped (no edited_content on this finding) ---")
        print()


def iter_round_diff_findings(output_dir, checkpoint=None, round_num=None, finding_id=None):
    round_diffs_dir = Path(output_dir) / "feedback" / "round-diffs"
    for path in sorted(round_diffs_dir.glob("*.diff.json")):
        doc = json.loads(path.read_text(encoding="utf-8"))
        if checkpoint and doc.get("checkpoint") != checkpoint:
            continue
        if round_num is not None and doc.get("round") != round_num:
            continue
        for finding in doc.get("per_finding", []):
            if finding_id and finding.get("id") != finding_id:
                continue
            label = "{} round{} / {}".format(doc["checkpoint"], doc["round"], finding.get("id"))
            yield finding, label


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument(
        "output_dir", nargs="?", default=None,
        help="A course output directory with feedback/round-diffs/ already populated. "
        "Omit to preview the one built-in sample finding instead.",
    )
    parser.add_argument("--checkpoint", default=None, help="Only this checkpoint (e.g. module1-materials).")
    parser.add_argument("--round", type=int, default=None, dest="round_num", help="Only this round number.")
    parser.add_argument("--id", default=None, dest="finding_id", help="Only this finding id.")
    args = parser.parse_args(argv)

    if args.output_dir is None:
        preview_one(SAMPLE_FINDING, "built-in sample")
        return 0

    found = False
    for finding, label in iter_round_diff_findings(args.output_dir, args.checkpoint, args.round_num, args.finding_id):
        preview_one(finding, label)
        found = True

    if not found:
        print(
            "No matching findings under {}/feedback/round-diffs/ -- run "
            "scripts/analysis/diff_validator_rounds.py first, or check --checkpoint/--round/--id.".format(
                args.output_dir
            ),
            file=sys.stderr,
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
