#!/usr/bin/env python
"""Run CheckEval's checklist-generation stage (Lee et al. 2025, EMNLP, Section 3.2)
over a CSV of human seed questions, logging every LLM call's raw output.

Writes only output/<run>/logs/*.jsonl -- never evaluation_dimensions/. Apply the
result with apply_checklist.py. Defaults and prompt templates come from
config.yaml (this folder); CheckEval-ref-dimension.csv (this folder) is the
worked seed CSV.

CSV columns:
  Artifact Level            required  e.g. "Course Outline"
  Dimension                 required  e.g. "Coherence"
  dimension description     required  what the (Artifact Level, Dimension) pair means;
                                      identical on every row of the group
  Sub-dimension             required  e.g. "Obj-coverage"
  Sub-dimension definition  optional  narrower definition rendered into the prompts
  seed questions            required  the raw English question

Rows sharing (Artifact Level, Dimension) form one group. Pipeline per group:
  1. Augment -> logs/augment.jsonl   diversification (one call per group) and
                                     elaboration (one call per row), tagged "phase"
  2. Merge   -> logs/merge.jsonl     clusters redundant candidates within each
                                     sub-dimension into one rewritten question
  3. Filter  -> logs/filter.jsonl    drops misaligned, redundant or poorly styled
                                     questions; no count cap

Usage:
  python scripts/evaluation/checklist_generation/generate_checklist.py seed_questions.csv [options]
  python scripts/evaluation/checklist_generation/generate_checklist.py seed_questions.csv --dry-run
  python scripts/evaluation/checklist_generation/generate_checklist.py seed_questions.csv --group "Course Outline / Coherence"
  python scripts/evaluation/checklist_generation/generate_checklist.py seed_questions.csv --reuse-augment output/<run>/logs/augment.jsonl
"""

import argparse
import asyncio
import csv
import io
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)

try:
    from claude_agent_sdk import ClaudeAgentOptions, ClaudeSDKClient, ResultMessage
