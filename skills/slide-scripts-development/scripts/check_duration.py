#!/usr/bin/env python3
"""Sum slide-script.json's '[~Ns]' narration beat markers and compare the
total against the module's stated duration, plus check each slide's own
narration total against its Slide Type's typical band.

Usage:
    python check_duration.py <path/to/slide-script.json> <module_duration_minutes>

Deterministic half of the deliverability duration check (see
slide-scripts-instruction.md) — flags a mismatch when total narration time
falls outside +/-30% of the module's stated duration. Also checks each
slide's summed beats against its Slide Type's typical narration band from
the slide-scripts-development skill's Step 3 Slide Time Management table
(e.g. Title/Intro ~10-20s, Concept ~60-120s), so a fix aimed at the
module's total duration doesn't silently blow past what an individual
slide's type should carry. Doesn't judge whether an individual beat's
content fits its own claimed seconds; that's the reviewer's semantic call.
"""
import json
import re
import sys
from pathlib import Path

if hasattr(sys.stdout, "reconfigure"):
    # Slide field names and content may contain non-ASCII (e.g. Thai) text;
    # Windows consoles default to a codepage that can't encode it otherwise.
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")

SLIDE_SCRIPT_FIELD = "Slide Script (บทบรรยาย)"
SLIDE_TYPE_FIELD = "Slide Type"
BEAT_TIME_RE = re.compile(r"^\[~\s*(\d+(?:\.\d+)?)\s*s\]", re.IGNORECASE)
TOLERANCE = 0.3

# Typical per-Slide-Type narration bands, from this skill's Step 3 Slide
# Time Management table. A `None` upper bound means open-ended (the
# table's "60-120s+" for Demo) — only the floor is enforced.
SLIDE_TYPE_BANDS = {
    "Title/Intro": (10, 20),
    "Concept": (60, 120),
    "Demo": (60, None),
}

# Activity/Workshop and Q&A/Break are both scripted as a short instruction/
# open-close beat plus one beat spanning the block itself (the activity's own
# duration, or the break/Q&A's actual off-slide length), so neither can be
# checked as one fixed band — only the instruction portion has a typical
# range; the block beat's length is set by the outline (Activity/Workshop) or
# the stated break/Q&A length (Q&A/Break), not by this table, so it's
# reported but not pass/failed.
ACTIVITY_INSTRUCTION_BAND = (20, 40)
ACTIVITY_BLOCK_THRESHOLD_SECONDS = 300
QA_BREAK_INSTRUCTION_BAND = (10, 20)
QA_BREAK_BLOCK_THRESHOLD_SECONDS = 60


def beat_seconds(script_text):
    total = 0.0
    unmatched = []
    beats = []
    for line in script_text.strip().splitlines():
        line = line.strip()
        if not line:
            continue
        match = BEAT_TIME_RE.match(line)
        if match:
            seconds = float(match.group(1))
            total += seconds
            beats.append(seconds)
        else:
            unmatched.append(line)
    return total, unmatched, beats


def classify_slide_type(raw_type):
    normalized = (raw_type or "").strip().lower()
    if "title" in normalized or "intro" in normalized:
        return "Title/Intro"
    if "concept" in normalized:
        return "Concept"
    if "demo" in normalized:
        return "Demo"
    if "activity" in normalized or "workshop" in normalized:
        return "Activity/Workshop"
    if "q&a" in normalized or "qa" in normalized or "break" in normalized:
        return "Q&A/Break"
    return None


def band_with_tolerance(lo, hi):
    lo_t = lo * (1 - TOLERANCE) if lo is not None else None
    hi_t = hi * (1 + TOLERANCE) if hi is not None else None
    return lo_t, hi_t


