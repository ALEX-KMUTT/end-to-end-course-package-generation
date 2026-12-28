"""Count module resources and their reliability tier from a course_information.md file.

Prefers the pipe-delimited format from reference/research-instruction.md
(`- Title: ... | Type: ... | Tier: 1 | Link/Citation: ... | ...`) but
tolerates drift: bare or markdown module headers, a separate "## Module
Resources" section, numbered-prose citations, and a "**Tier N**" group
heading above plain bullets. Each TOP-LEVEL bullet/numbered item under the
nearest module heading counts as one resource, credited to the tier it names
or else the group heading above it. Free-text "Tier N" matches are flagged
"legacy format" in the report.

Input:  <output_directory>/course_information.md
Output: per-module and whole-package counts on stdout

Usage:
    python scripts/analysis/count_module_resources.py path/to/output_directory
"""

import argparse
import json
import re
import sys
from pathlib import Path

from _log_common import ensure_utf8_stdout  # noqa: E402

ensure_utf8_stdout()

MODULE_HEADER_RE = re.compile(r"^#{0,6}\s*module\s+(\d+):\s*(.+?)\s*$", re.IGNORECASE)
BULLET_RE = re.compile(r"^(\s*)(?:-|\d+\.)\s+(.*)$")
TIER_GROUP_HEADING_RE = re.compile(r"^\s*\**\s*Tier\s*\d.*$", re.IGNORECASE)
LEGACY_TIER_RE = re.compile(r"Tier\s*(\d)", re.IGNORECASE)
RESOURCES_SECTION_RE = re.compile(r"^\s*#{0,6}\s*(?:module\s*\d*\s*)?resources\s*:?\s*$", re.IGNORECASE)
URL_RE = re.compile(r"https?://\S+")


def parse_pipe_fields(line):
    fields = {}
    for part in line.split("|"):
        part = part.strip().strip('"')
        if ":" not in part:
            continue
        label, value = part.split(":", 1)
        fields[label.strip().lower()] = value.strip()
    return fields


def resource_identity(line):
    """Dedup key for one resource line -- prefer its URL (present in nearly
    every citation, pipe-delimited or prose), then a pipe-delimited Title
    field, then a leading quoted title ("Title" -- ..., the prose format's
    convention), falling back to the whole normalized line so an unparseable
    entry still gets *some* identity instead of colliding with everything
    else. Same source cited in different modules for different intended
    uses is still one source at the whole-package level."""
    url_match = URL_RE.search(line)
    if url_match:
        return url_match.group(0).rstrip(".,);")
    fields = parse_pipe_fields(line)
    if fields.get("title"):
        return fields["title"].strip().lower()
    quoted_match = re.match(r'^\s*"([^"]+)"', line)
    if quoted_match:
        return quoted_match.group(1).strip().lower()
    return re.sub(r"\s+", " ", line.strip().lower())


def count_unique_resources(modules):
    """Whole-course-package unique source count -- the same source cited in
    several modules (common: a shared foundational reference) counts once
    here, unlike each module's own `total`, which counts every citation."""
    return len({resource_identity(line) for m in modules for line in m["resources"]})


def extract_tier(line):
    fields = parse_pipe_fields(line)
    tier_raw = fields.get("tier")
    if tier_raw is not None:
        match = re.match(r"^\s*(\d)\s*$", tier_raw)
        if match:
            return int(match.group(1)), False
    match = LEGACY_TIER_RE.search(line)
    if match:
        return int(match.group(1)), True
    return None, True


def _split_module_blocks(text):
    """[(number, name, block_lines), ...] -- one entry per module-heading
    OCCURRENCE (not yet merged by number), block_lines being everything up
    to the next module heading."""
    blocks = []
    number = name = None
    block_lines = []

    def flush():
        if number is not None:
            blocks.append((number, name, block_lines))

    for raw_line in text.splitlines():
        header_match = MODULE_HEADER_RE.match(raw_line)
        if header_match:
            flush()
            number, name = header_match.group(1), header_match.group(2)
            block_lines = []
            continue
        if number is not None:
            block_lines.append(raw_line)
    flush()
    return blocks


