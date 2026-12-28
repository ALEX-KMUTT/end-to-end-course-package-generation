#!/usr/bin/env python
"""
Pair each validator round's pre-fix snapshot with its post-fix state and
classify every finding as resolved / attempted_not_resolved / not_attempted /
anomaly / pending_next_round.

Round N's "before" is snapshot N (taken by
scripts/pipeline/content_snapshot_collector.py); its "after" is snapshot N+1,
or the current on-disk file for the latest round. A finding is matched to a
diff hunk by filename/module hint then location-token overlap, and to round
N+1's findings by id then location overlap; both are best-effort. For
slide-script.json / assessment.json, previous/edited content is the specific
slide/question object(s) the location names that actually changed, not raw
diff lines. Reads only -- never touches pipeline files.

Inputs:
  <OUTPUT_DIR>/feedback/snapshots-index.jsonl
  <OUTPUT_DIR>/feedback/snapshots/<checkpoint>-round<N>-before/*
  <OUTPUT_DIR>/feedback/<checkpoint>-feedback-<round>.json
  current course_information.md, modules/*/slide-script.json, modules/*/assessment.json
Output:
  <OUTPUT_DIR>/feedback/round-diffs/<checkpoint>-round<N>.diff.json

Usage:
  python scripts/analysis/diff_validator_rounds.py <OUTPUT_DIR>
  python scripts/analysis/diff_validator_rounds.py <OUTPUT_DIR> --checkpoint module-2-materials
"""

import argparse
import difflib
import json
import re
import sys
from collections import defaultdict
from pathlib import Path

INDEX_FILENAME = "snapshots-index.jsonl"
ROUND_DIFFS_DIRNAME = "round-diffs"

# Loose Unicode-aware token matcher (course content is frequently non-English);
# 3+ chars so single letters/numerals like "a", "1" don't spam matches.
_TOKEN_RE = re.compile(r"[^\W\d_]{3,}|\d{2,}", re.UNICODE)


def tokenize(text):
    return set(t.lower() for t in _TOKEN_RE.findall(text or ""))


# Every watched artifact a finding's `location` can name -- validator
# locations conventionally lead with the filename (e.g. "slide-script.json,
# Slide No. 9-44 ...", "assessment.json, questions 1, 2, ..."), which is a
# far stronger, cheap signal for which file a finding is about than
# searching diff content for token overlap.
KNOWN_ARTIFACT_BASENAMES = ("slide-script.json", "assessment.json", "course_information.md")

_MODULE_NUM_RE = re.compile(r"module\D{0,3}(\d+)", re.IGNORECASE)


def location_filename_hint(text):
    """Which KNOWN_ARTIFACT_BASENAMES entry `text` names, if any."""
    lower = (text or "").lower()
    for name in KNOWN_ARTIFACT_BASENAMES:
        if name in lower:
            return name
    return None


def location_module_number(text):
    """First "module N" mention in `text` (a finding's location, a
    checkpoint name, or a module directory's path), digits only --
    "module1-materials" or "Module 2, สไลด์ 5" or ".../Module 3 - .../"
    all yield "1"/"2"/"3". None if `text` never names a module number."""
    m = _MODULE_NUM_RE.search(text or "")
    return m.group(1).lstrip("0") or "0" if m else None


def strip_diff_header_lines(diff_text):
    """Unified-diff `---`/`+++`/`@@` header lines carry the file's own path
    (".../Module 1 - .../assessment.json") -- tokenizing them makes
    "module"/the module's own number look like matched CONTENT for any
    finding whose location happens to mention the same module, which is
    every finding raised against that module. Real-data bug this fixes: a
    module-1 slide-script.json finding matched module-1's assessment.json
    diff instead, purely because both diffs' headers say "Module 1". Only
    the actual +/- content lines should count as evidence of what changed."""
    return "\n".join(
        line for line in diff_text.splitlines()
        if not (line.startswith("---") or line.startswith("+++") or line.startswith("@@"))
    )


