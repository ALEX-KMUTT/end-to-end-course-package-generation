#!/usr/bin/env python
"""LLM-as-judge over a finished course output directory, using TypeSafe's Jev
decision model (https://openrouter.ai/typesafe/jev-1.13) via OpenRouter's
decisions API (POST https://openrouter.ai/api/alpha/decisions).

Jev answers narrow, typed questions about a block of text; it does not write
prose. That shapes which judge protocols (see judge_prompt.py) it supports:
  - checklist (default, supported): one "noul" pass/not_pass question per
    checklist item. A dimension with no `checklist:` block is refused.
  - verdict (EXPERIMENTAL, via --protocol verdict or auto): score approximated
    from a 3-label "score" question; "reason" is a synthesized one-liner, not
    real judge reasoning. Treat as weak signal only.
  - dimensions with `allowed_tools` (web-search groundedness) are skipped with
    an {"error": ...} entry -- the decisions API has no tool calling.

Outputs follow the same evaluation-<dimension>--<tag>.json /
evaluation-all--<tag>.json convention as run_llm_judge_openrouter.py
(--output-name overrides the stem).

Requires:
  pip install requests python-dotenv
  OPENROUTER_API_KEY in the environment or in the repo-root .env (auto-loaded).

Usage:
  python scripts/evaluation/run_llm_judge_jev.py <dimension> <output-directory> [--model SLUG] [--protocol checklist|verdict|auto]
  python scripts/evaluation/run_llm_judge_jev.py --all <output-directory>
"""

import argparse
import json
import os
import sys
import time
from pathlib import Path

# NOTE: stdout is wrapped for UTF-8 by run_llm_judge_openrouter (imported below),
# not here -- wrapping it twice orphans the first TextIOWrapper, whose GC finalizer
# then closes the underlying buffer out from under the second one ("ValueError: I/O
# operation on closed file" on the next print()).

try:
    import requests
