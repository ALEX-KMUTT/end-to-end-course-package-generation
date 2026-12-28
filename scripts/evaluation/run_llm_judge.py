#!/usr/bin/env python
"""LLM-as-judge over a finished course output directory, via the Claude Agent SDK.

Scores one dimension (or every dimension with --all) from
scripts/evaluation/evaluation_dimensions/*.yaml using the shared prompts in
judge_prompt.py. Dimensions that declare a `checklist:` block use the checklist
protocol; the rest use the open-ended verdict protocol (--protocol overrides).

Outputs (in <output-directory>):
  evaluation-<dimension>--<tag>.json  or  evaluation-all--<tag>.json
      <tag> is the --model slug, plus "--verdict" when --protocol verdict is forced.
  evaluation-<dimension>.json / evaluation-all.json   untagged latest-run alias
  judge-usage.jsonl                                   per-turn token usage/cost

Usage:
  python scripts/evaluation/run_llm_judge.py <dimension> <output-directory> [options]
  python scripts/evaluation/run_llm_judge.py --all <output-directory> [--concurrency N]

Example:
  python scripts/evaluation/run_llm_judge.py module-quality ./output/basic-machine-learning \\
      --model sonnet --effort high --dangerously-skip-permissions \\
      --output-name evaluation-module-quality-rerun
"""

import argparse
import asyncio
import io
import json
import re
import sys
import time
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)

