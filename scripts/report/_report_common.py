"""Shared helpers for the report scripts.

Provides:
  - DIMENSION_ORDER: fixed dimension display order.
  - Course-output loading (modules, dimension specs, --result NAME=PATH args).
  - evaluation-all.json normalization into metric -> subject -> label -> entry.
  - The per-section / overall average summary table.

Used by build_pipeline_comparison.py, build_exp_result_dashboard.py,
build_judge_agreement.py and judge_agreement_to_html.py. build_portal.py
stays import-free (it runs argparse at import time) and carries its own copies
of SECTION_PREFIXES / canonicalize_module_subject -- keep those in step with
the definitions here.
"""

import argparse
import html
import json
import re
import sys
from pathlib import Path

import yaml

SCRIPTS_DIR = Path(__file__).resolve().parents[1]

# Fixed display order for dimensions. Names not listed here fall back to
# alphabetical order, appended after every named entry.
DIMENSION_ORDER = [
    "course-information-completeness",
    "learner-profile-specificity",
    "learning-objectives-appropriateness",
    "learning-objectives-completeness",
    "course-outline-congruence",
    "course-outline-soundness",
    "course-outline-resource-fitness",
    "course-outline-time-management",
    "materials-slide-scripts-content-arrangement",
    "materials-slide-scripts-explanation-quality",
    "materials-slide-scripts-evidence-and-examples",
    "materials-slide-scripts-learner-activation",
    "materials-slide-scripts-time-management",
    "assessments-objective-coverage",
    "assessments-item-craft",
    "assessments-answer-accuracy",
    "assessments-demand-level-alignment",
    "course-package-cross-artifact-consistency",
    "course-package-delivery-fidelity",
]


def sort_dimension_names(names):
    rank = {name: i for i, name in enumerate(DIMENSION_ORDER)}
    return sorted(names, key=lambda n: (rank.get(n, len(rank)), n))


# ---------------------------------------------------------------------------
# Loading
# ---------------------------------------------------------------------------

def parse_result_arg(raw):
    """argparse type for NAME=PATH (or bare PATH) result arguments."""
    if "=" not in raw:
        path = Path(raw.strip())
        name = None
    else:
        name, path = raw.split("=", 1)
        name = name.strip()
        path = Path(path.strip())
    if not path.exists():
        raise argparse.ArgumentTypeError(f"path not found: {path}")
    return name, path


def _read_json(path):
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as e:
        print(f"Warning: failed to parse {path}: {e}", file=sys.stderr)
        return None


def load_modules(root):
    """module name -> {"slide_script": obj|None, "assessment": obj|None}"""
    modules_dir = root / "modules"
    modules = {}
    if not modules_dir.is_dir():
        return modules
    for module_dir in sorted(p for p in modules_dir.iterdir() if p.is_dir()):
        modules[module_dir.name] = {
            "slide_script": _read_json(module_dir / "slide-script.json"),
            "assessment": _read_json(module_dir / "assessment.json"),
        }
    return modules


def load_dimension_specs():
    """dimension -> {"description", "criteria" (legacy 1-5 rubric, {} for current
    dimensions), "description_th", "criteria_th", "description_short", "description_th_short",
    "instruction", "instruction_th", "scope", "checklist"}, read from each
    evaluation_dimensions/<dimension>.yaml.

    description_short/description_th_short are a UI-only condensed version of
    description(_th) -- never fed to run_llm_judge.py's grading prompt (judge_prompt.py
    reads description_en/description_th straight from the yaml, not through this loader),
    so shortening them only changes what a human reader sees, not what the LLM judge is
    instructed to check."""
    dim_dir = SCRIPTS_DIR / "evaluation" / "evaluation_dimensions"
    specs = {}
    if not dim_dir.is_dir():
        return specs
    for f in sorted(dim_dir.glob("*.yaml")):
        try:
            data = yaml.safe_load(f.read_text(encoding="utf-8"))
        except (OSError, yaml.YAMLError) as e:
            print(f"Warning: failed to parse {f}: {e}", file=sys.stderr)
            continue
        specs[data.get("dimension", f.stem)] = {
            "description": data.get("description_en", ""),
            "criteria": data.get("criteria_en", {}),
            "description_th": data.get("description_th", ""),
            "criteria_th": data.get("criteria_th", {}),
            "description_short": data.get("description_en_short", ""),
            "description_th_short": data.get("description_th_short", ""),
            "instruction": data.get("instruction_en", ""),
            "instruction_th": data.get("instruction_th", ""),
            "scope": "module" if data.get("per_module") else "course",
            # Closed-checklist dimensions (judge_prompt.py has_checklist()) carry no
            # "criteria" rubric -- the checklist questions are what a rater checks a
            # judge answer against, so consumers need them verbatim.
            "checklist": data.get("checklist") or [],
        }
    # Reorder per DIMENSION_ORDER so every consumer shows dimensions in the
    # same fixed order without each having to sort independently.
    return {name: specs[name] for name in sort_dimension_names(specs.keys())}


