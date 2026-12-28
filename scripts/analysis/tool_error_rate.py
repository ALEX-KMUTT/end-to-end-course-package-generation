#!/usr/bin/env python3
"""Compute tool-call error rate from a course-build output directory's transcripts.

Reads every *.jsonl under <output_dir>/.claude/projects/, including
subagents/ subfolders, and prints overall and per-tool counts/error rates.

Usage: python scripts/analysis/tool_error_rate.py <output_dir>
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from _log_common import ensure_utf8_stdout, iter_transcript_jsonl_files, load_jsonl  # noqa: E402

ensure_utf8_stdout()


def analyze(files):
    total_tool_use = 0
    total_tool_result = 0
    error_count = 0
    use_by_tool = Counter()
    error_by_tool = Counter()

    # tool_use entries carry the tool name; tool_result entries carry
    # is_error but reference tool_use_id, not the name. Map id -> name first.
    id_to_name = {}

    for file in files:
        for obj in load_jsonl(Path(file)):
            content = (obj.get("message") or {}).get("content")
            if not isinstance(content, list):
                continue

            for c in content:
                if not isinstance(c, dict):
                    continue

                if c.get("type") == "tool_use":
                    total_tool_use += 1
                    name = c.get("name", "?")
                    id_to_name[c.get("id")] = name
                    use_by_tool[name] += 1

                elif c.get("type") == "tool_result":
                    total_tool_result += 1
                    name = id_to_name.get(c.get("tool_use_id"), "?")
                    if c.get("is_error"):
                        error_count += 1
                        error_by_tool[name] += 1

    return {
        "total_tool_use": total_tool_use,
        "total_tool_result": total_tool_result,
        "error_count": error_count,
        "use_by_tool": use_by_tool,
        "error_by_tool": error_by_tool,
    }


def main():
    parser = argparse.ArgumentParser(description="Compute tool-call error rate from a course-build output directory's transcripts.")
    parser.add_argument("output_dir", help="Course output directory containing .claude/projects/")
    args = parser.parse_args()

    files = iter_transcript_jsonl_files(args.output_dir)
    if not files:
        print(f"No .jsonl files found under {args.output_dir}/.claude/projects", file=sys.stderr)
        sys.exit(1)

    result = analyze(files)
    rate = (
        (result["error_count"] / result["total_tool_result"]) * 100
        if result["total_tool_result"]
        else 0
    )

    print(f"Files analyzed:    {len(files)}")
    print(f"Total tool_use:    {result['total_tool_use']}")
    print(f"Total tool_result: {result['total_tool_result']}")
    print(f"Total errors:      {result['error_count']}")
    print(f"Error rate:        {rate:.2f}%")
    print()

    print(f"{'Tool':<16} {'Calls':<8} {'Errors':<8} {'Error %'}")
    print("-" * 44)
    for name, uses in result["use_by_tool"].most_common():
        errs = result["error_by_tool"].get(name, 0)
        tool_rate = (errs / uses * 100) if uses else 0
        print(f"{name:<16} {uses:<8} {errs:<8} {tool_rate:.2f}%")


if __name__ == "__main__":
    main()