try:
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
except ImportError:
    print(
        "[run_llm_judge] claude-agent-sdk is not installed -- "
        "run `pip install claude-agent-sdk` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

from judge_prompt import (
    VERDICT_JSON_SCHEMA,
    output_schema_for,
    has_checklist,
    score_checklist,
    build_judge_prompt,
    list_dimensions,
    load_dimension,
    read_course_info,
)
from judge_prompt import _discover_modules

# TokenLogger is the same JSONL usage logger scripts/pipeline's SDK entrypoints
# (run_simple_prompt_experiment.py, run_with_sdk_token_logging.py) use, so a
# judge run's usage log reads the same way as a generation run's. The plugin's
# hooks.json/trace_collector.py mechanism is not used here: it fires on tool-use
# and subagent events, and a judge turn calls no tools (allowed_tools=[]) and
# spawns no subagents, so only TokenLogger's per-ResultMessage usage/cost
# logging has anything to record.
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
from _sdk_pipeline_runner import TokenLogger  # noqa: E402

LABEL = "run_llm_judge"

DEFAULT_CONCURRENCY = 4
USAGE_LOG_FILENAME = "judge-usage.jsonl"


def _line(dimension, message):
    """Format one progress line, tagged with the dimension it came from.

    A concurrent sweep interleaves the output of several dimensions on one
    stream, so a line that does not name its own dimension cannot be attributed
    to one."""
    return "[{}] {}{}".format(LABEL, "{}: ".format(dimension) if dimension else "", message)


def _run_tag(model, protocol):
    """Filesystem-safe tag keeping one run's results from overwriting another's.
    Matches run_llm_judge_openrouter.py's convention, plus the protocol when it
    is not the default -- a checklist run and a verdict run of the same model on
    the same course are the two arms of the protocol comparison, and neither may
    land on the other's file."""
    tag = re.sub(r"[^0-9A-Za-z_.-]+", "-", str(model or "default").replace("/", "__"))
    return tag if protocol != "verdict" else tag + "--verdict"


def _write_result(directory, stem, model, protocol, payload):
    """Write <stem>--<tag>.json, then the untagged <stem>.json as the latest-run
    alias the report scripts read. The tagged file is the one that survives."""
    body = json.dumps(payload, indent=2, ensure_ascii=False)
    (directory / "{}--{}.json".format(stem, _run_tag(model, protocol))).write_text(body, encoding="utf-8")
    (directory / "{}.json".format(stem)).write_text(body, encoding="utf-8")


def _build_options(output_directory, model, effort, dangerously_skip_permissions, schema=VERDICT_JSON_SCHEMA):
    # Deliberately NOT isolating CLAUDE_CONFIG_DIR per output_directory here (unlike
    # run_with_sdk_token_logging.py) -- ClaudeSDKClient's streaming auth handshake
    # fails against a config dir populated by copying .credentials.json/.claude.json,
    # even though the same isolated dir authenticates fine for a one-shot `claude -p`
    # call. Using the default ~/.claude session directly sidesteps that.
    #
    # allowed_tools is forced to [] and max_turns to 1 regardless of what a
    # dimension's yaml declares: the prompt already embeds every file the judge
    # needs, so tool use or extra turns would only add cost/variance, not signal.
    return ClaudeAgentOptions(
        model=model,
        effort=effort,
        cwd=str(output_directory),
        allowed_tools=[],
        max_turns=1,
        permission_mode="bypassPermissions" if dangerously_skip_permissions else "acceptEdits",
        output_format={"type": "json_schema", "schema": schema},
    )


async def _run_single_turn(client, prompt, retries=4, dimension=None, module=None, logger=None):
    """Send prompt and return the turn's validated structured_output.

    A ResultMessage with no structured_output usually means the underlying
    API connection dropped mid-response (transient), not that the model
    declined to answer -- retry a few times before giving up and recording
    the error, since a silent one-off failure otherwise looks identical to
    a real judged score in the written output."""
    last_error = None
    for attempt in range(retries + 1):
        started = time.monotonic()
        await client.query(prompt)
        async for message in client.receive_messages():
            if isinstance(message, ResultMessage):
                if logger is not None:
                    logger.handle_result(message)
                elapsed_ms = round((time.monotonic() - started) * 1000)
                if message.structured_output is None:
                    last_error = {"error": "no structured_output on ResultMessage", "result": message.result}
                    if logger is not None:
                        logger.log(
                            "turn_error", dimension=dimension, module=module,
                            attempt=attempt + 1, elapsed_ms=elapsed_ms, detail=last_error,
                        )
                    break
                if logger is not None:
                    logger.log(
                        "turn_done", dimension=dimension, module=module,
                        attempt=attempt + 1, elapsed_ms=elapsed_ms,
                    )
                return message.structured_output
        if attempt < retries:
            print(_line(dimension, "  retrying turn after transient failure ({}/{}): {}".format(
                attempt + 1, retries, last_error)))
            if logger is not None:
                logger.log("turn_retry", dimension=dimension, module=module, attempt=attempt + 1)
    return last_error


async def evaluate_async(dimension, output_directory, model=None, effort=None,
                          dangerously_skip_permissions=False, write_result=True,
                          protocol="auto", output_name=None, logger=None):
    """Run one judge dimension against output_directory; write evaluation-<dimension>.json.

    `logger`, if given, is a TokenLogger the caller owns (opened/closed by
    evaluate() or evaluate_all()) -- passed through so every dimension in a
    sweep appends to the same judge-usage.jsonl instead of each opening its
    own. When None (a bare standalone call), this function opens and closes
    its own logger so a single-dimension run still gets a usage log."""
    spec = load_dimension(dimension, protocol=protocol)
    output_directory = Path(output_directory)
    course_info_text = read_course_info(output_directory)
    options = _build_options(output_directory, model, effort, dangerously_skip_permissions,
                             schema=output_schema_for(spec))

    owns_logger = logger is None
    if owns_logger:
        logger = TokenLogger(output_directory / USAGE_LOG_FILENAME)
        logger.log("run_start", dimension=dimension, model=model, effort=effort, protocol=protocol)

    print(_line(dimension, "running dimension"))
    dimension_started = time.monotonic()

    def _finish(turn):
        """Attach the derived figures for a checklist dimension; pass others through."""
        if not has_checklist(spec) or not isinstance(turn, dict) or "answers" not in turn:
            return turn
        derived = score_checklist(turn, spec)
        return {"score": derived["proportion"], **derived, "answers": turn["answers"]}

    try:
        async with ClaudeSDKClient(options=options) as client:
            if spec.get("per_module"):
                # Serial on purpose: the modules of one dimension share this client, and
                # a dimension's own concurrency is not what the sweep is bounded on.
                result = {}
                for name in _discover_modules(output_directory):
                    print(_line(dimension, "  module: {}".format(name)))
                    prompt = build_judge_prompt(spec, output_directory, course_info_text, module_dir_name=name)
                    result[name] = _finish(await _run_single_turn(
                        client, prompt, dimension=dimension, module=name, logger=logger,
                    ))
            else:
                prompt = build_judge_prompt(spec, output_directory, course_info_text)
                result = _finish(await _run_single_turn(client, prompt, dimension=dimension, logger=logger))
    finally:
        logger.log("dimension_done", dimension=dimension,
                    elapsed_ms=round((time.monotonic() - dimension_started) * 1000))
        if owns_logger:
            logger.close()

    print(_line(dimension, "done"))

    if write_result:
        _write_result(output_directory, output_name or "evaluation-{}".format(dimension), model, protocol, result)
    return result


async def evaluate_all_async(output_directory, model=None, effort=None,
                              dangerously_skip_permissions=False,
                              protocol="auto", concurrency=DEFAULT_CONCURRENCY, output_name=None):
    """Run every dimension against output_directory; write evaluation-all.json.

    Dimensions run concurrently, at most `concurrency` at a time. Each one opens
    its own ClaudeSDKClient and shares no state with the others, so the only
    reason to bound them at all is the provider's rate limits. Wall clock is the
    only thing concurrency changes -- the same prompts are sent at any value, so
    the token cost is identical.

    Two things must not become timing-dependent. Results are keyed in
    list_dimensions() order rather than completion order, so the written JSON is
    byte-identical whichever dimension finishes first. And a dimension that
    raises leaves an error value in its own slot instead of taking the rest of
    the sweep down with it, which matches how _run_single_turn already records a
    failed turn rather than propagating it."""
    output_directory = Path(output_directory)
    dimensions = list_dimensions()
    semaphore = asyncio.Semaphore(max(1, int(concurrency)))

    # One shared logger for the whole sweep -- every dimension's turns land in
    # the same judge-usage.jsonl, in whatever order they actually complete
    # (unlike evaluation-all.json, this file is a log, not a keyed result, so
    # completion-order interleaving is fine and expected). Safe without a
    # lock: asyncio is single-threaded, and TokenLogger's write+flush never
    # awaits mid-call, so two concurrent dimension tasks can't interleave
    # inside one write.
    logger = TokenLogger(output_directory / USAGE_LOG_FILENAME)
    logger.log(
        "run_start", mode="evaluate_all", dimensions=dimensions, model=model, effort=effort,
        protocol=protocol, concurrency=concurrency,
    )

    async def _guarded(dimension):
        async with semaphore:
            try:
                return await evaluate_async(
                    dimension, output_directory, model=model, effort=effort,
                    dangerously_skip_permissions=dangerously_skip_permissions,
                    write_result=False, protocol=protocol,
                    logger=logger,
                )
            except Exception as exc:
                logger.log("dimension_error", dimension=dimension,
                           error=type(exc).__name__, detail=str(exc))
                print(_line(dimension, "FAILED: {}: {}".format(type(exc).__name__, exc)))
                return {"error": "dimension raised {}".format(type(exc).__name__), "detail": str(exc)}

    try:
        # gather returns in the order the coroutines were passed, not the order they finished.
        settled = await asyncio.gather(*(_guarded(dimension) for dimension in dimensions))
    finally:
        logger.log("run_done")
        logger.close()
    results = dict(zip(dimensions, settled))

    _write_result(output_directory, output_name or "evaluation-all", model, protocol, results)
    return results


def evaluate(dimension, output_directory, model=None, effort=None,
              dangerously_skip_permissions=False, protocol="auto", output_name=None):
    """Sync wrapper around evaluate_async."""
    return asyncio.run(
        evaluate_async(
            dimension, output_directory, model=model, effort=effort,
            dangerously_skip_permissions=dangerously_skip_permissions,
            protocol=protocol, output_name=output_name,
        )
    )


def evaluate_all(output_directory, model=None, effort=None,
                  dangerously_skip_permissions=False, protocol="auto",
                  concurrency=DEFAULT_CONCURRENCY, output_name=None):
    """Sync wrapper around evaluate_all_async."""
    return asyncio.run(
        evaluate_all_async(
            output_directory, model=model, effort=effort,
            dangerously_skip_permissions=dangerously_skip_permissions,
            protocol=protocol,
            concurrency=concurrency, output_name=output_name,
        )
    )


def _build_parser():
    parser = argparse.ArgumentParser(description="Run an LLM-as-judge dimension over a course output directory.")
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
        "--concurrency", type=int, default=DEFAULT_CONCURRENCY, metavar="N",
        help="How many dimensions --all evaluates at once (default {}); ignored without --all. "
        "This shortens wall clock and nothing else: the same prompts are sent at every value, "
        "so the token cost of a sweep is identical whatever N is. Raising it risks the "
        "provider's rate limits; N=1 restores the old serial run.".format(DEFAULT_CONCURRENCY),
    )
    parser.add_argument("--model", default="sonnet", help="e.g. sonnet, opus, haiku, claude-sonnet-5.")
    parser.add_argument(
        "--protocol", choices=("auto", "checklist", "verdict"), default="auto",
        help="auto (default): closed checklist where a dimension declares one, open-ended verdict "
        "elsewhere. verdict: force the open-ended protocol even on a dimension that declares a "
        "checklist. checklist: fail rather than fall back on a dimension that has no checklist.",
    )
    parser.add_argument("--effort", default=None, help="low, medium, high, xhigh, max.")
    parser.add_argument(
        "--dangerously-skip-permissions",
        action="store_true",
        help="permission_mode=bypassPermissions instead of acceptEdits. Only matters for dimensions "
        "that allow WebSearch/WebFetch; this just removes the prompt-approval step for those.",
    )
    parser.add_argument(
        "--output-name",
        default=None,
        help="Override the output filename stem (default: evaluation-<dimension>, or evaluation-all with --all). "
        "Still written as <name>--<tag>.json plus the untagged <name>.json alias.",
    )
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.all and args.dimension:
        parser.error("dimension is not allowed together with --all.")
    if not args.all and not args.dimension:
        parser.error("dimension is required unless --all is given.")
    if args.concurrency < 1:
        parser.error("--concurrency must be at least 1.")

    if args.all:
        result = evaluate_all(
            args.output_directory,
            model=args.model,
            effort=args.effort,
            dangerously_skip_permissions=args.dangerously_skip_permissions,
            protocol=args.protocol,
            concurrency=args.concurrency,
            output_name=args.output_name,
        )
    else:
        result = evaluate(
            args.dimension,
            args.output_directory,
            model=args.model,
            effort=args.effort,
            dangerously_skip_permissions=args.dangerously_skip_permissions,
            protocol=args.protocol,
            output_name=args.output_name,
        )
    print(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
