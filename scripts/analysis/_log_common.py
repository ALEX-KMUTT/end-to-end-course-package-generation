#!/usr/bin/env python
"""
Shared helpers for the scripts/analysis/ tools (JSONL loading, transcript
discovery, UTF-8 stdout) -- not meant to be invoked directly. Also collapses
pipeline-trace.jsonl's raw hook payloads (discriminated by `hook_event_name`)
into one action per line for format-trace.jsonl.

Agent attribution reads `agent_type`/`agent_id` off each record and joins
Pre/Post tool pairs on `tool_use_id`, since SubagentStart/SubagentStop can be
unmatched or overlapping.
"""

import json
import sys
from datetime import datetime
from pathlib import Path

MAX_PREVIEW_CHARS = 160
MAX_MESSAGE_CHARS = 500

PRIMARY_INPUT_FIELD = {
    "Bash": "command",
    "Read": "file_path",
    "Write": "file_path",
    "Edit": "file_path",
    "Glob": "pattern",
    "Grep": "pattern",
}

TOOL_EVENTS = ("PreToolUse", "PostToolUse", "PostToolUseFailure")


def ensure_utf8_stdout():
    """Reconfigure stdout/stderr to UTF-8 if the platform default can't encode
    it (Windows' cp1252 console, mainly) -- call before printing any output
    that might contain non-ASCII glyphs (Thai course content, box-drawing
    characters, etc)."""
    if sys.stdout.encoding and sys.stdout.encoding.lower() != "utf-8":
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")


def iter_transcript_jsonl_files(output_dir: Path):
    """Every *.jsonl transcript file under <output_dir>/.claude/projects/,
    including subagents/ subfolders, sorted for deterministic processing.
    Empty if no transcripts were captured for this run."""
    projects_dir = Path(output_dir) / ".claude" / "projects"
    if not projects_dir.is_dir():
        return []
    return sorted(projects_dir.rglob("*.jsonl"))


def load_jsonl(filepath: Path):
    """Parse filepath as a stream of consecutive JSON values rather than
    strict one-object-per-newline: concurrent hook processes can leave a
    record without its trailing newline, gluing two records onto one
    physical line. A plain line-by-line reader would raise on that line and
    silently drop everything after it. An unparsable byte is skipped and
    reported instead of aborting the whole read."""
    records = []
    if not filepath.exists():
        return records
    try:
        with filepath.open("r", encoding="utf-8") as f:
            text = f.read()
    except OSError as e:
        print(f"Warning: Failed to read {filepath}: {e}", file=sys.stderr)
        return records

    decoder = json.JSONDecoder()
    idx = 0
    n = len(text)
    skipped = 0
    while idx < n:
        while idx < n and text[idx] in " \t\r\n":
            idx += 1
        if idx >= n:
            break
        try:
            obj, end = decoder.raw_decode(text, idx)
        except json.JSONDecodeError:
            # Resync past the bad byte and keep going.
            skipped += 1
            next_brace = text.find("{", idx + 1)
            idx = next_brace if next_brace != -1 else n
            continue
        records.append(obj)
        idx = end
    if skipped:
        print(f"Warning: {filepath}: resynced past {skipped} unparsable position(s)", file=sys.stderr)
    return records


def load_trace_records(output_dir: Path):
    """pipeline-trace.jsonl plus any overflow shards (see trace_collector.py),
    merged and sorted by `ts`."""
    records = load_jsonl(output_dir / "pipeline-trace.jsonl")
    for shard in sorted(output_dir.glob("pipeline-trace.jsonl.overflow-*.jsonl")):
        records.extend(load_jsonl(shard))
    records.sort(key=lambda r: r.get("ts", ""))
    return records


def compact_trace_overflow(output_dir: Path):
    """Fold overflow shards back into pipeline-trace.jsonl and delete them.
    Uses trace_collector's locked append so this is safe even if a build is
    still producing new shards. Never raises -- a failed compaction just
    leaves shards for next time. Returns the number folded in."""
    shards = sorted(output_dir.glob("pipeline-trace.jsonl.overflow-*.jsonl"))
    if not shards:
        return 0

    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "pipeline"))
    import trace_collector

    trace_path = output_dir / "pipeline-trace.jsonl"
    folded = 0
    for shard in shards:
        try:
            line = shard.read_text(encoding="utf-8")
        except OSError:
            continue
        if not line.strip():
            try:
                shard.unlink()
            except OSError:
                pass
            continue
        try:
            appended = trace_collector._append_line(trace_path, line)
        except OSError:
            appended = False
        if appended:
            try:
                shard.unlink()
                folded += 1
            except OSError:
                pass
    return folded


