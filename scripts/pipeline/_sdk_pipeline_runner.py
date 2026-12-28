#!/usr/bin/env python
"""
Shared engine behind scripts/pipeline/run_with_sdk_token_logging.py and
scripts/pipeline/run_simple_prompt_experiment.py -- not meant to be invoked
directly.

Uses ClaudeSDKClient, not one-shot query(): teaching-faculty backgrounds
agents and reacts to them in later turns of the same session, so the first
ResultMessage doesn't mean the pipeline finished. run_pipeline() keeps
receive_messages() open until course-build-todolist.md has no unchecked
items or the wall-clock cap is hit. Known gap: an AskUserQuestion mid-phase
(bypassPermissions doesn't cover it) idles the run until that cap.

Each session gets CLAUDE_CONFIG_DIR pointed at <output_directory>/.claude so
transcripts land in the course output folder. Because that hides the caller's
stored OAuth login, .credentials.json (refreshToken redacted) and .claude.json
are copied into the isolated dir so the subprocess rides on the same login;
ANTHROPIC_API_KEY, if set, still works unchanged.

Outputs (in <output_directory>): token-usage.jsonl, .claude/ transcripts.
"""

import asyncio
import dataclasses
import json
import os
import re
import shutil
import subprocess
import sys
from datetime import datetime, timezone
from pathlib import Path

from claude_agent_sdk import (
    AssistantMessage,
    ResultMessage,
    SystemMessage,
    ToolUseBlock,
)

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None  # python-dotenv not installed -- .env loading just no-ops

TOKEN_LOG_FILENAME = "token-usage.jsonl"
TODOLIST_FILENAME = "course-build-todolist.md"
REPO_ROOT = Path(__file__).resolve().parents[2]

# claude_agent_sdk's own subprocess transport default is 1 MiB
# (_DEFAULT_MAX_BUFFER_SIZE in claude_agent_sdk._internal.transport.subprocess_cli) -- too
# small for this pipeline, whose Agent-tool/tool-result messages routinely exceed it and
# abort the whole session with "JSON message exceeded maximum buffer size". 16 MiB comfortably
# covers a full module's slide-script/assessment content in one message.
DEFAULT_MAX_BUFFER_SIZE = 16 * 1024 * 1024

_UNCHECKED_RE = re.compile(r"^- \[ \]", re.MULTILINE)
_CHECKED_RE = re.compile(r"^- \[[xX]\]", re.MULTILINE)


def pipeline_is_complete(output_directory):
    """True once course-build-todolist.md has no unchecked items left."""
    todolist_path = Path(output_directory) / TODOLIST_FILENAME
    if not todolist_path.is_file():
        return False
    text = todolist_path.read_text(encoding="utf-8")
    if not _CHECKED_RE.search(text):
        return False  # template just copied in, or malformed
    return not _UNCHECKED_RE.search(text)


DEFAULT_DISALLOWED_TOOLS = "AskUserQuestion,ExitPlanMode,EnterPlanMode,NotebookEdit"


