#!/usr/bin/env python
"""
Render a run's pipeline-trace.jsonl and token-usage.jsonl (from
scripts/pipeline/run_with_sdk_token_logging.py) into readable reports.

A `result` record's totals are cumulative, so only the last one is used;
`step` records give an approximate per-agent breakdown. Transcript token
totals under .claude/projects/ are reported as an independent cross-check.

Outputs (in <output-directory>):
  format-trace.jsonl          one action per line (--trace-output)
  token-usage-summary.md      token/cost summary (--tokens-output)
  transcript-html/index.html  browsable archive via claude-code-log
                              (--skip-transcript-html to turn off;
                              --transcript-html-subdir, --transcript-detail,
                              --transcript-no-cache, --transcript-open-browser)

Usage:
  python scripts/analysis/postprocess_sdk_logs.py <output-directory> [options]

Examples:
  python scripts/analysis/postprocess_sdk_logs.py ./output_10
  python scripts/analysis/postprocess_sdk_logs.py ./output_10 --tokens-output usage.md
"""

import argparse
import os
import subprocess
import sys
from collections import OrderedDict
from pathlib import Path

from _log_common import (  # noqa: E402
    build_action_records,
    compact_trace_overflow,
    iter_transcript_jsonl_files,
    load_jsonl,
    load_trace_records,
    write_jsonl,
)

STEP_TOKEN_FIELDS = ["input_tokens", "output_tokens", "cache_creation_tokens", "cache_read_tokens"]
TRANSCRIPT_HTML_SUBDIR = "transcript-html"
TRANSCRIPT_DETAIL_LEVELS = ["full", "high", "low", "minimal", "user-only"]
TRANSCRIPT_USAGE_FIELD_MAP = {
    "input_tokens": "input_tokens",
    "output_tokens": "output_tokens",
    "cache_read_tokens": "cache_read_input_tokens",
    "cache_creation_tokens": "cache_creation_input_tokens",
}


def load_transcript_token_totals(output_dir):
    """Independent cross-check of session/model token totals, read straight
    from the Claude Code transcripts under <output_dir>/.claude/projects/
    (main session .jsonl plus each subagent's own .jsonl under its
    subagents/ subfolder).

    Unlike token-usage.jsonl's `result` records -- which only capture a
    session's cumulative usage if the SDK stream managed to emit a final
    ResultMessage -- each transcript line is flushed by Claude Code as the
    turn happens, so it keeps counting even if the process that was
    streaming token-usage.jsonl died or was replaced mid-run. This makes it
    the more reliable source for whether a run's *logged* total was actually
    complete, at the cost of having no `costUSD` field to report -- token
    counts only, no invented dollar figure.

    A message can appear more than once in a transcript (streaming
    re-writes the same line), so entries are deduped by the API's own
    message id before summing.
    """
    sessions = OrderedDict()
    jsonl_files = iter_transcript_jsonl_files(output_dir)
    if not jsonl_files:
        return sessions

    seen_message_ids = set()
    for jsonl_file in jsonl_files:
        for record in load_jsonl(jsonl_file):
            if record.get("type") != "assistant":
                continue
            message = record.get("message") or {}
            usage = message.get("usage")
            if not usage:
                continue
            message_id = message.get("id")
            if message_id:
                if message_id in seen_message_ids:
                    continue
                seen_message_ids.add(message_id)

            session_id = record.get("sessionId") or "unknown"
            session = sessions.setdefault(session_id, {"last_ts": None, "models": OrderedDict()})

            ts = record.get("timestamp")
            if ts and (session["last_ts"] is None or ts > session["last_ts"]):
                session["last_ts"] = ts

            model = message.get("model") or "?"
            model_totals = session["models"].setdefault(
                model, {field: 0 for field in TRANSCRIPT_USAGE_FIELD_MAP}
            )
            for field, usage_key in TRANSCRIPT_USAGE_FIELD_MAP.items():
                model_totals[field] += usage.get(usage_key) or 0

    return sessions


def _session_logged_tokens(result):
    """Sum of the 4 tracked token fields across a `result` record's
    model_usage, for comparison against the transcript-derived total."""
    if result is None:
        return 0
    total = 0
    for mu in (result.get("model_usage") or {}).values():
        total += (
            (mu.get("inputTokens") or 0)
            + (mu.get("outputTokens") or 0)
            + (mu.get("cacheReadInputTokens") or 0)
            + (mu.get("cacheCreationInputTokens") or 0)
        )
    return total


def _session_transcript_tokens(session):
    total = 0
    for model_totals in session["models"].values():
        total += sum(model_totals.values())
    return total