def write_jsonl(filepath: Path, records):
    with filepath.open("w", encoding="utf-8") as f:
        for record in records:
            f.write(json.dumps(record, ensure_ascii=False) + "\n")


def _truncate(value, limit=MAX_PREVIEW_CHARS):
    text = str(value)
    if len(text) > limit:
        return text[:limit].rstrip() + "…"
    return text


def _duration_seconds(ts_a, ts_b):
    try:
        return (datetime.fromisoformat(ts_b) - datetime.fromisoformat(ts_a)).total_seconds()
    except (ValueError, TypeError):
        return None


def _format_ts(ts):
    """"2026-07-16 06:16:39" instead of "2026-07-16T06:16:39.742+00:00"."""
    if not ts:
        return ts
    try:
        return datetime.fromisoformat(ts).strftime("%Y-%m-%d %H:%M:%S")
    except ValueError:
        return ts


def _describe_input(tool_name, tool_input):
    if not isinstance(tool_input, dict):
        return _truncate(tool_input) if tool_input else ""
    parts = []
    field = PRIMARY_INPUT_FIELD.get(tool_name)
    if field and field in tool_input:
        parts.append(_truncate(tool_input[field]))
    description = tool_input.get("description")
    if description and description not in parts:
        parts.append(f"({_truncate(description)})")
    if not parts:
        preview = ", ".join(f"{k}={_truncate(v)}" for k, v in tool_input.items())
        parts.append(_truncate(preview))
    return " ".join(parts)


def _tool_action_record(pre, post):
    base = pre or post
    tool_name = base.get("tool_name", "?")
    tool_input = (pre or {}).get("tool_input") or (post or {}).get("tool_input")

    record = {
        "ts": base.get("ts"),
        "agent": base.get("agent_type") or "main",
        "agent_id": base.get("agent_id"),
        "action": tool_name,
        "argument": _describe_input(tool_name, tool_input),
    }

    if post is None:
        record["status"] = "no_response"
    elif post.get("hook_event_name") == "PostToolUseFailure":
        record["status"] = "failed"

    if pre and post:
        seconds = _duration_seconds(pre.get("ts"), post.get("ts"))
        if seconds is not None:
            record["duration_s"] = round(seconds, 2)

    return record


def _other_action_record(record):
    hook_event = record.get("hook_event_name", "?")
    result = {
        "ts": record.get("ts"),
        "agent": record.get("agent_type") or "main",
        "agent_id": record.get("agent_id"),
        "action": hook_event,
    }
    if hook_event in ("Stop", "StopFailure"):
        result["argument"] = _truncate(record.get("last_assistant_message") or "", MAX_MESSAGE_CHARS)
    elif hook_event in ("SubagentStart", "SubagentStop"):
        result["argument"] = record.get("agent_id") or "?"
    else:
        result["argument"] = ""
    return result


def build_action_records(records):
    """Collapse raw hook payloads into one action per line, sorted by `ts`
    so concurrent subagents interleave in real chronological order."""
    pre_by_id = {}
    post_by_id = {}
    standalone = []  # tool events with no tool_use_id, plus non-tool events

    for record in records:
        hook_event = record.get("hook_event_name")
        tool_use_id = record.get("tool_use_id")
        if hook_event == "PreToolUse" and tool_use_id:
            pre_by_id[tool_use_id] = record
        elif hook_event in ("PostToolUse", "PostToolUseFailure") and tool_use_id:
            post_by_id[tool_use_id] = record
        elif hook_event == "PreToolUse":
            standalone.append(_tool_action_record(record, None))
        elif hook_event in ("PostToolUse", "PostToolUseFailure"):
            standalone.append(_tool_action_record(None, record))
        else:
            standalone.append(_other_action_record(record))

    actions = [_tool_action_record(pre, post_by_id.get(tool_use_id)) for tool_use_id, pre in pre_by_id.items()]
    actions.extend(
        _tool_action_record(None, post)
        for tool_use_id, post in post_by_id.items()
        if tool_use_id not in pre_by_id
    )
    actions.extend(standalone)

    # Sort on the raw ts before reformatting so same-second events stay ordered.
    actions.sort(key=lambda r: r.get("ts") or "")
    for action in actions:
        action["ts"] = _format_ts(action.get("ts"))
    return actions
