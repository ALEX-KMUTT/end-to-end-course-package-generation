"""Shared, backend-agnostic prompt building for LLM-as-judge over a finished
course output directory.

run_llm_judge.py (Claude Agent SDK), run_llm_judge_openrouter.py (OpenRouter chat
completions) and run_llm_judge_jev.py (OpenRouter decisions API) all import from
here, so the judge instruction text, checklist scoring and target/context
resolution cannot drift between backends -- only the transport to the model differs.

Dimension specs live in scripts/evaluation/evaluation_dimensions/*.yaml.
"""

import copy
import re
from pathlib import Path

try:
    import yaml
except ImportError:
    import sys
    print(
        "[judge_prompt] pyyaml is not installed -- run `pip install pyyaml` first.",
        file=sys.stderr,
    )
    raise SystemExit(1)

JUDGE_PROMPT_TEMPLATE = """
## Persona
You are an instructional-design quality judge scoring the dimension "{dimension}".
The target and context content have already been extracted for you below -- you have no
tools and cannot read any other file. Judge only from what is given.

## Target Content
Score ONLY this content.
---
{target_content}
---

## Context Content
Background only -- do not judge or penalize anything found here that isn't also in the
target content above.
---
{context_content}
---

## Instruction
{prompt}

## Output
- "score" is one of 0, 0.5, or 1, mechanically derived from your Bad bullets' severity tags
below -- not a separate holistic judgement: any Bad tagged [blocking] -> score 0; else any
Bad tagged [minor] -> score 0.5; no Bad bullets at all -> score 1.

- "reason", write exactly three labeled sections, each short bullets, terse -- no padding, no restating the score.
Keep every bullet concise: one short sentence or fragment, no multi-clause explanations.
Each bullet must point to where in the content it applies -- e.g. slide number/title, quiz question number, section name -- so the issue is locatable without re-reading the whole file.
Every Bad bullet must start with its severity tag, [blocking] or [minor]:

    - Good: <what works> (<location>)

    - Bad: [blocking|minor] <what's wrong or missing> (<location>)

    - Suggest: <concrete edit to fix each Bad bullet -- what to change it to, not just what's wrong> (<location>)"""

NO_CONTEXT_PLACEHOLDER = "(none -- target content is self-contained)"

PROMPT_DIR = Path(__file__).resolve().parent / "evaluation_dimensions"

# Enforced via each backend's own structured-output mechanism (Claude Agent SDK's
# output_format / OpenRouter's response_format) -- the score/reason shape below is
# the single source of truth for both.
VERDICT_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "score": {
            "type": "number",
            "enum": [0, 0.5, 1],
            "description": (
                "Mechanically derived from the Bad bullets' severity tags in \"reason\", not "
                "a separate holistic judgement: any Bad tagged [blocking] -> 0; else any Bad "
                "tagged [minor] -> 0.5; no Bad bullets at all -> 1."
            ),
        },
        "reason": {
            "type": "string",
            "description": (
                "Why scored this way. Exactly three labeled sections, each short "
                "bullet points, terse. Each bullet names a location (slide number/title, "
                "quiz question number, section name) so the issue is findable:\n"
                "Good: <what works> (<location>)\n"
                "Bad: [blocking|minor] <what's wrong or missing> (<location>)\n"
                "Suggest: <concrete edit fixing each Bad bullet -- the replacement text/change, "
                "not just a restatement of the problem> (<location>)\n"
                "Every Bad bullet must start with its severity tag, [blocking] or [minor]. "
                "Omit a section's bullets (but keep the label) if nothing applies. "
                "No padding, no restating the score. Keep every bullet concise -- one "
                "short sentence or fragment, no multi-clause explanations."
            ),
        },
    },
    "required": ["score", "reason"],
    "additionalProperties": False,
}