def _extract_resource_lines(block_lines):
    """Top-level bullets under a "Resources" heading/label only -- a module
    block also contains its own outline (concept/fact/procedure/... bullets
    at the same top-level indent), which are not resources and must not be
    scoped in just because they share indentation. Deeper-indented lines are
    continuation detail of the bullet above, not their own resource.
    Bullets are credited to a preceding "**Tier N ...**" group heading when
    the bullet doesn't already name its own tier."""
    resources_lines = []
    in_resources = False
    for raw_line in block_lines:
        if RESOURCES_SECTION_RE.match(raw_line):
            in_resources = True
            continue
        if in_resources:
            resources_lines.append(raw_line)

    bullet_indents = [len(m.group(1)) for m in (BULLET_RE.match(l) for l in resources_lines) if m]
    if not bullet_indents:
        return []
    top_indent = min(bullet_indents)

    resources = []
    current_tier_heading = None
    for raw_line in resources_lines:
        bullet_match = BULLET_RE.match(raw_line)
        if bullet_match:
            if len(bullet_match.group(1)) == top_indent:
                text = bullet_match.group(2)
                if current_tier_heading and "tier" not in text.lower():
                    text = f"{current_tier_heading} {text}"
                resources.append(text)
            continue
        if TIER_GROUP_HEADING_RE.match(raw_line):
            current_tier_heading = raw_line.strip()

    return resources


def parse_course_information(text):
    """A module-number heading may recur (once in the outline, again under a
    later "## Module Resources" section) -- merge same-numbered headings into
    one entry instead of double-counting the module, accumulating resource
    lines found under any occurrence of it."""
    modules_by_number = {}
    order = []

    for number, name, block_lines in _split_module_blocks(text):
        if number not in modules_by_number:
            modules_by_number[number] = {"number": number, "name": name, "resources": []}
            order.append(number)
        modules_by_number[number]["resources"].extend(_extract_resource_lines(block_lines))

    return [modules_by_number[n] for n in order]


def summarize(modules):
    report = []
    for module in modules:
        tier_counts = {"1": 0, "2": 0, "3": 0, "unknown": 0}
        legacy_count = 0
        for resource_line in module["resources"]:
            tier, is_legacy = extract_tier(resource_line)
            if is_legacy:
                legacy_count += 1
            if tier in (1, 2, 3):
                tier_counts[str(tier)] += 1
            else:
                tier_counts["unknown"] += 1
        report.append(
            {
                "number": module["number"],
                "name": module["name"],
                "total": len(module["resources"]),
                "tiers": tier_counts,
                "legacy_format_count": legacy_count,
            }
        )
    return report


def build_report_json(report, modules):
    total_sources = sum(e["total"] for e in report)
    unique_sources = count_unique_resources(modules)
    return {
        "modules": report,
        "summary": {
            "module_count": len(report),
            "total_sources": total_sources,
            "unique_sources": unique_sources,
            "duplicate_citations": total_sources - unique_sources,
            "legacy_format_entries": sum(e["legacy_format_count"] for e in report),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output_directory", type=Path, help="Course output directory containing course_information.md")
    args = parser.parse_args()

    course_info_path = args.output_directory / "course_information.md"
    if not course_info_path.exists():
        print(f"course_information.md not found in: {args.output_directory}", file=sys.stderr)
        sys.exit(1)

    text = course_info_path.read_text(encoding="utf-8")
    modules = parse_course_information(text)
    if not modules:
        print("No modules found — check that headers match 'module N: <name>'.", file=sys.stderr)
        sys.exit(1)

    report = summarize(modules)
    print(json.dumps(build_report_json(report, modules), ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
