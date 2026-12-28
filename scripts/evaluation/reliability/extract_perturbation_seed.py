#!/usr/bin/env python
"""Extract per-dimension Target/Context text from a finished course output
directory as a seed for minimal-pair perturbation tests of the judge.

Writes one JSON file with, per dimension (per module where per_module), the
resolved "good" target/context text, an empty "bad" slot, and the dimension's
checklist questions for reference. Hand-edit "bad" to break exactly one
checklist-relevant fact, then run both through the judge
(scripts/evaluation/judge_prompt.py's build_judge_prompt) -- only the targeted
item(s) should flip pass -> not_pass. Review the edits with
generate_review_html.py; check judge reliability with score_agreement.py.

Usage:
  python scripts/evaluation/reliability/extract_perturbation_seed.py \\
      <output-directory> -o seed.json
  python scripts/evaluation/reliability/extract_perturbation_seed.py \\
      <output-directory> --dimension assessments-coherence --dimension assessments-practicality \\
      --module "Module 1 - ..." -o seed.json
"""

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from judge_prompt import (  # noqa: E402
    list_dimensions,
    load_dimension,
    read_course_info,
    _discover_modules,
    _resolve_content,
)

LABEL = "extract_perturbation_seed"


def _checklist_reference(spec):
    """The dimension's checklist questions, kept alongside the extracted content so
    whoever hand-authors the "bad" variant knows which id(s) a given fact backs."""
    return [
        {
            "id": item["id"],
            "question": " ".join(str(item["question"]).split()),
            "critical": bool(item.get("critical")),
        }
        for item in spec.get("checklist", [])
    ]


def extract_dimension(dimension, output_directory, course_info_text, modules=None):
    """One dimension's seed entry: resolved "good" target/context (per module, if
    the dimension is per_module), an empty "bad" slot for each, and the checklist
    questions for reference. `modules`, if given, restricts a per_module dimension
    to those module directory names instead of every module."""
    spec = load_dimension(dimension)
    entry = {
        "dimension": dimension,
        "per_module": bool(spec.get("per_module")),
        "checklist": _checklist_reference(spec),
    }
    if spec.get("per_module"):
        available = _discover_modules(output_directory)
        names = [m for m in available if modules is None or m in modules]
        missing = sorted(set(modules or []) - set(available))
        if missing:
            raise ValueError("{}: no such module(s) under output_directory: {}".format(dimension, ", ".join(missing)))
        entry["modules"] = {}
        for name in names:
            target = _resolve_content(spec["target"], output_directory, course_info_text, name)
            context = _resolve_content(spec.get("context"), output_directory, course_info_text, name)
            entry["modules"][name] = {
                "target": {"good": target, "bad": None},
                "context": {"good": context, "bad": None},
            }
    else:
        target = _resolve_content(spec["target"], output_directory, course_info_text, None)
        context = _resolve_content(spec.get("context"), output_directory, course_info_text, None)
        entry["target"] = {"good": target, "bad": None}
        entry["context"] = {"good": context, "bad": None}
    return entry


def extract_all(output_directory, dimensions=None, modules=None):
    output_directory = Path(output_directory)
    course_info_text = read_course_info(output_directory)
    names = dimensions or list_dimensions()
    result = {}
    for dimension in names:
        print("[{}] extracting {}".format(LABEL, dimension))
        result[dimension] = extract_dimension(
            dimension, output_directory, course_info_text,
            modules=modules,
        )
    return {"source_directory": str(output_directory), "dimensions": result}


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Extract each dimension's judge-prompt target/context content from a real "
        "course output directory, as a good/bad perturbation-authoring seed.",
    )
    parser.add_argument("output_directory", help="Finished course output directory to extract from.")
    parser.add_argument(
        "--dimension", "-d", action="append", default=None,
        help="Restrict to this dimension (repeatable). Default: every dimension under "
        "scripts/evaluation/evaluation_dimensions/.",
    )
    parser.add_argument(
        "--module", "-m", action="append", default=None,
        help="Restrict per_module dimensions to this module directory name (repeatable). "
        "Default: every module. Ignored for non-per_module dimensions.",
    )
    parser.add_argument("-o", "--output", default=None, help="Write JSON here instead of stdout.")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    result = extract_all(
        args.output_directory,
        dimensions=args.dimension,
        modules=set(args.module) if args.module else None,
    )
    body = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(body, encoding="utf-8")
        print("[{}] wrote {}".format(LABEL, args.output))
    else:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