# --- Structural (non-diff) before/after content lookup -------------------
#
# slide-script.json and assessment.json are both schema-fixed JSON (see
# skills/slide-scripts-development/slidescript_schema.json and
# skills/assessment-development/assessment_schema.json): the former is a
# bare list of slide objects keyed by the integer "Slide No."; the latter is
# a dict with a "questions" list of objects keyed by integer "id". Looking a
# finding's own slide/question numbers up directly in both snapshots avoids
# difflib's line-based diffing entirely for these two files -- no
# renumbering-cascade noise (see extract_edited_content's docstring for the
# bug this replaces), and bounded to just the objects the finding actually
# names instead of the whole file.
#
# A finding's `location` can plausibly name numbers of BOTH kinds in the
# same string (real-data case: a read-testing finding's location literally
# reads "Module 2, สไลด์ 19-20 ... และ assessment.json ข้อ 14" -- a slide
# range AND a question id together). Never guess between them: which regex
# runs is decided by matched_file's own basename (already resolved via
# location_filename_hint/location_module_number before this point), so a
# slide-script.json match only ever extracts slide numbers, an
# assessment.json match only ever extracts question ids -- the other
# keyword's numbers in the same location are never touched.
_NUM_SEGMENT_RE = r"[0-9]+(?:\s*[-–]\s*[0-9]+)?(?:\s*(?:,|and|และ)\s*[0-9]+(?:\s*[-–]\s*[0-9]+)?)*"
_SLIDE_LOCATOR_RE = re.compile(r"(?:slide\s*no\.?|slide|สไลด์)\s*(" + _NUM_SEGMENT_RE + r")", re.IGNORECASE)
_QUESTION_LOCATOR_RE = re.compile(r"(?:ข้อ|questions?)\s*(" + _NUM_SEGMENT_RE + r")", re.IGNORECASE)

# A range wider than this is almost certainly a mis-parse (stray dash
# between unrelated numbers), not a real "slides 9-44" span -- skip rather
# than silently expanding to something absurd.
_MAX_RANGE_SPAN = 200


def _expand_number_segment(segment):
    numbers = set()
    for part in re.split(r"\s*(?:,|and|และ)\s*", segment):
        part = part.strip()
        if not part:
            continue
        m = re.match(r"^([0-9]+)\s*[-–]\s*([0-9]+)$", part)
        if m:
            lo, hi = int(m.group(1)), int(m.group(2))
            if lo <= hi and (hi - lo) <= _MAX_RANGE_SPAN:
                numbers.update(range(lo, hi + 1))
            continue
        if part.isdigit():
            numbers.add(int(part))
    return numbers


def extract_slide_numbers(text):
    """Every "Slide No."/slide/สไลด์-anchored number or range in `text`,
    expanded to a set of ints. Only call this once matched_file is already
    known to be a slide-script.json -- see the module note above."""
    numbers = set()
    for match in _SLIDE_LOCATOR_RE.finditer(text or ""):
        numbers |= _expand_number_segment(match.group(1))
    return numbers


def extract_question_ids(text):
    """Every ข้อ/question(s)-anchored number or range in `text`, expanded to
    a set of ints. Only call this once matched_file is already known to be
    an assessment.json -- see the module note above."""
    numbers = set()
    for match in _QUESTION_LOCATOR_RE.finditer(text or ""):
        numbers |= _expand_number_segment(match.group(1))
    return numbers


def _index_objects_by_key(json_text, container_key, item_key):
    """Parses json_text into {item_key value -> object}, for whichever of
    the two watched-JSON shapes container_key selects: None means the
    top-level value itself is the list (slide-script.json); a string means
    look inside data[container_key] for the list (assessment.json's
    "questions"). Returns {} (not None) on anything that doesn't parse or
    doesn't match the expected shape, so callers can treat "nothing indexed"
    and "empty index" the same way."""
    if not json_text:
        return {}
    try:
        data = json.loads(json_text)
    except ValueError:
        return {}
    items = data if container_key is None else (data.get(container_key) if isinstance(data, dict) else None)
    if not isinstance(items, list):
        return {}
    return {obj.get(item_key): obj for obj in items if isinstance(obj, dict) and item_key in obj}


