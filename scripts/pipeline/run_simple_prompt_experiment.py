#!/usr/bin/env python
"""
Simple-prompt baseline: ONE ordinary prompt through claude_agent_sdk's
ClaudeSDKClient -- no pipeline, no skills, no verifier, no rubric, no
sub-agents.

Single turn only: no `agents=` (no delegation), no plugin/skill loading
(`setting_sources=[]`), one client.query that stops at the first
ResultMessage, with a "finish every file before you stop" trailer appended
to the prompt. Reuses _sdk_pipeline_runner's isolated-config-dir +
credential-copy machinery, so the run rides on this session's own login
(ANTHROPIC_API_KEY still works as a fallback).

Inputs:  --input course-input.json/.txt, --prompt <prompt>.md
Outputs (in --out): course-input.json/.txt and _prompt-as-sent.md (staged
  copies; a "course-input.json" reference in the prompt is rewritten to
  "course-input.txt" when --input is .txt), token-usage.jsonl, the generated
  course files, .claude/ transcripts.

Requires: pip install claude-agent-sdk  (Python 3.10+)

Usage:
  python scripts/pipeline/run_simple_prompt_experiment.py \\
      --input path/to/course-input.json \\
      --prompt scripts/pipeline/prompts/simple-prompt-v4.md \\
      --out ~/course-runs/my-course-simpleprompt \\
      --model sonnet --dangerously-skip-permissions
"""

import argparse
import asyncio
import hashlib
import shutil
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

try:
    from claude_agent_sdk import (
        AssistantMessage,
        ClaudeAgentOptions,
        ClaudeSDKClient,
        ResultMessage,
        SystemMessage,
    )
except ImportError:
    print(
        "[run_simple_prompt_experiment] claude-agent-sdk is not installed -- "
        "run `pip install claude-agent-sdk` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _sdk_pipeline_runner import (  # noqa: E402
    DEFAULT_DISALLOWED_TOOLS as _SHARED_DEFAULT_DISALLOWED_TOOLS,
    TokenLogger,
    cleanup_auth_files,
    setup_claude_config_dir,
)

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

LABEL = "run_simple_prompt_experiment"
REPO_ROOT = Path(__file__).resolve().parents[2]

# This arm is "no delegation at all": a single headless turn with no one left
# running to catch a background subagent's output once client.query() returns.
# Task must be disallowed by its registration name, not "Agent": the SDK
# registers the subagent-launch tool as "Task" in system:init's tools list even
# though the model's own tool_use blocks for it are named "Agent" (confirmed
# against claude_agent_sdk 0.2.144 / bundled Claude Code 2.1.246). Leaving Task
# enabled lets a run spawn `Agent(run_in_background=True)` subagents that get
# killed mid-write when the main turn's ResultMessage fires.
DEFAULT_DISALLOWED_TOOLS = _SHARED_DEFAULT_DISALLOWED_TOOLS + ",Task"

# Trailer appended after the prompt file's own text on every run.
SESSION_TRAILER = (
    "\n\n(Write the files into the current directory. This is a single "
    "headless turn -- there is no next turn and no one to report back to, "
    "so finish every file before you stop.)"
)


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Run the simple-prompt baseline (one ordinary prompt, no pipeline, no "
        "skills, no sub-agents) through the Claude Agent SDK, so it can reuse this session's "
        "own login instead of requiring a separately-billed ANTHROPIC_API_KEY the way a bare "
        "`claude -p` subprocess does. Single turn, no delegation, no plugin.",
    )
    parser.add_argument(
        "--input", required=True, help="Path to course-input.json or course-input.txt."
    )
    parser.add_argument("--prompt", required=True, help="Path to the simple-prompt .md file.")
    parser.add_argument(
        "--out",
        required=True,
        help="Run directory to create. course-input.json/.txt and _prompt-as-sent.md are copied "
        "in here; use a directory outside this repo so no "
        "project-level .claude/settings.json is ever nearby to accidentally load.",
    )
    parser.add_argument("--model", default=None, help="e.g. sonnet, opus, haiku, claude-sonnet-5.")
    parser.add_argument("--effort", default=None, help="low, medium, high, xhigh, max.")
    parser.add_argument(
        "--disallowed-tools",
        default=DEFAULT_DISALLOWED_TOOLS,
        help="Comma-separated built-in tool names to disable. Defaults to tools a headless run "
        "can never usefully call (AskUserQuestion, ExitPlanMode/EnterPlanMode, NotebookEdit), "
        "plus Task -- this arm is single-turn with no delegation by design, and Task (not "
        "'Agent': see the DEFAULT_DISALLOWED_TOOLS comment above) is the Agent tool's actual "
        "registration name, so disallowing it blocks sub-agent spawning outright rather than "
        "just discouraging it in prose. Everything else (Read, Write, Bash, ...) stays "
        "available, matching a plain `claude -p` session's default tool set minus delegation; "
        "pass an empty string to disable nothing.",
    )
    parser.add_argument(
        "--dangerously-skip-permissions",
        action="store_true",
        help="permission_mode=bypassPermissions -- removes every human checkpoint.",
    )
    parser.add_argument(
        "--max-minutes",
        type=float,
        default=60.0,
        help="Wall-clock safety cap for this single turn. Default 60.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Stage course-input and the prompt into --out, print the exact prompt text that "
        "would be sent, and exit -- no SDK session, no ~/.claude credential copy.",
    )
    return parser


INPUT_SUFFIXES = (".json", ".txt")


