#!/usr/bin/env python
"""LLM-as-judge over a finished course output directory, via OpenRouter's
chat-completions API (no Claude Agent SDK harness).

Same dimension prompts and checklist/verdict protocols as run_llm_judge.py
(shared via judge_prompt.py); only the transport differs:
  - structured output: response_format json_schema, with a manual JSON-parse
    fallback for providers that reject that parameter.
  - retries on missing output and on HTTP 429/5xx.
  - dimensions whose yaml declares allowed_tools get OpenRouter's server-side
    `openrouter:web_search` tool turned on automatically.

Outputs (in <output-directory>): evaluation-<dimension>--<tag>.json or
evaluation-all--<tag>.json, where <tag> is the --model slug with "/" -> "__"
(e.g. evaluation-module-quality--openai__gpt-4o.json), plus the untagged
evaluation-<dimension>.json / evaluation-all.json alias. Run once per candidate
model to build a per-model result set without overwriting.

Requires:
  pip install requests python-dotenv
  OPENROUTER_API_KEY in the environment or in the repo-root .env (copy
  .env.example; auto-loaded at import when python-dotenv is installed).

Usage:
  python scripts/evaluation/run_llm_judge_openrouter.py <dimension> <output-directory> [--model SLUG] [--protocol auto|checklist|verdict] [--effort low|medium|high] [--output-name STEM]
  python scripts/evaluation/run_llm_judge_openrouter.py --all <output-directory>

Example:
  python scripts/evaluation/run_llm_judge_openrouter.py module-quality ./output/basic-machine-learning \\
      --model openai/gpt-4o
"""

import argparse
import io
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)

try:
    import requests
except ImportError:
    print(
        "[run_llm_judge_openrouter] requests is not installed -- run `pip install requests` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

try:
    from dotenv import load_dotenv
    # Repo root .env, regardless of the cwd the script is invoked from --
    # scripts/evaluation/run_llm_judge_openrouter.py -> repo root is two levels up.
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
except ImportError:
    pass  # OPENROUTER_API_KEY must already be set in the environment instead.

from judge_prompt import (
    VERDICT_JSON_SCHEMA,
    output_schema_for,
    has_checklist,
    score_checklist,
    build_judge_prompt,
    list_dimensions,
    load_dimension,
    read_course_info,
    _discover_modules,
)

LABEL = "run_llm_judge_openrouter"
OPENROUTER_URL = "https://openrouter.ai/api/v1/chat/completions"
DEFAULT_MODEL = "anthropic/claude-sonnet-4.5"
DEFAULT_EFFORT = "medium"

# Fixed across every candidate model/call so a rerun is comparable -- doesn't
# guarantee bit-identical output on every provider, but removes seed as a
# source of run-to-run variance where the provider does honor it.
SEED = 42

# Rough score field, kept in sync with judge_prompt.VERDICT_JSON_SCHEMA, for
# validating a hand-parsed JSON object when a provider won't honor response_format.
_VALID_SCORES = {0, 0.5, 1}
_VALID_ANSWERS = {"pass", "not_pass"}

_CHECKLIST_FALLBACK_INSTRUCTION = (
    "\n\nRespond with ONLY a single JSON object matching this shape, no prose, no "
    "markdown fence: {\"answers\": [{\"id\": \"...\", \"answer\": \"pass\"|\"not_pass\", "
    "\"evidence\": \"...\"}, ...]} -- one entry per checklist question, id echoed verbatim."
)
_VERDICT_FALLBACK_INSTRUCTION = (
    "\n\nRespond with ONLY a single JSON object matching this shape, no prose, no "
    "markdown fence: {\"score\": 0|0.5|1, \"reason\": \"...\"}"
)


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


def _headers():
    # HTTP-Referer/X-Title are optional but recommended by OpenRouter for
    # attributing requests on https://openrouter.ai/activity.
    return {
        "Authorization": "Bearer {}".format(_api_key()),
        "Content-Type": "application/json",
        "HTTP-Referer": "https://github.com/",
        "X-Title": "end-to-end-course-package-generation llm-judge",
    }


def _build_payload(model, prompt, use_web_plugin, use_structured_output, schema, schema_name, temperature=0, effort=DEFAULT_EFFORT):
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": prompt}],
        "temperature": temperature,
        "seed": SEED,
        # Pin every candidate to the same reasoning depth -- without this, each
        # model falls back to its own provider default (some reason by default,
        # some don't, some can't be turned off), which would confound a judge-
        # quality comparison with a reasoning-vs-no-reasoning difference instead.
        # Ignored (harmlessly) by models with no reasoning support.
        "reasoning": {"effort": effort},
    }
    if use_structured_output:
        payload["response_format"] = {
            "type": "json_schema",
            "json_schema": {"name": schema_name, "strict": True, "schema": schema},
        }
    if use_web_plugin:
        # OpenRouter's server-side web_search tool runs search grounded on the
        # prompt and injects results before the model answers -- the closest
        # harness-free equivalent to giving the model WebSearch/WebFetch tools.
        # (The older `plugins: [{"id": "web"}]` / ":online" suffix form is deprecated.)
        payload["tools"] = [{
            "type": "openrouter:web_search",
            "parameters": {"search_context_size": "medium"},
        }]
    return payload