def summarize_sdk_tokens(records):
    """Per session: last `result` record's totals plus a per-agent_type
    `step` breakdown (approximate)."""
    sessions = OrderedDict()

    def _session(session_id):
        if session_id not in sessions:
            sessions[session_id] = {
                "last_result": None,
                "agents": OrderedDict(),
            }
        return sessions[session_id]

    for record in records:
        session_id = record.get("session_id") or "unknown"
        event = record.get("event")
        if event == "result":
            totals = _session(session_id)
            # Records arrive ts-ascending and are cumulative, so last one wins.
            totals["last_result"] = record
        elif event == "step":
            totals = _session(session_id)
            agent_type = record.get("agent_type") or "?"
            agent = totals["agents"].setdefault(
                agent_type, {"steps": 0, **{f: 0 for f in STEP_TOKEN_FIELDS}}
            )
            agent["steps"] += 1
            for field in STEP_TOKEN_FIELDS:
                agent[field] += record.get(field) or 0

    return sessions


def render_markdown(output_dir, sessions, transcript_sessions=None):
    """Session totals are based on .claude/ transcripts (tokens per model),
    which keep counting even if the SDK's `result`-record stream died
    mid-run. Cost (USD) is only ever known via token-usage.jsonl's `result`
    records (transcripts carry no costUSD), so it's attached from there when
    available and flagged as incomplete when the transcript shows more
    tokens than that `result` record accounted for."""
    transcript_sessions = transcript_sessions or OrderedDict()
    lines = [f"# Token Usage Summary — {output_dir}", ""]

    lines.append(
        "## Session totals (tokens from `.claude/` transcripts; cost from token-usage.jsonl's "
        "last `result` record, flagged when that record undercounts the transcript)"
    )
    lines.append("")
    lines.append("| Session | Outcome | Tokens | Cost (USD) | Models (transcript tokens) | Note |")
    lines.append("|---|---|---:|---:|---|---|")

    session_ids = list(transcript_sessions.keys())
    session_ids.extend(sid for sid in sessions if sid not in transcript_sessions)

    grand_cost = 0.0
    any_incomplete = False
    for session_id in session_ids:
        transcript_session = transcript_sessions.get(session_id)
        result = (sessions.get(session_id) or {}).get("last_result")
        logged_tokens = _session_logged_tokens(result)

        if transcript_session:
            transcript_tokens = _session_transcript_tokens(transcript_session)
            model_parts = [
                "{} (in={}, out={}, cache_read={}, cache_creation={})".format(
                    model,
                    totals["input_tokens"],
                    totals["output_tokens"],
                    totals["cache_read_tokens"],
                    totals["cache_creation_tokens"],
                )
                for model, totals in transcript_session["models"].items()
            ]
            models_str = "; ".join(model_parts) or "?"
        else:
            transcript_tokens = logged_tokens
            models_str = "(no transcript found under .claude/projects/)"

        if result is None:
            cost_str = "n/a"
            note = "no result record logged"
        else:
            cost = result.get("total_cost_usd") or 0.0
            grand_cost += cost
            if transcript_session and transcript_tokens > logged_tokens * 1.01:
                pct = ((transcript_tokens / logged_tokens) - 1) * 100 if logged_tokens else float("inf")
                cost_str = "${:.4f}*".format(cost)
                note = "*result log short by ~{:.0f}% tokens -- likely incomplete".format(pct)
                any_incomplete = True
            else:
                cost_str = "${:.4f}".format(cost)
                note = ""

        lines.append(
            "| `{}` | {} | {} | {} | {} | {} |".format(
                session_id,
                (result.get("subtype") if result else "?"),
                transcript_tokens,
                cost_str,
                models_str,
                note,
            )
        )

    total_note = " (excludes incomplete sessions -- true total is higher)" if any_incomplete else ""
    lines.append("| **TOTAL** | | | ${:.4f}{} | | |".format(grand_cost, total_note))

    lines.append("")
    lines.append("## Per-agent step breakdown (as-recorded, approximate -- see note)")
    lines.append("")
    lines.append("| Session | Agent | Steps | Input | Output | Cache Read | Cache Creation |")
    lines.append("|---|---|---:|---:|---:|---:|---:|")
    for session_id, data in sessions.items():
        for agent_type, agent in data["agents"].items():
            lines.append(
                "| `{}` | {} | {} | {} | {} | {} | {} |".format(
                    session_id,
                    agent_type,
                    agent["steps"],
                    agent["input_tokens"],
                    agent["output_tokens"],
                    agent["cache_read_tokens"],
                    agent["cache_creation_tokens"],
                )
            )

    lines.append("")
    lines.append(
        "> **Note:** `step` records capture each assistant message's usage as reported "
        "mid-stream by the Agent SDK, so the per-agent token columns above are "
        "approximate and will not sum to the session totals table -- use the totals "
        "table for actual cost/token accounting, and this one only to see which agent "
        "was doing the work."
    )

    return "\n".join(lines) + "\n"


