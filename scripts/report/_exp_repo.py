"""Layout of an experiment data folder, shared by the report
scripts that walk it (build_exp_result_dashboard.py, build_pipeline_comparison.py,
build_blind_compare.py).

Provides:
  - PIPELINES / PIPELINE_LABELS: the pipeline arms and their display names.
  - Sample discovery from input/json.
  - Generation-status analysis of one pipeline directory.
  - The evaluation-all--<judge>.json filename convention.
"""

import json
from pathlib import Path

PIPELINES = ["val", "simpleprompt", "simpleprompt_json"]
PIPELINE_LABELS = {
    "val": "val (phased pipeline)",
    "simpleprompt": "simpleprompt (single-shot, text input)",
    "simpleprompt_json": "simpleprompt_json (single-shot, JSON input)",
}


# ---------------------------------------------------------------------------
# Scanning
# ---------------------------------------------------------------------------

def discover_sample_slugs(repo):
    """The files in input/json are the source of truth for what "complete" means, not
    whatever output dirs happen to exist yet."""
    input_dir = repo / "input" / "json"
    if input_dir.is_dir():
        slugs = sorted(p.stem for p in input_dir.glob("*.json"))
        if slugs:
            return slugs
    # Fall back to whatever output dirs already exist if input/json is missing.
    output_dir = repo / "output"
    if output_dir.is_dir():
        return sorted(p.name for p in output_dir.iterdir() if p.is_dir())
    return []


def module_is_populated(module_dir):
    for name in ("slide-script.json", "assessment.json"):
        f = module_dir / name
        if not f.is_file():
            return False
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return False
        if not data:
            return False
    return True


def checklist_progress(todolist_path):
    """(checked, total) from a course-build-todolist.md's '- [ ]'/'- [x]' items."""
    if not todolist_path.is_file():
        return None
    text = todolist_path.read_text(encoding="utf-8", errors="replace")
    checked = text.count("- [x]") + text.count("- [X]")
    unchecked = text.count("- [ ]")
    total = checked + unchecked
    return (checked, total) if total else None


POINTER_FILENAME = ".claude-course-trace-target"


def active_trace_target(plugin_repo_root):
    """Resolved path the trace pointer currently names, or None.

    build-course writes `<plugin_repo_root>/.claude-course-trace-target`
    (the cwd every pipeline run uses) with the output_directory it's
    driving, and teaching-faculty deletes that pointer *during* Course
    package assembly -- before its own SubagentStop/Stop hook ever fires.
    So a finished build's pipeline-trace.jsonl essentially never ends on a
    terminal event; requiring one (the previous heuristic) meant a
    structurally-complete run stayed "in progress" forever. Whether the
    pointer currently targets this exact directory is the actual signal
    for "a build is live against it right now"."""
    pointer = plugin_repo_root / POINTER_FILENAME
    if not pointer.is_file():
        return None
    try:
        lines = pointer.read_text(encoding="utf-8-sig").splitlines()
    except OSError:
        return None
    target = lines[0].strip() if lines else ""
    if not target:
        return None
    try:
        return Path(target).resolve()
    except OSError:
        return None


def latest_mtime(path):
    if not path.exists():
        return None
    best = path.stat().st_mtime
    if path.is_dir():
        for child in path.rglob("*"):
            try:
                m = child.stat().st_mtime
            except OSError:
                continue
            if m > best:
                best = m
    return best


def analyze_generation(pipeline_dir, active_target):
    """Returns a dict: status in {not_started, in_progress, complete},
    plus detail fields used for display. `active_target` is the resolved
    path (or None) the trace pointer currently names -- see
    active_trace_target()."""
    if not pipeline_dir.is_dir():
        return {"status": "not_started", "n_modules": 0, "checklist": None, "last_activity": None}

    course_info = (pipeline_dir / "course_information.md").is_file()
    modules_dir = pipeline_dir / "modules"
    modules = []
    if modules_dir.is_dir():
        modules = sorted(m for m in modules_dir.iterdir() if m.is_dir())
    populated_modules = [m for m in modules if module_is_populated(m)]

    checklist = checklist_progress(pipeline_dir / "course-build-todolist.md")
    last_activity = latest_mtime(pipeline_dir)

    structurally_done = bool(course_info) and bool(populated_modules) and len(populated_modules) == len(modules)
    # A structurally-complete dir can still be mid an open QA loop (modules
    # already fully written, but the build keeps revising them) -- the
    # pointer still targeting this exact directory is what actually means
    # "still running", not the trace's last event (see active_trace_target).
    is_actively_targeted = active_target is not None and active_target == pipeline_dir.resolve()

    if structurally_done and not is_actively_targeted:
        status = "complete"
    elif course_info or modules:
        status = "in_progress"
    else:
        status = "not_started"

    return {
        "status": status,
        "n_modules": len(modules),
        "n_populated_modules": len(populated_modules),
        "checklist": checklist,
        "last_activity": last_activity,
    }


def judge_key_from_filename(filename):
    """evaluation-all.json -> "" (default); evaluation-all--opus.json -> "opus";
    evaluation-all--openai__gpt-5.6-sol.json -> "openai__gpt-5.6-sol"."""
    stem = filename[: -len(".json")]
    prefix = "evaluation-all"
    if stem == prefix:
        return ""
    if stem.startswith(prefix + "--"):
        return stem[len(prefix) + 2 :]
    return None


def judge_label(key):
    if key == "":
        return "Default (evaluation-all.json)"
    slug = key.replace("__", "/")
    lower = slug.lower()
    if lower == "opus" or lower.endswith("/opus") or "claude-opus" in lower:
        return "Opus"
    if "gpt-5.6-sol" in lower:
        return "GPT-5.6 Sol"
    if "gemini" in lower:
        return "Gemini " + slug.split("/")[-1].replace("gemini-", "").replace("-", " ").title()
    return slug