def lookup_changed_objects(before_text, after_text, numbers, container_key, item_key):
    """Objects keyed by item_key (e.g. "Slide No." or "id") among `numbers`
    that actually differ between before_text and after_text -- present with
    different content on both sides, or present on only one (inserted or
    removed). Deliberately narrower than "every object `numbers` names":
    a finding's location can declare a wide range (real-data case: "Slide
    No. 9-44", 36 slides) that mostly wasn't touched by the fix -- returning
    all 36 both sides serializes to far MORE text than the old line-diff
    ever did, working against the whole point of structural lookup. Only
    the objects that actually changed keep the result bounded to the real
    edit, the same way the diff-based approach was, without diff-line noise
    or the renumbering-cascade artifact that caused it.

    Returns (previous_json_or_None, edited_json_or_None)."""
    before_index = _index_objects_by_key(before_text, container_key, item_key)
    after_index = _index_objects_by_key(after_text, container_key, item_key)
    previous_matched, edited_matched = [], []
    for n in sorted(numbers):
        before_obj, after_obj = before_index.get(n), after_index.get(n)
        if before_obj == after_obj:
            continue  # unchanged -- in the declared range but not part of the actual edit
        if before_obj is not None:
            previous_matched.append(before_obj)
        if after_obj is not None:
            edited_matched.append(after_obj)
    previous_json = json.dumps(previous_matched, ensure_ascii=False, indent=2) if previous_matched else None
    edited_json = json.dumps(edited_matched, ensure_ascii=False, indent=2) if edited_matched else None
    return previous_json, edited_json


def load_snapshot_index(output_dir):
    index_path = Path(output_dir) / "feedback" / INDEX_FILENAME
    entries_by_checkpoint = {}
    if not index_path.is_file():
        return entries_by_checkpoint
    for line in index_path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except ValueError:
            continue
        entries_by_checkpoint.setdefault(rec["checkpoint"], []).append(rec)
    for entries in entries_by_checkpoint.values():
        entries.sort(key=lambda r: r["round"])
    return entries_by_checkpoint


def load_feedback(output_dir, checkpoint, round_num):
    path = Path(output_dir) / "feedback" / "{}-feedback-{}.json".format(checkpoint, round_num)
    if not path.is_file():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def extract_findings(feedback_doc):
    """Normalizes a feedback doc's findings into one shape regardless of
    which field-name variant is in use: the current schema
    (reference/feedback-schema.md: issue/fix), the known variant seen in
    some existing output (why_it_fails/actionable_revision), and
    read-testing's own shape (what_happened/actionable_revision, no
    `dimension` field at all -- read-testing has no formal dimension
    taxonomy the way instructional-designer's course-*-instruction.md
    dimensions do, so an empty "dimension" for these is expected, not a gap).
    Also picks up out_of_scope_issues when a doc carries no local findings,
    so a needs_global_resolution round still gets tracked."""
    if not feedback_doc:
        return []
    raw = feedback_doc.get("findings") or feedback_doc.get("out_of_scope_issues") or []
    normalized = []
    for f in raw:
        normalized.append({
            "id": f.get("id"),
            "location": f.get("location", ""),
            "dimension": f.get("dimension", ""),
            "issue": f.get("issue") or f.get("why_it_fails") or f.get("what_happened") or "",
            "fix": f.get("fix") or f.get("actionable_revision") or "",
            "severity": f.get("severity", ""),
            "status": f.get("status", ""),
        })
    return normalized


def is_open(finding):
    """A finding explicitly marked resolved (some existing output carries
    this even though the current schema drops resolved findings entirely)
    never counts as still-open."""
    return finding.get("status") != "resolved"


def common_location_tokens(findings, min_fraction=0.2, min_count=3):
    """Tokens appearing in at least `min_count` findings AND at least
    `min_fraction` of the given pool -- structural boilerplate like
    "module"/"slide" (nearly every location in a course names one) rather
    than anything distinguishing two specific findings.

    MUST be scored against the whole course's finding history (every round
    of every checkpoint), never just the two rounds being diffed -- a token
    shared by exactly one true-match pair looks "common" if the pool is only
    those two findings, which defeats the point (the real fix signal is
    almost always something the round-N and round-(N+1) entries share).
    Real-data checks that shaped this:
      - a Thai course's "สไลด์" (slide) got clipped to "สไลด" by the
        tokenizer (a combining mark isn't a \\w char), and being in nearly
        every location in the WHOLE course, correctly clears the bar here.
      - one checkpoint's only finding recurred across two rounds sharing
        "slide"/a slide number; scored against a 2-item pool both tokens
        looked "common" and wiped out the real match. Scored against the
        whole course's ~30 findings, "slide" still clears the bar but the
        slide number doesn't, so the true match signal survives.
    """
    counts = defaultdict(int)
    for f in findings:
        for tok in tokenize((f.get("location") or "").lower()):
            counts[tok] += 1
    total = len(findings) or 1
    threshold = max(min_count, int(total * min_fraction))
    return {tok for tok, n in counts.items() if n >= threshold}


