#!/usr/bin/env python
"""
Check a completed build's actual tool-call sequence against an expected-flow
spec in JSON.

Reads the .claude/ session + subagent transcripts (the complete SDK log,
unlike hook-written pipeline-trace.jsonl). Parent/child agent linkage comes
from each subagent's *.meta.json sidecar (parentAgentId/spawnDepth), not
SubagentStart/SubagentStop events.

Usage:
  python scripts/analysis/flow_conformance.py <output-directory> <flow.json> [--session SESSION_ID[,SESSION_ID...]] [--merge]

  --session  only check these session_id(s) (default: every session found)
  --merge    combine the matched sessions into one graph (root streams
             time-sorted, subagent trees merged) before checking -- use when
             a build was resumed across several sessions.

Flow spec: a flat list of named phases (see scripts/analysis/flow_examples/*.json).

  {
    "id": "m2-dev",                 unique name, used as a `parent` reference
    "parent": null,                 id of an earlier phase; null = root session.
                                     Siblings (same parent) are checked in list
                                     order by real timestamps; "order_check": false
                                     exempts a phase, and a shared "order_group"
                                     name marks concurrent siblings.
    "agent": "teaching-assistant",  substring match on the spawned subagent type;
                                     null = check in the parent's own scope.
    "occurrence": [1, 1],           which spawn-instances of this (parent, agent)
                                     pair the phase covers, 1-indexed: [1, null] =
                                     all, [2, null] = 2nd onward. Ignored when
                                     `agent` is null.
    "optional": false,              true = no lower bound on occurrences (or, when
                                     `agent` is null, every check becomes soft).
                                     A finite upper bound is always a hard cap.
    "agent_check": null,            check string that filters which spawned children
                                     count, by their OWN event stream -- for one agent
                                     type spawned for different purposes.
    "ordered": true,                false = checks may occur in any order
    "checks": ["Skill:slide-scripts-development", "Skill:assessment-development"]
  }

Check strings are "Tool" or "Tool:substring" (matched against the stringified
tool input). Prefix "?" makes a check optional; "|" joins alternatives, e.g.
"?Skill:slide-scripts-validation|Skill:assessment-validation". Listed checks
must occur as an ordered subsequence; unlisted calls are skipped over.
"""

import argparse
import json
import sys
from pathlib import Path

from _log_common import load_jsonl  # noqa: E402

ROOT_AGENT_ID = "__root__"


# ------------------------------------------------------------------ loading

def load_jsonl_tool_uses(path):
    """[{ts, tool, input}] for every tool_use block in an SDK transcript, in
    file order (== chronological)."""
    events = []
    for rec in load_jsonl(path):
        if rec.get("type") != "assistant":
            continue
        msg = rec.get("message") or {}
        for block in msg.get("content") or []:
            if isinstance(block, dict) and block.get("type") == "tool_use":
                events.append({
                    "ts": rec.get("timestamp"),
                    "tool": block.get("name"),
                    "input": block.get("input") or {},
                })
    return events


def searchable_text(tool, inp):
    if not isinstance(inp, dict):
        return f"{tool} {inp}"
    return tool + " " + " ".join(str(v) for v in inp.values())


class BuildGraph:
    """One or more sessions' root event streams (merged and time-sorted)
    plus every subagent's, linked by parentAgentId from the *.meta.json
    sidecars. A single course build can span multiple sessions (e.g. the
    user picks it back up in a new conversation), so subagents_dir/meta
    ids only need to be unique across whatever sessions are merged together
    -- which they are, since agent ids are per-invocation uuids."""

    def __init__(self, sessions):
        """sessions: list of (session_jsonl_path, subagents_dir) to merge."""
        root_events = []
        for session_jsonl_path, _ in sessions:
            root_events.extend(load_jsonl_tool_uses(session_jsonl_path))
        root_events.sort(key=lambda ev: ev["ts"] or "")

        self.events = {ROOT_AGENT_ID: root_events}
        self.meta = {}  # agent_id -> {agentType, description, parentAgentId, spawnDepth}
        self.children_of = {}  # parent_id -> [child_id, ...] in spawn order

        metas = []
        for _, subagents_dir in sessions:
            if not subagents_dir.exists():
                continue
            for meta_path in sorted(subagents_dir.glob("agent-*.meta.json")):
                agent_id = meta_path.name[len("agent-"):-len(".meta.json")]
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    continue
                self.meta[agent_id] = meta
                self.events[agent_id] = load_jsonl_tool_uses(meta_path.with_name(f"agent-{agent_id}.jsonl"))
                metas.append((agent_id, meta))

        def first_ts(agent_id):
            evs = self.events.get(agent_id) or []
            return evs[0]["ts"] if evs else ""

        metas.sort(key=lambda pair: first_ts(pair[0]) or "")
        for agent_id, meta in metas:
            parent = meta.get("parentAgentId") if meta.get("spawnDepth", 1) > 1 else ROOT_AGENT_ID
            self.children_of.setdefault(parent, []).append(agent_id)

    def label(self, agent_id):
        if agent_id == ROOT_AGENT_ID:
            return "root"
        meta = self.meta.get(agent_id, {})
        return meta.get("description") or f"{meta.get('agentType', '?')}:{agent_id}"

    def children_matching(self, parent_id, agent_substr):
        return [
            cid for cid in self.children_of.get(parent_id, [])
            if agent_substr in (self.meta.get(cid, {}).get("agentType") or "")
        ]


