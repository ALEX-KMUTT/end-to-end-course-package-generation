#!/usr/bin/env python
"""Average checklist-dimension score, cost, token count, and wall-clock time per
pipeline across every sample in an output-tree root.

Per-module dimensions are averaged down to one course-level number using
scripts/evaluation/reliability/checklist_agreement.py's list_dimensions /
select_modules / score_of, loaded by explicit file path.

Inputs (per <output_dir>/<sample>/<pipeline>/):
  - evaluation-all[--<tag>].json  judge scores (--tag picks the judge; default opus).
  - token-usage.jsonl             SDK usage log. Each {"event": "result"} record's
                                  total_cost_usd is a running cumulative total, so
                                  cost is read from the LAST "result" record only
                                  (multi-turn runs log many; single-turn runs log one).
                                  total_tokens comes from that same record's
                                  model_usage: input + output + cache read + cache
                                  creation tokens, summed over every model.
                                  wall_minutes = span from earliest to latest "ts".

Output: per-pipeline averages printed to stdout, or written as JSON with -o.

Usage:
  python scripts/report/aggregate_dimension_scores.py <repo>/output

  python scripts/report/aggregate_dimension_scores.py <output_dir> \\
      --tag opus --pipelines simpleprompt,simpleprompt_json,val -o summary.json
"""

import argparse
import importlib.util
import io
import json
import statistics
import sys
from datetime import datetime
from pathlib import Path

if hasattr(sys.stdout, "buffer"):
    sys.stdout = io.TextIOWrapper(sys.stdout.buffer, encoding="utf-8", errors="replace", line_buffering=True)

SCRIPTS_DIR = Path(__file__).resolve().parents[1]