def locations_match(a, b, common=frozenset()):
    """Best-effort 'same finding' test between a round-N finding and a
    round-(N+1) finding whose ids differ (see the id-equality fast path this
    feeds into) -- substring containment, or enough shared distinctive word
    tokens once structural boilerplate (`common`) and bare numbers are
    discarded. Numbers are excluded here even though tokenize() extracts
    them: a location listing several item/slide/question numbers (real-data
    case: "questions 1, 2, 3, 5, 6, 9, 11, 12, 13, 14, 15") coincidentally
    shares 2+ digits with an unrelated finding that happens to mention one of
    them, which is enough to false-match under the >=2-token rule -- a bare
    number is too weak/coincidental a signal for cross-finding identity
    compared to a shared distinctive word. A False return here means 'no
    evidence found', not 'proven different' -- callers must not treat it as a
    confident negative on its own."""
    la = (a.get("location") or "").strip().lower()
    lb = (b.get("location") or "").strip().lower()
    if not la or not lb:
        return False
    if la in lb or lb in la:
        return True
    ta = {t for t in tokenize(la) - common if not t.isdigit()}
    tb = {t for t in tokenize(lb) - common if not t.isdigit()}
    if not ta or not tb:
        return False
    overlap = ta & tb
    smaller = min(len(ta), len(tb))
    return len(overlap) >= 2 or (smaller and len(overlap) / smaller >= 0.5)


def read_snapshot_file(output_dir, round_entry, rel_path):
    for f in round_entry["files"]:
        if f["path"] == rel_path:
            snap_path = Path(output_dir) / f["snapshot_path"]
            try:
                return snap_path.read_text(encoding="utf-8", errors="replace")
            except OSError:
                return None
    return None


def read_current_file(output_dir, rel_path):
    path = Path(output_dir) / rel_path
    if not path.is_file():
        return None
    try:
        return path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return None


def extract_edited_content(diff_hunk):
    """Pulls the actual revised text back out of a unified diff -- every '+'
    line (skipping the '+++ tofile' header), unprefixed. This is "the edited
    content" scoring wants: the new passage itself, not diff syntax. A hunk
    that only removed lines (pure deletion) yields "" -- callers treat that
    as no revised text to show, not a missing hunk."""
    if not diff_hunk:
        return None
    lines = []
    for line in diff_hunk.splitlines():
        if line.startswith("+++"):
            continue
        if line.startswith("+"):
            lines.append(line[1:])
    return "\n".join(lines).strip()


def extract_previous_content(diff_hunk):
    """Mirror of extract_edited_content for the OTHER side of the same
    hunk: every '-' line (skipping the '--- fromfile' header), unprefixed.
    This is what the flagged location actually said before the fix --
    letting revision-fidelity scoring see both sides instead of judging the
    edit in isolation."""
    if not diff_hunk:
        return None
    lines = []
    for line in diff_hunk.splitlines():
        if line.startswith("---"):
            continue
        if line.startswith("-"):
            lines.append(line[1:])
    return "\n".join(lines).strip()


def diff_pair(before_text, after_text, rel_path):
    if before_text is None or after_text is None or before_text == after_text:
        return None
    diff_lines = difflib.unified_diff(
        before_text.splitlines(keepends=True),
        after_text.splitlines(keepends=True),
        fromfile="before/" + rel_path,
        tofile="after/" + rel_path,
        n=2,
    )
    return "".join(diff_lines)


