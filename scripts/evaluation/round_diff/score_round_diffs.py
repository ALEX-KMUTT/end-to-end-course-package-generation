#!/usr/bin/env python
"""Score every finding in <OUTPUT_DIR>/feedback/round-diffs/*.diff.json (written
by scripts/analysis/diff_validator_rounds.py) with the Claude Agent SDK, on the
two prompts in round_diff_prompts.py:

  suggestion_actionability -- was the validator's `fix` specific and correct?
      Scored for every finding.
  revision_fidelity        -- did the actual edit do what `fix` said? Scored only
      for findings with `edited_content` present.

One ClaudeSDKClient session, one turn per score, retried on transient failures.

Outputs:
  - each *.diff.json updated in place: "suggestion_actionability": {score, reason}
    and, where scored, "revision_fidelity": {score, reason} on each per_finding entry
  - <OUTPUT_DIR>/feedback/round-diffs/scores-summary.json with per-checkpoint and
    overall averages

Usage:
  python scripts/evaluation/round_diff/score_round_diffs.py <OUTPUT_DIR> [--model sonnet] [--effort low]
"""

import argparse
import asyncio
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

try:
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
except ImportError:
    print(
        "[score_round_diffs] claude-agent-sdk is not installed -- "
        "run `pip install claude-agent-sdk` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

from round_diff_prompts import (
    EVAL_DIM_DIR,
    build_suggestion_actionability_prompt,
    build_revision_fidelity_prompt,
)

LABEL = "score_round_diffs"

# Same pass/not-pass + one-line-reason convention as judge_prompt.py's
# VERDICT_JSON_SCHEMA, minus the Good/Bad/Suggest bullet scaffold -- these
# prompts score one isolated finding, not a whole content file, so there's
# only one location to talk about and the scaffold is pure overhead.
SCORE_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {"type": "number", "enum": [0, 1]},
        "reason": {"type": "string", "description": "One short sentence. No padding, no restating the score."},
    },
    "required": ["score", "reason"],
    "additionalProperties": False,
}


def _build_options(output_directory, model, effort):
    return ClaudeAgentOptions(
        model=model,
        effort=effort,
        cwd=str(output_directory),
        # Read + Glob (plus add_dirs, since EVAL_DIM_DIR sits outside cwd) let the
        # suggestion_actionability judge open evaluation_dimensions/*.yaml itself for
        # its concern-match check -- see round_diff_prompts.py's module docstring.
        allowed_tools=["Read", "Glob"],
        add_dirs=[EVAL_DIM_DIR],
        permission_mode="acceptEdits",
        output_format={"type": "json_schema", "schema": SCORE_SCHEMA},
    )


async def _run_single_turn(client, prompt, retries=2):
    """Same retry contract as run_llm_judge.py's _run_single_turn: a
    ResultMessage with no structured_output usually means a transient
    connection drop, not a refusal -- retry before recording the error."""
    last_error = None
    for attempt in range(retries + 1):
        await client.query(prompt)
        async for message in client.receive_messages():
            if isinstance(message, ResultMessage):
                if message.structured_output is None:
                    last_error = {"error": "no structured_output on ResultMessage", "result": message.result}
                    break
                return message.structured_output
        if attempt < retries:
            print("[{}]   retrying after transient failure ({}/{}): {}".format(
                LABEL, attempt + 1, retries, last_error))
    return last_error


def load_round_diff_files(output_dir):
    round_diffs_dir = Path(output_dir) / "feedback" / "round-diffs"
    return sorted(round_diffs_dir.glob("*.diff.json"))


async def score_all_async(output_dir, model=None, effort=None):
    files = load_round_diff_files(output_dir)
    if not files:
        print(
            "[{}] no round-diff files under {}/feedback/round-diffs -- run "
            "diff_validator_rounds.py first".format(LABEL, output_dir),
            file=sys.stderr,
        )
        return {}

    options = _build_options(output_dir, model, effort)
    per_checkpoint_scores = defaultdict(lambda: {"actionability": [], "fidelity": []})

    async with ClaudeSDKClient(options=options) as client:
        for path in files:
            doc = json.loads(path.read_text(encoding="utf-8"))
            checkpoint = doc["checkpoint"]
            changed = False
            for finding in doc.get("per_finding", []):
                print("[{}] {} round{} finding {}".format(LABEL, checkpoint, doc["round"], finding.get("id")))

                a_result = await _run_single_turn(client, build_suggestion_actionability_prompt(finding))
                finding["suggestion_actionability"] = a_result
                changed = True
                if isinstance(a_result, dict) and "score" in a_result:
                    per_checkpoint_scores[checkpoint]["actionability"].append(a_result["score"])

                if finding.get("edited_content"):
                    f_result = await _run_single_turn(client, build_revision_fidelity_prompt(finding))
                    finding["revision_fidelity"] = f_result
                    if isinstance(f_result, dict) and "score" in f_result:
                        per_checkpoint_scores[checkpoint]["fidelity"].append(f_result["score"])

            if changed:
                path.write_text(json.dumps(doc, indent=2, ensure_ascii=False), encoding="utf-8")

    return per_checkpoint_scores


def _avg(values):
    return round(sum(values) / len(values), 2) if values else None


def summarize(per_checkpoint_scores):
    summary = {}
    all_actionability, all_fidelity = [], []
    for checkpoint, scores in per_checkpoint_scores.items():
        summary[checkpoint] = {
            "avg_suggestion_actionability": _avg(scores["actionability"]),
            "n_actionability": len(scores["actionability"]),
            "avg_revision_fidelity": _avg(scores["fidelity"]),
            "n_fidelity": len(scores["fidelity"]),
        }
        all_actionability.extend(scores["actionability"])
        all_fidelity.extend(scores["fidelity"])
    summary["overall"] = {
        "avg_suggestion_actionability": _avg(all_actionability),
        "n_actionability": len(all_actionability),
        "avg_revision_fidelity": _avg(all_fidelity),
        "n_fidelity": len(all_fidelity),
    }
    return summary


def score_all(output_dir, model=None, effort=None):
    per_checkpoint_scores = asyncio.run(score_all_async(output_dir, model=model, effort=effort))
    return summarize(per_checkpoint_scores)


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output_dir", type=Path)
    parser.add_argument("--model", default="sonnet", help="e.g. sonnet, opus, haiku, claude-sonnet-5.")
    parser.add_argument("--effort", default=None, help="low, medium, high, xhigh, max.")
    args = parser.parse_args(argv)

    summary = score_all(args.output_dir, model=args.model, effort=args.effort)
    print(json.dumps(summary, indent=2, ensure_ascii=False))

    if summary:
        result_path = args.output_dir / "feedback" / "round-diffs" / "scores-summary.json"
        result_path.write_text(json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