def _extract_json_object(text):
    """Best-effort extraction of the first {...} JSON object in free-form text,
    for providers/models that ignore response_format and just talk."""
    fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
    candidates = [fence_match.group(1)] if fence_match else []
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        candidates.append(text[start:end + 1])
    for candidate in candidates:
        try:
            return json.loads(candidate)
        except json.JSONDecodeError:
            continue
    return None


def _model_tag(model):
    """OpenRouter model slug -> filesystem-safe tag for output filenames, e.g.
    "openai/gpt-5.6-sol" -> "openai__gpt-5.6-sol". Keeps runs against different
    --model values from overwriting each other's evaluation-<dimension>.json."""
    return re.sub(r"[^0-9A-Za-z_.-]+", "-", model.replace("/", "__"))


def _run_tag(model, protocol):
    """Filesystem-safe tag, plus the protocol when it is not the default -- matches
    run_llm_judge.py's convention so a checklist run and a forced-verdict run of
    the same model on the same course never land on the same file."""
    tag = _model_tag(model)
    return tag if protocol != "verdict" else tag + "--verdict"


def _validate_verdict(obj):
    if not isinstance(obj, dict):
        return False
    if obj.get("score") not in _VALID_SCORES:
        return False
    if not isinstance(obj.get("reason"), str) or not obj["reason"].strip():
        return False
    return True


def _validate_checklist(obj):
    if not isinstance(obj, dict) or not isinstance(obj.get("answers"), list) or not obj["answers"]:
        return False
    for entry in obj["answers"]:
        if not isinstance(entry, dict):
            return False
        if not isinstance(entry.get("id"), str) or not entry["id"].strip():
            return False
        if entry.get("answer") not in _VALID_ANSWERS:
            return False
        if not isinstance(entry.get("evidence"), str) or not entry["evidence"].strip():
            return False
    return True


def _log_usage(output_directory, model, dimension, module_name, usage):
    """Append one call's OpenRouter usage/cost accounting to
    <output_directory>/usage-openrouter.jsonl and print a one-line summary --
    usage is always included in every OpenRouter response, no request opt-in
    needed. Lets a multi-model sweep be read against cost, not just score."""
    if not usage:
        return
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "model": model,
        "dimension": dimension,
        "module": module_name,
        "usage": usage,
    }
    log_path = Path(output_directory) / "usage-openrouter.jsonl"
    with log_path.open("a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")

    cost = usage.get("cost")
    print("[{}]   usage: prompt={} completion={} total={} cost={}".format(
        LABEL, usage.get("prompt_tokens"), usage.get("completion_tokens"),
        usage.get("total_tokens"), "${:.4f}".format(cost) if cost is not None else "n/a",
    ))


def _post_completion(payload, timeout=180):
    """One HTTP call to OpenRouter, retrying on transient network/HTTP errors.
    Returns the parsed response JSON, or an {"error": ...} dict on failure."""
    backoff = 2
    last_error = None
    for attempt in range(4):
        try:
            response = requests.post(OPENROUTER_URL, headers=_headers(), json=payload, timeout=timeout)
        except requests.RequestException as exc:
            last_error = {"error": "request failed: {}".format(exc)}
        else:
            if response.status_code == 200:
                return response.json()
            if response.status_code in (429, 500, 502, 503, 504):
                last_error = {"error": "HTTP {}: {}".format(response.status_code, response.text[:500])}
            else:
                # Non-retryable (4xx like bad model/schema) -- surface immediately.
                return {"error": "HTTP {}: {}".format(response.status_code, response.text[:500])}
        if attempt < 3:
            print("[{}]   retrying request after {} ({}/3)".format(LABEL, last_error, attempt + 1))
            time.sleep(backoff)
            backoff *= 2
    return last_error