def resolve_previous_and_edited_content(matched_file, file_texts, per_file_diffs, location):
    """Decide previous_content/edited_content for one finding, once
    matched_file (which watched artifact it's about) is already known:

    - course_information.md: the WHOLE file, before and after, verbatim --
      it's prose, not a schema-fixed array of objects, so there's no stable
      per-item key to look up and no renumbering-cascade risk to avoid.
    - slide-script.json / assessment.json: of the slide/question object(s)
      the location names, keep only the ones that actually changed between
      snapshots (see lookup_changed_objects) -- bounded to the real edit, no
      diff-line noise, no renumbering artifact, since this isn't diffing at
      all, just indexing by the file's own stable key. Falls back to the old
      line-diff extraction (extract_previous_content/extract_edited_content)
      only when no number parses out of the location, or nothing named
      actually differs (e.g. a wide-range location where the fallback then
      still shows whatever the diff caught) -- so a finding never goes
      silently empty just because this structural lookup found nothing.
    - no matched_file at all: both None (no evidence found for this finding
      this round)."""
    if not matched_file:
        return None, None

    before_text, after_text = file_texts.get(matched_file, (None, None))
    basename = Path(matched_file).name
    diff_hunk = per_file_diffs.get(matched_file)

    if basename == "course_information.md":
        return before_text, after_text

    if basename == "slide-script.json":
        numbers = extract_slide_numbers(location)
        previous_content, edited_content = (
            lookup_changed_objects(before_text, after_text, numbers, None, "Slide No.") if numbers else (None, None)
        )
        if previous_content is None and edited_content is None:
            return extract_previous_content(diff_hunk), extract_edited_content(diff_hunk)
        return previous_content, edited_content

    if basename == "assessment.json":
        question_ids = extract_question_ids(location)
        previous_content, edited_content = (
            lookup_changed_objects(before_text, after_text, question_ids, "questions", "id")
            if question_ids else (None, None)
        )
        if previous_content is None and edited_content is None:
            return extract_previous_content(diff_hunk), extract_edited_content(diff_hunk)
        return previous_content, edited_content

    # An artifact type not covered above (shouldn't happen against the
    # watched-artifact list, but never silently misreport -- fall back to
    # the plain line-diff extraction same as before this change).
    return extract_previous_content(diff_hunk), extract_edited_content(diff_hunk)


def process_checkpoint(output_dir, checkpoint, rounds, common_tokens=frozenset()):
    """rounds: this checkpoint's snapshot-index entries, sorted by round.
    common_tokens: structural-boilerplate tokens computed once across the
    WHOLE course's finding history (see common_location_tokens) and passed
    in by main() -- never recomputed per checkpoint or per round-pair,
    since a small pool defeats the point of the filter."""
    results = []
    for i, entry in enumerate(rounds):
        round_num = entry["round"]
        next_entry = rounds[i + 1] if i + 1 < len(rounds) else None

        this_feedback = load_feedback(output_dir, checkpoint, round_num)
        # Only findings THIS round is actively raising (new/unresolved). A
        # finding some schemas carry forward marked "resolved" documents a
        # fix from an earlier round, not new work for this round -- looping
        # over it again here would re-diff a transition that already
        # happened and (with no later round to compare against) misreport it
        # as stuck. Real-data check: a read-testing checkpoint repeats every
        # closed finding with status "resolved" in its last two rounds; only
        # filtering here stopped those from being mis-tagged pending/anomaly.
        findings = [f for f in extract_findings(this_feedback) if is_open(f)]

        next_feedback = load_feedback(output_dir, checkpoint, next_entry["round"]) if next_entry else None
        # No next round captured yet, and this round wasn't the checkpoint's
        # clearing round -- the fix may still be in progress, unvalidated.
        pending = (next_entry is None and (this_feedback or {}).get("status") != "cleared") or \
                  (next_entry is not None and next_feedback is None)
        next_findings_open = [f for f in extract_findings(next_feedback) if is_open(f)] if next_feedback else []

        rel_paths = {f["path"] for f in entry["files"]}
        if next_entry:
            rel_paths |= {f["path"] for f in next_entry["files"]}
        per_file_diffs = {}
        file_texts = {}  # rel_path -> (before_text, after_text), for structural lookup below
        for rel_path in sorted(rel_paths):
            before_text = read_snapshot_file(output_dir, entry, rel_path)
            after_text = read_snapshot_file(output_dir, next_entry, rel_path) if next_entry \
                else read_current_file(output_dir, rel_path)
            file_texts[rel_path] = (before_text, after_text)
            diff_text = diff_pair(before_text, after_text, rel_path)
            if diff_text:
                per_file_diffs[rel_path] = diff_text

        per_finding = []
        claimed_files = set()
        for f in findings:
            # Filename hint first (strong, cheap): a location naming
            # "slide-script.json" is never about assessment.json. When it
            # also names/implies a module number, narrow to that module's
            # copy so a 4-module course with several files changed this
            # round can't cross-match between modules either. Only when
            # neither hint narrows to exactly one file does content-token
            # overlap (headers stripped -- see strip_diff_header_lines) get
            # a say, and only among the already-narrowed candidates.
            filename_hint = location_filename_hint(f["location"])
            module_hint = location_module_number(f["location"]) or location_module_number(checkpoint)

            if filename_hint:
                candidates = [(p, t) for p, t in per_file_diffs.items() if Path(p).name == filename_hint]
            else:
                candidates = list(per_file_diffs.items())
            if module_hint:
                narrowed = [(p, t) for p, t in candidates if location_module_number(p) == module_hint]
                if narrowed:
                    candidates = narrowed

            matched_file = None
            if len(candidates) == 1:
                matched_file = candidates[0][0]
            elif candidates:
                loc_tokens = tokenize(f["location"])
                if loc_tokens:
                    for rel_path, diff_text in candidates:
                        if loc_tokens & tokenize(strip_diff_header_lines(diff_text)):
                            matched_file = rel_path
                            break
            hunk_found = matched_file is not None
            if matched_file:
                claimed_files.add(matched_file)

            if pending:
                classification = "pending_next_round"
            else:
                # Same id is the strong signal when available -- real-data
                # check: a finding's location text can get reworded round to
                # round (new slide numbers, a different phrasing) with no
                # surviving token overlap at all, while its id stays fixed.
                # Location-token matching is the fallback for schemas that
                # reuse generic/non-stable ids.
                still_listed = any(
                    (f.get("id") and g.get("id") and f["id"] == g["id"]) or locations_match(f, g, common_tokens)
                    for g in next_findings_open
                )
                if hunk_found and not still_listed:
                    classification = "resolved"
                elif hunk_found and still_listed:
                    classification = "attempted_not_resolved"
                elif not hunk_found and not still_listed:
                    classification = "anomaly"
                else:
                    classification = "not_attempted"

            previous_content, edited_content = resolve_previous_and_edited_content(
                matched_file, file_texts, per_file_diffs, f["location"]
            )

            per_finding.append({
                "id": f["id"],
                "location": f["location"],
                "dimension": f["dimension"],
                "severity": f["severity"],
                "issue": f["issue"],
                "fix": f["fix"],
                "diff_hunk": per_file_diffs.get(matched_file) if matched_file else None,
                "previous_content": previous_content,
                "edited_content": edited_content,
                "classification": classification,
            })

        unmatched_hunks = [
            {"path": rel_path, "diff_hunk": diff_text}
            for rel_path, diff_text in per_file_diffs.items()
            if rel_path not in claimed_files
        ]

        results.append({
            "checkpoint": checkpoint,
            "round": round_num,
            "pending": pending,
            "per_finding": per_finding,
            "unmatched_hunks": unmatched_hunks,
        })
    return results