def add_common_options(parser):
    """Options shared by every entrypoint script built on this engine."""
    parser.add_argument("--model", default=None, help="e.g. sonnet, opus, haiku, claude-sonnet-5.")
    parser.add_argument("--effort", default=None, help="low, medium, high, xhigh, max.")
    parser.add_argument(
        "--disallowed-tools",
        default=DEFAULT_DISALLOWED_TOOLS,
        help="Comma-separated built-in tool names to disable. Defaults to tools this pipeline "
        "never needs (AskUserQuestion, ExitPlanMode/EnterPlanMode, NotebookEdit). Pass an empty "
        "string to disable nothing.",
    )
    parser.add_argument(
        "--agent",
        default=None,
        help="Agent for the session (e.g. teaching-faculty). Passed through as the CLI's "
        "--agent flag. Left unset by default so the session picks up the 'agent' key from "
        "<plugin-dir>/.claude/settings.json (currently teaching-faculty) instead.",
    )
    parser.add_argument(
        "--dangerously-skip-permissions",
        action="store_true",
        help="permission_mode=bypassPermissions -- removes every human checkpoint.",
    )
    parser.add_argument(
        "--plugin-dir", default=".", help="Plugin root directory. Defaults to this repo's root."
    )
    parser.add_argument(
        "--cwd", default=None, help="Session working directory. Defaults to the current directory."
    )
    parser.add_argument(
        "--max-minutes",
        type=float,
        default=240.0,
        help="Wall-clock safety cap. The session is stopped (run counts as incomplete) if "
        "course-build-todolist.md still has unchecked items once this elapses. Default 120.",
    )
    parser.add_argument(
        "--session-id",
        default=None,
        help="Resume this exact SDK session id (from <output_directory>/.claude/projects/.../<session_id>.jsonl) "
        "instead of relying on build-course's own resume-by-course_information.md detection. Use when a prior "
        "run died mid-phase and you want to continue the same transcript/session rather than start a fresh one.",
    )
    parser.add_argument(
        "--max-buffer-size",
        type=int,
        default=DEFAULT_MAX_BUFFER_SIZE,
        help="Max bytes claude_agent_sdk buffers for a single line of CLI subprocess stdout "
        "before raising 'JSON message exceeded maximum buffer size' (its own default is 1 MiB, "
        "too small for this pipeline's large tool-result/content messages). Default {} bytes "
        "({} MiB).".format(DEFAULT_MAX_BUFFER_SIZE, DEFAULT_MAX_BUFFER_SIZE // (1024 * 1024)),
    )
    return parser


def _read_macos_keychain_credentials():
    """On macOS, `claude /login` writes OAuth to the login Keychain instead
    of ~/.claude/.credentials.json (Linux-only plaintext file). Returns the
    parsed dict, or None if unavailable (best-effort)."""
    if sys.platform != "darwin":
        return None
    try:
        result = subprocess.run(
            ["security", "find-generic-password", "-s", "Claude Code-credentials", "-w"],
            capture_output=True,
            text=True,
            timeout=10,
        )
        if result.returncode != 0:
            return None
        return json.loads(result.stdout)
    except (OSError, ValueError, subprocess.TimeoutExpired):
        return None


def _copy_auth_files(claude_config_dir):
    """Best-effort copy of the caller's `claude /login` session into the new
    isolated CLAUDE_CONFIG_DIR, so this rides on the caller's Pro/Max
    subscription instead of requiring a separately-billed ANTHROPIC_API_KEY.
    Mirrors claude_agent_sdk's private session_resume._copy_auth_files
    (duplicated here since it's not a published helper). A missing/unreadable
    source file just means no copy; ANTHROPIC_API_KEY still works unchanged."""
    caller_config_dir = os.environ.get("CLAUDE_CONFIG_DIR")
    source_config_dir = Path(caller_config_dir) if caller_config_dir else Path.home() / ".claude"

    creds_src = source_config_dir / ".credentials.json"
    data = None
    if creds_src.is_file():
        try:
            data = json.loads(creds_src.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            data = None
    if data is None and not caller_config_dir:
        # Only fall back to the default-user Keychain entry when the caller
        # didn't point at some other CLAUDE_CONFIG_DIR -- a custom config dir
        # with no plaintext file means "no login there", not "check Keychain".
        data = _read_macos_keychain_credentials()

    if isinstance(data, dict):
        oauth = data.get("claudeAiOauth")
        if isinstance(oauth, dict):
            # Refresh token is single-use; dropping it here stops the
            # subprocess from consuming (and invalidating) the parent's.
            oauth.pop("refreshToken", None)
        try:
            (claude_config_dir / ".credentials.json").write_text(
                json.dumps(data), encoding="utf-8"
            )
        except OSError:
            pass

    claude_json_src = (
        Path(caller_config_dir) / ".claude.json" if caller_config_dir else Path.home() / ".claude.json"
    )
    if claude_json_src.is_file():
        try:
            shutil.copyfile(claude_json_src, claude_config_dir / ".claude.json")
        except OSError:
            pass


def cleanup_auth_files(output_directory):
    """Delete credentials copied into <output_directory>/.claude/ once the
    session is done -- course output dirs get zipped/shared, so a live token
    left there is exposure. Call only after the SDK client has fully closed.
    Leaves projects/ and .claude.json alone; best-effort."""
    claude_config_dir = Path(output_directory) / ".claude"
    creds_path = claude_config_dir / ".credentials.json"
    try:
        creds_path.unlink()
    except OSError:
        pass


def setup_claude_config_dir(output_directory, label="_sdk_pipeline_runner", require_credentials=True):
    """mkdir <output_directory>/.claude, best-effort copy the caller's login
    into it (_copy_auth_files), and -- unless require_credentials=False --
    fail loudly if neither that copy nor ANTHROPIC_API_KEY leaves the
    isolated session with any way to authenticate. Shared by every SDK
    entrypoint (run_with_sdk_token_logging.py via build_options,
    run_llm_judge.py directly) so they don't each reimplement this setup
    with their own (previously inconsistent) credential checking."""
    claude_config_dir = Path(output_directory) / ".claude"
    claude_config_dir.mkdir(parents=True, exist_ok=True)
    _copy_auth_files(claude_config_dir)

    if (
        require_credentials
        and not os.environ.get("ANTHROPIC_API_KEY")
        and not (claude_config_dir / ".credentials.json").is_file()
    ):
        raise SystemExit(
            f"[{label}] No credentials available for the isolated "
            "session: ANTHROPIC_API_KEY is unset and no ~/.claude/.credentials.json "
            "was found to copy. Run `claude` and `/login` once (Pro/Max subscription), "
            "or set ANTHROPIC_API_KEY (separately-billed API usage, https://console.anthropic.com) "
            "before running."
        )
    return claude_config_dir


def build_options(args, ClaudeAgentOptions):
    plugin_path = args.plugin_dir or str(REPO_ROOT)
    disallowed_tools = [t.strip() for t in args.disallowed_tools.split(",") if t.strip()]

    # Scope this session's config dir to <output_directory>/.claude instead of
    # ~/.claude, so transcripts (projects/<cwd>/<session_id>.jsonl and each
    # Agent-tool call's subagents/agent-*.jsonl) land directly under the
    # course output folder. trace_collector.py's hook-driven mirror stays as
    # a fallback for paths that don't set CLAUDE_CONFIG_DIR this way.
    #
    # A repo-root .env is opt-in for ANTHROPIC_API_KEY; load_dotenv never
    # overrides an already-set env var, so an explicit shell var still wins.
    if load_dotenv is not None:
        load_dotenv(REPO_ROOT / ".env")

    claude_config_dir = setup_claude_config_dir(args.output_directory)

    return ClaudeAgentOptions(
        plugins=[{"type": "local", "path": plugin_path}],
        model=args.model,
        effort=args.effort,
        disallowed_tools=disallowed_tools,
        permission_mode="bypassPermissions" if args.dangerously_skip_permissions else None,
        cwd=args.cwd,
        resume=args.session_id,
        max_buffer_size=args.max_buffer_size,
        extra_args={"agent": args.agent} if args.agent else {},
        env={
            # Headless/SDK runs don't get Explore/Plan/general-purpose's usual
            # value (fast codebase search, plan-mode research) since teaching-faculty
            # never runs interactively -- drop them so it can only delegate to the
            # plugin's own agents (instructional-designer, student).
            "CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS": "1",
            # fork is a separate mechanism from the built-in agents disabled
            # above -- on by default via server-side rollout (CLI >= 2.1.161)
            # independent of CLAUDE_AGENT_SDK_DISABLE_BUILTIN_AGENTS. Learning
            # materials development delegates each module to a fresh
            # teaching-faculty sub-agent instance (Agent tool, no fork) rather
            # than forking itself, so it's pinned off explicitly here instead
            # of left to depend on that rollout state for a headless run.
            "CLAUDE_CODE_FORK_SUBAGENT": "0",
            "CLAUDE_CONFIG_DIR": str(claude_config_dir),
        },
    ), plugin_path


def _usage_get(usage, key, default=None):
    """usage may be a dict or an attribute object -- handle either."""
    if usage is None:
        return default
    if isinstance(usage, dict):
        return usage.get(key, default)
    return getattr(usage, key, default)


def _to_plain(value):
    """Flatten an SDK dataclass/object into JSON-able data."""
    if dataclasses.is_dataclass(value) and not isinstance(value, type):
        return {k: _to_plain(v) for k, v in dataclasses.asdict(value).items()}
    if isinstance(value, dict):
        return {k: _to_plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_to_plain(v) for v in value]
    return value


def _now():
    return datetime.now(timezone.utc).isoformat(timespec="milliseconds")


class TokenLogger:
    """One JSONL record per assistant step plus one per result, flushed
    immediately so a killed run keeps everything up to its last step."""

    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self._handle = self.path.open("a", encoding="utf-8")
        self.session_id = None
        self._seen_message_ids = set()
        self._tool_use_agent = {}  # tool_use_id -> subagent_type, for Agent-tool invocations

    def _write(self, record):
        record = {"ts": _now(), "session_id": self.session_id, **record}
        record = {k: v for k, v in record.items() if v is not None}
        self._handle.write(json.dumps(record, ensure_ascii=False) + "\n")
        self._handle.flush()

    def handle_system_init(self, message):
        self.session_id = message.data.get("session_id")
        self._write(
            {
                "event": "session_init",
                "plugins": message.data.get("plugins"),
                "skills": message.data.get("skills"),
            }
        )

    def handle_assistant(self, message):
        for block in message.content:
            if isinstance(block, ToolUseBlock) and block.name == "Agent":
                block_input = block.input or {}
                subagent_type = block_input.get("subagent_type") or block_input.get("description")
                if subagent_type:
                    self._tool_use_agent[block.id] = subagent_type

        message_id = getattr(message, "message_id", None)
        if message_id is None or message_id in self._seen_message_ids:
            return
        self._seen_message_ids.add(message_id)

        usage = getattr(message, "usage", None)
        parent_id = getattr(message, "parent_tool_use_id", None)
        agent_type = self._tool_use_agent.get(parent_id, "main") if parent_id else "main"

        self._write(
            {
                "event": "step",
                "message_id": message_id,
                "agent_type": agent_type,
                "input_tokens": _usage_get(usage, "input_tokens"),
                "output_tokens": _usage_get(usage, "output_tokens"),
                "cache_creation_tokens": _usage_get(usage, "cache_creation_input_tokens"),
                "cache_read_tokens": _usage_get(usage, "cache_read_input_tokens"),
            }
        )

    def handle_result(self, message):
        self._write(
            {
                "event": "result",
                "subtype": message.subtype,
                "total_cost_usd": message.total_cost_usd,
                "usage": _to_plain(message.usage),
                "model_usage": _to_plain(getattr(message, "model_usage", None)),
            }
        )

    def log(self, event, **fields):
        self._write({"event": event, **fields})

    def close(self):
        self._handle.close()


async def run_pipeline(client, prompt, output_directory, max_minutes, label, run_args=None):
    """Send `prompt` and keep consuming receive_messages() across turns
    until pipeline_is_complete() or the wall-clock cap is hit. run_args, if
    given, is logged/printed up front for after-the-fact confirmation.
    Returns exit code: 0 complete, 1 incomplete/error, 130 interrupted."""
    token_log_path = Path(output_directory) / TOKEN_LOG_FILENAME
    logger = TokenLogger(token_log_path)
    print("[{}] writing {}".format(label, token_log_path))

    if run_args:
        logger.log("run_start", **run_args)
        print("[{}] run arguments:".format(label))
        for key, value in run_args.items():
            print("  {}: {}".format(key, value))

    deadline = asyncio.get_event_loop().time() + max_minutes * 60
    returncode = 1
    try:
        await client.query(prompt)
        messages = client.receive_messages()
        while True:
            remaining = deadline - asyncio.get_event_loop().time()
            if remaining <= 0:
                logger.log("timeout", max_minutes=max_minutes)
                print(
                    "[{}] wall-clock cap ({} min) reached -- stopping; "
                    "pipeline may still be incomplete.".format(label, max_minutes)
                )
                break
            try:
                message = await asyncio.wait_for(messages.__anext__(), timeout=remaining)
            except asyncio.TimeoutError:
                logger.log("timeout", max_minutes=max_minutes)
                print(
                    "[{}] wall-clock cap ({} min) reached -- stopping; "
                    "pipeline may still be incomplete.".format(label, max_minutes)
                )
                break
            except StopAsyncIteration:
                print("[{}] session stream ended".format(label))
                break

            if isinstance(message, SystemMessage) and message.subtype == "init":
                logger.handle_system_init(message)
            elif isinstance(message, AssistantMessage):
                logger.handle_assistant(message)
            elif isinstance(message, ResultMessage):
                logger.handle_result(message)
                # Only check completion right after a ResultMessage is logged --
                # checking on every message could break before that turn's own
                # ResultMessage came off the stream, dropping the trailing result row.
                if pipeline_is_complete(output_directory):
                    logger.log("pipeline_complete")
                    print(
                        "[{}] course-build-todolist.md has no unchecked items -- "
                        "pipeline complete.".format(label)
                    )
                    returncode = 0
                    break
    except KeyboardInterrupt:
        print("[{}] interrupted".format(label))
        returncode = 130
    except Exception as exc:
        print("[{}] session ended with an error: {}".format(label, exc), file=sys.stderr)
        returncode = 1
    finally:
        if returncode not in (0, 130) and not pipeline_is_complete(output_directory):
            print(
                "[{}] WARNING: session ended without course-build-todolist.md showing full "
                "completion -- treat this run as partial, not finished. "
                "Re-run run_with_sdk_token_logging.py against the same output_directory to "
                "pick it back up -- build-course detects the existing course_information.md "
                "and resumes at the first incomplete phase.".format(label)
            )
        logger.close()

    print("[{}] done -- token usage written to {}".format(label, token_log_path))
    return returncode
