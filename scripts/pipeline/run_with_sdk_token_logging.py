#!/usr/bin/env python
"""
Run the instructional-course-builder build-course pipeline through the
Claude Agent SDK, logging token/cost usage from the SDK message stream.
Engine and options live in scripts/pipeline/_sdk_pipeline_runner.py.

Always passes --mode=full-auto (headless; hitl pauses would idle until
--max-minutes). Covers both a fresh build and resuming one: build-course
resumes at the first missing phase if output_directory already has a
course_information.md. Pass --session-id to resume the exact SDK session
instead. --skip-validation forwards build-course's flag of the same name
(instructional-designer and student skip their review) -- never the default.

Outputs (in <output-directory>): token-usage.jsonl, .claude/ transcripts,
the generated course package.

Requires: pip install claude-agent-sdk  (Python 3.10+)

Usage:
  python scripts/pipeline/run_with_sdk_token_logging.py <course-input.json> <output-directory> [options]

Example:
  python scripts/pipeline/run_with_sdk_token_logging.py course-input.json ./my-course-output \\
      --model sonnet --effort high --dangerously-skip-permissions
"""

import argparse
import asyncio
import sys

try:
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient
except ImportError:
    print(
        "[run_with_sdk_token_logging] claude-agent-sdk is not installed -- "
        "run `pip install claude-agent-sdk` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

from _sdk_pipeline_runner import add_common_options, build_options, cleanup_auth_files, run_pipeline

LABEL = "run_with_sdk_token_logging"


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Run build-course via the Agent SDK, logging token/cost usage as it streams in.",
    )
    parser.add_argument("course_input", help="Path to course-input.json.")
    parser.add_argument(
        "output_directory",
        help="Directory the pipeline writes into; token-usage.jsonl is appended here.",
    )
    parser.add_argument(
        "--skip-validation",
        action="store_true",
        help="Pass build-course's --skip-validation flag through -- instructional-designer "
        "and student bypass their own review everywhere they'd otherwise run.",
    )
    add_common_options(parser)
    return parser


async def main_async(args):
    prompt = "/instructional-course-builder:build-course {} {} --mode=full-auto".format(
        args.course_input, args.output_directory
    )
    if args.skip_validation:
        prompt += " --skip-validation"

    options, plugin_path = build_options(args, ClaudeAgentOptions)
    print("[{}] plugin: {}".format(LABEL, plugin_path))

    run_args = {
        "course_input": args.course_input,
        "output_directory": args.output_directory,
        "prompt": prompt,
        "model": args.model,
        "effort": args.effort,
        "disallowed_tools": args.disallowed_tools,
        "agent": args.agent,
        "permission_mode": options.permission_mode,
        "plugin_path": plugin_path,
        "cwd": args.cwd,
        "max_minutes": args.max_minutes,
        "mode": "full-auto",
        "resume_session_id": args.session_id,
        "skip_validation": args.skip_validation,
    }

    async with ClaudeSDKClient(options=options) as client:
        returncode = await run_pipeline(
            client, prompt, args.output_directory, args.max_minutes, LABEL, run_args=run_args
        )
    # Only after the client has fully closed -- output dirs get zipped/shared often.
    cleanup_auth_files(args.output_directory)
    return returncode


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