def _load_reliability_checklist_agreement():
    """importlib by explicit path rather than sys.path + `import checklist_agreement`,
    so the module resolved is unambiguously scripts/evaluation/reliability/'s whatever
    else happens to sit on sys.path."""
    path = SCRIPTS_DIR / "evaluation" / "reliability" / "checklist_agreement.py"
    spec = importlib.util.spec_from_file_location("_reliability_checklist_agreement", path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


ca = _load_reliability_checklist_agreement()

LABEL = "aggregate_dimension_scores"

DEFAULT_OUTPUT_DIR = str(Path(__file__).resolve().parents[2] / "data" / "output")
DEFAULT_TAG = "opus"


def _eval_file(pipeline_dir, tag):
    """<pipeline_dir>/evaluation-all--<tag>.json if tag is given, else the
    untagged evaluation-all.json alias (whatever model last wrote it)."""
    return pipeline_dir / ("evaluation-all--{}.json".format(tag) if tag else "evaluation-all.json")


def discover_pipelines(sample_dir, pipelines, tag):
    """Subdirectories of a sample dir that actually hold the target eval file --
    auto-discovered, or filtered down to `pipelines` if given. Skips anything
    without the file (e.g. a stale *_old/*_timeout variant that was never
    re-judged) rather than erroring the whole run over one missing file."""
    names = pipelines if pipelines else sorted(p.name for p in sample_dir.iterdir() if p.is_dir())
    return [name for name in names if _eval_file(sample_dir / name, tag).exists()]


def course_level_score(payload, path, dimension):
    """One dimension of one evaluation-all.json, averaged to a single
    course-level number: the module scores themselves for a per_module
    dimension, or the lone course-level score otherwise. None if every
    module hit score_checklist()'s insufficient-evidence floor."""
    modules = ca.select_modules(payload, path, dimension)
    scores = [ca.score_of(result) for result in modules.values()]
    scores = [s for s in scores if s is not None]
    return sum(scores) / len(scores) if scores else None


TOKEN_FIELDS = ("inputTokens", "outputTokens", "cacheReadInputTokens", "cacheCreationInputTokens")


def total_tokens_of(model_usage):
    """Sum of TOKEN_FIELDS over every model in a "result" record's model_usage
    (the main model plus any helper model, e.g. Haiku for web search). None if
    model_usage is missing or empty."""
    if not model_usage:
        return None
    return sum(usage.get(field) or 0 for usage in model_usage.values() for field in TOKEN_FIELDS)


def usage_stats(pipeline_dir):
    """(cost_usd, total_tokens, wall_minutes) from <pipeline_dir>/token-usage.jsonl.
    cost_usd and total_tokens come from the LAST "result" record -- its
    total_cost_usd and model_usage are already the session's cumulative
    totals, so summing across records (one per agent turn) would
    multiply-count them. Both None if the file is missing/empty or has no
    "result" record. wall_minutes is None if fewer than two timestamped
    records exist."""
    path = pipeline_dir / "token-usage.jsonl"
    if not path.exists():
        return None, None, None
    cost_usd = None
    total_tokens = None
    timestamps = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line:
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError:
            continue
        if record.get("event") == "result" and record.get("total_cost_usd") is not None:
            cost_usd = record["total_cost_usd"]
            total_tokens = total_tokens_of(record.get("model_usage"))
        ts = record.get("ts")
        if ts:
            timestamps.append(ts)
    wall_minutes = None
    if len(timestamps) >= 2:
        first = datetime.fromisoformat(min(timestamps))
        last = datetime.fromisoformat(max(timestamps))
        wall_minutes = (last - first).total_seconds() / 60.0
    return cost_usd, total_tokens, wall_minutes


def stats_of(values):
    """{"mean", "min", "max", "variance", "n"} over the non-None values.
    variance is the population variance (ddof=0) -- these are the complete
    set of samples run, not a sample drawn from a larger population -- so
    it's defined (as 0.0) even for n=1, and None only when n=0."""
    values = [v for v in values if v is not None]
    if not values:
        return {"mean": None, "min": None, "max": None, "variance": None, "n": 0}
    return {
        "mean": sum(values) / len(values),
        "min": min(values),
        "max": max(values),
        "variance": statistics.pvariance(values),
        "n": len(values),
    }


def aggregate(output_dir, tag=DEFAULT_TAG, pipelines=None):
    """{"output_dir", "tag", "samples", "pipelines", "dimensions",
    "per_sample": {sample: {pipeline: {"dimensions": {dim: score|null},
        "score": overall_score|null, "cost_usd": float|null,
        "total_tokens": int|null, "wall_minutes": float|null}}},
    "pipeline_dimension_average": {pipeline: {dimension: avg|null}},
    "pipeline_stats": {pipeline: {"score"|"cost_usd"|"total_tokens"|"wall_minutes": stats_of(...)}},
    "missing": [{"sample", "pipeline", "reason"}]}."""
    output_dir = Path(output_dir)
    if not output_dir.is_dir():
        raise SystemExit("[{}] not a directory: {}".format(LABEL, output_dir))

    samples = sorted(p.name for p in output_dir.iterdir() if p.is_dir())
    per_sample = {}
    dimensions = set()
    pipelines_seen = set()
    missing = []

    for sample in samples:
        sample_dir = output_dir / sample
        per_sample[sample] = {}
        for pipeline in discover_pipelines(sample_dir, pipelines, tag):
            pipeline_dir = sample_dir / pipeline
            path = _eval_file(pipeline_dir, tag)
            try:
                payload = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError) as exc:
                missing.append({"sample": sample, "pipeline": pipeline, "reason": str(exc)})
                continue
            dims = ca.list_dimensions(payload)
            if not dims:
                missing.append({"sample": sample, "pipeline": pipeline, "reason": "not evaluation-all.json shaped"})
                continue
            pipelines_seen.add(pipeline)
            dim_scores = {}
            for dim in dims:
                dimensions.add(dim)
                try:
                    dim_scores[dim] = course_level_score(payload, str(path), dim)
                except ValueError as exc:
                    missing.append({"sample": sample, "pipeline": pipeline, "dimension": dim, "reason": str(exc)})
                    dim_scores[dim] = None
            overall_vals = [v for v in dim_scores.values() if v is not None]
            overall_score = sum(overall_vals) / len(overall_vals) if overall_vals else None
            cost_usd, total_tokens, wall_minutes = usage_stats(pipeline_dir)
            per_sample[sample][pipeline] = {
                "dimensions": dim_scores,
                "score": overall_score,
                "cost_usd": cost_usd,
                "total_tokens": total_tokens,
                "wall_minutes": wall_minutes,
            }

    pipelines_out = pipelines if pipelines else sorted(pipelines_seen)
    dimensions_out = sorted(dimensions)

    pipeline_dimension_average = {}
    pipeline_stats = {}
    for pipeline in pipelines_out:
        dim_avgs = {}
        for dim in dimensions_out:
            vals = [
                per_sample[s][pipeline]["dimensions"][dim]
                for s in samples
                if pipeline in per_sample.get(s, {}) and per_sample[s][pipeline]["dimensions"].get(dim) is not None
            ]
            dim_avgs[dim] = sum(vals) / len(vals) if vals else None
        pipeline_dimension_average[pipeline] = dim_avgs

        entries = [per_sample[s][pipeline] for s in samples if pipeline in per_sample.get(s, {})]
        pipeline_stats[pipeline] = {
            "score": stats_of(e["score"] for e in entries),
            "cost_usd": stats_of(e["cost_usd"] for e in entries),
            "total_tokens": stats_of(e["total_tokens"] for e in entries),
            "wall_minutes": stats_of(e["wall_minutes"] for e in entries),
        }

    return {
        "output_dir": str(output_dir),
        "tag": tag,
        "samples": samples,
        "pipelines": pipelines_out,
        "dimensions": dimensions_out,
        "per_sample": per_sample,
        "pipeline_dimension_average": pipeline_dimension_average,
        "pipeline_stats": pipeline_stats,
        "missing": missing,
    }


def _build_parser():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "output_dir", nargs="?", default=DEFAULT_OUTPUT_DIR,
        help="Root output directory holding one subdirectory per sample (default: {}).".format(DEFAULT_OUTPUT_DIR),
    )
    parser.add_argument(
        "--tag", default=DEFAULT_TAG,
        help="Judge tag to read, i.e. evaluation-all--<tag>.json (default: {}). "
        "Pass an empty string to read the untagged evaluation-all.json alias instead.".format(DEFAULT_TAG),
    )
    parser.add_argument(
        "--pipelines", default=None,
        help="Comma-separated pipeline subdirectory names to include (default: auto-discover every "
        "subdirectory of each sample that has the target eval file).",
    )
    parser.add_argument("-o", "--output", default=None, help="Write JSON here instead of stdout.")
    return parser


def main(argv=None):
    args = _build_parser().parse_args(argv)
    pipelines = [p.strip() for p in args.pipelines.split(",") if p.strip()] if args.pipelines else None
    result = aggregate(args.output_dir, tag=args.tag, pipelines=pipelines)
    body = json.dumps(result, indent=2, ensure_ascii=False)
    if args.output:
        Path(args.output).write_text(body, encoding="utf-8")
        print("[{}] wrote {}".format(LABEL, args.output), file=sys.stderr)
    else:
        print(body)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