except ImportError:
    print(
        "[generate_checklist] claude-agent-sdk is not installed -- "
        "run `pip install claude-agent-sdk` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

try:
    import yaml
except ImportError:
    print(
        "[generate_checklist] pyyaml is not installed -- run `pip install pyyaml` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

LABEL = "generate_checklist"
HERE = Path(__file__).resolve().parent
CONFIG_PATH = HERE / "config.yaml"
DEFAULT_OUTPUT_DIR = HERE / "output"

REQUIRED_COLUMNS = ("Artifact Level", "Dimension", "dimension description", "Sub-dimension", "seed questions")


def load_config():
    config = yaml.safe_load(CONFIG_PATH.read_text(encoding="utf-8"))
    required = ("model", "diversify_prompt", "elaborate_prompt", "merge_prompt", "filter_prompt",
                "artifact_level_targets")
    missing = [k for k in required if config.get(k) is None]
    if missing:
        raise ValueError("{} is missing required key(s): {}".format(CONFIG_PATH, ", ".join(missing)))
    return config


CONFIG = load_config()

MAX_DIVERSIFIED = CONFIG.get("max_diversified_per_question") or None
MAX_ELABORATED = CONFIG.get("max_elaborated_per_question") or None
MAX_FILTERED = CONFIG.get("max_filtered_per_subdimension") or None


def _count_kwargs():
    """Prompt-facing sentences for each step's max-output config, plugged into the
    {..._count_instruction} placeholders in config.yaml's prompt templates. Passed
    to every .format() call regardless of which placeholders that template actually
    uses -- str.format() ignores unused kwargs."""
    return {
        "diversify_count_instruction": (
            "Create at most {} diversified question(s) per sub-dimension.".format(MAX_DIVERSIFIED)
            if MAX_DIVERSIFIED else
            "Create as many diversified questions per sub-dimension as are genuinely useful "
            "(no fixed maximum)."
        ),
        "elaborate_count_instruction": (
            "up to {} sub-sub-questions".format(MAX_ELABORATED)
            if MAX_ELABORATED else
            "as many sub-sub-questions as are genuinely useful (no fixed maximum)"
        ),
        "filter_count_instruction": (
            "Keep at most {} question(s) per sub-dimension after filtering.".format(MAX_FILTERED)
            if MAX_FILTERED else
            "Keep as many questions per sub-dimension as pass the criteria above (no fixed maximum)."
        ),
    }


def _line(group, message):
    return "[{}] {}{}".format(LABEL, "{}: ".format(group) if group else "", message)


def _run_tag():
    return datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")


def _append_jsonl(path, record):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("a", encoding="utf-8") as handle:
        handle.write(json.dumps(record, ensure_ascii=False) + "\n")


# ---------------------------------------------------------------------------
# CSV loading
# ---------------------------------------------------------------------------

def load_seed_rows(csv_path):
    """Read the seed-question CSV into {group: [row, ...]}, where group is
    "Artifact Level / Dimension". Row order within a group is preserved from the file."""
    path = Path(csv_path)
    if not path.is_file():
        raise FileNotFoundError("{} not found.".format(path))

    by_group = {}
    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError("{} is missing required column(s): {}".format(path, ", ".join(missing)))
        has_sub_dim_description = "Sub-dimension definition" in (reader.fieldnames or [])
        for line_number, raw in enumerate(reader, start=2):
            artifact_level = (raw.get("Artifact Level") or "").strip()
            ce_dimension = (raw.get("Dimension") or "").strip()
            dim_description = (raw.get("dimension description") or "").strip()
            sub_dimension = (raw.get("Sub-dimension") or "").strip()
            sub_dim_description = (raw.get("Sub-dimension definition") or "").strip() if has_sub_dim_description else ""
            question_en = (raw.get("seed questions") or "").strip()
            if not artifact_level and not ce_dimension and not sub_dimension and not question_en:
                continue  # blank row
            if not question_en:
                raise ValueError("{}:{}: missing \"seed questions\".".format(path, line_number))
            if not dim_description:
                raise ValueError(
                    "{}:{}: missing \"dimension description\" for {} / {}.".format(
                        path, line_number, artifact_level, ce_dimension
                    )
                )
            group = "{} / {}".format(artifact_level, ce_dimension)
            row = {
                "row_id": "r{}".format(line_number),
                "group": group,
                "artifact_level": artifact_level,
                "dimension": ce_dimension,
                "dim_description": dim_description,
                "sub_dimension": sub_dimension,
                "sub_dim_description": sub_dim_description,
                "context_hint": " > ".join(p for p in (artifact_level, ce_dimension, sub_dimension) if p),
                "question_en": question_en,
            }
            existing = by_group.get(group)
            if existing and existing[0]["dim_description"] != dim_description:
                raise ValueError(
                    "{}:{}: \"dimension description\" for {} disagrees with an earlier row in the same "
                    "group -- every row sharing an Artifact Level/Dimension must give the same "
                    "description.".format(path, line_number, group)
                )
            by_group.setdefault(group, []).append(row)
    return by_group


# ---------------------------------------------------------------------------
# Stage 1 -- augment: Question Diversification and Question Elaboration, CheckEval's
# two augmentation strategies (Lee et al. 2025, Section 3.2, prompts in Appendix F
# Figures 7-8). Neither call sees the other's output ("performed independently
# rather than sequentially") -- they differ in granularity by design here:
# diversification is batched per group (every seed question in one Artifact
# Level/Dimension, one call, matching Figure 7); elaboration runs per sub-dimension
# and seed question (one call per row), so each seed gets its own focused 3-10
# sub-sub-question breakdown instead of sharing a call with its siblings.
# ---------------------------------------------------------------------------

DIVERSIFY_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "diversified_by_sub_dimension": {
            "type": "array",
            "description": "One entry per sub-dimension listed above, in the same order.",
            "items": {
                "type": "object",
                "properties": {
                    "sub_dimension": {
                        "type": "string",
                        "description": "The sub-dimension's name, exactly as given above.",
                    },
                    "diversified": {
                        "type": "array",
                        "items": {"type": "string"},
                        **({"maxItems": MAX_DIVERSIFIED} if MAX_DIVERSIFIED else {}),
                        "description": (
                            "Up to {} questions".format(MAX_DIVERSIFIED) if MAX_DIVERSIFIED else "Questions"
                        ) + (
                            " exploring different perspectives or contexts of this "
                            "sub-dimension's seed question -- distinct facets, not "
                            "reworded copies of the seed and not narrower cases of it."
                        ),
                    },
                },
                "required": ["sub_dimension", "diversified"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["diversified_by_sub_dimension"],
    "additionalProperties": False,
}

# Same {"sub_dimension": ..., "...": [...]} shape as DIVERSIFY_JSON_SCHEMA's list
# items, just not wrapped in a list -- elaborate_row() already runs per sub-dimension
# and seed question, so there is only ever the one entry to return. (An earlier
# version tried a dynamic dict key -- {"Obj-coverage": [...]} -- instead of this named
# "sub_dimension" field; that hung indefinitely against the live API, confirmed by
# isolated testing. Constrained JSON generation needs every key enumerable in the
# schema ahead of time -- it can supply a value, never invent the key itself.)
ELABORATE_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "sub_dimension": {
            "type": "string",
            "description": "The sub-dimension's name, exactly as given above.",
        },
        "elaborated": {
            "type": "array",
            "items": {"type": "string"},
            **({"maxItems": MAX_ELABORATED} if MAX_ELABORATED else {}),
            "description": (
                "{} questions".format(
                    "Up to {}".format(MAX_ELABORATED) if MAX_ELABORATED else "Several"
                ) + " that narrow this seed question's own check into more "
                "specific, concrete sub-cases of the exact same thing -- not a different "
                "facet of the sub-dimension."
            ),
        },
    },
    "required": ["sub_dimension", "elaborated"],
    "additionalProperties": False,
}


async def _run_single_turn(options, prompt, retries=2, group=None):
    """One independent turn against a fresh client -- deliberately not reusing a
    client across groups, so no conversation history leaks between them."""
    last_error = None
    for attempt in range(retries + 1):
        async with ClaudeSDKClient(options=options) as client:
            await client.query(prompt)
            async for message in client.receive_messages():
                if isinstance(message, ResultMessage):
                    if message.structured_output is None:
                        last_error = {"error": "no structured_output on ResultMessage", "result": message.result}
                        break
                    return message.structured_output
        if attempt < retries:
            print(_line(group, "  retrying turn after transient failure ({}/{}): {}".format(
                attempt + 1, retries, last_error)))
    raise RuntimeError("turn failed after retries: {}".format(last_error))


def _render_sub_dim_seed_questions(rows):
    """{sub_dim_and_seed_questions} -- every row's Sub-dimension + seed question,
    numbered. The model is expected to key its answer by each sub-dimension's name,
    exactly as printed here -- see _norm_key() for how that's matched back to a row."""
    lines = []
    for i, row in enumerate(rows, start=1):
        lines.append("{}. {}".format(i, row["sub_dimension"] or "(unnamed)"))
        if row.get("sub_dim_description"):
            lines.append('   Definition: "{}"'.format(row["sub_dim_description"]))
        lines.append('   Seed question: "{}"'.format(row["question_en"]))
    return "\n".join(lines)


def _norm_key(value):
    """Whitespace/case-insensitive match for a sub-dimension name -- the model echoes
    it back as a dict key rather than an opaque id, so exact-string matching is too
    fragile against harmless variation (extra spaces, different casing)."""
    return re.sub(r"\s+", " ", str(value or "").strip()).casefold()


def _resolve_target_component(artifact_level):
    return CONFIG["artifact_level_targets"].get(
        artifact_level,
        "{} (no course_information.md mapping on file for this artifact level -- "
        "see artifact_level_targets in config.yaml)".format(artifact_level),
    )


def _group_prompt(template_key, rows):
    """Renders a template against every row of a group at once -- used by
    diversify_group(), which is batched per group."""
    return CONFIG[template_key].format(
        target_component=_resolve_target_component(rows[0]["artifact_level"]),
        dimension=rows[0]["dimension"],
        dim_description=rows[0]["dim_description"],
        sub_dim_and_seed_questions=_render_sub_dim_seed_questions(rows),
        **_count_kwargs(),
    )


def _row_prompt(template_key, row):
    """Renders a template against a single row -- used by elaborate_row(), which
    runs per sub-dimension and seed question."""
    return CONFIG[template_key].format(
        target_component=_resolve_target_component(row["artifact_level"]),
        dimension=row["dimension"],
        dim_description=row["dim_description"],
        sub_dim_and_seed_questions=_render_sub_dim_seed_questions([row]),
        **_count_kwargs(),
    )


def _extract_diversify_by_sub_dimension(result):
    """{"diversified_by_sub_dimension": [{"sub_dimension": ..., "diversified": [...]}, ...]}
    -> {normalized sub_dimension: [...]}."""
    by_sub_dim = {}
    for entry in (result or {}).get("diversified_by_sub_dimension") or []:
        sub_dim = (entry or {}).get("sub_dimension")
        questions = (entry or {}).get("diversified") or []
        cleaned = [str(q).strip() for q in questions if str(q).strip()]
        by_sub_dim[_norm_key(sub_dim)] = cleaned[:MAX_DIVERSIFIED] if MAX_DIVERSIFIED else cleaned
    return by_sub_dim


async def diversify_group(group, rows, model, effort):
    """Question Diversification for every seed question in this group at once.
    Independent of elaborate_row() -- neither call sees the other's output."""
    options = ClaudeAgentOptions(
        model=model, effort=effort, allowed_tools=[], permission_mode="acceptEdits",
        output_format={"type": "json_schema", "schema": DIVERSIFY_JSON_SCHEMA},
    )
    result = await _run_single_turn(options, _group_prompt("diversify_prompt", rows), group=group)
    by_sub_dim = _extract_diversify_by_sub_dimension(result)
    return {row["row_id"]: by_sub_dim.get(_norm_key(row["sub_dimension"]), []) for row in rows}


async def elaborate_row(group, row, model, effort):
    """Question Elaboration for one sub-dimension and seed question. Independent of
    diversify_group() and of every other row's elaborate_row() call."""
    options = ClaudeAgentOptions(
        model=model, effort=effort, allowed_tools=[], permission_mode="acceptEdits",
        output_format={"type": "json_schema", "schema": ELABORATE_JSON_SCHEMA},
    )
    result = await _run_single_turn(options, _row_prompt("elaborate_prompt", row), group=group)
    if _norm_key(result.get("sub_dimension")) != _norm_key(row["sub_dimension"]):
        print(_line(group, "  elaborate[{}]: model echoed sub_dimension {!r}, expected {!r} -- using its answer anyway".format(
            row["row_id"], result.get("sub_dimension"), row["sub_dimension"])))
    cleaned = [str(q).strip() for q in (result.get("elaborated") or []) if str(q).strip()]
    return cleaned[:MAX_ELABORATED] if MAX_ELABORATED else cleaned


async def augment_group(group, rows, model, effort):
    """Both augmentation steps for this group, run concurrently since they are all
    independent of each other -- the one group-wide diversify call and one
    elaborate_row() call per row. Returns {row_id: (diversified, elaborated)} -- a
    row diversify_group() didn't echo back gets an empty list rather than a KeyError."""
    diversified_by_row, *elaborated_lists = await asyncio.gather(
        diversify_group(group, rows, model, effort),
        *(elaborate_row(group, row, model, effort) for row in rows),
    )
    return {
        row["row_id"]: (diversified_by_row.get(row["row_id"], []), elaborated_lists[i])
        for i, row in enumerate(rows)
    }


# ---------------------------------------------------------------------------
# Stage 2 -- merge: one call per group. For each sub-dimension's own candidate pool
# (never across sub-dimensions -- that's left to the filter stage below), the model
# partitions every candidate's number into clusters and, for any cluster of 2+ truly
# redundant candidates, supplies one rewritten question folding in every nuance the
# cluster individually covered.
#
# Candidates are clustered by *number* (matching _render_numbered_candidate_pool()'s
# per-sub-dimension numbering), not by echoing text back -- so a genuinely
# non-redundant candidate is still resolved from the number the model assigned it,
# never from string-matching its own possibly-drifted echo. What actually reaches
# the filter stage (_extract_merged() below) is built here in code, not trusted
# from the model's prose claim to have "passed it through unchanged":
#   - a cluster of exactly one candidate number -> that candidate's original text,
#     read straight from the pool this process itself rendered (immune to the model
#     paraphrasing a question it was supposed to leave untouched).
#   - a cluster of 2+ candidate numbers -> the model's merged_question rewrite (the
#     original members are dropped -- this is the one case a raw candidate doesn't
#     reach the filter stage, on purpose, since a merge cluster's rewrite fully
#     represents its members' checks).
#   - any candidate number the model's clusters never mention -> its original text,
#     same as a singleton cluster (a safety net against the model silently omitting
#     a candidate rather than either passing it through or clustering it away).
# ---------------------------------------------------------------------------

MERGE_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "merged_by_sub_dimension": {
            "type": "array",
            "description": "One entry per sub-dimension listed above, in the same order.",
            "items": {
                "type": "object",
                "properties": {
                    "sub_dimension": {
                        "type": "string",
                        "description": "The sub-dimension's name, exactly as given above.",
                    },
                    "clusters": {
                        "type": "array",
                        "description": (
                            "A partition of this sub-dimension's candidate numbers (1..N, "
                            "as listed above) into clusters. Every candidate number must "
                            "appear in exactly one cluster."
                        ),
                        "items": {
                            "type": "object",
                            "properties": {
                                "source_indices": {
                                    "type": "array",
                                    "items": {"type": "integer"},
                                    "description": (
                                        "One or more of this sub-dimension's candidate "
                                        "numbers that belong in this cluster -- a single "
                                        "number for a candidate with no redundant partner, "
                                        "two or more for a truly redundant group."
                                    ),
                                },
                                "merged_question": {
                                    "type": "string",
                                    "description": (
                                        "Required only when source_indices has 2+ entries: "
                                        "the one rewritten question that folds in every "
                                        "nuance those redundant candidates individually "
                                        "covered. Ignored (the original candidate text is "
                                        "used instead) when source_indices has just one "
                                        "entry -- leave it empty in that case."
                                    ),
                                },
                            },
                            "required": ["source_indices", "merged_question"],
                            "additionalProperties": False,
                        },
                    },
                },
                "required": ["sub_dimension", "clusters"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["merged_by_sub_dimension"],
    "additionalProperties": False,
}


async def merge_group_raw(group, rows, candidates_by_row, model, effort):
    """The merge LLM call's raw structured output -- kept separate from
    _extract_merged() so the untouched model response can be logged before any
    postprocessing happens."""
    options = ClaudeAgentOptions(
        model=model,
        effort=effort,
        allowed_tools=[],
        permission_mode="acceptEdits",
        output_format={"type": "json_schema", "schema": MERGE_JSON_SCHEMA},
    )
    return await _run_single_turn(options, _merge_prompt(rows, candidates_by_row), group=group)


def _resolve_merge_clusters(clusters, pool):
    """One sub-dimension's clusters (candidate-number partition) plus its numbered
    candidate pool -> the flat list of questions that reach the filter stage, per the
    rules in the comment above MERGE_JSON_SCHEMA."""
    covered = set()
    resolved = []
    for cluster in clusters or []:
        indices = sorted({
            i for i in (cluster or {}).get("source_indices") or []
            if isinstance(i, int) and 1 <= i <= len(pool)
        })
        if not indices:
            continue
        covered.update(indices)
        if len(indices) == 1:
            resolved.append(pool[indices[0] - 1])
        else:
            merged_question = str((cluster or {}).get("merged_question") or "").strip()
            if merged_question:
                resolved.append(merged_question)
            else:
                # Model flagged a real (2+) redundant cluster but gave no rewrite --
                # keep every original member rather than silently drop them.
                resolved.extend(pool[i - 1] for i in indices)
    # Any candidate number missing from every cluster -- safety net, see comment above.
    resolved.extend(pool[i - 1] for i in range(1, len(pool) + 1) if i not in covered)
    return resolved


def _extract_merged(merge_result, rows, candidates_by_row):
    """{row_id: [resolved question, ...]} -- a flat list per row, ready to hand to
    the filter stage in place of its raw (diversified, elaborated) tuple. candidates_by_row
    must be the same raw tuple form _merge_prompt() rendered, so candidate numbers
    resolve back to the exact text the model saw."""
    by_sub_dim = {}
    for entry in (merge_result or {}).get("merged_by_sub_dimension") or []:
        sub_dim = (entry or {}).get("sub_dimension")
        by_sub_dim[_norm_key(sub_dim)] = (entry or {}).get("clusters") or []

    result = {}
    for row in rows:
        pool = _row_candidates(row, candidates_by_row)
        clusters = by_sub_dim.get(_norm_key(row["sub_dimension"]))
        # No entry at all for this sub-dimension -- treat as "everything passes
        # through untouched" rather than silently dropping the whole pool.
        result[row["row_id"]] = _resolve_merge_clusters(clusters, pool) if clusters is not None else list(pool)
    return result


# ---------------------------------------------------------------------------
# Stage 3 -- filter: one call per group (per Dimension, batching every sub-dimension
# in it -- never per sub-dimension alone), reviewing the whole candidate pool the
# merge stage produced and trimming it down to what earns its place.
#
# Same {"sub_dimension": ..., "questions": [...]} named-key shape as
# DIVERSIFY_JSON_SCHEMA's list items -- not the dynamic-dict-key form the paper's own
# Figure 9 shows ({"Sub-dimension Name": [...]}), which hangs indefinitely against the
# live API for the same reason ELABORATE_JSON_SCHEMA's first draft did (see the note
# above ELABORATE_JSON_SCHEMA): constrained JSON generation needs every key
# enumerable in the schema ahead of time, so a value is fine, a dynamic key is not.
# ---------------------------------------------------------------------------

FILTER_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "filtered_by_sub_dimension": {
            "type": "array",
            "description": "One entry per sub-dimension listed above, in the same order.",
            "items": {
                "type": "object",
                "properties": {
                    "sub_dimension": {
                        "type": "string",
                        "description": "The sub-dimension's name, exactly as given above.",
                    },
                    "questions": {
                        "type": "array",
                        "items": {"type": "string"},
                        **({"maxItems": MAX_FILTERED} if MAX_FILTERED else {}),
                        "description": (
                            "The questions kept for this sub-dimension after filtering "
                            + ("(at most {})".format(MAX_FILTERED) if MAX_FILTERED else "")
                            + " -- verbatim from the candidate list above, never reworded, "
                            "trimmed, or invented."
                        ),
                    },
                },
                "required": ["sub_dimension", "questions"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["filtered_by_sub_dimension"],
    "additionalProperties": False,
}


def _row_candidates(row, candidates_by_row):
    """A row's full candidate pool as a flat list of question strings. Accepts either
    augment_group()'s raw (diversified, elaborated) tuple form -- prepending the seed
    question -- or the merge stage's already-flat, already-resolved list form."""
    entry = candidates_by_row[row["row_id"]]
    if isinstance(entry, tuple):
        diversified, elaborated = entry
        return [row["question_en"]] + diversified + elaborated
    return list(entry)


def _render_numbered_candidate_pool(rows, candidates_by_row):
    """{numbered_candidate_pool} -- every row's full candidate pool, grouped by
    sub-dimension, numbered 1..N *within each sub-dimension's own block* (numbering
    restarts per sub-dimension). The merge stage asks the model to cluster by these
    numbers rather than by echoing text back, so clustering survives duplicate or
    near-identical candidate wording that plain string-matching couldn't tell apart."""
    lines = []
    for row in rows:
        candidates = _row_candidates(row, candidates_by_row)
        lines.append('"{}":'.format(row["sub_dimension"] or "(unnamed)"))
        if row.get("sub_dim_description"):
            lines.append('  Definition: "{}"'.format(row["sub_dim_description"]))
        for i, q in enumerate(candidates, start=1):
            lines.append('  {}. "{}"'.format(i, q))
        lines.append("")
    return "\n".join(lines)


def _render_list_of_sub_questions(rows, candidates_by_row):
    """{list_of_sub_questions} -- every row's full candidate pool, grouped by
    sub-dimension. Built entirely from the prior stage's own output -- nothing here
    is hand-typed, so each stage only ever sees what came out of the one before it."""
    lines = []
    for row in rows:
        candidates = _row_candidates(row, candidates_by_row)
        lines.append('"{}":'.format(row["sub_dimension"] or "(unnamed)"))
        if row.get("sub_dim_description"):
            lines.append('  Definition: "{}"'.format(row["sub_dim_description"]))
        for q in candidates:
            lines.append('  - "{}"'.format(q))
        lines.append("")
    return "\n".join(lines)


def _merge_prompt(rows, candidates_by_row):
    return CONFIG["merge_prompt"].format(
        target_component=_resolve_target_component(rows[0]["artifact_level"]),
        dimension=rows[0]["dimension"],
        dim_description=rows[0]["dim_description"],
        numbered_candidate_pool=_render_numbered_candidate_pool(rows, candidates_by_row),
        **_count_kwargs(),
    )


def _filter_prompt(rows, candidates_by_row):
    return CONFIG["filter_prompt"].format(
        target_component=_resolve_target_component(rows[0]["artifact_level"]),
        dimension=rows[0]["dimension"],
        dim_description=rows[0]["dim_description"],
        list_of_sub_questions=_render_list_of_sub_questions(rows, candidates_by_row),
        **_count_kwargs(),
    )


async def filter_group_raw(group, rows, candidates_by_row, model, effort):
    """The filter LLM call's raw structured output -- kept separate from
    _extract_kept() so the untouched model response can be logged before any
    postprocessing (whitespace stripping, ...) happens."""
    options = ClaudeAgentOptions(
        model=model,
        effort=effort,
        allowed_tools=[],
        permission_mode="acceptEdits",
        output_format={"type": "json_schema", "schema": FILTER_JSON_SCHEMA},
    )
    return await _run_single_turn(options, _filter_prompt(rows, candidates_by_row), group=group)


def _extract_kept(filter_result, rows):
    """The filter stage's own criteria (alignment, redundancy, style) impose no
    count limit -- whatever it kept per sub-dimension is final, with no cap here."""
    by_sub_dim = {}
    for entry in (filter_result or {}).get("filtered_by_sub_dimension") or []:
        sub_dim = (entry or {}).get("sub_dimension")
        questions = (entry or {}).get("questions") or []
        cleaned = [str(q).strip() for q in questions if str(q).strip()]
        by_sub_dim[_norm_key(sub_dim)] = cleaned[:MAX_FILTERED] if MAX_FILTERED else cleaned
    return {row["row_id"]: by_sub_dim.get(_norm_key(row["sub_dimension"]), []) for row in rows}


# ---------------------------------------------------------------------------
# Orchestration
# ---------------------------------------------------------------------------

def load_augment_log(path):
    """Reload a prior run's logs/augment.jsonl into the same {row_id: (diversified,
    elaborated)} shape augment_group() returns, keyed additionally by group so a
    re-run can look up each group's rows without re-calling the LLM.
    Used by --reuse-augment to replay only the merge+filter stages (e.g. after
    editing merge_prompt or filter_prompt in config.yaml) without paying for
    diversify/elaborate again."""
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
            row_id = record.get("row_id")
            phase = record.get("phase")
            if not group or not row_id or phase not in ("diversification", "elaboration"):
                raise ValueError("{}:{}: missing group/row_id, or phase isn't "
                                  "\"diversification\"/\"elaboration\".".format(path, line_number))
            entry = by_group.setdefault(group, {}).setdefault(row_id, {"diversification": [], "elaboration": []})
            entry[phase] = record.get("questions") or []
    return {
        group: {row_id: (entry["diversification"], entry["elaboration"]) for row_id, entry in rows.items()}
        for group, rows in by_group.items()
    }


def load_merge_log(path):
    """Reload a prior run's logs/merge.jsonl into {group: {normalized sub_dimension:
    [questions]}}, ready to hand straight to the filter stage -- skips the
    diversify/elaborate calls *and* the merge LLM call entirely. Reads the
    code-resolved "resolved_by_sub_dimension" field where present (current runs);
    falls back to "result.merged_by_sub_dimension[].questions" for merge.jsonl from
    before that field existed (pre-cluster-redesign runs, which stored the resolved
    list directly under "questions" rather than as a candidate-number cluster).
    Used by --reuse-merge to re-run only the filter stage (e.g. after editing
    filter_prompt in config.yaml) without paying for augment or merge again."""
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
                raise ValueError("{}:{}: missing \"group\".".format(path, line_number))
            entries = record.get("resolved_by_sub_dimension")
            if entries is None:
                entries = ((record.get("result") or {}).get("merged_by_sub_dimension")) or []
            by_sub_dim = {}
            for entry in entries or []:
                sub_dim = (entry or {}).get("sub_dimension")
                questions = [str(q).strip() for q in (entry or {}).get("questions") or [] if str(q).strip()]
                by_sub_dim[_norm_key(sub_dim)] = questions
            by_group[group] = by_sub_dim  # last occurrence wins
    return by_group


async def _merge_then_filter(group, rows, candidates_by_row, model, effort, run_dir, dry_run):
    """Shared tail of process_group() for both the normal path and --reuse-augment:
    merge each sub-dimension's own candidate pool down (collapsing redundant clusters
    into one rewritten question), then filter what's left. candidates_by_row here is
    always the augment stage's raw (diversified, elaborated)-tuple form."""
    pre_merge_count = sum(len(_row_candidates(row, candidates_by_row)) for row in rows)
    print(_line(group, "merging candidate pool ({} raw question(s) across {} row(s))".format(pre_merge_count, len(rows))))
    merge_result = await merge_group_raw(group, rows, candidates_by_row, model, effort)
    merged_by_row = _extract_merged(merge_result, rows, candidates_by_row)
    if not dry_run:
        # "result" is the model's raw cluster output (for auditing what it decided);
        # "resolved_by_sub_dimension" is what _extract_merged() actually built from it
        # (post code-side cluster resolution) -- the same shape filter.jsonl already
        # uses, so downstream tooling (analyze_logs.py) can read it the same way.
        _append_jsonl(run_dir / "logs" / "merge.jsonl", {
            "group": group,
            "result": merge_result,
            "resolved_by_sub_dimension": [
                {"sub_dimension": row["sub_dimension"], "questions": merged_by_row[row["row_id"]]}
                for row in rows
            ],
        })
    merged_count = sum(len(v) for v in merged_by_row.values())
    print(_line(group, "  merged/passed-through to {} question(s)".format(merged_count)))

    print(_line(group, "filtering candidate pool"))
    filter_result = await filter_group_raw(group, rows, merged_by_row, model, effort)
    kept_by_row = _extract_kept(filter_result, rows)
    if not dry_run:
        _append_jsonl(run_dir / "logs" / "filter.jsonl", {"group": group, "result": filter_result})
    kept_count = sum(len(v) for v in kept_by_row.values())
    print(_line(group, "kept {} checklist question(s) across {} row(s)".format(kept_count, len(rows))))
    return kept_count


async def process_group(group, rows, model, effort, run_dir, dry_run, reused_candidates=None, reused_merged=None):
    if reused_merged is not None:
        candidates_by_row = {row["row_id"]: reused_merged.get(_norm_key(row["sub_dimension"]), []) for row in rows}
        print(_line(group, "reusing {} row(s)' merge output from prior run (no diversify/elaborate/merge calls)".format(len(rows))))
        print(_line(group, "filtering candidate pool"))
        filter_result = await filter_group_raw(group, rows, candidates_by_row, model, effort)
        kept_by_row = _extract_kept(filter_result, rows)
        if not dry_run:
            _append_jsonl(run_dir / "logs" / "filter.jsonl", {"group": group, "result": filter_result})
        kept_count = sum(len(v) for v in kept_by_row.values())
        print(_line(group, "kept {} checklist question(s) across {} row(s)".format(kept_count, len(rows))))
        return kept_count

    if reused_candidates is not None:
        missing = [row["row_id"] for row in rows if row["row_id"] not in reused_candidates]
        if missing:
            raise ValueError("{}: --reuse-augment log has no augment record for row(s) {} -- "
                              "does the CSV still match the run that log came from?".format(
                                  group, ", ".join(missing)))
        candidates_by_row = {row["row_id"]: reused_candidates[row["row_id"]] for row in rows}
        print(_line(group, "reusing {} raw question(s)' augment output from prior run (no diversify/elaborate calls)".format(len(rows))))
        return await _merge_then_filter(group, rows, candidates_by_row, model, effort, run_dir, dry_run)

    print(_line(group, "augmenting {} raw question(s) as one batch (diversification + elaboration, independently)".format(len(rows))))
    candidates_by_row = await augment_group(group, rows, model, effort)
    for row in rows:
        diversified, elaborated = candidates_by_row[row["row_id"]]
        if dry_run:
            print(_line(group, "  augment[{}]: +{} diversified, +{} elaborated".format(
                row["row_id"], len(diversified), len(elaborated))))
        else:
            base = {
                "group": group, "row_id": row["row_id"], "artifact_level": row["artifact_level"],
                "dimension": row["dimension"], "sub_dimension": row["sub_dimension"],
                "question_en": row["question_en"],
            }
            # Logged as two separate lines -- one per independent augmentation call -- so
            # each phase's raw output is analyzable on its own, not just the merged pair.
            _append_jsonl(run_dir / "logs" / "augment.jsonl", dict(base, phase="diversification", questions=diversified))
            _append_jsonl(run_dir / "logs" / "augment.jsonl", dict(base, phase="elaboration", questions=elaborated))

    return await _merge_then_filter(group, rows, candidates_by_row, model, effort, run_dir, dry_run)


async def run(csv_path, model, effort, group_filter, output_dir, run_tag, dry_run,
              reuse_augment=None, reuse_merge=None):
    by_group = load_seed_rows(csv_path)
    if group_filter:
        missing = [g for g in group_filter if g not in by_group]
        if missing:
            raise ValueError("--group {} not found in {}. Available: {}".format(
                ", ".join(missing), csv_path, ", ".join(sorted(by_group))))
        by_group = {g: rows for g, rows in by_group.items() if g in group_filter}

    augment_by_group = None
    if reuse_augment:
        augment_by_group = load_augment_log(reuse_augment)
        missing = [g for g in by_group if g not in augment_by_group]
        if missing:
            raise ValueError("--reuse-augment {} has no group(s) {} -- does the CSV still match "
                              "the run that log came from?".format(reuse_augment, ", ".join(missing)))

    merge_by_group = None
    if reuse_merge:
        merge_by_group = load_merge_log(reuse_merge)
        missing = [g for g in by_group if g not in merge_by_group]
        if missing:
            raise ValueError("--reuse-merge {} has no group(s) {} -- does the CSV still match "
                              "the run that log came from?".format(reuse_merge, ", ".join(missing)))

    run_dir = None if dry_run else output_dir / run_tag
    if run_dir:
        stage_note = (
            " (filter stage only, replaying {})".format(reuse_merge) if reuse_merge else
            " (merge+filter stage only, replaying {})".format(reuse_augment) if reuse_augment else
            ""
        )
        print(_line(None, "run {} -- writing logs to {}{}".format(run_tag, run_dir, stage_note)))

    for group, rows in by_group.items():
        reused_merged = merge_by_group[group] if merge_by_group is not None else None
        reused_candidates = augment_by_group[group] if augment_by_group is not None else None
        await process_group(group, rows, model, effort, run_dir, dry_run,
                             reused_candidates=reused_candidates, reused_merged=reused_merged)


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("csv_path", help="CSV of raw CheckEval-style seed questions -- see module docstring for schema.")
    parser.add_argument("--group", action="append", default=None,
                         help="Only process this \"Artifact Level / Dimension\" group (repeatable). "
                         "Default: every group found in the CSV.")
    parser.add_argument("--model", default=CONFIG["model"], help="e.g. sonnet, opus, haiku, claude-sonnet-5.")
    parser.add_argument("--effort", default=CONFIG.get("effort"), help="low, medium, high, xhigh, max.")
    parser.add_argument("--output-dir", default=DEFAULT_OUTPUT_DIR, type=Path,
                         help="Where run logs are written (default {}).".format(DEFAULT_OUTPUT_DIR))
    parser.add_argument("--run-tag", default=None,
                         help="Subfolder of --output-dir for this run (default: a UTC timestamp).")
    parser.add_argument("--dry-run", action="store_true",
                         help="Print progress only -- no logs written.")
    reuse_group = parser.add_mutually_exclusive_group()
    reuse_group.add_argument("--reuse-augment", type=Path, default=None,
                         help="Path to a prior run's logs/augment.jsonl. Skips the diversify/elaborate "
                         "LLM calls entirely and replays only the merge+filter stages against that log's "
                         "candidates -- e.g. after editing merge_prompt or filter_prompt in config.yaml and "
                         "wanting to re-run without regenerating candidates. CSV rows must match the run "
                         "that log came from (same groups/sub-dimensions).")
    reuse_group.add_argument("--reuse-merge", type=Path, default=None,
                         help="Path to a prior run's logs/merge.jsonl. Skips diversify/elaborate *and* the "
                         "merge LLM call entirely, and replays only the filter stage against that log's "
                         "resolved candidates -- e.g. after editing just filter_prompt in config.yaml and "
                         "wanting to re-filter without regenerating candidates or re-merging. Also works "
                         "against merge.jsonl from before the cluster-based merge redesign. CSV rows must "
                         "match the run that log came from (same groups/sub-dimensions).")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)
    run_tag = args.run_tag or _run_tag()
    asyncio.run(run(args.csv_path, args.model, args.effort, args.group,
                    args.output_dir, run_tag, args.dry_run, args.reuse_augment, args.reuse_merge))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