def render_transcript_html(output_dir, out_subdir, detail, no_cache, open_browser):
    """Render <output_dir>/.claude/projects/ (already in claude-code-log's
    native layout, since _sdk_pipeline_runner.py scopes CLAUDE_CONFIG_DIR
    there) into a browsable HTML archive via claude-code-log. Soft-fails
    (warns, returns False) since this is enrichment on top of the trace/token
    reports, not something that should block them."""
    projects_dir = output_dir / ".claude" / "projects"
    if not projects_dir.is_dir():
        print(
            f"No {projects_dir} -- skipping HTML transcript rendering "
            "(only runs launched through _sdk_pipeline_runner.py get one).",
            file=sys.stderr,
        )
        return False

    try:
        import claude_code_log  # noqa: F401
    except ImportError:
        print(
            "claude-code-log not installed -- skipping HTML transcript rendering "
            "(pip install claude-code-log; https://github.com/daaain/claude-code-log).",
            file=sys.stderr,
        )
        return False

    html_out = output_dir / out_subdir
    html_out.mkdir(parents=True, exist_ok=True)

    cmd = [
        sys.executable, "-m", "claude_code_log.cli",
        "--all-projects",
        "--projects-dir", str(projects_dir),
        "-o", str(html_out),
        "--detail", detail,
    ]
    if no_cache:
        cmd.append("--no-cache")
    if open_browser:
        cmd.append("--open-browser")

    print(f"Rendering HTML transcripts from {projects_dir} into {html_out}...")
    # claude-code-log's output can include non-ASCII glyphs; Windows' default
    # cp1252 stdout can't encode them and would crash the subprocess.
    env = {**os.environ, "PYTHONIOENCODING": "utf-8"}
    result = subprocess.run(cmd, env=env)
    if result.returncode != 0:
        print(
            f"claude-code-log exited with code {result.returncode} -- HTML transcript rendering incomplete.",
            file=sys.stderr,
        )
        return False

    print(f"  Wrote {html_out / 'index.html'}")
    return True


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Render pipeline-trace.jsonl and token-usage.jsonl (SDK logging approach) into readable reports."
    )
    parser.add_argument("output_directory", help="Directory containing pipeline-trace.jsonl and token-usage.jsonl")
    parser.add_argument("--trace-output", default="format-trace.jsonl", help="Formatted trace filename (default: format-trace.jsonl)")
    parser.add_argument("--tokens-output", default="token-usage-summary.md", help="Token summary filename (default: token-usage-summary.md)")
    parser.add_argument(
        "--skip-transcript-html", action="store_true",
        help="Skip rendering .claude/projects/ into an HTML transcript archive via claude-code-log.",
    )
    parser.add_argument(
        "--transcript-html-subdir", default=TRANSCRIPT_HTML_SUBDIR,
        help=f"Subdirectory of output_directory to write the HTML transcript archive into (default: {TRANSCRIPT_HTML_SUBDIR})",
    )
    parser.add_argument(
        "--transcript-detail", default="full", choices=TRANSCRIPT_DETAIL_LEVELS,
        help="claude-code-log --detail level for the HTML archive (default: full -- everything, "
        "including tool calls and hook/system noise).",
    )
    parser.add_argument(
        "--transcript-no-cache", action="store_true",
        help="Pass --no-cache through to claude-code-log (force reprocessing every transcript).",
    )
    parser.add_argument(
        "--transcript-open-browser", action="store_true",
        help="Open the generated index.html when rendering finishes.",
    )

    args = parser.parse_args(argv)

    output_dir = Path(args.output_directory)
    trace_file = output_dir / "pipeline-trace.jsonl"
    token_file = output_dir / "token-usage.jsonl"

    print(f"Loading {trace_file} (plus any overflow shards)...")
    trace_records = load_trace_records(output_dir)
    print(f"  Loaded {len(trace_records)} records")

    folded = compact_trace_overflow(output_dir)
    if folded:
        print(f"  Folded {folded} overflow shard(s) back into {trace_file.name} and removed them")

    print(f"Loading {token_file}...")
    token_records = load_jsonl(token_file)
    print(f"  Loaded {len(token_records)} records")

    if trace_records:
        trace_output = output_dir / args.trace_output
        print(f"Writing {trace_output}...")
        write_jsonl(trace_output, build_action_records(trace_records))
    else:
        print("No pipeline-trace records found -- skipping formatted trace.", file=sys.stderr)

    sessions = summarize_sdk_tokens(token_records)
    print(f"Loading transcripts under {output_dir / '.claude' / 'projects'} for cross-check...")
    transcript_sessions = load_transcript_token_totals(output_dir)
    print(f"  Loaded usage for {len(transcript_sessions)} transcript session(s)")

    if sessions or transcript_sessions:
        tokens_output = output_dir / args.tokens_output
        print(f"Writing {tokens_output}...")
        tokens_output.write_text(
            render_markdown(output_dir, sessions, transcript_sessions), encoding="utf-8"
        )
    else:
        print("No token-usage records found -- skipping token summary.", file=sys.stderr)

    if not args.skip_transcript_html:
        render_transcript_html(
            output_dir,
            args.transcript_html_subdir,
            args.transcript_detail,
            args.transcript_no_cache,
            args.transcript_open_browser,
        )

    if not trace_records and not token_records:
        print("Nothing found in either file.", file=sys.stderr)
        return 1

    print("Done!")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