# ------------------------------------------------------------------ checks

def parse_check(raw):
    optional = raw.startswith("?")
    body = raw[1:] if optional else raw
    alts = []
    for alt in body.split("|"):
        if ":" in alt:
            tool, substr = alt.split(":", 1)
        else:
            tool, substr = alt, None
        alts.append((tool, substr))
    return optional, alts


def event_matches(ev, alts):
    for tool, substr in alts:
        if ev["tool"] != tool:
            continue
        if substr is None or substr in searchable_text(ev["tool"], ev["input"]):
            return True
    return False


def run_checks(events, start_cursor, checks, ordered, label, report):
    """Advance a cursor through `events` (from start_cursor) consuming
    `checks`. Returns the cursor after the last matched check."""
    if not ordered:
        farthest = start_cursor
        for raw in checks:
            optional, alts = parse_check(raw)
            idx = next((i for i in range(start_cursor, len(events)) if event_matches(events[i], alts)), -1)
            if idx < 0:
                if not optional:
                    report.fail(f"[{label}] expected {raw!r} not found")
                continue
            report.ok(f"[{label}] {raw}", events[idx]["ts"])
            farthest = max(farthest, idx + 1)
        return farthest

    cursor = start_cursor
    for raw in checks:
        optional, alts = parse_check(raw)
        idx = next((i for i in range(cursor, len(events)) if event_matches(events[i], alts)), -1)
        if idx < 0:
            if not optional:
                report.fail(f"[{label}] expected {raw!r} not found after position {cursor}")
            continue
        report.ok(f"[{label}] {raw}", events[idx]["ts"])
        cursor = idx + 1
    return cursor


class Report:
    """One ordered stream of entries, OK and FAIL interleaved in the order
    they're produced -- which follows phase-list order, since phases are
    walked in file order and each phase's own checks are appended in order
    as they're matched (or fail to be). Printing this stream directly (not
    bucketing all OKs before all FAILs) is what makes the report read in
    the same order as the JSON spec."""

    def __init__(self):
        self.entries = []  # [{"kind": "OK"|"FAIL", "text": str, "ts": str|None}]

    def ok(self, label, ts):
        self.entries.append({"kind": "OK", "text": label, "ts": ts})

    def fail(self, msg):
        self.entries.append({"kind": "FAIL", "text": msg, "ts": None})

    @property
    def violations(self):
        return [e["text"] for e in self.entries if e["kind"] == "FAIL"]


def parse_occurrence(spec):
    if spec is None:
        return 1, 1
    lo, hi = spec
    return lo, hi


# ------------------------------------------------------------------ engine

def _span(entries):
    """(min_ts, max_ts) over a slice of Report entries, OK ones with a ts.
    None if there's nothing usable -- an absent/skipped-optional phase has
    no span and can't be ordered against anything."""
    stamps = [e["ts"] for e in entries if e["kind"] == "OK" and e["ts"]]
    if not stamps:
        return None
    return min(stamps), max(stamps)


