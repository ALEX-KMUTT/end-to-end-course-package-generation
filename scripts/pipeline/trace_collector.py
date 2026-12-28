#!/usr/bin/env python
"""
Pipeline trace hook for the instructional-course-builder plugin.

Registered in hooks/hooks.json against every tool/subagent/stop event, so it
must cost nothing when no build is running and never fail loudly (nothing
raises past main(); registered "async": true). Scoped via the pointer file
`<cwd>/.claude-course-trace-target`: build-course writes it, teaching-faculty
deletes it, and its absence means skip.

The first hook event to see an unbound pointer claims it by appending its
`session_id` as a second line; later events from other sessions in the same
cwd skip the write instead of contaminating the trace. build-course rewrites
the pointer's first line on every bootstrap/resume, dropping stale bindings.

Concurrent hooks append under a bounded cross-process lock. If the lock
can't be taken, the record goes to its own overflow shard, and later hook
firings fold pending shards back into the main file. Shards left after the
last hook are compacted by compact_trace_overflow in
scripts/analysis/_log_common.py (run via scripts/analysis/postprocess_sdk_logs.py).

Input:  hook JSON on stdin.
Output: <OUTPUT_DIR>/pipeline-trace.jsonl (plus transient overflow shards).
"""

import json
import os
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path

POINTER_FILENAME = ".claude-course-trace-target"
TRACE_FILENAME = "pipeline-trace.jsonl"

# Bounded so a stuck writer can't hang the real tool call. Past this,
# _append_line returns False and the caller falls back to _write_overflow.
_LOCK_TIMEOUT_S = 2.0
_LOCK_POLL_S = 0.02

if sys.platform == "win32":
    import msvcrt

    def _acquire_lock(handle, timeout=_LOCK_TIMEOUT_S):
        # LK_NBLCK fails immediately (LK_LOCK retries internally up to 10s,
        # defeating the timeout) so this loop's own deadline governs the wait.
        deadline = time.monotonic() + timeout
        handle.seek(0)
        while time.monotonic() < deadline:
            try:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                return True
            except OSError:
                time.sleep(_LOCK_POLL_S)
        return False

    def _release_lock(handle):
        handle.seek(0)
        msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)

    def _append_line(path, line):
        """True if appended under the lock; False if the lock couldn't be
        acquired within _LOCK_TIMEOUT_S -- callers must fall back, not treat
        this as a silent success."""
        if not path.exists():
            path.touch()
        with path.open("r+b") as handle:
            if not _acquire_lock(handle):
                return False
            try:
                handle.seek(0, os.SEEK_END)
                handle.write(line.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                _release_lock(handle)
            return True

else:
    import fcntl

    def _acquire_lock(handle, timeout=_LOCK_TIMEOUT_S):
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            try:
                fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                return True
            except OSError:
                time.sleep(_LOCK_POLL_S)
        return False

    def _release_lock(handle):
        fcntl.flock(handle.fileno(), fcntl.LOCK_UN)

    def _append_line(path, line):
        with path.open("ab") as handle:
            if not _acquire_lock(handle):
                return False
            try:
                handle.write(line.encode("utf-8"))
                handle.flush()
                os.fsync(handle.fileno())
            finally:
                _release_lock(handle)
            return True


def _claim_owner_session(pointer_path, session_id):
    """First hook event to see an unbound pointer claims it for `session_id`,
    written as the pointer file's second line; later calls return the
    existing binding instead of overwriting it. Returns the owning
    session_id (this one, if just claimed) or None if the lock couldn't be
    acquired -- callers must fail open on None, not treat it as unbound,
    since a real binding may already exist and just be unreadable right now.
    """
    try:
        with pointer_path.open("r+b") as handle:
            if not _acquire_lock(handle):
                return None
            try:
                handle.seek(0)
                raw = handle.read().decode("utf-8-sig", errors="replace")
                lines = raw.splitlines()
                output_dir = lines[0].strip() if lines else ""
                if len(lines) > 1 and lines[1].strip():
                    return lines[1].strip()
                handle.seek(0)
                handle.write("{}\n{}\n".format(output_dir, session_id).encode("utf-8"))
                handle.truncate()
                handle.flush()
                os.fsync(handle.fileno())
                return session_id
            finally:
                _release_lock(handle)
    except OSError:
        return None


def _write_overflow(output_dir, line):
    """Last resort when _append_line can't get the lock in time: give this
    record its own file instead of dropping it. pid + random suffix
    guarantees no two overflow writers collide, so no lock is needed."""
    overflow_path = Path(output_dir) / "{}.overflow-{}-{}.jsonl".format(
        TRACE_FILENAME, os.getpid(), uuid.uuid4().hex[:8]
    )
    overflow_path.write_text(line, encoding="utf-8")


def _fold_pending_overflow(output_dir, trace_path):
    """Run just before this process appends its own record: fold earlier
    overflow shards back into the main file, oldest first (best-effort
    ordering via filename). Stops at the first shard it can't place, since
    that means the lock is contended again -- leave the rest for the next
    hook or for postprocess-time compaction."""
    try:
        shards = sorted(Path(output_dir).glob("{}.overflow-*.jsonl".format(TRACE_FILENAME)))
    except OSError:
        return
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
        if _append_line(trace_path, line):
            try:
                shard.unlink()
            except OSError:
                pass
        else:
            break


def _resolve_output_dir(cwd):
    pointer = Path(cwd) / POINTER_FILENAME
    if not pointer.is_file():
        return None
    try:
        # utf-8-sig strips a leading BOM (some Windows writers emit one);
        # an unstripped BOM glues onto the path and breaks every trace write.
        # Only the first line is the path -- a second line, if present, is
        # the owning session_id from _claim_owner_session, not part of it.
        lines = pointer.read_text(encoding="utf-8-sig").splitlines()
        output_dir = lines[0].strip() if lines else ""
    except OSError:
        return None
    return output_dir or None


def _build_record(payload):
    record = {"ts": datetime.now(timezone.utc).isoformat(timespec="milliseconds")}
    record.update(payload)
    return record


def main():
    try:
        payload = json.load(sys.stdin)
    except (ValueError, OSError):
        return
    if not isinstance(payload, dict):
        return

    cwd = payload.get("cwd") or "."
    output_dir = _resolve_output_dir(cwd)
    if not output_dir:
        return

    session_id = payload.get("session_id")
    if session_id:
        owner = _claim_owner_session(Path(cwd) / POINTER_FILENAME, session_id)
        if owner and owner != session_id:
            # Pointer belongs to a different Claude Code session sharing
            # this cwd (e.g. a manual review session) -- not this build.
            return

    try:
        trace_path = Path(output_dir) / TRACE_FILENAME
        trace_path.parent.mkdir(parents=True, exist_ok=True)
        _fold_pending_overflow(output_dir, trace_path)
        record = _build_record(payload)
        line = json.dumps(record, ensure_ascii=False) + "\n"
        if not _append_line(trace_path, line):
            _write_overflow(output_dir, line)
    except OSError:
        pass


if __name__ == "__main__":
    try:
        main()
    except Exception:
        # Must never surface an error into the real session.
        pass