# ---------------------------------------------------------------------------
# evaluation-all.json normalization
# ---------------------------------------------------------------------------

def _checklist_reason(entry):
    """Closed-checklist dimensions (score_checklist() in judge_prompt.py) carry no
    top-level "reason" -- the per-question answers/evidence are the reasoning.
    Render them into the same free-text shape the verdict protocol's "reason"
    field has, so downstream renderers need no branch on which protocol
    produced the entry."""
    lines = []
    if entry.get("insufficient_evidence"):
        lines.append("insufficient evidence: {}/{} questions answered (need {})".format(
            entry.get("answered", 0), len(entry.get("answers") or []), entry.get("min_answered", "?")))
    critical_failed = entry.get("critical_failed") or []
    if critical_failed:
        lines.append("critical failed: " + ", ".join(critical_failed))
    for a in entry.get("answers") or []:
        mark = "PASS" if a.get("answer") == "pass" else "FAIL"
        lines.append("[{}] {} -- {}".format(a.get("id", "?"), mark, a.get("evidence", "")))
    return "\n".join(lines)


def _reason_for(entry):
    if entry.get("reason"):
        return entry["reason"]
    if "answers" in entry:
        return _checklist_reason(entry)
    return ""


def _entry_for(entry):
    """{"score", "reason"} plus, for a checklist entry, the raw per-question "answers"
    so a renderer can pair each against the dimension's stated checklist question by id."""
    out = {"score": entry["score"], "reason": _reason_for(entry)}
    if "answers" in entry:
        out["answers"] = entry["answers"]
    return out


def normalize_metric(value):
    """Return dict of subject-key -> {"score": int|None, "reason": str, "answers"?: [...]}.

    score is None for a checklist entry that hit score_checklist()'s
    insufficient_evidence floor -- callers must skip None rather than sum it."""
    if isinstance(value, dict) and "score" in value:
        return {"course": _entry_for(value)}
    if isinstance(value, dict):
        out = {}
        for key, entry in value.items():
            if isinstance(entry, dict) and "score" in entry:
                out[key] = _entry_for(entry)
        return out
    if isinstance(value, list):
        out = {}
        for entry in value:
            if isinstance(entry, dict) and "score" in entry:
                key = entry.get("module", entry.get("name", str(len(out))))
                out[key] = _entry_for(entry)
        return out
    return {}


def canonicalize_module_subject(subject, module_dirs):
    """Map a per_module verdict's free-text "module" key (e.g. "module 1: ปูพื้นฐาน
    Machine Learning") to the actual modules/<dir-name> slug (e.g. "module-1") it
    refers to, so it lines up with the module-scope dimensions' subject keys
    (which are the dir name itself).

    scope="course" + per_module=true dimensions return the module's display name
    straight out of course_information.md, not the directory slug that
    scope="module" dimensions (materials-*, assessment-*) use -- so without this
    the two subject-key schemes never match up. Falls back to the original
    subject unchanged if no leading module number is found or it's out of range
    for this result's module directories."""
    if subject in module_dirs:
        return subject
    m = re.match(r"^module\s*[-_]?\s*(\d+)\b", subject, re.IGNORECASE)
    if not m:
        return subject
    index = int(m.group(1)) - 1
    if 0 <= index < len(module_dirs):
        return module_dirs[index]
    return subject