def _run_single_turn(prompt, model, use_web_plugin, output_directory, dimension, is_checklist, schema, module_name=None, retries=2, effort=DEFAULT_EFFORT):
    """Send prompt to OpenRouter and return a validated result dict -- {"answers": [...]}
    for a checklist dimension, {"score", "reason"} for a verdict one -- or an
    {"error": ...} dict after exhausting retries.

    `schema` is the dimension's structured-output schema (from
    judge_prompt.output_schema_for) -- for a checklist dimension it enums the id
    field to the dimension's declared ids, so a hallucinated/mislabeled id is a
    schema violation that retries instead of a silently missing answer.

    Tries response_format=json_schema first; if the provider rejects that param
    (some OpenRouter backends 400 on it) or returns something that doesn't parse,
    falls back to asking for bare JSON and extracting it from the text reply.
    Every response that carries a usage object gets logged via _log_usage,
    including failed-parse/fallback attempts -- those still cost tokens."""
    schema_name = "checklist" if is_checklist else "verdict"
    validate = _validate_checklist if is_checklist else _validate_verdict
    fallback_instruction = _CHECKLIST_FALLBACK_INSTRUCTION if is_checklist else _VERDICT_FALLBACK_INSTRUCTION

    last_error = None
    for attempt in range(retries + 1):
        payload = _build_payload(model, prompt, use_web_plugin, use_structured_output=True, schema=schema, schema_name=schema_name, effort=effort)
        response = _post_completion(payload)
        if isinstance(response, dict):
            _log_usage(output_directory, model, dimension, module_name, response.get("usage"))
        result = _parse_response(response, validate)
        if result is None:
            # response_format may not be supported by this model/provider -- retry
            # once per attempt without it, instructing the model in-prompt instead.
            fallback_prompt = prompt + fallback_instruction
            payload = _build_payload(model, fallback_prompt, use_web_plugin, use_structured_output=False, schema=schema, schema_name=schema_name, effort=effort)
            response = _post_completion(payload)
            if isinstance(response, dict):
                _log_usage(output_directory, model, dimension, module_name, response.get("usage"))
            result = _parse_response(response, validate)

        if isinstance(result, dict) and "error" not in result:
            return result
        last_error = result if isinstance(result, dict) else {"error": "unparseable response", "raw": response}
        if attempt < retries:
            print("[{}]   retrying turn after transient failure ({}/{}): {}".format(
                LABEL, attempt + 1, retries, last_error))
    return last_error


def _parse_response(response, validate):
    """response -> validated result dict, or None if unparseable (caller should
    retry differently), or {"error": ...} if the API call itself failed."""
    if response is None or "error" in response:
        return response
    try:
        content = response["choices"][0]["message"]["content"]
    except (KeyError, IndexError, TypeError):
        return {"error": "unexpected response shape", "raw": response}
    if isinstance(content, list):
        # Some providers return content as a list of parts; join the text parts.
        content = "".join(part.get("text", "") for part in content if isinstance(part, dict))
    try:
        result = json.loads(content)
    except (json.JSONDecodeError, TypeError):
        result = _extract_json_object(content or "")
    if result is not None and validate(result):
        return result
    return None


def _write_result(directory, stem, model, protocol, payload):
    """Write <stem>--<tag>.json, then the untagged <stem>.json as the latest-run
    alias the report scripts read. The tagged file is the one that survives.
    Matches run_llm_judge.py's naming convention."""
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    (directory / "{}--{}.json".format(stem, _run_tag(model, protocol))).write_text(body, encoding="utf-8")
    (directory / "{}.json".format(stem)).write_text(body, encoding="utf-8")


