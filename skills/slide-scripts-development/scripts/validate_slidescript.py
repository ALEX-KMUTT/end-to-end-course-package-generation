#!/usr/bin/env python3
"""Validate a module's slide-script.json against slidescript_schema.json.

Usage:
    python validate_slidescript.py <path/to/slide-script.json>

slide-script.json is expected to be a plain JSON array of slide objects, one
per slide, each with exactly the fields defined in slidescript_schema.json
(see skills/slide-scripts-development/SKILL.md for the expected file layout).
This is a structural check, not a content review — it confirms the file is
shaped correctly, not that the slides are well-designed; that judgment
belongs to reference/slide-scripts-instruction.md and the
instructional-designer QA gate.
"""
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    # Slide field names and content may contain non-ASCII (e.g. Thai) text;
    # Windows consoles default to a codepage that can't encode it otherwise.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SCHEMA_PATH = Path(__file__).resolve().parent.parent / "slidescript_schema.json"

SLIDE_SCRIPT_FIELD = "Slide Script (บทบรรยาย)"
BEAT_PREFIX_RE = re.compile(r"^\[.+?\]")

SLIDE_CONTENT_FIELD = "Slide Content (เนื้อหาบนสไลด์)"
# The closed element vocabulary a slide's on-screen content is written from. A slide uses
# only the tags it actually needs -- there is no required set and no "N/A" placeholder.
# An element opens with its tag and may run over onto following lines (a code block, a
# table's rows), so only lines that themselves open a new element are tag-checked.
CONTENT_TAGS = (
    "heading", "bullet", "code", "table",              # text the learner reads
    "image", "diagram", "chart", "screenshot",          # what the visual shows, spelled out
)
CONTENT_TAG_RE = re.compile(r"^\[(?:{})\]\s*\S".format("|".join(CONTENT_TAGS)))


def type_ok(value, type_str):
    if "integer" in type_str.lower():
        return isinstance(value, int) and not isinstance(value, bool)
    return isinstance(value, str)


def main():
    if len(sys.argv) != 2:
        print("Usage: python validate_slidescript.py <path/to/slide-script.json>")
        sys.exit(2)

    target_path = Path(sys.argv[1])
    schema = json.loads(SCHEMA_PATH.read_text(encoding="utf-8"))
    required_fields = list(schema.keys())

    try:
        text = target_path.read_text(encoding="utf-8")
    except OSError as exc:
        print(f"FAIL — could not read {target_path}: {exc}")
        sys.exit(1)

    try:
        slides = json.loads(text)
    except json.JSONDecodeError as exc:
        print(f"FAIL — could not parse {target_path} as JSON: {exc}")
        sys.exit(1)

    if not isinstance(slides, list) or not slides:
        print(f"FAIL — expected a non-empty JSON array of slide objects, got {type(slides).__name__}")
        sys.exit(1)

    errors = []
    slide_numbers = []
    for i, slide in enumerate(slides):
        path = f"slides[{i}]"
        if not isinstance(slide, dict):
            errors.append(f"{path}: expected an object, got {type(slide).__name__}")
            continue

        for field in required_fields:
            if field not in slide:
                errors.append(f"{path}: missing required field '{field}'")
                continue
            value = slide[field]
            field_type = schema[field]["type"]
            if not type_ok(value, field_type):
                errors.append(f"{path}.{field}: expected {field_type}, got {type(value).__name__}")
            elif isinstance(value, str) and not value.strip():
                errors.append(f"{path}.{field}: must not be empty")

        extra = set(slide.keys()) - set(required_fields)
        if extra:
            errors.append(f"{path}: unexpected field(s) not in slidescript_schema.json: {sorted(extra)}")

        script = slide.get(SLIDE_SCRIPT_FIELD)
        if isinstance(script, str) and script.strip():
            beats = [ln.strip() for ln in script.strip().splitlines() if ln.strip()]
            if len(beats) < 2:
                errors.append(
                    f"{path}.{SLIDE_SCRIPT_FIELD}: expected a transcript log of multiple timed "
                    "beats, one per line (e.g. '[~20s] Recap: ...'), got what looks like a "
                    "single block instead"
                )
            else:
                bad_lines = [n for n, ln in enumerate(beats, start=1) if not BEAT_PREFIX_RE.match(ln)]
                if bad_lines:
                    errors.append(
                        f"{path}.{SLIDE_SCRIPT_FIELD}: line(s) {bad_lines} missing a leading "
                        "time marker like '[~20s]'"
                    )

        content = slide.get(SLIDE_CONTENT_FIELD)
        if isinstance(content, str) and content.strip():
            lines = [ln.strip() for ln in content.strip().splitlines() if ln.strip()]
            vocabulary = ", ".join("[{}]".format(t) for t in CONTENT_TAGS)
            if not CONTENT_TAG_RE.match(lines[0]):
                errors.append(
                    f"{path}.{SLIDE_CONTENT_FIELD}: must open with an element tag followed by "
                    f"that element's content -- one of {vocabulary}"
                )
            bad_lines = [
                n for n, ln in enumerate(lines, start=1)
                if ln.startswith("[") and not CONTENT_TAG_RE.match(ln)
            ]
            if bad_lines:
                errors.append(
                    f"{path}.{SLIDE_CONTENT_FIELD}: line(s) {bad_lines} open an element with a "
                    f"tag outside the vocabulary, or with no content after it -- use one of {vocabulary}"
                )

        if isinstance(slide.get("Slide No."), int) and not isinstance(slide.get("Slide No."), bool):
            slide_numbers.append(slide["Slide No."])

    if slide_numbers and (
        len(set(slide_numbers)) != len(slide_numbers) or slide_numbers != sorted(slide_numbers)
    ):
        errors.append(f"'Slide No.' values must be unique and in ascending order, got {slide_numbers}")

    if errors:
        print(f"FAIL — {len(errors)} issue(s) in {target_path}:")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    print(f"OK — {target_path} matches slidescript_schema.json ({len(slides)} slides)")


if __name__ == "__main__":
    main()
