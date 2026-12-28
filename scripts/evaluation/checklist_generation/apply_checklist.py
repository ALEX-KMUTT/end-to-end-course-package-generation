#!/usr/bin/env python
"""Write a checklist-generation run's filter.jsonl questions into the `checklist:`
block of scripts/evaluation/evaluation_dimensions/<dimension>.yaml files.

This is the explicit "apply" step after generate_checklist.py (which only writes
logs). All of a group's sub-dimension questions are pooled into one flat
per_target checklist, English only. Existing dimension files only -- it never
scaffolds a new yaml.

Inputs:
  FILTER_JSONL   output/<run>/logs/filter.jsonl from generate_checklist.py; one
                 {"group": "<Artifact Level> / <Dimension>", "result": {...}} per
                 line, last occurrence of a group wins.
  --map GROUP:DIMENSION-STEM   (repeatable) which group goes into which yaml.
                 Required unless --all is given -- the mapping is never guessed.
  --all          apply every group, slugifying it into the stem
                 ("Materials / Slide Scripts / Coherence" -> materials-slide-scripts-coherence);
                 an explicit --map overrides.
  --csv PATH     CheckEval-ref-dimension.csv-shaped seed CSV; also replaces each
                 mapped dimension's description_en with the group's "dimension
                 description" column.
  --dry-run      print the resulting checklist instead of writing.

Usage:
  python scripts/evaluation/checklist_generation/apply_checklist.py FILTER_JSONL \\
      --map "Course Outline / Coherence:course-outline-coherence" \\
      --map "Course Outline / Progressiveness:course-outline-progressiveness"
  python scripts/evaluation/checklist_generation/apply_checklist.py FILTER_JSONL \\
      --csv CheckEval-ref-dimension.csv --map "Assessments / Coherence:assessments-coherence"
  python scripts/evaluation/checklist_generation/apply_checklist.py FILTER_JSONL --all --dry-run
"""

import argparse
import csv as csv_module
import json
import re
import sys
from pathlib import Path

EVAL_DIMENSIONS_DIR = Path(__file__).resolve().parent.parent / "evaluation_dimensions"

_TOP_KEY_START_RE = re.compile(r"(?m)^[A-Za-z_][A-Za-z0-9_]*:")


def _top_key_re(key):
    return re.compile(r"(?m)^{}:.*\r?\n".format(re.escape(key)))


def _line(dimension, message):
    return "[apply_checklist] {}{}".format("{}: ".format(dimension) if dimension else "", message)


def load_filter_jsonl(path):
    """{group: [question, question, ...]} -- every sub-dimension's questions for that
    group, pooled flat and in file order. A group appearing on multiple lines keeps
    only the last line's content."""
    by_group = {}
    with Path(path).open("r", encoding="utf-8") as handle:
        for line_number, raw_line in enumerate(handle, start=1):
            raw_line = raw_line.strip()
            if not raw_line:
                continue
            try:
                record = json.loads(raw_line)
            except json.JSONDecodeError as exc:
                raise ValueError("{}:{}: not valid JSON -- {}".format(path, line_number, exc))
            group = record.get("group")
            if not group:
                raise ValueError("{}:{}: record has no \"group\".".format(path, line_number))
            entries = ((record.get("result") or {}).get("filtered_by_sub_dimension")) or []
            questions = []
            for entry in entries:
                for q in (entry or {}).get("questions") or []:
                    q = str(q).strip()
                    if q:
                        questions.append(q)
            by_group[group] = questions  # last occurrence wins
    return by_group


