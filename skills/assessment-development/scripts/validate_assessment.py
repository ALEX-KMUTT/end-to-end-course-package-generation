#!/usr/bin/env python3
"""Validate a module's assessment.json against assessment_schema.json.

Usage:
    python validate_assessment.py <path/to/assessment.json>

Checks the file against the field-by-field contract in assessment_schema.json
(required fields, expected types) plus the consistency rules the schema can't
express on its own: single_choice answers must be one of the listed options,
true_false answers must be real booleans, question ids must be unique, and
pass_score must fall in a sane 1-100 range. This is a structural check, not a
content review — it says nothing about whether the questions are actually
good; that judgment belongs to reference/assessment-instruction.md and the
instructional-designer QA gate.
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    # Question text and options may contain non-ASCII (e.g. Thai) content;
    # Windows consoles default to a codepage that can't encode it otherwise.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "assessment_schema.json"


def type_ok(value, type_str):
    type_str = type_str.lower()
    if "array of objects" in type_str:
        return isinstance(value, list) and all(isinstance(v, dict) for v in value)
    if "array of short text" in type_str:
        return isinstance(value, list) and all(isinstance(v, str) for v in value)
    # e.g. "short text or boolean" -> value may be a string or a boolean
    for kind in (k.strip() for k in type_str.split(" or ")):
        if "integer" in kind:
            if isinstance(value, int) and not isinstance(value, bool):
                return True
        elif "boolean" in kind:
            if isinstance(value, bool):
                return True
        else:
            if isinstance(value, str):
                return True
    return False


def check_fields(record, schema, path, errors, skip=()):
    for field, field_schema in schema.items():
        if field in skip:
            continue
        if field not in record:
            errors.append(f"{path}: missing required field '{field}'")
            continue
        value = record[field]
        if not type_ok(value, field_schema["type"]):
            errors.append(
                f"{path}.{field}: expected {field_schema['type']}, "
                f"got {type(value).__name__} ({value!r})"
            )


TARGET_LEVELS = {"recall_or_comprehension", "apply_or_higher"}


def check_question(q, item_schema, path, errors):
    check_fields(q, item_schema, path, errors, skip={"options"})

    if q.get("target_level") not in TARGET_LEVELS:
        errors.append(
            f"{path}.target_level: must be one of {sorted(TARGET_LEVELS)}, "
            f"got {q.get('target_level')!r}"
        )

    if q.get("type") == "single_choice":
        if "options" not in q:
            errors.append(f"{path}: single_choice question is missing 'options'")
        elif not type_ok(q["options"], item_schema["options"]["type"]):
            errors.append(f"{path}.options: expected {item_schema['options']['type']}")
        elif q.get("answer") not in q["options"]:
            errors.append(
                f"{path}: answer {q.get('answer')!r} is not one of options {q['options']}"
            )

    if q.get("type") == "true_false" and not isinstance(q.get("answer"), bool):
        errors.append(f"{path}: true_false question's answer must be a boolean, "
                       f"got {type(q.get('answer')).__name__}")


def main():
    if len(sys.argv) != 2:
        print("Usage: python validate_assessment.py <path/to/assessment.json>")
        sys.exit(2)

    target_path = Path(sys.argv[1])
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))

    try:
        data = json.loads(target_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        print(f"FAIL — could not read {target_path}: {exc}")
        sys.exit(1)

    if not isinstance(data, dict):
        print(f"FAIL — expected {target_path} to contain a JSON object, got {type(data).__name__}")
        sys.exit(1)

    errors = []
    check_fields(data, schema, target_path.name, errors, skip={"questions"})

    questions = data.get("questions")
    if not isinstance(questions, list) or not questions:
        errors.append("questions: must be a non-empty array")
    else:
        item_schema = schema["questions"]["items"]
        seen_ids = set()
        for i, q in enumerate(questions):
            path = f"questions[{i}]"
            if not isinstance(q, dict):
                errors.append(f"{path}: expected an object, got {type(q).__name__}")
                continue
            check_question(q, item_schema, path, errors)
            qid = q.get("id")
            if qid in seen_ids:
                errors.append(f"{path}: duplicate question id {qid!r}")
            seen_ids.add(qid)

    pass_score = data.get("pass_score")
    if isinstance(pass_score, int) and not isinstance(pass_score, bool) and not (0 < pass_score <= 100):
        errors.append(f"pass_score: {pass_score} is outside the expected 1-100 range")

    if errors:
        print(f"FAIL — {len(errors)} issue(s) in {target_path}:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print(f"OK — {target_path} matches assessment_schema.json ({len(questions)} questions)")


if __name__ == "__main__":
    main()
