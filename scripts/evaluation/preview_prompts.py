#!/usr/bin/env python
"""Print the fully formatted judge prompt for each evaluation dimension without
calling any LLM.

Runs the same target/context resolution run_llm_judge.py uses, against a finished
course directory you pass with --fixture-dir.

Usage:
  python scripts/evaluation/preview_prompts.py --fixture-dir path/to/course                            # all dimensions
  python scripts/evaluation/preview_prompts.py learning-objectives-completeness --fixture-dir path/to/course  # one dimension
"""

import argparse
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace", line_buffering=True)

sys.path.insert(0, str(Path(__file__).resolve().parent))
from judge_prompt import list_dimensions, load_dimension, build_judge_prompt, read_course_info, _discover_modules  # noqa: E402


def preview(dimension, fixture_dir):
    spec = load_dimension(dimension)
    course_info_text = read_course_info(fixture_dir)

    print("=" * 88)
    print("DIMENSION: {}".format(dimension))
    print("=" * 88)

    if spec.get("per_module"):
        for module_name in _discover_modules(fixture_dir):
            print("--- module: {} ---".format(module_name))
            prompt = build_judge_prompt(
                spec, fixture_dir, course_info_text,
                module_dir_name=module_name,
            )
            print(prompt)
            print()
    else:
        prompt = build_judge_prompt(spec, fixture_dir, course_info_text)
        print(prompt)
        print()


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "dimension", nargs="?", default=None,
        help="Name of a single dimension to preview (e.g. learning-objectives-completeness). Omit to preview all.",
    )
    parser.add_argument(
        "--fixture-dir", required=True,
        help="Course output directory to resolve target/context content against.",
    )
    args = parser.parse_args(argv)

    fixture_dir = Path(args.fixture_dir)
    dimensions = [args.dimension] if args.dimension else list_dimensions()
    for dimension in dimensions:
        preview(dimension, fixture_dir)

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