# ---------------------------------------------------------------------------
# Closed-checklist protocol.
#
# A dimension carrying a `checklist:` block is evaluated by answering each of its
# questions independently rather than by enumerating faults. The evaluator never
# sees which items are `critical` -- that field is declared in the yaml at design
# time and applied by score_checklist() afterwards, so no severity judgement is
# delegated to the evaluator at run time.
#
# Every checklist question is answered exactly once against the target as a
# whole -- no per-item enumeration, no target-identification field.
# ---------------------------------------------------------------------------
CHECKLIST_JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "answers": {
            "type": "array",
            "description": "Exactly one entry per checklist question.",
            "items": {
                "type": "object",
                "properties": {
                    "id": {
                        "type": "string",
                        "description": "The checklist item's id, verbatim.",
                    },
                    "answer": {
                        "type": "string",
                        "enum": ["pass", "not_pass"],
                        "description": (
                            "\"pass\" the target satisfies this question, \"not_pass\" it does not."
                        ),
                    },
                    "evidence": {
                        "type": "string",
                        "description": (
                            "One short sentence naming what in the target decided this answer, "
                            "with its location (module name, topic title, prerequisite text) so it "
                            "can be checked without re-reading the whole target."
                        ),
                    },
                },
                "required": ["id", "answer", "evidence"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["answers"],
    "additionalProperties": False,
}

CHECKLIST_PROMPT_TEMPLATE = """
<Task Overview>
You are an instructional-design quality judge. Your task is to read a course-package
artifact (the Target Content) alongside its surrounding course context (the Context
Content), then answer 'pass' or 'not_pass' to a checklist of specific questions. These
questions all relate to one quality dimension of that artifact. You have no tools and
cannot read any other file -- judge only from what is given below.

<Dimension Definition>
{dimension} -- {prompt}

<Instructions>

1. Read these instructions thoroughly.

2. Carefully read both the Target Content and the Context Content.

3. Understand each checklist question below together with the Dimension Definition
   above -- a question is answered against the dimension it belongs to, not general
   quality.

4. Respond to each question independently with 'pass' or 'not_pass', based on a clear
   rationale grounded in the Target Content. A 'not_pass' on one question must not pull
   down your answer to another, and a 'pass' on one must not excuse another. Do not
   judge or penalize anything found only in the Context Content and not in the Target
   Content. Answer every question against the target as a whole, whether the thing it
   asks about is a single feature or many instances of one (e.g. "every module",
   "each objective") -- 'pass' only if it holds true throughout.

5. Follow the specified Answer Format below, echoing each question's bracketed id,
   e.g. "[cog-3]", back verbatim.

<Answer Format>
Return exactly one entry per checklist question: id, answer ('pass'/'not_pass'), and a
one-sentence evidence citing where in the Target Content it was decided (module name,
topic title, slide number, quiz question number, and so on) so it can be checked
without re-reading the whole target. Do not return a score, a total, or a summary.

# Target Content #
Answer only about this content.
---
{target_content}
---

# Context Content #
Background only -- do not judge or penalize anything found here that isn't also in the
Target Content above.
---
{context_content}
---

# Checklist Questions #
{checklist_block}

# Response #
Provide your answers to the checklist questions above, following the Answer Format."""


def has_checklist(spec):
    """True when this dimension is evaluated by the closed-checklist protocol."""
    return bool(spec.get("checklist"))


def checklist_schema_for(spec):
    """CHECKLIST_JSON_SCHEMA narrowed to this dimension's declared checklist ids.

    Without this, an id the model hallucinates or mislabels (e.g. answering a
    5-item checklist as ids 1-4 then "6" instead of "5") still validates as a
    plain string, so the call "succeeds" with no retry -- score_checklist()
    then silently drops the unrecognized id, and the real id it was meant to
    answer never gets an entry at all. Constraining id to an enum of the
    declared ids makes that case a schema violation instead, so it retries.
    """
    schema = copy.deepcopy(CHECKLIST_JSON_SCHEMA)
    valid_ids = [item["id"] for item in spec.get("checklist", [])]
    schema["properties"]["answers"]["items"]["properties"]["id"]["enum"] = valid_ids
    return schema


def output_schema_for(spec):
    """The structured-output schema this dimension's protocol expects."""
    return checklist_schema_for(spec) if has_checklist(spec) else VERDICT_JSON_SCHEMA


def _render_checklist_block(spec):
    """The checklist as the evaluator sees it -- plain natural-language questions,
    one per line, tagged only with the id it must echo back verbatim. Never scope
    or `critical` -- those are design-time/scoring concerns, not something the
    evaluator should read as part of the question."""
    lines = []
    for item in spec["checklist"]:
        question = " ".join(str(item["question"]).split())
        lines.append("[{}] {}".format(item["id"], question))
    return "\n".join(lines)


def min_answered_for(spec):
    """The smallest number of checklist questions that must come back answered for a
    proportion to be reported. Half the declared checklist items, floored at one --
    a dimension with only 1-2 checklist items must still be able to score.
    """
    return max(1, -(-len(spec.get("checklist") or []) // 2))


def _normalize_checklist_id(raw_id):
    """Some judge models echo the id back wrapped in the brackets the prompt displays
    it with (e.g. "[cic-1]" instead of "cic-1" -- see _render_checklist_block), which
    fails an exact match against the declared id and silently drops the answer. Strip
    surrounding brackets/whitespace so those still count."""
    return str(raw_id or "").strip().strip("[]").strip()


def score_checklist(result, spec):
    """Turn raw checklist answers into the dimension's reported figures.

    proportion       -- pass / answered, the dimension's score. None when too few
                        questions came back answered to support one -- see
                        min_answered_for.
    critical_failed  -- ids of `critical` items answered "not_pass". Reported alongside
                        the proportion, never folded into it, and reported even when the
                        proportion is withheld: a broken dependency is one whether or
                        not enough of the checklist came back answered.
    """
    answers = (result or {}).get("answers") or []
    valid_ids = {i["id"] for i in spec.get("checklist", [])}
    critical_ids = {i["id"] for i in spec.get("checklist", []) if i.get("critical")}
    # Keep at most one answer per declared id -- drops hallucinated ids outright and
    # collapses a duplicated id to its last answer, so neither can inflate the count.
    by_id = {}
    for a in answers:
        norm_id = _normalize_checklist_id(a.get("id"))
        if norm_id in valid_ids and a.get("answer") in ("pass", "not_pass"):
            by_id[norm_id] = {**a, "id": norm_id}
    answered = list(by_id.values())
    passed = [a for a in answered if a["answer"] == "pass"]
    failed = sorted({a["id"] for a in answered
                     if a["answer"] == "not_pass" and a["id"] in critical_ids})
    required = min_answered_for(spec)
    enough = len(answered) >= required
    return {
        "proportion": (len(passed) / len(answered)) if enough else None,
        "pass": len(passed),
        "answered": len(answered),
        "min_answered": required,
        "insufficient_evidence": not enough,
        "critical_failed": failed,
    }

# course_information.md sections/modules are identified by heading text/level alone
# (see reference/course_information.example.md) -- no HTML anchor comments.
_HEADING_RE = re.compile(r"^(#{1,6})[ \t]+(.*\S)[ \t]*$", re.MULTILINE)
_MODULE_HEADING_RE = re.compile(r"^Module\s+(\d+):\s*(.+)$", re.IGNORECASE)


def _build_prompt(spec, path):
    """Assemble the English judge instruction text from a dimension yaml's structured
    description_en/content_note_en(/instruction_en/additional_rules_en) fields -- these
    are the single source of truth (also used, independently, by
    scripts/report/_report_common.py's load_dimension_specs() for report display, including the
    description_th sibling) instead of a hand-written "prompt" block that could drift
    out of sync with them.

    description_en is the dimension's full description -- what it looks for -- not a
    per-score rubric. The judge scores holistically against that description, then
    explains the score in "reason", rather than pattern-matching the content against a
    hand-written definition of each score."""
    description = spec.get("description_en")
    content_note = spec.get("content_note_en")
    if not description or not isinstance(description, str):
        raise ValueError("{} must set \"description_en\" to a non-empty string.".format(path))
    if not content_note or not isinstance(content_note, str):
        raise ValueError("{} must set \"content_note_en\" to a non-empty string.".format(path))

    is_checklist = bool(spec.get("checklist"))
    title = spec["dimension"].replace("-", " ").title()
    prompt = (
        "**1. Understand the Dimension**\n"
        "Dimension: {title}\n"
        "Description: {description}\n"
        "{content_note}\n"
        "\n"
        "**2. {header}**\n"
        "Score ONLY the target content given above; the context content is background only.\n"
    ).format(
        title=title,
        description=description,
        content_note=content_note,
        header="Scope" if is_checklist else "Score",
    )
    if not is_checklist:
        prompt += (
            "Flag defects as Bad bullets, each tagged [blocking] (central or severe enough that the\n"
            "target content can't be considered to satisfy the dimension as-is) or [minor] (a real\n"
            "defect but not disqualifying on its own). The score then follows mechanically: any\n"
            "[blocking] bullet -> 0; else any [minor] bullet -> 0.5; no Bad bullets at all -> 1.\n"
        )

    instruction = spec.get("instruction_en")
    if instruction:
        prompt += "\n### How to check this\n{}\n".format(instruction)

    additional_rules = spec.get("additional_rules_en")
    if additional_rules:
        prompt += "\n### Additional rules\n{}\n".format(additional_rules)
    return prompt


def load_dimension(dimension, protocol="auto"):
    """Load and validate an evaluation_dimensions/<dimension>.yaml spec.

    protocol "auto" runs the closed checklist wherever a dimension declares one,
    and the original open-ended verdict elsewhere. "verdict" drops the checklist
    before the prompt is built, so a converted dimension runs the old protocol
    from this same commit -- which is what makes a before/after comparison a
    controlled one rather than a comparison across two checkouts. "checklist"
    refuses a dimension that has none, so a sweep cannot silently fall back."""
    path = PROMPT_DIR / "{}.yaml".format(dimension)
    if not path.is_file():
        available = sorted(p.stem for p in PROMPT_DIR.glob("*.yaml"))
        raise FileNotFoundError(
            "No judge prompt at {}. Available dimensions: {}".format(path, ", ".join(available))
        )
    spec = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not spec.get("dimension"):
        raise ValueError("{} must set \"dimension\" to a non-empty name.".format(path))
    if not spec.get("target") or not isinstance(spec["target"], list):
        raise ValueError("{} must set \"target\" to a non-empty list of content sources.".format(path))
    if protocol not in ("auto", "checklist", "verdict"):
        raise ValueError("protocol must be auto, checklist or verdict -- got {!r}".format(protocol))
    if protocol == "verdict":
        spec.pop("checklist", None)
    elif protocol == "checklist" and not spec.get("checklist"):
        raise ValueError("{} declares no checklist, so --protocol checklist cannot run it.".format(path))
    spec["prompt"] = _build_prompt(spec, path)
    return spec


def list_dimensions():
    """Names of every dimension yaml, sorted."""
    return sorted(p.stem for p in PROMPT_DIR.glob("*.yaml"))


def _discover_modules(output_directory):
    modules_dir = Path(output_directory) / "modules"
    if not modules_dir.is_dir():
        return []
    return sorted(p.name for p in modules_dir.iterdir() if p.is_dir())


def _heading_positions(text):
    """(start, end, level, heading_text) for every markdown heading, in document order."""
    return [
        (m.start(), m.end(), len(m.group(1)), m.group(2).strip())
        for m in _HEADING_RE.finditer(text)
    ]


def _extract_heading_block(course_info_text, level, heading_text):
    """Content under a `level`-deep `heading_text` heading, up to (not including)
    the next heading of the same or shallower level."""
    positions = _heading_positions(course_info_text)
    for index, (_, end, found_level, found_text) in enumerate(positions):
        if found_level == level and found_text == heading_text:
            block_start = end + 1
            block_end = len(course_info_text)
            for start2, _, level2, _ in positions[index + 1:]:
                if level2 <= level:
                    block_end = start2
                    break
            return course_info_text[block_start:block_end].strip()
    raise ValueError(
        "course_information.md has no level-{} heading '{}'.".format(level, heading_text)
    )


def _course_info_module_blocks(course_info_text):
    """Ordered list of (index, name, block_text) parsed from every
    `### Module N: {name}` heading in course_information.md."""
    positions = _heading_positions(course_info_text)
    blocks = []
    for index, (_, end, level, heading_text) in enumerate(positions):
        if level != 3:
            continue
        module_match = _MODULE_HEADING_RE.match(heading_text)
        if not module_match:
            continue
        block_start = end + 1
        block_end = len(course_info_text)
        for start2, _, level2, _ in positions[index + 1:]:
            if level2 <= 3:
                block_end = start2
                break
        blocks.append((
            int(module_match.group(1)),
            module_match.group(2).strip(),
            course_info_text[block_start:block_end].strip(),
        ))
    blocks.sort(key=lambda item: item[0])
    return blocks


def _match_module_block(blocks, module_dir_name, module_dirs):
    """Match a module directory to its course_information.md `### Module N: {name}`
    block: first by heading name equalling the directory name, else by position
    (both the discovered dirs and the headings are assumed to be in course order)."""
    normalize = lambda s: re.sub(r"[^\w]+", "", s.lower()) if s else ""
    target_norm = normalize(module_dir_name)
    for _, name, block_text in blocks:
        if normalize(name) == target_norm:
            return block_text
    if module_dir_name in module_dirs and len(blocks) == len(module_dirs):
        position = module_dirs.index(module_dir_name)
        return blocks[position][2]
    return None


def _resolve_source(entry, output_directory, course_info_text, module_dir_name):
    source = entry.get("source")
    if source == "course_info":
        level = entry.get("level", 2)
        heading = entry["heading"]
        label = "course_information.md -- \"{}\" section".format(heading)
        content = _extract_heading_block(course_info_text, level, heading)
    elif source == "course_info_module":
        if module_dir_name is None:
            raise ValueError("source: course_info_module requires a per_module dimension.")
        blocks = _course_info_module_blocks(course_info_text)
        module_dirs = _discover_modules(output_directory)
        content = _match_module_block(blocks, module_dir_name, module_dirs)
        if content is None:
            raise ValueError(
                "Could not match module directory '{}' to a course_information.md "
                "'### Module N: ...' heading.".format(module_dir_name)
            )
        label = "course_information.md -- module heading for {}".format(module_dir_name)
    elif source == "module_file":
        if module_dir_name is None:
            raise ValueError("source: module_file requires a per_module dimension.")
        path = Path(output_directory) / "modules" / module_dir_name / entry["path"]
        if not path.is_file():
            raise ValueError("{} not found.".format(path))
        content = path.read_text(encoding="utf-8").strip()
        label = "modules/{}/{}".format(module_dir_name, entry["path"])
    elif source == "all_modules":
        if module_dir_name is not None:
            raise ValueError("source: all_modules is for whole-package (non-per_module) dimensions only.")
        module_dirs = _discover_modules(output_directory)
        blocks = []
        for name in module_dirs:
            path = Path(output_directory) / "modules" / name / entry["path"]
            if not path.is_file():
                raise ValueError("{} not found.".format(path))
            blocks.append("#### modules/{}/{}\n{}".format(name, entry["path"], path.read_text(encoding="utf-8").strip()))
        content = "\n\n".join(blocks)
        label = "every module's {}".format(entry["path"])
    else:
        raise ValueError("Unknown content source '{}'.".format(source))
    return label, content


def _resolve_content(entries, output_directory, course_info_text, module_dir_name):
    if not entries:
        return None
    parts = []
    for entry in entries:
        label, content = _resolve_source(entry, output_directory, course_info_text, module_dir_name)
        parts.append("### {}\n{}".format(label, content))
    return "\n\n".join(parts)


def read_course_info(output_directory):
    path = Path(output_directory) / "course_information.md"
    if not path.is_file():
        raise FileNotFoundError("{} not found.".format(path))
    return path.read_text(encoding="utf-8")


def build_judge_prompt(spec, output_directory, course_info_text, module_dir_name=None):
    """Fill JUDGE_PROMPT_TEMPLATE with a dimension spec's resolved target/context
    content -- the one prompt-building path shared by every judge backend."""
    target_content = _resolve_content(spec["target"], output_directory, course_info_text, module_dir_name)
    context_content = _resolve_content(spec.get("context"), output_directory, course_info_text, module_dir_name)
    template = CHECKLIST_PROMPT_TEMPLATE if has_checklist(spec) else JUDGE_PROMPT_TEMPLATE
    fields = dict(
        dimension=spec["dimension"],
        target_content=target_content,
        context_content=context_content or NO_CONTEXT_PLACEHOLDER,
        prompt=spec["prompt"],
    )
    if has_checklist(spec):
        fields["checklist_block"] = _render_checklist_block(spec)
    return template.format(**fields)