def evaluate(dimension, output_directory, model=DEFAULT_MODEL, write_result=True, protocol="auto", output_name=None, effort=DEFAULT_EFFORT):
    """Run one judge dimension against output_directory; write evaluation-<dimension>.json."""
    spec = load_dimension(dimension, protocol=protocol)
    output_directory = Path(output_directory)
    course_info_text = read_course_info(output_directory)
    use_web_plugin = bool(spec.get("allowed_tools"))
    is_checklist = has_checklist(spec)
    schema = output_schema_for(spec)

    print("[{}] running dimension '{}'{}".format(
        LABEL, dimension, " (web plugin on)" if use_web_plugin else ""))

    def _finish(turn):
        """Attach the derived figures for a checklist dimension; pass others through."""
        if not is_checklist or not isinstance(turn, dict) or "answers" not in turn:
            return turn
        derived = score_checklist(turn, spec)
        return {"score": derived["proportion"], **derived, "answers": turn["answers"]}

    if spec.get("per_module"):
        result = {}
        for name in _discover_modules(output_directory):
            print("[{}]   module: {}".format(LABEL, name))
            prompt = build_judge_prompt(spec, output_directory, course_info_text, module_dir_name=name)
            turn = _run_single_turn(prompt, model, use_web_plugin, output_directory, dimension, is_checklist, schema, module_name=name, effort=effort)
            result[name] = _finish(turn)
    else:
        prompt = build_judge_prompt(spec, output_directory, course_info_text)
        turn = _run_single_turn(prompt, model, use_web_plugin, output_directory, dimension, is_checklist, schema, effort=effort)
        result = _finish(turn)

    if write_result:
        _write_result(output_directory, output_name or "evaluation-{}".format(dimension), model, protocol, result)
    return result


def evaluate_all(output_directory, model=DEFAULT_MODEL, protocol="auto", output_name=None, effort=DEFAULT_EFFORT):
    """Run every dimension against output_directory; write evaluation-all.json."""
    output_directory = Path(output_directory)
    results = {}
    for dimension in list_dimensions():
        results[dimension] = evaluate(
            dimension, output_directory, model=model,
            write_result=False, protocol=protocol, effort=effort,
        )

    _write_result(output_directory, output_name or "evaluation-all", model, protocol, results)
    return results


def _build_parser():
    parser = argparse.ArgumentParser(description="Run an LLM-as-judge dimension over a course output directory, via OpenRouter.")
    parser.add_argument(
        "dimension", nargs="?", default=None,
        help="Name of a file under scripts/evaluation/evaluation_dimensions/ (without .yaml). Omit when using --all.",
    )
    parser.add_argument("output_directory", help="Course output directory to evaluate.")
    parser.add_argument(
        "--all", action="store_true",
        help="Run every dimension under scripts/evaluation/evaluation_dimensions/ and write all results "
        "together to <output_directory>/evaluation-all.json instead of one file per dimension.",
    )
    parser.add_argument(
        "--model", default=DEFAULT_MODEL,
        help="OpenRouter model slug, e.g. openai/gpt-4o, google/gemini-2.5-pro, meta-llama/llama-3.1-405b-instruct. "
        "See https://openrouter.ai/models.",
    )
    parser.add_argument(
        "--protocol", choices=("auto", "checklist", "verdict"), default="auto",
        help="auto (default): closed checklist where a dimension declares one, open-ended verdict "
        "elsewhere. verdict: force the open-ended protocol even on a converted dimension. "
        "checklist: fail rather than fall back on a dimension that has no checklist. Matches "
        "run_llm_judge.py's --protocol.",
    )
    parser.add_argument(
        "--output-name",
        default=None,
        help="Override the output filename stem (default: evaluation-<dimension>, or evaluation-all with --all). "
        "Still written as <name>--<tag>.json plus the untagged <name>.json alias.",
    )
    parser.add_argument(
        "--effort", choices=("low", "medium", "high"), default=DEFAULT_EFFORT,
        help="OpenRouter reasoning effort for every call (default: %(default)s). Ignored (harmlessly) by "
        "models with no reasoning support.",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.all and args.dimension:
        parser.error("dimension is not allowed together with --all.")
    if not args.all and not args.dimension:
        parser.error("dimension is required unless --all is given.")

    if args.all:
        result = evaluate_all(
            args.output_directory,
            model=args.model,
            protocol=args.protocol,
            output_name=args.output_name,
            effort=args.effort,
        )
    else:
        result = evaluate(
            args.dimension,
            args.output_directory,
            model=args.model,
            protocol=args.protocol,
            output_name=args.output_name,
            effort=args.effort,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