def main():
    parser = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    parser.add_argument("output_dir", type=Path)
    parser.add_argument(
        "--checkpoint", default=None,
        help="Only process this checkpoint; default is every checkpoint found in snapshots-index.jsonl.",
    )
    args = parser.parse_args()

    entries_by_checkpoint = load_snapshot_index(args.output_dir)
    if not entries_by_checkpoint:
        print(
            "[diff_validator_rounds] no {} under {}/feedback -- nothing to do".format(
                INDEX_FILENAME, args.output_dir
            ),
            file=sys.stderr,
        )
        return

    # Always the WHOLE course's finding history, regardless of --checkpoint --
    # the boilerplate baseline needs the full pool even when only scoring one
    # checkpoint (see common_location_tokens).
    all_findings = [
        f
        for checkpoint, rounds in entries_by_checkpoint.items()
        for entry in rounds
        for f in extract_findings(load_feedback(args.output_dir, checkpoint, entry["round"]))
    ]
    common_tokens = common_location_tokens(all_findings)

    out_dir = args.output_dir / "feedback" / ROUND_DIFFS_DIRNAME
    out_dir.mkdir(parents=True, exist_ok=True)

    written = 0
    for checkpoint, rounds in entries_by_checkpoint.items():
        if args.checkpoint and checkpoint != args.checkpoint:
            continue
        for result in process_checkpoint(args.output_dir, checkpoint, rounds, common_tokens):
            out_path = out_dir / "{}-round{}.diff.json".format(checkpoint, result["round"])
            out_path.write_text(json.dumps(result, indent=2, ensure_ascii=False), encoding="utf-8")
            written += 1

    print("[diff_validator_rounds] wrote {} round-diff file(s) to {}".format(written, out_dir))


if __name__ == "__main__":
    main()
