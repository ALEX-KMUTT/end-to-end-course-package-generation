#!/usr/bin/env python3
"""Produce an answer-free copy of a module's assessment.json for blind attempts.

Usage:
    python strip_answers.py <path/to/assessment.json> [output_path]

Reads a module's assessment.json and writes a copy with each question's
`answer` field removed — everything else (`question`, `options`, `score`,
etc.) is left intact. The student agent reads this blind copy while
attempting a module's quiz, so it is structurally unable to see the answer
key before committing to its own answer, then reads the original
assessment.json afterward to grade itself.

If output_path is omitted, the copy is written alongside the source file as
assessment.blind.json. Keep this file on disk once that module's quiz has
been graded — it's the record of the blind attempt.
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    # Question text and options may contain non-ASCII (e.g. Thai) content;
    # Windows consoles default to a codepage that can't encode it otherwise.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")


def main():
    if len(sys.argv) not in (2, 3):
        print("Usage: python strip_answers.py <path/to/assessment.json> [output_path]")
        sys.exit(2)

    source_path = Path(sys.argv[1])
    output_path = Path(sys.argv[2]) if len(sys.argv) == 3 else source_path.with_name("assessment.blind.json")

    try:
        data = json.loads(source_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL — could not read {source_path}: {exc}")
        sys.exit(1)

    questions = data.get("questions")
    if not isinstance(questions, list):
        print(f"FAIL — {source_path} has no 'questions' array to strip answers from")
        sys.exit(1)

    for q in questions:
        if isinstance(q, dict):
            q.pop("answer", None)

    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"OK — wrote {output_path} ({len(questions)} question(s), answers stripped)")


if __name__ == "__main__":
    main()