def _stage_run_directory(output_directory, input_path, prompt_path):
    """Copy course-input.json/.txt and the prompt file into output_directory
    so the prompt's own
    "course-input.json in this folder" line resolves to a real file the
    model can Read, and the exact wording sent always travels with the run.
    The staged filename keeps input_path's own extension (.json or .txt);
    callers must rewrite any "course-input.json" reference in the prompt
    text to match when input_path isn't .json.
    Returns (staged_input_path, staged_prompt_path)."""
    output_directory.mkdir(parents=True, exist_ok=True)
    staged_input = output_directory / f"course-input{input_path.suffix}"
    staged_prompt = output_directory / "_prompt-as-sent.md"
    shutil.copyfile(input_path, staged_input)
    shutil.copyfile(prompt_path, staged_prompt)
    return staged_input, staged_prompt


async def main_async(args):
    if load_dotenv is not None:
        load_dotenv(REPO_ROOT / ".env")

    input_path = Path(args.input)
    prompt_path = Path(args.prompt)
    output_directory = Path(args.out)
    if not input_path.is_file():
        raise SystemExit(f"[{LABEL}] no such input: {input_path}")
    if input_path.suffix not in INPUT_SUFFIXES:
        raise SystemExit(
            f"[{LABEL}] --input must be {' or '.join(INPUT_SUFFIXES)}, got: {input_path.suffix}"
        )
    if not prompt_path.is_file():
        raise SystemExit(f"[{LABEL}] no such prompt: {prompt_path}")

    staged_input, staged_prompt = _stage_run_directory(output_directory, input_path, prompt_path)

    prompt_text = staged_prompt.read_text(encoding="utf-8").rstrip("\n") + SESSION_TRAILER
    if staged_input.name != "course-input.json":
        prompt_text = prompt_text.replace("course-input.json", staged_input.name)

    if args.dry_run:
        print(f"[{LABEL}] dry run -- staged {staged_input} and {staged_prompt}, no SDK call made.")
        print("=" * 88)
        print(prompt_text)
        print("=" * 88)
        return 0

    claude_config_dir = setup_claude_config_dir(output_directory, label=LABEL)
    disallowed_tools = [t.strip() for t in args.disallowed_tools.split(",") if t.strip()]

    options = ClaudeAgentOptions(
        model=args.model,
        effort=args.effort,
        disallowed_tools=disallowed_tools,
        # No agents=, no plugins=: this arm has nothing to delegate to and no
        # skill library to load. setting_sources=[] additionally makes sure
        # a project-level .claude/settings.json is never picked up even if
        # --out is ever pointed inside this repo.
        setting_sources=[],
        permission_mode="bypassPermissions" if args.dangerously_skip_permissions else None,
        cwd=str(output_directory),
        env={"CLAUDE_CONFIG_DIR": str(claude_config_dir)},
    )

    run_args = {
        "input": str(input_path),
        "prompt": {
            "file": str(prompt_path),
            "sha256": hashlib.sha256(prompt_path.read_bytes()).hexdigest()[:12],
        },
        "output_directory": str(output_directory),
        "model": args.model,
        "effort": args.effort,
        "disallowed_tools": args.disallowed_tools,
        "permission_mode": options.permission_mode,
        "max_minutes": args.max_minutes,
        "mode": "simple-prompt",
    }

    token_logger = TokenLogger(output_directory / "token-usage.jsonl")
    token_logger.log("run_start", **run_args)
    print(f"[{LABEL}] writing {output_directory}/token-usage.jsonl")
    for key, value in run_args.items():
        print(f"  {key}: {value}")

    deadline = asyncio.get_event_loop().time() + args.max_minutes * 60
    returncode = 1
    try:
        async with ClaudeSDKClient(options=options) as client:
            await client.query(prompt_text)
            messages = client.receive_messages()
            while True:
                remaining = deadline - asyncio.get_event_loop().time()
                if remaining <= 0:
                    token_logger.log("timeout", max_minutes=args.max_minutes)
                    print(f"[{LABEL}] wall-clock cap ({args.max_minutes} min) reached -- stopping.")
                    break
                try:
                    message = await asyncio.wait_for(messages.__anext__(), timeout=remaining)
                except asyncio.TimeoutError:
                    token_logger.log("timeout", max_minutes=args.max_minutes)
                    print(f"[{LABEL}] wall-clock cap ({args.max_minutes} min) reached -- stopping.")
                    break
                except StopAsyncIteration:
                    print(f"[{LABEL}] session stream ended")
                    break

                if isinstance(message, SystemMessage) and message.subtype == "init":
                    token_logger.handle_system_init(message)
                elif isinstance(message, AssistantMessage):
                    token_logger.handle_assistant(message)
                elif isinstance(message, ResultMessage):
                    token_logger.handle_result(message)
                    # This arm is single-turn by design --
                    # the first ResultMessage IS the end of the run, not a
                    # checkpoint to poll past.
                    token_logger.log("turn_complete")
                    print(f"[{LABEL}] single turn complete.")
                    returncode = 0
                    break
    except KeyboardInterrupt:
        print(f"[{LABEL}] interrupted")
        returncode = 130
    except Exception as exc:
        print(f"[{LABEL}] session ended with an error: {exc}", file=sys.stderr)
        returncode = 1
    finally:
        token_logger.close()

    cleanup_auth_files(output_directory)
    print(f"[{LABEL}] done -- token usage written to {output_directory}/token-usage.jsonl")
    return returncode


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    return asyncio.run(main_async(args))


if __name__ == "__main__":
    raise SystemExit(main())
