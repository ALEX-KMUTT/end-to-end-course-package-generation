#!/usr/bin/env python
"""
Pre-fix content snapshot hook for the instructional-course-builder plugin.

Registered in hooks/hooks.json on PostToolUse (alongside trace_collector.py),
so it must cost nothing when no build is running and never fail loudly.
Scoped via the pointer file `<cwd>/.claude-course-trace-target` (build-course
writes it, teaching-faculty deletes it); its absence means skip. Standalone --
no import from trace_collector.py.

Whenever the just-written file matches
`<OUTPUT_DIR>/feedback/<checkpoint>-feedback-<round>.json` (instructional-designer
has just judged the current on-disk state, so a fix is about to be applied),
it copies every watched artifact's current bytes into
`<OUTPUT_DIR>/feedback/snapshots/<checkpoint>-round<round>-before/<flattened-name>`
and appends one line to `<OUTPUT_DIR>/feedback/snapshots-index.jsonl`.
Round N's "after" is round N+1's "before" (or the final on-disk file); that
pairing is done by scripts/analysis/diff_validator_rounds.py, not here.

Only reads watched artifacts and writes into its own `feedback/snapshots/`
subtree; never edits, moves, or deletes pipeline files.

Input: hook JSON on stdin.
"""

import hashlib
import json
import os
import re
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

POINTER_FILENAME = ".claude-course-trace-target"
SNAPSHOTS_DIRNAME = "snapshots"
INDEX_FILENAME = "snapshots-index.jsonl"

# Matches "<checkpoint>-feedback-<round>.json", e.g.
# "module-2-materials-feedback-3.json" -> checkpoint="module-2-materials", round=3
FEEDBACK_FILE_RE = re.compile(r"^(?P<checkpoint>.+)-feedback-(?P<round>\d+)\.json$")

_LOCK_TIMEOUT_S = 2.0
_LOCK_POLL_S = 0.02