except ImportError:
    print(
        "[run_llm_judge_jev] requests is not installed -- run `pip install requests` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

try:
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass

from judge_prompt import (
    has_checklist,
    score_checklist,
    list_dimensions,
    load_dimension,
    read_course_info,
    _discover_modules,
    _resolve_content,
)
from run_llm_judge_openrouter import _headers, _model_tag, _run_tag, _write_result

LABEL = "run_llm_judge_jev"
DECISIONS_URL = "https://openrouter.ai/api/alpha/decisions"
DEFAULT_MODEL = "typesafe/jev-1.13"

_NOUL_PASS_THRESHOLD = 0.5  # answers["<id>"]["noul"] >= this -> "pass"


def _api_key():
    key = os.environ.get("OPENROUTER_API_KEY")
    if not key:
        print(
            "[{}] OPENROUTER_API_KEY is not set -- get one at https://openrouter.ai/keys "
            "and export it first.".format(LABEL),
            file=sys.stderr,
        )
        raise SystemExit(1)
    return key


def _build_state(spec, output_directory, course_info_text, module_dir_name):
    """The target+context content Jev evaluates against, as a single "state"
    string -- everything build_judge_prompt() would otherwise wrap in a chat
    prompt template, minus the template (Jev has no chat turn, just state +
    typed questions)."""
    target_content = _resolve_content(spec["target"], output_directory, course_info_text, module_dir_name)
    context_content = _resolve_content(spec.get("context"), output_directory, course_info_text, module_dir_name)
    parts = [
        "Dimension: {}".format(spec["dimension"]),
        spec["prompt"],
        "\n## Target Content (judge only this)\n---\n{}\n---".format(target_content),
    ]
    if context_content:
        parts.append("\n## Context Content (background only, do not judge)\n---\n{}\n---".format(context_content))
    return "\n\n".join(parts)


def _checklist_questions(spec):
    """One "noul" (boolean-probability) question per checklist item -- pass/
    not_pass is exactly the decision "noul" is for."""
    return {
        item["id"]: {
            "type": "noul",
            "instructions": " ".join(str(item["question"]).split()),
            "criteria": {
                "true": "The target content satisfies this question.",
                "false": "The target content does not satisfy this question.",
            },
        }
        for item in spec["checklist"]
    }


_VERDICT_LABELS = ["fails the dimension", "partially meets the dimension", "fully meets the dimension"]
_VERDICT_SCORES = [0, 0.5, 1]


def _verdict_question(spec):
    """EXPERIMENTAL -- see module docstring. A single 3-label "score" question
    standing in for this repo's normal 0/0.5/1 verdict; Jev cannot produce the
    prose "reason" the real verdict protocol wants."""
    return {
        "verdict": {
            "type": "score",
            "instructions": (
                "Overall, how well does the target content meet the dimension described above?"
            ),
            "criteria": _VERDICT_LABELS,
        }
    }


def _post_decision(payload, timeout=180):
    """One HTTP call to the decisions API, retrying on transient network/HTTP
    errors -- same retry policy as run_llm_judge_openrouter.py's _post_completion."""
    backoff = 2
    last_error = None
    for attempt in range(4):
        try:
            response = requests.post(DECISIONS_URL, headers=_headers(), json=payload, timeout=timeout)
        except requests.RequestException as exc:
            last_error = {"error": "request failed: {}".format(exc)}
        else:
            if response.status_code == 200:
                return response.json()
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = {"error": "HTTP {}: {}".format(response.status_code, response.text[:500])}
            else:
                return {"error": "HTTP {}: {}".format(response.status_code, response.text[:500])}
        if attempt < 3:
            print("[{}]   retrying request after {} ({}/3)".format(LABEL, last_error, attempt + 1))
            time.sleep(backoff)
            backoff *= 2
    return last_error


def _run_checklist_turn(state, spec, model, retries=2):
    """-> {"answers": [{"id", "answer", "evidence"}, ...]} (judge_prompt.score_checklist's
    expected shape) or {"error": ...}."""
    questions = _checklist_questions(spec)
    payload = {"model": model, "state": state, "questions": questions}
    last_error = None
    for attempt in range(retries + 1):
        response = _post_decision(payload)
        if isinstance(response, dict) and "error" in response:
            last_error = response
        else:
            try:
                raw_answers = response["answers"]
                answers = []
                for qid in questions:
                    noul = raw_answers[qid]["noul"]
                    answers.append({
                        "id": qid,
                        "answer": "pass" if noul >= _NOUL_PASS_THRESHOLD else "not_pass",
                        "evidence": "Jev noul={:.2f} (threshold {})".format(noul, _NOUL_PASS_THRESHOLD),
                    })
                return {"answers": answers}
            except (KeyError, TypeError) as exc:
                last_error = {"error": "unexpected response shape: {}".format(exc), "raw": response}
        if attempt < retries:
            print("[{}]   retrying turn after transient failure ({}/{}): {}".format(
                LABEL, attempt + 1, retries, last_error))
    return last_error


def _run_verdict_turn(state, spec, model, retries=2):
    """EXPERIMENTAL -- see module docstring. -> {"score", "reason"} or {"error": ...}."""
    questions = _verdict_question(spec)
    payload = {"model": model, "state": state, "questions": questions}
    last_error = None
    for attempt in range(retries + 1):
        response = _post_decision(payload)
        if isinstance(response, dict) and "error" in response:
            last_error = response
        else:
            try:
                raw_score = response["answers"]["verdict"]["score"]
                # ASSUMPTION: "score" is an expectation value over the criteria list's
                # indices (0 .. len(labels)-1) -- not documented by TypeSafe/OpenRouter.
                # Normalized to 0..1 then snapped to this repo's 0/0.5/1 scale.
                normalized = raw_score / (len(_VERDICT_LABELS) - 1)
                normalized = min(1.0, max(0.0, normalized))
                score = min(_VERDICT_SCORES, key=lambda s: abs(s - normalized))
                label = _VERDICT_LABELS[round(normalized * (len(_VERDICT_LABELS) - 1))]
                reason = (
                    "[Jev decision, not prose judging] score type=\"{}\" (raw={:.3f}) -> {}"
                ).format(label, raw_score, score)
                return {"score": score, "reason": reason}
            except (KeyError, TypeError, ZeroDivisionError) as exc:
                last_error = {"error": "unexpected response shape: {}".format(exc), "raw": response}
        if attempt < retries:
            print("[{}]   retrying turn after transient failure ({}/{}): {}".format(
                LABEL, attempt + 1, retries, last_error))
    return last_error


def evaluate(dimension, output_directory, model=DEFAULT_MODEL, write_result=True, protocol="checklist", output_name=None):
    """Run one judge dimension against output_directory via Jev; write
    evaluation-<dimension>.json. protocol="checklist" (default) refuses a
    dimension with no checklist rather than silently falling back to the
    experimental verdict path -- pass protocol="auto" or "verdict" to opt into
    that (see module docstring)."""
    spec = load_dimension(dimension, protocol=protocol if protocol != "checklist" else "auto")
    if protocol == "checklist" and not has_checklist(spec):
        return {"error": "dimension '{}' has no checklist -- refusing under --protocol checklist "
                          "(pass --protocol verdict/auto to run Jev's experimental verdict path).".format(dimension)}
    if spec.get("allowed_tools"):
        return {"error": "dimension '{}' declares allowed_tools (needs web search) -- not supported "
                          "by the Jev decisions API.".format(dimension)}

    output_directory = Path(output_directory)
    course_info_text = read_course_info(output_directory)
    is_checklist = has_checklist(spec)

    print("[{}] running dimension '{}' ({})".format(LABEL, dimension, "checklist" if is_checklist else "verdict [experimental]"))

    def _run_one(module_dir_name=None):
        state = _build_state(spec, output_directory, course_info_text, module_dir_name)
        if is_checklist:
            turn = _run_checklist_turn(state, spec, model)
            if isinstance(turn, dict) and "answers" in turn:
                derived = score_checklist(turn, spec)
                return {"score": derived["proportion"], **derived, "answers": turn["answers"]}
            return turn
        return _run_verdict_turn(state, spec, model)

    if spec.get("per_module"):
        result = {}
        for name in _discover_modules(output_directory):
            print("[{}]   module: {}".format(LABEL, name))
            result[name] = _run_one(name)
    else:
        result = _run_one()

    if write_result:
        _write_result(output_directory, output_name or "evaluation-{}".format(dimension), model, protocol, result)
    return result


def evaluate_all(output_directory, model=DEFAULT_MODEL, protocol="checklist", output_name=None):
    """Run every dimension against output_directory; write evaluation-all.json.
    Dimensions that can't run on Jev (no checklist under --protocol checklist,
    or needing allowed_tools) get an {"error": ...} entry instead of aborting
    the whole sweep."""
    output_directory = Path(output_directory)
    results = {}
    for dimension in list_dimensions():
        results[dimension] = evaluate(
            dimension, output_directory, model=model,
            write_result=False, protocol=protocol,
        )
    _write_result(output_directory, output_name or "evaluation-all", model, protocol, results)
    return results


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Run an LLM-as-judge dimension over a course output directory, via OpenRouter's "
        "Jev (typesafe) decisions API."
    )
    parser.add_argument(
        "dimension", nargs="?", default=None,
        help="Name of a file under scripts/evaluation/evaluation_dimensions/ (without .yaml). Omit when using --all.",
    )
    parser.add_argument("output_directory", help="Course output directory to evaluate.")
    parser.add_argument(
        "--all", action="store_true",
        help="Run every dimension and write all results together to <output_directory>/evaluation-all.json.",
    )
    parser.add_argument("--model", default=DEFAULT_MODEL, help="OpenRouter Jev model slug (default: %(default)s).")
    parser.add_argument(
        "--protocol", choices=("checklist", "verdict", "auto"), default="checklist",
        help="checklist (default, supported): refuse any dimension without a checklist. "
        "verdict/auto: also run Jev's EXPERIMENTAL score-only approximation of the verdict "
        "protocol on dimensions with no checklist -- see this script's module docstring "
        "before trusting that output.",
    )
    parser.add_argument(
        "--output-name", default=None,
        help="Override the output filename stem (default: evaluation-<dimension>, or evaluation-all with --all).",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.all and args.dimension:
        parser.error("dimension is not allowed together with --all.")
    if not args.all and not args.dimension:
        parser.error("dimension is required unless --all is given.")

    _api_key()  # fail fast rather than after building prompts

    if args.all:
        result = evaluate_all(args.output_directory, model=args.model, protocol=args.protocol, output_name=args.output_name)
    else:
        result = evaluate(
            args.dimension, args.output_directory, model=args.model,
            protocol=args.protocol, output_name=args.output_name,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