def collect_metrics(results):
    """metric -> subject -> label -> {"score", "reason"}.

    results: [{"name", "eval_data", "modules"}, ...] -- "modules" as load_modules()
    returns it (only its keys are used, for module-subject canonicalization)."""
    metrics = {}
    for r in results:
        module_dirs = sorted(r["modules"].keys())
        for metric, raw_value in r["eval_data"].items():
            normalized = normalize_metric(raw_value)
            subjects = metrics.setdefault(metric, {})
            for subject, entry in normalized.items():
                canonical = canonicalize_module_subject(subject, module_dirs)
                subjects.setdefault(canonical, {})[r["name"]] = entry
    return metrics


# ---------------------------------------------------------------------------
# Summary table
# ---------------------------------------------------------------------------

def render_summary_table(first_col_label, header_labels, row_defs, extra_header=""):
    """row_defs: list of (row_label, [cell_html, ...]) or (row_label, [cell_html, ...],
    row_class) already rendered by the caller -- row_class (e.g. a subtotal/overall
    row) is optional and defaults to no class."""
    header = "".join(f"<th>{html.escape(l)}</th>" for l in header_labels) + extra_header
    rows_html = []
    for row_def in row_defs:
        row_label, cells = row_def[0], row_def[1]
        row_class = row_def[2] if len(row_def) > 2 else ""
        class_attr = f' class="{row_class}"' if row_class else ""
        rows_html.append(f"<tr{class_attr}><td>{html.escape(row_label)}</td>{''.join(cells)}</tr>")
    body = "".join(rows_html)
    return (
        '<table class="summary">'
        f'<thead><tr><th>{html.escape(first_col_label)}</th>{header}</tr></thead>'
        f'<tbody>{body}</tbody>'
        '</table>'
    )


# Dimension-name prefixes (see evaluation_dimensions/*.yaml's "dimension" field)
# that group individual metrics into a section -- e.g. "assessments-item-craft"
# and "assessments-answer-accuracy" both roll up into an "Assessments" subtotal.
# Longest-first so "materials-slide-scripts" matches before any shorter prefix
# would.
SECTION_PREFIXES = sorted([
    "assessments",
    "course-information",
    "course-outline",
    "course-package",
    "learner-profile",
    "learning-objectives",
    "materials-slide-scripts",
], key=len, reverse=True)


def _section_for_metric(metric):
    for prefix in SECTION_PREFIXES:
        if metric == prefix or metric.startswith(prefix + "-"):
            return prefix
    return metric


def render_metrics_summary_section(metrics, labels):
    """Average score per label, per metric, as a compact table, with a
    per-section subtotal row (e.g. "Assessments average") each time the
    metric's section changes, plus a final "Overall average" row -- the mean
    across every metric's per-label average -- so the compared samples'
    headline scores are visible without eyeballing every row."""
    row_defs = []
    overall = {label: [] for label in labels}
    current_section = None
    section_scores = {label: [] for label in labels}

    def flush_section():
        if current_section is None or not any(section_scores.values()):
            return
        cells = []
        for label in labels:
            scores = section_scores[label]
            avg = sum(scores) / len(scores) if scores else None
            cells.append(f"<td><strong>{avg:.2f}</strong></td>" if avg is not None else "<td>-</td>")
        title = current_section.replace("-", " ").title()
        row_defs.append((f"{title} average", cells, "section-avg-row"))

    for metric in sorted(metrics.keys()):
        section = _section_for_metric(metric)
        if section != current_section:
            flush_section()
            current_section = section
            section_scores = {label: [] for label in labels}
        subjects = metrics[metric]
        cells = []
        for label in labels:
            scores = [entry[label]["score"] for entry in subjects.values()
                      if label in entry and entry[label]["score"] is not None]
            avg = sum(scores) / len(scores) if scores else None
            if avg is not None:
                overall[label].append(avg)
                section_scores[label].append(avg)
            cells.append(f"<td>{avg:.2f}</td>" if avg is not None else "<td>-</td>")
        row_defs.append((metric, cells))
    flush_section()

    overall_cells = []
    for label in labels:
        avgs = overall[label]
        overall_avg = sum(avgs) / len(avgs) if avgs else None
        overall_cells.append(f"<td><strong>{overall_avg:.2f}</strong></td>" if overall_avg is not None else "<td>-</td>")
    row_defs.append(("Overall average", overall_cells, "overall-avg-row"))
    return render_summary_table("Metric", labels, row_defs)
