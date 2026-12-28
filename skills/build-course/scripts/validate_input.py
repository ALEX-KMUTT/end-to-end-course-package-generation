#!/usr/bin/env python3
"""Validate a course input JSON against reference/input_schema.json.

Usage:
    python validate_input.py <path/to/course-input.json>

Checks the file against the field-by-field contract in input_schema.json:
all four top-level groups present (course_structure, learner_profile,
instructor_preference, institutional_requirement), required fields
non-empty, domain_expertise restricted to its enum, duration accepted as
any string (including an explicit "unspecified"/"ไม่กำหนด" — downstream
design phases decide what to do with it, not this check),
education_level/assessment_format pinned to their fixed values, and the
three nullable instructor_preference fields (emphasis_and_intent, style,
assessment_focus) allowed to be null. institutional_requirement and
user_reference are top-level leaf fields, both nullable — the former
null when no institutional policy/constraint applies, the latter null
when the instructor has no specific reference course/material in mind.
This is a structural check, not a judgment about whether the course
itself is well-scoped — that belongs to the design phases downstream.
"""
import json
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    # Field values may contain non-ASCII (e.g. Thai) content; Windows
    # consoles default to a codepage that can't encode it otherwise.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCHEMA_PATH = Path(__file__).resolve().parent.parent.parent.parent / "reference" / "input_schema.json"

GROUPS = ("course_structure", "learner_profile", "instructor_preference")
LEAF_GROUPS = ("institutional_requirement", "user_reference")


def type_ok(value, type_str):
    type_str = type_str.lower()
    nullable = "null" in type_str

    if value is None:
        return nullable

    if "list of short text" in type_str:
        return isinstance(value, list) and len(value) > 0 and all(
            isinstance(v, str) and v.strip() for v in value
        )

    if "number & unit" in type_str:
        return isinstance(value, str)

    if "short text" in type_str or "long text" in type_str:
        return isinstance(value, str) and value.strip() != ""

    return False


def check_field(value, field_schema, path, errors):
    type_str = field_schema["type"]
    if not type_ok(value, type_str):
        errors.append(f"{path}: expected {type_str}, got {value!r}")
        return
    if value is None:
        return  # a valid null on a nullable field — nothing further to check

    enum = field_schema.get("enum")
    if enum is not None and value not in enum:
        errors.append(f"{path}: {value!r} is not one of {enum}")

    fixed = field_schema.get("value")
    if fixed is not None and value != fixed:
        errors.append(f"{path}: expected fixed value {fixed!r}, got {value!r}")


def check_group(data, schema, group_name, errors):
    group = data.get(group_name)
    if not isinstance(group, dict):
        errors.append(f"{group_name}: missing required group or not an object")
        return
    for field, field_schema in schema[group_name].items():
        if field not in group:
            errors.append(f"{group_name}.{field}: missing required field")
            continue
        check_field(group[field], field_schema, f"{group_name}.{field}", errors)


def main():
    if len(sys.argv) != 2:
        print("Usage: python validate_input.py <path/to/course-input.json>")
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

    for group_name in GROUPS:
        check_group(data, schema, group_name, errors)

    for field in LEAF_GROUPS:
        if field not in data:
            errors.append(f"{field}: missing required field")
        else:
            check_field(data[field], schema[field], field, errors)

    if errors:
        print(f"FAIL — {len(errors)} issue(s) in {target_path}:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print(f"OK — {target_path} matches input_schema.json")


if __name__ == "__main__":
    main()