if sys.platform == "win32":
    import msvcrt

    def _append_line_locked(path, line):
        """True if appended under the lock; False if the lock couldn't be
        acquired within _LOCK_TIMEOUT_S -- same contract as trace_collector.py's
        _append_line, duplicated here rather than shared so this collector has
        no runtime dependency on that module."""
        if not path.exists():
            path.touch()
        with path.open("r+b") as handle:
            deadline = time.monotonic() + _LOCK_TIMEOUT_S
            handle.seek(0)
            locked = False
            while time.monotonic() < deadline:
                try:
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    time.sleep(_LOCK_POLL_S)
            if not locked:
                return False
            try:
                handle.seek(0, os.SEEK_END)
                handle.write(line.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            return True

else:
    import fcntl

    def _append_line_locked(path, line):
        with path.open("ab") as handle:
            deadline = time.monotonic() + _LOCK_TIMEOUT_S
            locked = False
            while time.monotonic() < deadline:
                try:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    time.sleep(_LOCK_POLL_S)
            if not locked:
                return False
            try:
                handle.write(line.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
            return True


def _write_overflow(output_dir, line):
    """Last resort when the index lock can't be acquired in time: give this
    record its own file instead of dropping it (same pattern as
    trace_collector.py's overflow shards). pid + uuid suffix avoids needing a
    lock for this write."""
    import uuid
    overflow_path = Path(output_dir) / SNAPSHOTS_DIRNAME / "{}.overflow-{}-{}.jsonl".format(
        INDEX_FILENAME, os.getpid(), uuid.uuid4().hex[:8]
    )
    overflow_path.parent.mkdir(parents=True, exist_ok=True)
    overflow_path.write_text(line, encoding="utf-8")


def _resolve_output_dir(cwd):
    pointer = Path(cwd) / POINTER_FILENAME
    if not pointer.is_file():
        return None
    try:
        # utf-8-sig strips a leading BOM some Windows writers emit; an
        # unstripped BOM glues onto the path and breaks every downstream read.
        # Only the first line is the path -- trace_collector.py's session
        # binding may have appended an owning session_id as a second line.
        lines = pointer.read_text(encoding="utf-8-sig").splitlines()
        output_dir = lines[0].strip() if lines else ""
    except OSError:
        return None
    return output_dir or None


def _matches_feedback_write(file_path, output_dir):
    """True if file_path is `<output_dir>/feedback/<checkpoint>-feedback-<round>.json`.
    Returns (checkpoint, round) on match, else None -- resolved via Path so
    Windows path separators and case don't matter."""
    try:
        candidate = Path(file_path).resolve()
        feedback_dir = (Path(output_dir) / "feedback").resolve()
    except OSError:
        return None
    if candidate.parent != feedback_dir:
        return None
    match = FEEDBACK_FILE_RE.match(candidate.name)
    if not match:
        return None
    return match.group("checkpoint"), int(match.group("round"))


def _watched_artifacts(output_dir):
    """Every content file a validation checkpoint can judge: course_information.md
    at the package root, plus each module's slide-script.json and assessment.json.
    Yields (relative_posix_path, absolute_path) for files that currently exist --
    a checkpoint earlier in the build won't have module files yet, which is fine,
    just nothing to snapshot for those paths this round."""
    base = Path(output_dir)
    candidates = [base / "course_information.md"]
    modules_dir = base / "modules"
    if modules_dir.is_dir():
        for module_dir in sorted(modules_dir.iterdir()):
            if not module_dir.is_dir():
                continue
            candidates.append(module_dir / "slide-script.json")
            candidates.append(module_dir / "assessment.json")
    for path in candidates:
        if path.is_file():
            rel = path.relative_to(base).as_posix()
            yield rel, path


def _flatten(rel_path):
    """"modules/module-1/slide-script.json" -> "modules__module-1__slide-script.json"
    -- keeps every snapshot in one flat directory per round, no nested mkdir churn."""
    return rel_path.replace("/", "__")


def _snapshot_round(output_dir, checkpoint, round_num):
    snapshot_dir = Path(output_dir) / "feedback" / SNAPSHOTS_DIRNAME / "{}-round{}-before".format(
        checkpoint, round_num
    )
    files_recorded = []
    for rel_path, abs_path in _watched_artifacts(output_dir):
        try:
            content = abs_path.read_bytes()
        except OSError:
            continue
        snapshot_dir.mkdir(parents=True, exist_ok=True)
        dest = snapshot_dir / _flatten(rel_path)
        try:
            dest.write_bytes(content)
        except OSError:
            continue
        files_recorded.append({
            "path": rel_path,
            "sha256": hashlib.sha256(content).hexdigest(),
            "snapshot_path": dest.relative_to(Path(output_dir)).as_posix(),
        })
    return files_recorded


def main():
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return
    if not isinstance(payload, dict):
        return
    if payload.get("hook_event_name") != "PostToolUse":
        return
    if payload.get("tool_name") not in ("Write", "Edit", "MultiEdit"):
        return

    tool_input = payload.get("tool_input")
    file_path = tool_input.get("file_path") if isinstance(tool_input, dict) else None
    if not file_path:
        return

    cwd = payload.get("cwd") or "."
    output_dir = _resolve_output_dir(cwd)
    if not output_dir:
        return

    match = _matches_feedback_write(file_path, output_dir)
    if not match:
        return
    checkpoint, round_num = match

    try:
        files_recorded = _snapshot_round(output_dir, checkpoint, round_num)
        if not files_recorded:
            return
        record = {
            "ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds"),
            "checkpoint": checkpoint,
            "round": round_num,
            "trigger_file": file_path,
            "files": files_recorded,
        }
        line = json.dumps(record, ensure_ascii=False) + "\n"
        index_path = Path(output_dir) / "feedback" / INDEX_FILENAME
        index_path.parent.mkdir(parents=True, exist_ok=True)
        if not _append_line_locked(index_path, line):
            _write_overflow(output_dir, line)
    except OSError:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Must never surface an error into the real session.
        pass