def check_slide_type_band(slide_no, raw_type, beats):
    """Return (status_line, error_message_or_None) for one slide."""
    category = classify_slide_type(raw_type)
    if category is None:
        return (
            f"  Slide {slide_no} ({raw_type!r}): unrecognized Slide Type — band check skipped",
            None,
        )

    if category == "Activity/Workshop":
        instruction_beats = [b for b in beats if b < ACTIVITY_BLOCK_THRESHOLD_SECONDS]
        block_beats = [b for b in beats if b >= ACTIVITY_BLOCK_THRESHOLD_SECONDS]
        instruction_total = sum(instruction_beats)
        lo, hi = band_with_tolerance(*ACTIVITY_INSTRUCTION_BAND)
        block_note = (
            f", activity block ~{sum(block_beats):.0f}s (not banded here — set by the outline)"
            if block_beats
            else ", no activity block beat found"
        )
        status = (
            f"  Slide {slide_no} (Activity/Workshop): instruction ~{instruction_total:.0f}s "
            f"(typical {ACTIVITY_INSTRUCTION_BAND[0]}-{ACTIVITY_INSTRUCTION_BAND[1]}s){block_note}"
        )
        if not (lo <= instruction_total <= hi):
            return status, (
                f"Slide {slide_no}: Activity/Workshop instruction narration ~{instruction_total:.0f}s "
                f"falls outside the typical {ACTIVITY_INSTRUCTION_BAND[0]}-{ACTIVITY_INSTRUCTION_BAND[1]}s "
                f"band (+/-{TOLERANCE * 100:.0f}% tolerance: {lo:.0f}-{hi:.0f}s)"
            )
        return status, None

    if category == "Q&A/Break":
        instruction_beats = [b for b in beats if b < QA_BREAK_BLOCK_THRESHOLD_SECONDS]
        block_beats = [b for b in beats if b >= QA_BREAK_BLOCK_THRESHOLD_SECONDS]
        instruction_total = sum(instruction_beats)
        lo, hi = band_with_tolerance(*QA_BREAK_INSTRUCTION_BAND)
        block_note = (
            f", block ~{sum(block_beats):.0f}s (not banded here — set by the stated break/Q&A length)"
            if block_beats
            else ", no block beat found"
        )
        status = (
            f"  Slide {slide_no} (Q&A/Break): open/close ~{instruction_total:.0f}s "
            f"(typical {QA_BREAK_INSTRUCTION_BAND[0]}-{QA_BREAK_INSTRUCTION_BAND[1]}s){block_note}"
        )
        if not (lo <= instruction_total <= hi):
            return status, (
                f"Slide {slide_no}: Q&A/Break open/close narration ~{instruction_total:.0f}s "
                f"falls outside the typical {QA_BREAK_INSTRUCTION_BAND[0]}-{QA_BREAK_INSTRUCTION_BAND[1]}s "
                f"band (+/-{TOLERANCE * 100:.0f}% tolerance: {lo:.0f}-{hi:.0f}s)"
            )
        return status, None

    lo_raw, hi_raw = SLIDE_TYPE_BANDS[category]
    lo, hi = band_with_tolerance(lo_raw, hi_raw)
    total = sum(beats)
    hi_label = f"{hi_raw}" if hi_raw is not None else f"{lo_raw}+"
    status = f"  Slide {slide_no} ({category}): ~{total:.0f}s (typical {lo_raw}-{hi_label}s)"

    out_of_band = total < lo or (hi is not None and total > hi)
    if out_of_band:
        bound_desc = f"{lo:.0f}-{hi:.0f}s" if hi is not None else f">= {lo:.0f}s"
        return status, (
            f"Slide {slide_no}: {category} narration ~{total:.0f}s falls outside the typical "
            f"{lo_raw}-{hi_label}s band (+/-{TOLERANCE * 100:.0f}% tolerance: {bound_desc})"
        )
    return status, None


def main():
    if len(sys.argv) != 3:
        print("Usage: python check_duration.py <path/to/slide-script.json> <module_duration_minutes>")
        sys.exit(2)

    target_path = Path(sys.argv[1])
    try:
        module_minutes = float(sys.argv[2])
    except ValueError:
        print(f"FAIL — module_duration_minutes must be a number, got {sys.argv[2]!r}")
        sys.exit(2)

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

    rows = []
    type_rows = []
    errors = []
    type_errors = []
    total_seconds = 0.0
    for i, slide in enumerate(slides):
        if not isinstance(slide, dict):
            errors.append(f"slides[{i}]: expected an object, got {type(slide).__name__}")
            continue
        slide_no = slide.get("Slide No.", i)
        script = slide.get(SLIDE_SCRIPT_FIELD)
        if not isinstance(script, str) or not script.strip():
            errors.append(f"Slide {slide_no}: no '{SLIDE_SCRIPT_FIELD}' narration to time")
            continue
        seconds, unmatched, beats = beat_seconds(script)
        if unmatched:
            errors.append(
                f"Slide {slide_no}: {len(unmatched)} beat(s) with no parseable '[~Ns]' marker — "
                f"line(s): {unmatched}"
            )
        rows.append((slide_no, seconds))
        total_seconds += seconds
        if beats:
            type_rows.append((slide_no, slide.get(SLIDE_TYPE_FIELD), beats))

    total_minutes = total_seconds / 60
    lower, upper = module_minutes * (1 - TOLERANCE), module_minutes * (1 + TOLERANCE)

    type_by_slide = {slide_no: (raw_type, beats) for slide_no, raw_type, beats in type_rows}

    print("Per-slide narration time:")
    for slide_no, seconds in rows:
        typed = type_by_slide.get(slide_no)
        if typed is None:
            print(f"  Slide {slide_no}: ~{seconds:.0f}s")
            continue
        raw_type, beats = typed
        status, type_error = check_slide_type_band(slide_no, raw_type, beats)
        print(status)
        if type_error:
            type_errors.append(type_error)

    print(
        f"Total narration time: ~{total_minutes:.1f} min "
        f"(module duration: {module_minutes:.1f} min, tolerance +/-{TOLERANCE * 100:.0f}%)"
    )

    errors.extend(type_errors)

    if errors:
        print(f"FAIL — {len(errors)} issue(s):")
        for e in errors:
            print(f"  - {e}")
        sys.exit(1)

    if not (lower <= total_minutes <= upper):
        print(
            f"FAIL — total narration time {total_minutes:.1f} min falls outside the "
            f"+/-{TOLERANCE * 100:.0f}% band ({lower:.1f}-{upper:.1f} min) around the "
            f"module's stated {module_minutes:.1f} min"
        )
        sys.exit(1)

    print("OK — total narration time matches the module's stated duration within tolerance")


if __name__ == "__main__":
    main()