def run_flow(graph, phases, report):
    resolved = {}       # phase id -> [agent_id, ...] instances this phase covers
    cursors = {}         # agent_id -> next unread event index (shared across phases in the same scope)
    child_cache = {}      # (parent_instance, agent_substr) -> [child_id, ...] (full list, before occurrence slicing)
    last_sibling = {}     # parent_id -> (phase_id, max_ts) of the latest ordered sibling seen so far

    by_id = {}
    for phase in phases:
        pid = phase["id"]
        if pid in by_id:
            raise ValueError(f"duplicate phase id: {pid!r}")
        by_id[pid] = phase

    # Several phases can deliberately share one spawn pool (e.g. module-dev-1..4
    # all slice occurrence ranges out of the same "teaching-assistant spawned
    # under root" pool). The upper-bound check below must cap against the pool
    # as a whole -- the max `hi` any phase sharing that (parent, agent,
    # agent_check) triple declares -- not each individual phase's own `hi`,
    # or a legitimately shared pool would false-fail on its earliest slice.
    pool_max_hi = {}
    pool_unbounded = set()
    for phase in phases:
        if phase.get("agent") is None:
            continue
        key = (phase.get("parent"), phase.get("agent"), phase.get("agent_check"))
        p_lo, p_hi = parse_occurrence(phase.get("occurrence"))
        if p_hi is None:
            pool_unbounded.add(key)
        else:
            pool_max_hi[key] = max(pool_max_hi.get(key, 0), p_hi)
    excess_checked = set()

    for phase in phases:
        pid = phase["id"]
        parent_id = phase.get("parent")
        agent_substr = phase.get("agent")
        ordered = phase.get("ordered", True)
        checks = phase.get("checks", [])
        lo, hi = parse_occurrence(phase.get("occurrence"))
        checkpoints_before = len(report.entries)

        if parent_id is None:
            parent_instances = [ROOT_AGENT_ID]
        else:
            if parent_id not in resolved:
                raise ValueError(f"phase {pid!r} references parent {parent_id!r} before it's defined")
            parent_instances = resolved[parent_id]

        if agent_substr is None:
            # Same scope as parent -- just keep checking the same instance(s).
            # `occurrence` doesn't apply here (nothing is being spawned); use
            # "optional": true to make every check in the phase soft instead.
            if phase.get("optional"):
                checks = [c if c.startswith("?") else "?" + c for c in checks]
            instances = parent_instances
            for inst in instances:
                label = f"{graph.label(inst)} / {pid}"
                start = cursors.get(inst, 0)
                cursors[inst] = run_checks(graph.events.get(inst, []), start, checks, ordered, label, report)
            resolved[pid] = instances
            _check_sibling_order(phase, parent_id, checkpoints_before, report, last_sibling)
            continue

        agent_check = phase.get("agent_check")

        this_phase_instances = []
        for parent_inst in parent_instances:
            # agent_check partitions the pool by what the child actually did, so
            # optional phases that reuse the same agent type for different
            # purposes (e.g. a course-QA gate and a package-QA gate both spawned
            # as instructional-designer) don't collide on spawn position.
            cache_key = (parent_inst, agent_substr, agent_check)
            if cache_key not in child_cache:
                candidates = graph.children_matching(parent_inst, agent_substr)
                if agent_check:
                    _, alts = parse_check(agent_check)
                    candidates = [
                        cid for cid in candidates
                        if any(event_matches(ev, alts) for ev in graph.events.get(cid, []))
                    ]
                child_cache[cache_key] = candidates
            all_children = child_cache[cache_key]

            start_idx = max(lo - 1, 0)
            hi_eff = len(all_children) if hi is None else hi
            selected = all_children[start_idx:hi_eff]
            # `lo` doubles as "the occurrence range starts here"; whether that start
            # must actually be reached is separate -- "optional": true (e.g. a recheck
            # round that's fine not existing at all) skips the requirement.
            if len(all_children) < lo and not phase.get("optional"):
                report.fail(
                    f"[{graph.label(parent_inst)}] expected >= {lo} occurrence(s) of agent "
                    f"'{agent_substr}' for phase {pid!r}, found {len(all_children)}"
                )
            pool_key = (parent_inst, parent_id, agent_substr, agent_check)
            if pool_key not in excess_checked:
                excess_checked.add(pool_key)
                spec_key = (parent_id, agent_substr, agent_check)
                if spec_key not in pool_unbounded:
                    cap = pool_max_hi.get(spec_key)
                    if cap is not None and len(all_children) > cap:
                        report.fail(
                            f"[{graph.label(parent_inst)}] expected <= {cap} occurrence(s) of agent "
                            f"'{agent_substr}' for phase {pid!r} (and any sibling phases sharing its "
                            f"parent+agent+agent_check pool), found {len(all_children)} -- "
                            f"a new agent was spawned instead of the expected one continuing"
                        )

            for inst in selected:
                label = f"{graph.label(inst)} ({pid})"
                cursors[inst] = run_checks(graph.events.get(inst, []), 0, checks, ordered, label, report)
                this_phase_instances.append(inst)

        resolved[pid] = this_phase_instances
        _check_sibling_order(phase, parent_id, checkpoints_before, report, last_sibling)