def load_csv_descriptions(path):
    """{group: description} from a CheckEval-ref-dimension.csv-shaped CSV's "dimension
    description" column. Every row sharing a group must give the identical
    description -- same rule generate_checklist.py's load_seed_rows() already
    enforces, since it's a group-level property just repeated per row."""
    by_group = {}
    with Path(path).open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv_module.DictReader(handle)
        required = ("Artifact Level", "Dimension", "dimension description")
        missing = [c for c in required if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("{} is missing required column(s): {}".format(path, ", ".join(missing)))
        for line_number, raw in enumerate(reader, start=2):
            artifact_level = (raw.get("Artifact Level") or "").strip()
            dimension_col = (raw.get("Dimension") or "").strip()
            description = (raw.get("dimension description") or "").strip()
            if not artifact_level and not dimension_col:
                continue  # blank row
            if not description:
                continue  # not every row need supply one; skip rather than blank a group out
            group = "{} / {}".format(artifact_level, dimension_col)
            existing = by_group.get(group)
            if existing is not None and existing != description:
                raise ValueError(
                    "{}:{}: \"dimension description\" for {} disagrees with an earlier row in the "
                    "same group.".format(path, line_number, group)
                )
            by_group[group] = description
    return by_group


def _default_prefix(dimension):
    """Fallback checklist-id prefix when none is on file for this dimension yet:
    first letter of each hyphen-segment, padded from the last segment when that
    leaves fewer than 3 characters. This project's existing prefixes (loc, cog,
    arm, ...) are hand-chosen mnemonics, not algorithmic."""
    segments = [s for s in dimension.lower().split("-") if s]
    prefix = "".join(s[0] for s in segments)
    if len(prefix) < 3 and segments:
        prefix += segments[-1][1:3 - len(prefix) + 1]
    return (prefix or "chk")[:4]


def _existing_prefix(original_text):
    """Reuse whatever prefix the file's own existing checklist ids already use
    (e.g. "cog" from "cog-3"), so re-running this script doesn't change every id."""
    match = re.search(r"(?m)^\s*-\s*id:\s*([a-z]+)-\d+\s*$", original_text)
    return match.group(1) if match else None


def _yaml_folded_block(text, indent):
    """A ">-" folded scalar body, wrapped to roughly 100 columns like the rest of
    this project's yaml, indented under its own line."""
    words = text.split()
    lines, current = [], ""
    for word in words:
        candidate = "{} {}".format(current, word).strip()
        if len(indent) + len(candidate) > 100 and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    return "\n".join("{}{}".format(indent, line) for line in lines)


def build_checklist_block(dimension, questions, id_prefix):
    """The literal `checklist:\n  - id: ...` text for this dimension's questions --
    one scope: per_target item per question, no item_source, no question_th."""
    if not questions:
        raise ValueError("{}: no questions to write -- refusing to blank out the checklist.".format(dimension))
    lines = ["checklist:"]
    for i, question in enumerate(questions, start=1):
        lines.append("  - id: {}-{}".format(id_prefix, i))
        lines.append("    scope: per_target")
        lines.append("    question: >-")
        lines.append(_yaml_folded_block(question, "      "))
        lines.append("    critical: false")
        lines.append("")
    return "\n".join(lines).rstrip("\n") + "\n"


def build_description_block(description):
    """The literal `description_en: >-\n  ...` text for a dimension's CSV-sourced
    description -- a single folded paragraph, not the hand-written bulleted form."""
    return "description_en: >-\n{}\n".format(_yaml_folded_block(description, "  "))


def splice_top_key(original_text, key, block_text):
    """Replace an existing top-level `<key>:` block in place -- touching nothing
    else in the file, so the diff is exactly what changed. Refuses to add a key
    that isn't already there, since this script only updates existing dimension
    files, never scaffolds one."""
    key_match = _top_key_re(key).search(original_text)
    if not key_match:
        raise ValueError("no top-level \"{}:\" key found -- this script only updates an existing "
                          "dimension file, it does not scaffold one.".format(key))
    rest = original_text[key_match.end():]
    end_match = _TOP_KEY_START_RE.search(rest)
    end = key_match.end() + (end_match.start() if end_match else len(rest))
    return original_text[:key_match.start()] + block_text + original_text[end:]


def apply_one(dimension, questions, description, dry_run):
    path = EVAL_DIMENSIONS_DIR / "{}.yaml".format(dimension)
    if not path.is_file():
        raise FileNotFoundError("{} not found -- this script only updates an existing dimension file.".format(path))
    text = path.read_text(encoding="utf-8")
    id_prefix = _existing_prefix(text) or _default_prefix(dimension)
    checklist_block_text = build_checklist_block(dimension, questions, id_prefix)
    text = splice_top_key(text, "checklist", checklist_block_text)

    description_block_text = None
    if description is not None:
        description_block_text = build_description_block(description)
        text = splice_top_key(text, "description_en", description_block_text)

    if dry_run:
        print(_line(dimension, "-- dry run, would write {} ({} items, prefix {!r}{}) --".format(
            path, len(questions), id_prefix, ", description updated" if description is not None else "")))
        print(checklist_block_text)
        if description_block_text is not None:
            print(description_block_text)
        return

    path.write_text(text, encoding="utf-8")
    print(_line(dimension, "wrote {} -- {} checklist item(s), prefix {!r}{}".format(
        path, len(questions), id_prefix, ", description updated" if description is not None else "")))


def _slugify_group(group):
    """"Artifact Level / Dimension[/ ...]" -> "artifact-level-dimension[-...]", the
    same stem convention every existing evaluation_dimensions/*.yaml already uses
    (e.g. "Materials / Slide Scripts / Coherence" -> "materials-slide-scripts-coherence").
    Used by --all to derive a dimension stem when no explicit --map gives one."""
    words = []
    for part in group.split("/"):
        words.extend(part.split())
    return "-".join(w.lower() for w in words)


def _parse_map(pairs):
    mapping = []
    for raw in pairs:
        if ":" not in raw:
            raise ValueError("--map {!r} must be \"<group>:<dimension-stem>\".".format(raw))
        group, dimension = raw.split(":", 1)
        group, dimension = group.strip(), dimension.strip()
        if not group or not dimension:
            raise ValueError("--map {!r} must be \"<group>:<dimension-stem>\".".format(raw))
        mapping.append((group, dimension))
    return mapping


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("filter_jsonl", help="Path to a filter.jsonl written by generate_checklist.py.")
    parser.add_argument("--map", action="append", default=[], dest="maps", metavar="GROUP:DIMENSION",
                         help="\"<group>:<dimension-stem>\" -- repeatable. Required at least once "
                         "unless --all is given.")
    parser.add_argument("--all", action="store_true",
                         help="Apply every group in FILTER_JSONL, deriving each dimension stem by "
                         "slugifying the group. --map for a group overrides its derived stem.")
    parser.add_argument("--csv", default=None,
                         help="CheckEval-ref-dimension.csv-shaped CSV -- when given, each --map'd "
                         "dimension's description_en is also replaced with that group's "
                         "\"dimension description\" column.")
    parser.add_argument("--dry-run", action="store_true", help="Print the resulting checklist instead of writing it.")
    args = parser.parse_args(argv)

    if not args.maps and not args.all:
        parser.error("at least one --map \"<group>:<dimension-stem>\" is required, or pass --all.")
    mapping = _parse_map(args.maps)

    by_group = load_filter_jsonl(args.filter_jsonl)
    descriptions_by_group = load_csv_descriptions(args.csv) if args.csv else {}

    if args.all:
        explicit_groups = {group for group, _ in mapping}
        for group in by_group:
            if group not in explicit_groups:
                mapping.append((group, _slugify_group(group)))

    exit_code = 0
    for group, dimension in mapping:
        if group not in by_group:
            message = "FAILED: group {!r} not found in {}. Available: {}".format(
                group, args.filter_jsonl, ", ".join(sorted(by_group)))
            print(_line(dimension, message), file=sys.stderr)
            exit_code = 1
            continue
        description = None
        if args.csv:
            if group not in descriptions_by_group:
                message = "FAILED: group {!r} not found in {}. Available: {}".format(
                    group, args.csv, ", ".join(sorted(descriptions_by_group)))
                print(_line(dimension, message), file=sys.stderr)
                exit_code = 1
                continue
            description = descriptions_by_group[group]
        try:
            apply_one(dimension, by_group[group], description, args.dry_run)
        except (FileNotFoundError, ValueError) as exc:
            print(_line(dimension, "FAILED: {}".format(exc)), file=sys.stderr)
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