def _check_sibling_order(phase, parent_id, checkpoints_before, report, last_sibling):
    """Phases sharing the same `parent` are siblings; their JSON list order is
    taken as the expected real-time order between them.

    "order_group" lets several siblings be dispatched concurrently (e.g.
    module-dev-1..4 all delegated to subagents at the same time): give them
    all the same order_group string and they are never compared against each
    other, but the group as a whole is still checked against whatever came
    before it and whatever comes after -- the first member of a new group is
    compared against the previous group's finish time, and every member
    (in any order) extends the group's recorded finish time.

    "order_check": false is a plainer escape hatch -- skip the comparison
    for this phase specifically (it still extends the timeline for whoever
    comes next), with no grouping semantics."""
    pid = phase["id"]
    group = phase.get("order_group", pid)
    span = _span(report.entries[checkpoints_before:])
    if span is None:
        return  # phase produced nothing (absent/optional) -- nothing to order
    this_min, this_max = span

    prev = last_sibling.get(parent_id)
    if prev is not None:
        prev_group, prev_max = prev
        if group == prev_group:
            # Same concurrent group as whatever was last recorded -- no
            # comparison, just extend the group's finish time below.
            last_sibling[parent_id] = (group, max(this_max, prev_max))
            return
        if phase.get("order_check", True) and this_min < prev_max:
            report.fail(
                f"phase {pid!r} started at {this_min} before prior phase/group "
                f"{prev_group!r} finished at {prev_max} (expected {prev_group!r} before {pid!r} per phase list order)"
            )
    last_sibling[parent_id] = (group, this_max)


# ------------------------------------------------------------------ CLI

def _print_report(report):
    for e in report.entries:
        if e["kind"] == "OK":
            print(f"  OK   {e['ts']}  {e['text']}")
        else:
            print(f"  FAIL {e['text']}")


def find_sessions(output_dir):
    sessions = []
    for proj_dir in (output_dir / ".claude" / "projects").glob("*"):
        if not proj_dir.is_dir():
            continue
        for session_jsonl in proj_dir.glob("*.jsonl"):
            session_id = session_jsonl.stem
            sessions.append((session_id, session_jsonl, proj_dir / session_id / "subagents"))
    return sessions


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("output_dir")
    parser.add_argument("flow_json")
    parser.add_argument("--session", help="Only check this session_id, or a comma-separated list of them "
                                           "(default: all sessions found)")
    parser.add_argument("--merge", action="store_true",
                         help="Treat all matched sessions as one build: merge their root event streams "
                              "(time-sorted) and subagent trees into a single graph before checking the "
                              "flow. Use when a course build was resumed across multiple sessions instead "
                              "of finishing in one. Without this flag, each session is checked separately.")
    args = parser.parse_args()

    output_dir = Path(args.output_dir)
    flow = json.loads(Path(args.flow_json).read_text(encoding="utf-8"))
    phases = flow["phases"]

    sessions = find_sessions(output_dir)
    if args.session:
        wanted = set(args.session.split(","))
        sessions = [s for s in sessions if s[0] in wanted]
    if not sessions:
        print(f"error: no session transcripts found under {output_dir}/.claude/projects", file=sys.stderr)
        return 2

    exit_code = 0

    if args.merge:
        session_ids = [s[0] for s in sessions]
        print(f"=== merged sessions: {', '.join(session_ids)} ===")
        graph = BuildGraph([(jsonl, subagents_dir) for _, jsonl, subagents_dir in sessions])
        report = Report()
        try:
            run_flow(graph, phases, report)
        except ValueError as e:
            print(f"  error: {e}", file=sys.stderr)
            return 2

        _print_report(report)

        if report.violations:
            print(f"\n  RESULT: FAIL -- {len(report.violations)} violation(s)\n")
            exit_code = 1
        else:
            print("\n  RESULT: PASS -- all expected checkpoints matched, in order\n")

        return exit_code

    session_results = []  # [(session_id, passed)]
    for session_id, session_jsonl, subagents_dir in sessions:
        print(f"=== session {session_id} ===")
        graph = BuildGraph([(session_jsonl, subagents_dir)])
        report = Report()
        try:
            run_flow(graph, phases, report)
        except ValueError as e:
            print(f"  error: {e}", file=sys.stderr)
            return 2

        _print_report(report)

        session_failed = bool(report.violations)
        session_results.append((session_id, not session_failed))
        if session_failed:
            print(f"\n  RESULT: FAIL -- {len(report.violations)} violation(s)\n")
            exit_code = 1
        else:
            print("\n  RESULT: PASS -- all expected checkpoints matched, in order\n")

    if len(session_results) > 1:
        print("=== overall ===")
        for session_id, passed in session_results:
            print(f"  {'PASS' if passed else 'FAIL'}  {session_id}")
        overall = "PASS" if all(passed for _, passed in session_results) else "FAIL"
        print(f"\nOVERALL RESULT: {overall}")

    return exit_code


if __name__ == "__main__":
    sys.exit(main())
