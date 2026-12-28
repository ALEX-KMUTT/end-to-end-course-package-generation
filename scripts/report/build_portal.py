#!/usr/bin/env python3
"""Single-file HTML review portal for a generated course package.

Usage:
  python scripts/report/build_portal.py <course_dir> <course_input.json> [options]

Builds (one per run):
  - Plain portal (default, writes course-review.html): read-only, every artefact
    rendered in full, plus a "Scores" tab built from any evaluation-all--<tag>.json
    in course_dir, with a judge-model switcher.
  - Collector (--collect, writes course-review-data-collector.html): scoring form
    for an independent human score. Shows each dimension's condensed checklist
    beside the content it judges; no LLM judge output and no filenames/paths, so
    the rater stays blind.
  - Judge-collector (--judge-collect, writes course-review-judge-collector.html):
    the --collect form plus every LLM judge's pass/fail and evidence beside each
    checklist item, tagged by provider/model. For calibration against a judge's
    read, not for a blind score.

Options:
  --output PATH     Write the portal here instead of the default filename.
  --collect         Build the scoring version instead of the plain portal.
  --judge-collect   Build the scoring version with judge evidence shown inline --
                     mutually exclusive with --collect.
  --label TEXT      Reviewer-facing name, used in place of the run directory name
                     (keeps a rater blind to a condition the directory name encodes).
                     Only used with --collect/--judge-collect.
  --dimensions DIR  Rubric dimension .yaml directory. Defaults to
                     scripts/evaluation/evaluation_dimensions. Only used with
                     --collect/--judge-collect.
  --judge-model TAG Which judge's evidence is listed first for each checklist item
                     (the others follow in tag order). Defaults to 'opus'. Only used
                     with --judge-collect.
"""
import argparse, json, html, re, sys
from pathlib import Path

# Default lives here and nowhere else: the portal is written beside the course it
# describes, so a course folder stays self-contained and can be moved or zipped whole.
DEFAULT_FILENAME = "course-review.html"
COLLECTOR_FILENAME = "course-review-data-collector.html"
JUDGE_COLLECTOR_FILENAME = "course-review-judge-collector.html"

# Where each dimension's scoring card is rendered. The whole point of the collector is that a
# rater grades a dimension while looking at the artefact it judges, so this map must stay in
# step with each dimension's own `target:` field. A dimension missing from here still renders —
# it lands on the final tab rather than vanishing silently.
SLOT_LABEL = {
    "overview": "course setup — objectives and basics",
    "outline": "course outline",
    "materials": "module materials",
    "quiz": "module assessment",
    "package": "the whole package",
}

DIM_SLOT = {
    # order here = order the cards appear
    "learner-profile-specificity": "overview",
    "learning-objectives-completeness": "overview",
    "learning-objectives-appropriateness": "overview",
    "course-information-completeness": "overview",
    "course-outline-congruence": "outline",
    "course-outline-soundness": "outline",
    "course-outline-resource-fitness": "outline",
    "course-outline-time-management": "outline",
    "materials-slide-scripts-content-arrangement": "materials",
    "materials-slide-scripts-explanation-quality": "materials",
    "materials-slide-scripts-evidence-and-examples": "materials",
    "materials-slide-scripts-learner-activation": "materials",
    "materials-slide-scripts-time-management": "materials",
    "assessments-item-craft": "quiz",
    "assessments-answer-accuracy": "quiz",
    "assessments-objective-coverage": "quiz",
    "assessments-demand-level-alignment": "quiz",
    # these read the whole package at once, only judgeable after every other tab
    # has been seen -- explicit here (rather than left unmapped) so they render
    # once on the final tab instead of also falling into "unplaced dimensions"
    "course-package-cross-artifact-consistency": "package",
    "course-package-delivery-fidelity": "package",
}

ap = argparse.ArgumentParser(description="Build a single-file HTML review portal for a generated course package.")
ap.add_argument("course_dir", help="Course output directory (holds course_information.md, modules/, research/).")
ap.add_argument("course_input", help="The course-input.json this course was built from.")
ap.add_argument("--output", default=None,
                help=f"Write the portal here instead of <course_dir>/{DEFAULT_FILENAME}.")
collect_mode = ap.add_mutually_exclusive_group()
collect_mode.add_argument("--collect", action="store_true",
                help="Build the scoring version: every rubric dimension rendered inline beside the "
                     f"content it judges, plus JSON export. Writes {COLLECTOR_FILENAME} by default. "
                     "Shows no LLM judge output -- see --judge-collect for the variant that does.")
collect_mode.add_argument("--judge-collect", action="store_true",
                help="Same scoring form as --collect, but with each checklist item showing the LLM "
                     f"judge's own pass/fail and evidence for that item right beside it. Writes "
                     f"{JUDGE_COLLECTOR_FILENAME} by default. For calibration/agreement review, not for "
                     "gathering an independent blind score -- the whole point of --collect is that a "
                     "rater forms their own read before seeing the judge's; this shows it upfront instead.")
ap.add_argument("--label", default=None,
                help="Name shown to the reviewer and used in the export filename, instead of the "
                     "run directory name. Use it to keep a rater blind to the condition when the "
                     "directory name encodes one (e.g. '...-noval'). Only used with --collect/--judge-collect.")
ap.add_argument("--dimensions", default=None,
                help="Directory of rubric dimension .yaml files. Defaults to "
                     "scripts/evaluation/evaluation_dimensions in this checkout. Only used with "
                     "--collect/--judge-collect.")
ap.add_argument("--judge-model", default="opus",
                help="Which judge model's evidence to list first for each checklist item; every other "
                     "judge that scored this course follows in tag order. Match the tag "
                     "run_llm_judge_openrouter.py wrote, e.g. 'openai__gpt-5.6-sol'. Defaults to "
                     "'opus'. Only used with --judge-collect.")
args = ap.parse_args()

# --judge-collect is a --collect variant everywhere except judge visibility: SHOW_JUDGE gates the
# one thing that differs (rendering judge evidence beside each checklist item), while every other
# `args.collect`-gated branch below (rater UI, zero-context filenames/paths, export JS, DIMS
# loading, ...) applies to both once they're folded into the same flag here.
SHOW_JUDGE = args.judge_collect
args.collect = args.collect or args.judge_collect

course_dir = Path(args.course_dir).expanduser().resolve()
input_json = Path(args.course_input).expanduser().resolve()
_default_name = (JUDGE_COLLECTOR_FILENAME if SHOW_JUDGE else
                  COLLECTOR_FILENAME if args.collect else DEFAULT_FILENAME)
out_path   = Path(args.output).expanduser() if args.output else course_dir / _default_name

if not course_dir.is_dir():
    sys.exit(f"[build_portal] course_dir not found: {course_dir}")
if not input_json.is_file():
    sys.exit(f"[build_portal] course_input not found: {input_json}")
E = lambda s: html.escape(str(s), quote=False)
A = lambda s: html.escape(str(s), quote=True)   # attribute-safe

def pathnote(x):
    """Filesystem paths are useful when reading a build yourself and are noise — and a leak of
    someone's folder layout — in a page handed to an outside reviewer. Collector mode prints
    none of them."""
    return "" if args.collect else f"<div class='pathnote'>{E(x)}</div>"

def missing_note(filename, label):
    """A 'file not found' notice for a build script. Outside collect mode the filename is a
    useful debugging detail; inside it, a scorer is meant to have zero context on how the
    output was produced -- a source filename is exactly that kind of context -- so the notice
    is generic there instead."""
    return f"<p class='muted'>{E(label)}</p>" if args.collect else f"<p class='muted'>{E(filename)} not found</p>"

# ---------------- JUDGES (every judge run sitting in course_dir) ----------------
# tag -> {dimension: result}. run_llm_judge.py / run_llm_judge_openrouter.py's
# _write_result() always writes both a tagged file (evaluation-all--<tag>.json,
# or evaluation-<dimension>--<tag>.json for a partial rerun) and an untagged
# alias of whatever ran last -- so scanning for the tagged files picks up every
# judge model that has ever scored this course_dir (e.g. "sonnet",
# "openai__gpt-5.6-terra") without double-counting the untagged alias.
def discover_judges():
    out = {}
    for f in sorted(course_dir.glob("evaluation-*--*.json")):
        m = re.match(r'^evaluation-(.+?)--(.+)$', f.stem)
        if not m:
            continue
        dim_or_all, tag = m.groups()
        try:
            raw = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as e:
            print(f"[build_portal] warning: could not read {f}: {e}", file=sys.stderr)
            continue
        if not isinstance(raw, dict):
            continue
        bucket = out.setdefault(tag, {})
        if dim_or_all == "all":
            bucket.update(raw)
        else:
            bucket.setdefault(dim_or_all, raw)
    if not out:
        default = course_dir / "evaluation-all.json"
        if default.is_file():
            try:
                raw = json.loads(default.read_text(encoding="utf-8"))
                if isinstance(raw, dict):
                    out["default"] = raw
            except (OSError, json.JSONDecodeError) as e:
                print(f"[build_portal] warning: could not read {default}: {e}", file=sys.stderr)
    return out

# Plain --collect is used to gather a human rater's own, independent scores -- showing any LLM
# judge output there would anchor the rater on the model's read before they form their own, so
# judge discovery is skipped outright rather than merely hidden. --judge-collect wants exactly
# that judge output, just moved next to the scoring form instead of the read-only portal, so it
# discovers judges the same as the plain portal does.
JUDGES = {} if (args.collect and not SHOW_JUDGE) else discover_judges()

# ---------------- DIMS (rubric dimension yaml) ----------------
# Needed to render checklist question text/descriptions beside a judge's raw
# answers. --collect can't function without it (hard-required, as before, for the
# rater's own checklist); the plain portal's Scores/Outline/Materials judge cards
# only need it when there is actually a judge result to show one, and degrade
# gracefully without it (checklist ids/evidence still render -- see
# _judge_checklist_html) rather than forcing a PyYAML dependency onto every
# plain-portal build.
DIMS = {}
if args.collect or JUDGES:
    ddir = Path(args.dimensions).expanduser() if args.dimensions else (
        Path(__file__).resolve().parent.parent / "evaluation/evaluation_dimensions")
    try:
        import yaml
    except ImportError:
        if args.collect:
            sys.exit("[build_portal] --collect needs PyYAML (pip install pyyaml)")
        yaml = None
    if yaml is not None:
        if not ddir.is_dir():
            if args.collect:
                sys.exit(f"[build_portal] dimensions directory not found: {ddir}\n"
                         f"                pass --dimensions <path>")
        else:
            for yf in sorted(ddir.glob("*.yaml")):
                spec = yaml.safe_load(yf.read_text(encoding="utf-8")) or {}
                key = spec.get("dimension") or yf.stem
                DIMS[key] = spec
            if not DIMS and args.collect:
                sys.exit(f"[build_portal] no dimension yaml found in {ddir}")

# ---------------- markdown ----------------
def inline(s):
    s = E(s)
    s = re.sub(r'\[([^\]]+)\]\((https?://[^)]+)\)', r'<a href="\2" target="_blank" rel="noopener">\1</a>', s)
    s = re.sub(r'`([^`]+)`', r'<code>\1</code>', s)
    s = re.sub(r'\*\*([^*]+)\*\*', r'<strong>\1</strong>', s)
    s = re.sub(r'(?<![\w*])\*([^*]+)\*(?![\w*])', r'<em>\1</em>', s)
    s = re.sub(r'(?<!["\'>=])(https?://[^\s<)\]|]+)', r'<a href="\1" target="_blank" rel="noopener">\1</a>', s)
    return s

def md(text):
    out, ul, code, tbl = [], False, False, []
    def flush_tbl():
        nonlocal tbl
        if not tbl: return
        rows = [r for r in tbl if not re.match(r'^\s*\|[\s:|-]+\|\s*$', r)]
        cells = [[c.strip() for c in r.strip().strip('|').split('|')] for r in rows]
        if cells:
            head = "".join(f"<th>{inline(c)}</th>" for c in cells[0])
            body = "".join("<tr>" + "".join(f"<td>{inline(c)}</td>" for c in r) + "</tr>" for r in cells[1:])
            out.append(f"<div class='tblwrap'><table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table></div>")
        tbl = []
    for raw in text.split("\n"):
        line = raw.rstrip()
        if line.strip().startswith("```"):
            flush_tbl(); out.append("</pre>" if code else "<pre class='code'>"); code = not code; continue
        if code: out.append(E(line)); continue
        if line.strip().startswith("|") and line.strip().endswith("|"):
            if ul: out.append("</ul>"); ul = False
            tbl.append(line); continue
        flush_tbl()
        if re.match(r'^\s*[-*+]\s+', line):
            if not ul: out.append("<ul>"); ul = True
            out.append("<li>" + inline(re.sub(r'^\s*[-*+]\s+', '', line)) + "</li>"); continue
        if ul: out.append("</ul>"); ul = False
        m = re.match(r'^(#{1,6})\s+(.*)$', line)
        if m: out.append(f"<h{len(m.group(1))+1}>{inline(m.group(2))}</h{len(m.group(1))+1}>"); continue
        if re.match(r'^\s*---+\s*$', line): out.append("<hr>"); continue
        if not line.strip(): continue
        out.append("<p>" + inline(line) + "</p>")
    if ul: out.append("</ul>")
    flush_tbl()
    if code: out.append("</pre>")
    return "\n".join(out)

# ---------------- helpers ----------------
def tier_badge(t):
    t = str(t).strip()
    cls = {"1":"t1","2":"t2","3":"t3"}.get(t, "t2")
    return f"<span class='tier {cls}'>Tier {E(t)}</span>"

def pipe_fields(line):
    """'Title: X | Type: Y | ...' -> ordered dict"""
    d = {}
    for part in line.split(" | "):
        if ":" in part:
            k, v = part.split(":", 1); d[k.strip()] = v.strip()
        elif part.strip(): d[part.strip()] = ""
    return d

def source_card(line, kind="resource"):
    f = pipe_fields(line)
    title = f.pop("Title", "") or f.pop("title", "")
    link  = f.pop("Link/Citation", "")
    tier  = f.pop("Tier", "")
    typ   = f.pop("Type", "")
    src   = f.pop("Source/Author", "")
    rows = "".join(f"<div class='frow'><span class='fk'>{E(k)}</span><span class='fv'>{inline(v)}</span></div>"
                   for k, v in f.items() if v)
    linkhtml = f"<a class='srclink' href='{E(link)}' target='_blank' rel='noopener'>{E(link)}</a>" if link.startswith("http") else (f"<span class='fv'>{E(link)}</span>" if link else "")
    return f"""<article class="src {kind}">
      <header class="srch"><h4>{E(title)}</h4>{tier_badge(tier) if tier else ''}</header>
      <div class="srcmeta">{f"<span class='chip'>{E(typ)}</span>" if typ else ''}{f"<span class='by'>{E(src)}</span>" if src else ''}</div>
      {linkhtml}{rows}</article>"""

ELEM_TYPES = ["concept","fact","principle","procedure","activity","process","rule"]

def render_outline_block(lines):
    """Topic bullets + nested typed knowledge elements."""
    out, open_topic = [], False
    for ln in lines:
        m_top = re.match(r'^(?:-|\d+[.)])\s+(.*)$', ln)
        m_sub = re.match(r'^\s{2,}-\s+(.*)$', ln)
        if m_sub:
            body = m_sub.group(1)
            mt = re.match(r'^(' + "|".join(ELEM_TYPES) + r')\s*:\s*(.*)$', body, re.I)
            if mt:
                out.append(f"<li class='el'><span class='eltype {mt.group(1).lower()}'>{E(mt.group(1))}</span>"
                           f"<span class='eltext'>{inline(mt.group(2))}</span></li>")
            else:
                out.append(f"<li class='el'><span class='eltext'>{inline(body)}</span></li>")
        elif m_top:
            if open_topic: out.append("</ul></li>")
            head = m_top.group(1)
            head = re.sub(r'^\*\*\s*(.*?)\s*\*\*$', r'\1', head.strip())
            mm = re.match(r'^(.*?)\s*\((~?[^;)]+)(?:;\s*prereq:\s*([^)]+))?\)\s*$', head)
            if mm:
                name, dur, pre = mm.group(1), mm.group(2), mm.group(3)
                pretag = f"<span class='pre'>prereq: {E(pre)}</span>" if pre and pre.strip().lower() != "none" else ""
                out.append(f"<li class='topic'><div class='topich'><span class='tname'>{inline(name)}</span>"
                           f"<span class='tdur'>{E(dur)}</span>{pretag}</div><ul class='els'>")
            else:
                out.append(f"<li class='topic'><div class='topich'><span class='tname'>{inline(head)}</span></div><ul class='els'>")
            open_topic = True
    if open_topic: out.append("</ul></li>")
    return "<ul class='topics'>" + "".join(out) + "</ul>"

# ---------------- INPUT ----------------
GROUP_LABEL = {"course_structure":"Course structure","learner_profile":"Learner profile",
               "instructor_preference":"Instructor preference","institutional_requirement":"Institutional requirement",
               "user_reference":"User reference"}
def panel_input():
    try: data = json.loads(input_json.read_text(encoding="utf-8"))
    except Exception as e:
        return (f"<p class='muted'>Could not read course input — {E(e)}</p>" if args.collect
                else f"<p class='muted'>Could not read {E(input_json)} — {E(e)}</p>")
    def val(v):
        if v is None: return "<span class='null'>not specified</span>"
        if isinstance(v, list):
            return "<ol class='goals'>" + "".join(f"<li>{inline(x)}</li>" for x in v) + "</ol>"
        if isinstance(v, bool): return E(str(v))
        return inline(v)
    cards = []
    for k, v in data.items():
        label = GROUP_LABEL.get(k, k.replace("_", " ").capitalize())
        if isinstance(v, dict):
            rows = "".join(f"<div class='frow'><span class='fk'>{E(f.replace('_',' '))}</span>"
                           f"<span class='fv'>{val(fv)}</span></div>" for f, fv in v.items())
        else:
            rows = f"<div class='frow solo'><span class='fv'>{val(v)}</span></div>"
        cards.append(f"<section class='card in'><h3>{E(label)}</h3>{rows}</section>")
    return (pathnote(input_json) + "<div class='grid2'>" + "".join(cards) + "</div>")


# ---------------- SCORING ----------------
def _judge_sees(spec):
    """One line naming exactly what the judge is handed for this dimension, so the rater
    knows they are looking at the same evidence rather than guessing."""
    def names(entries):
        out = []
        for e in entries or []:
            h = e.get("heading")
            src = e.get("source", "")
            out.append(h if h else {"module_file": "this module's own files",
                                    "all_modules": "every module",
                                    "course_input": "the course input",
                                    "course_info_module": "this module's outline entry",
                                    "course_info": "course information"}.get(src, src))
        seen, uniq = set(), []
        for x in out:
            if x not in seen: seen.add(x); uniq.append(x)
        return uniq
    tgt, ctx = names(spec.get("target")), names(spec.get("context"))
    bits = []
    if tgt: bits.append("judges: " + ", ".join(tgt))
    if ctx: bits.append("context: " + ", ".join(ctx))
    return " · ".join(bits)

def _bullets(text):
    """Dimension descriptions are a lead line then '-' bullets separated by blank lines."""
    lines = [l.strip() for l in str(text or "").split("\n") if l.strip()]
    lead = [l for l in lines if not l.startswith("- ")]
    buls = [l[2:].strip() for l in lines if l.startswith("- ")]
    head = lead[0] if lead else ""
    return head, buls

def _checklist_score_rows_html(items, judge_rows=None):
    """One Pass / Not pass row per checklist question -- the rater answers the same
    fixed instrument, item by item, that the LLM judge itself is held to (see
    judge_prompt.CHECKLIST_JSON_SCHEMA), so a human score and the judge's score are
    directly comparable question-by-question rather than as two holistic numbers.

    judge_rows (--judge-collect only): {tag: module-resolved judge result} for this checklist's
    dimension -- see _judge_resolved_for(). `items` here is always drawn straight from the
    dimension's own checklist: (see score_card()'s `simplified: true` filter), so every id is
    one the judge actually answered, and _judge_item_html() below can always find it."""
    rows = []
    for it in items or []:
        iid = it.get("id", "")
        crit = "<span class='jcrit'>critical</span>" if it.get("critical") else ""
        rows.append(
            f"<div class='clrow' data-item=\"{A(iid)}\">"
            f"<div class='clq'><span class='jid'>[{E(iid)}]</span>{crit}"
            f"<span class='cqtext'>{inline(it.get('question',''))}</span></div>"
            f"{_judge_item_html(iid, judge_rows)}"
            f"<div class='clbtns' role='group'>"
            f"<button type='button' class='ib pass' data-v='pass'>Pass</button>"
            f"<button type='button' class='ib notpass' data-v='not_pass'>Not pass</button>"
            f"<button type='button' class='ibclear' data-v=''>clear</button>"
            f"</div></div>"
        )
    return "".join(rows)

def _norm_checklist_id(raw_id):
    """Mirrors judge_prompt.py's _normalize_checklist_id(): some judge models (every
    one seen so far except the Claude-harness judge) echo an id back wrapped in the
    brackets the prompt displays it with (e.g. "[cic-1]") or with stray whitespace.
    score_checklist() normalizes for its own pass/fail tally, but the raw "answers"
    array in the written result keeps the model's original, unnormalized ids -- so
    without this, every one of that judge's rows falls through to "no answer" here
    even though the pass/not_pass is right there under a slightly different key."""
    return str(raw_id or "").strip().strip("[]").strip()

def _judge_item_answer(entry, iid):
    """One judge's answer to a single checklist item id, if it answered it. entry is a
    module-resolved JUDGES[tag][dim] result (see _judge_resolved_for())."""
    by_id = {_norm_checklist_id(a.get("id")): a for a in (entry.get("answers") or [])}
    return by_id.get(_norm_checklist_id(iid))

def _judge_tag_label(tag):
    """A judge tag as written by run_llm_judge_openrouter.py ('openai__gpt-5.6-sol') shown as
    provider/model ('openai/gpt-5.6-sol'); bare tags ('opus') pass through unchanged."""
    return tag.replace("__", "/")

def _judge_item_html(iid, judge_rows):
    """--judge-collect only: one checklist row's judge reads, right beside the rater's own
    Pass/Not pass buttons for that same question. Every judge that scored this dimension gets
    its own box, labelled with its provider/model tag so a rater can tell whose reasoning they
    are reading; --judge-model's judge is listed first, the rest in tag order."""
    if not judge_rows:
        return ""
    tags = sorted(judge_rows, key=lambda t: (t != args.judge_model, t))
    panels = []
    for tag in tags:
        a = _judge_item_answer(judge_rows[tag], iid)
        if a is None:
            cls, mark, body = "none", "?", "<span class='jev empty'>no judge answer</span>"
        else:
            ok = a.get("answer") == "pass"
            cls, mark = ("ok", "PASS") if ok else ("bad", "FAIL")
            body = f"<span class='jev'>{inline(a.get('evidence',''))}</span>"
        panels.append(f"<div class='jpanel {cls}'><span class='jtag'>{E(_judge_tag_label(tag))}</span>"
                      f"<span class='jmark'>{mark}</span>{body}</div>")
    return f"<div class='cljudge'>{''.join(panels)}</div>"

def _checklist_stat_bits(entry):
    """The pass/answered/insufficient-evidence/critical-failed summary line shared by
    the single-judge checklist view and the Scores tab's compare table's Result row."""
    crit = entry.get("critical_failed") or []
    proportion = entry.get("proportion")
    bits = [f"{entry.get('pass',0)}/{entry.get('answered',0)} passed"]
    if proportion is None:
        bits.append(f"insufficient evidence (need {entry.get('min_answered','?')} answered)")
    if crit:
        bits.append("critical failed: " + ", ".join(crit))
    return " · ".join(bits)

def _judge_checklist_html(entry, items):
    """entry: score_checklist()'s derived figures plus the raw per-question answers.
    items: this dimension's checklist questions from the yaml, so each answer is shown
    beside the actual question text it answered -- not just its bare id."""
    by_id = {_norm_checklist_id(a.get("id")): a for a in (entry.get("answers") or [])}
    order = items or [{"id": a.get("id", "")} for a in (entry.get("answers") or [])]
    rows = []
    for it in order:
        iid = it.get("id", "")
        a = by_id.pop(_norm_checklist_id(iid), None)
        crit = "<span class='jcrit'>critical</span>" if it.get("critical") else ""
        qtext = f"<span class='jq'>{inline(it.get('question',''))}</span>" if it.get("question") else ""
        if a is None:
            rows.append(f"<li class='jans none'><span class='jmark'>?</span><span class='jid'>{E(iid)}</span>"
                         f"{crit}{qtext}<span class='jev empty'>no answer</span></li>")
            continue
        ok = a.get("answer") == "pass"
        rows.append(f"<li class='jans {'ok' if ok else 'bad'}'>"
                     f"<span class='jmark'>{'PASS' if ok else 'FAIL'}</span>"
                     f"<span class='jid'>{E(iid)}</span>{crit}{qtext}"
                     f"<span class='jev'>{inline(a.get('evidence',''))}</span></li>")
    return f"<div class='jstat'>{E(_checklist_stat_bits(entry))}</div><ul class='jans-list'>{''.join(rows)}</ul>"

def _judge_verdict_html(entry):
    badge = {0: "Fail", 0.5: "Partial", 1: "Pass"}.get(entry.get("score"), "unscored")
    return f"<div class='jstat'>score: {E(badge)}</div><div class='jreason'>{md(entry.get('reason',''))}</div>"

def score_card(dim, scope="course", module=None):
    """One rubric dimension, rendered where the artefact it judges is displayed. The
    rater answers the dimension's own checklist item by item -- pass / not pass --
    the same two-value scale the LLM judge itself is held to, so a human score and
    the judge's score line up question-by-question instead of as two holistic
    Fail/Partial/Pass numbers that can't be compared at that grain. One card per
    dimension, following scripts/evaluation/evaluation_dimensions/*.yaml exactly --
    no merging of dimensions under a shared component heading."""
    spec = DIMS.get(dim, {})
    key = f"{scope}|{dim}|{module or ''}"
    # The rater answers a subset of the dimension's own checklist -- whichever items the yaml
    # tags `simplified: true` -- not a separate duplicated list, so there is exactly one place
    # (checklist:) holding the actual question text and no way for a "simplified" item to drift
    # from it. Falls back to the full checklist when nothing is tagged, rather than an empty card.
    full = spec.get("checklist") or []
    items = [it for it in full if it.get("simplified")] or full
    item_ids = json.dumps([it.get("id", "") for it in items])
    modlabel = f"<span class='smod'>{E(short(module))}</span>" if module else ""
    judge_rows = _judge_resolved_for(dim, module) if SHOW_JUDGE else None
    return f"""<section class="score" data-key="{A(key)}" data-dim="{A(dim)}" data-items="{A(item_ids)}">
  <header class="scoreh"><span class="sdim">{E(dim)}</span>{modlabel}
    <span class="sstate" data-state>0 / {len(items)}</span></header>
  <div class="cl-score-list">{_checklist_score_rows_html(items, judge_rows)}</div>
  <textarea class="sreason" rows="2" placeholder="Notes (optional)"></textarea>
</section>"""

def srow(content, scores):
    """One review block: the artefact on the left, the dimensions that judge it on the right,
    tops aligned. Outside collect mode there is no right column, so the content passes through
    untouched and the plain portal keeps its original single-column layout."""
    if not args.collect or not scores:
        return content
    return (f"<div class='srow'><div class='scontent'>{content}</div>"
            f"<div class='sscores'>{scores}</div></div>")

def score_block(slot, module=None, scope="course"):
    """Every dimension assigned to one slot, in the order the map declares them -- one card
    per dimension, following scripts/evaluation/evaluation_dimensions/*.yaml exactly."""
    if not args.collect: return ""
    # DIM_SLOT's declaration order is the reading order of the page, so cards line up with the
    # content beside them; anything not declared there falls in afterwards, alphabetically.
    dims = ([d for d in DIM_SLOT if d in DIMS and DIM_SLOT[d] == slot]
            + [d for d in DIMS if d not in DIM_SLOT and slot == "package"])
    if not dims: return ""
    cards = "".join(score_card(d, scope, module) for d in dims)
    return (f"<div class='scoreblock' data-slot='{A(slot)}'>"
            f"<div class='sblabel'>Score these now — {E(SLOT_LABEL.get(slot, slot))}</div>"
            + cards + "</div>")

# ---------------- plain-portal judge cards (inline, next to Outline/Materials/Quiz) ----------------
# Collect mode shows none of this -- JUDGES is forced empty there (see above), so
# judge_score_block()/judge_row() are no-ops under --collect without needing their
# own `if args.collect` guard at each call site. Defined here, ahead of the eager
# panel_materials/panel_quiz module-level calls below, which reach these through
# render_slides()/render_quiz().
def _judge_body_html(dim, entry):
    """One judge's raw checklist/verdict read on one dimension, no wrapper -- the
    shared innermost renderer both the Scores tab's compare columns and the Outline/
    Materials swap panels build on, so the two views can never drift out of sync on
    how a judge's answer is actually displayed."""
    if entry.get("error"):
        return f"<div class='jerr'>{E(entry['error'])}</div>"
    items = DIMS.get(dim, {}).get("checklist") or []
    return _judge_checklist_html(entry, items) if "answers" in entry else _judge_verdict_html(entry)

def _is_per_module_container(spec, entry):
    """A per_module dimension's JUDGES[tag][dim] is a dict of module-dir-name ->
    result rather than a bare result -- read the yaml's own per_module flag when
    available, falling back to the result's own shape (a bare result always carries
    "score" or "error" at the top level; a per_module dict's top-level keys are
    module dir names instead, which practically never collide with those two)."""
    if spec:
        return bool(spec.get("per_module"))
    return not ({"score", "error"} & entry.keys())

_MOD_NUM_RE = re.compile(r'^module\s*[-_]?\s*(\d+)\b', re.IGNORECASE)

def _canon_module_key(m):
    """A per_module judge result's module key is the actual modules/<dir> slug for a
    module-scope dimension (materials-/assessments-*, keyed by _discover_modules())
    but free text straight out of course_information.md -- echoed back in the
    model's own words -- for a course-scope per_module dimension. Two judge models
    phrase that free text differently even for the same module (see
    _report_common.py's canonicalize_module_subject(), which exists for exactly
    this reason), so without mapping both back to the same dir slug, one real
    module's two judges land in two separate by_module groups instead of one --
    each with only its own judge, looking like the other judge's column vanished."""
    dirnames = [d.name for d in mods]
    if m in dirnames:
        return m
    mm = _MOD_NUM_RE.match(str(m).strip())
    if not mm:
        return m
    idx = int(mm.group(1)) - 1
    return dirnames[idx] if 0 <= idx < len(dirnames) else m

def _module_entry(entry, module):
    """entry.get(module), tolerant of the same free-text-vs-slug mismatch
    _canon_module_key() handles -- module is always the real dir slug here (the
    caller already knows which module it's rendering next to), so this canonicalizes
    entry's own keys to find the one that matches instead of the reverse."""
    if module in entry:
        return entry[module]
    for k, v in entry.items():
        if _canon_module_key(k) == module:
            return v
    return None

def _judge_resolved_for(dim, module):
    """{tag: entry} for this dimension (module-resolved for a per_module dimension) across every
    discovered judge -- the same per_module/per_target resolution judge_card() does for the
    plain portal's inline judge rail, reused here so --judge-collect's checklist rows show the
    identical judge read, just beside the scoring form instead of a separate card."""
    spec = DIMS.get(dim, {})
    out = {}
    for tag in sorted(JUDGES.keys()):
        entry = JUDGES.get(tag, {}).get(dim)
        if module is not None and isinstance(entry, dict) and _is_per_module_container(spec, entry):
            entry = _module_entry(entry, module)
        if isinstance(entry, dict) and not entry.get("error"):
            out[tag] = entry
    return out

def judge_switch_html():
    """Buttons to flip which one judge's read every .jpanel on the page shows --
    rendered once at the top of each judge_score_block() (right beside the rail it
    controls) rather than once globally in the page header, so it reads next to the
    result it affects. Every instance stays in sync: the shared JS queries all
    .jswbtn/.jpanel elements sitewide on each click, wherever they live in the DOM.
    Skipped entirely when there is only one judge -- nothing to switch between."""
    tags = sorted(JUDGES.keys())
    if len(tags) < 2:
        return ""
    btns = "".join(f"<button type='button' class='jswbtn{' on' if i==0 else ''}' data-judge=\"{A(t)}\">{E(t)}</button>"
                   for i, t in enumerate(tags))
    return f"<div class='jswitch' role='group'><span class='jswitch-label'>Judge</span>{btns}</div>"

def judge_card(dim, module=None):
    """Inline counterpart to score_card(), rendered next to the Outline/Materials
    content a dimension judges -- but showing every discovered judge's read (one
    module's worth, when module is given) instead of the rater's own pass/not-pass
    buttons. With two or more judges, each one's read sits in a hidden panel the
    reader flips between with the judge switcher at the top of this rail; with only
    one judge there is nothing to switch to, so its read renders directly instead of
    behind a panel that would otherwise stay hidden forever (judge_switch_html()
    renders no buttons in that case, and nothing else would ever un-hide it)."""
    spec = DIMS.get(dim, {})
    lead, _ = _bullets(spec.get("description_en"))
    tags = sorted(JUDGES.keys())
    switchable = len(tags) >= 2
    panels = []
    for t in tags:
        entry = JUDGES.get(t, {}).get(dim)
        if module is not None and isinstance(entry, dict) and _is_per_module_container(spec, entry):
            entry = _module_entry(entry, module)
        if not isinstance(entry, dict):
            continue
        body = _judge_body_html(dim, entry)
        panels.append(f"<div class='jpanel' data-judge=\"{A(t)}\" hidden>{body}</div>" if switchable else body)
    if not panels:
        return ""
    modlabel = f"<span class='smod'>{E(short(module))}</span>" if module else ""
    return f"""<section class="score">
  <header class="scoreh"><span class="sdim">{E(dim)}</span>{modlabel}</header>
  {f"<p class='sdesc'>{E(lead)}</p>" if lead else ""}
  {''.join(panels)}
</section>"""

def judge_score_block(slot, module=None):
    """Plain-portal analogue of score_block(): every dimension assigned to this slot,
    as judge_card()s instead of rater input. No-op once JUDGES is empty (nothing
    discovered, or --collect), so callers don't need their own guard."""
    if not JUDGES:
        return ""
    dims = [d for d in DIM_SLOT if DIM_SLOT[d] == slot]
    cards = [c for c in (judge_card(d, module) for d in dims) if c]
    if not cards:
        return ""
    return (f"<div class='scoreblock'>{judge_switch_html()}"
            f"<div class='sblabel'>LLM judge — {E(SLOT_LABEL.get(slot, slot))}</div>"
            + "".join(cards) + "</div>")

def judge_row(content, blockhtml):
    """Plain-portal analogue of srow(): content on the left, this slot's judge cards
    on the right. Passes content through unchanged when there is nothing to show."""
    if not blockhtml:
        return content
    return (f"<div class='srow'><div class='scontent'>{content}</div>"
            f"<div class='sscores'>{blockhtml}</div></div>")

# ---------------- OUTLINE ----------------
def panel_outline():
    f = course_dir / "course_information.md"
    if not f.is_file(): return missing_note("course_information.md", "Course information not found")
    raw = f.read_text(encoding="utf-8")
    fm = {}
    mfm = re.match(r'^---\n(.*?)\n---\n', raw, re.S)
    if mfm:
        for ln in mfm.group(1).split("\n"):
            if ":" in ln: k, v = ln.split(":", 1); fm[k.strip()] = v.strip()
    secs, cur, buf = {}, None, []
    for ln in raw.split("\n"):
        m = re.match(r'^##\s+(.+)$', ln)
        if m and not ln.startswith("###"):
            if cur: secs[cur] = buf
            cur, buf = m.group(1).strip(), []
        elif cur is not None: buf.append(ln)
    if cur: secs[cur] = buf
    P = []
    title = fm.get("course_name") or ""
    meta = " · ".join(x for x in [f"{fm.get('module_count','?')} modules", f"updated {fm.get('updated','')}"] if x.strip())
    P.append(f"<div class='hero out'><h2>{E(title)}</h2><div class='heromet'>{E(meta)}</div></div>")
    if "Learner Profile" in secs:
        P.append(f"<section class='card out'><h3>Learner profile</h3><div class='prose'>"
                 f"{md(chr(10).join(secs['Learner Profile']))}</div></section>")
    if "Learning Objectives" in secs:
        items = [re.sub(r'^\s*\d+[.)]\s*', '', l) for l in secs["Learning Objectives"] if re.match(r'^\s*\d+[.)]', l)]
        lis = "".join(f"<li><span class='onum'>{i}</span><span>{inline(t)}</span></li>" for i, t in enumerate(items, 1))
        P.append(f"<section class='card out'><h3>Learning objectives</h3><ol class='objs'>{lis}</ol></section>")
    if "Course Basics" in secs:
        rows = []
        for ln in secs["Course Basics"]:
            m = re.match(r'^\*\*(.+?):\*\*\s*(.*)$', ln.strip())
            if m: rows.append(f"<div class='frow'><span class='fk'>{E(m.group(1))}</span><span class='fv'>{inline(m.group(2))}</span></div>")
        P.append(f"<section class='card out'><h3>Course basics</h3>{''.join(rows)}</section>")
    if "Reference Course" in secs:
        body = [l for l in secs["Reference Course"] if l.strip()]
        inner = source_card(body[0], "ref") if body and "|" in body[0] else f"<div class='prose'>{md(chr(10).join(body))}</div>"
        P.append(f"<section class='card out'><h3>Reference course</h3>{inner}</section>")
    B2 = len(P)   # block 2 starts here: the module cards. Everything above — profile,
                  # objectives, basics, reference — is one block, scored together.
    if "Course Outline" in secs:
        txt = "\n".join(secs["Course Outline"])
        mchunks = re.split(r'(?m)^###\s+', txt)
        for idx, chunk in enumerate(mchunks[1:]):
            lines = chunk.split("\n")
            mname = lines[0].strip()
            dur = next((re.sub(r'^\*\*Duration:\*\*\s*', '', l).strip() for l in lines if l.startswith("**Duration:")), "")
            desc, ol, res, mode = [], [], [], "desc"
            for l in lines[1:]:
                if l.startswith("**Duration:"): continue
                if l.startswith("**Outline:"): mode = "ol"; continue
                if re.match(r'^####\s', l): mode = "res"; continue
                (desc if mode=="desc" else ol if mode=="ol" else res).append(l)
            resources = "".join(source_card(r.lstrip("- ").strip()) for r in res if r.strip().startswith("- "))
            # Jump straight to this module's slides/assessment without leaving the Outline tab to
            # hunt for the Materials/Quiz tab buttons and then the right module sub-tab by hand --
            # one click does both. idx lines up with the module-dirs list (mods, module-level) the
            # same way _canon_module_key()/_report_common.py already assume elsewhere: outline
            # module order in course_information.md matches modules/ dir sort order.
            jump = (f"""<div class="modjumps">
                <button type="button" class="modjump" data-tab="materials" data-sub="mat-{idx}">View slides →</button>
                <button type="button" class="modjump" data-tab="quiz" data-sub="quiz-{idx}">View assessment →</button>
              </div>""" if idx < len(mods) else "")
            P.append(f"""<section class="card mod">
              <header class="modh"><h3>{E(mname)}</h3><span class="dur">{E(dur)}</span>{jump}</header>
              <div class="prose moddesc">{md(chr(10).join(desc))}</div>
              {render_outline_block([l for l in ol if l.strip()])}
              {f"<div class='reshead'>Module resources</div>{resources}" if resources else ""}
            </section>""")
    if args.collect:
        return (srow("".join(P[:B2]), score_block("overview"))
                + srow("".join(P[B2:]), score_block("outline")))
    return (judge_row("".join(P[:B2]), judge_score_block("overview"))
            + judge_row("".join(P[B2:]), judge_score_block("outline")))

# ---------------- RESEARCH ----------------
def sub(group, items, render):
    if not items: return "<p class='muted'>No files</p>"
    nav = "".join(f"<button class='sbtn{' on' if i==0 else ''}' data-sub='{group}-{i}'>{E(l)}</button>"
                  for i,(l,_) in enumerate(items))
    panes = "".join(f"<div class='subpane{' on' if i==0 else ''}' id='{group}-{i}'>{render(p)}</div>"
                    for i,(_,p) in enumerate(items))
    return f"<nav class='subnav'>{nav}</nav>{panes}"

def render_research(f):
    raw = f.read_text(encoding="utf-8")
    head = {}
    for k in ("URL","Tier","Date accessed"):
        m = re.search(rf'^{k}:\s*(.+)$', raw, re.M)
        if m: head[k] = m.group(1).strip()
    strip = ""
    if head:
        bits = []
        if "Tier" in head: bits.append(tier_badge(head["Tier"]))
        if "Date accessed" in head: bits.append(f"<span class='chip'>accessed {E(head['Date accessed'])}</span>")
        if "URL" in head: bits.append(f"<a class='srclink' href='{E(head['URL'])}' target='_blank' rel='noopener'>{E(head['URL'])}</a>")
        strip = f"<div class='resstrip'>{''.join(bits)}</div>"
    body = re.sub(r'^(URL|Tier|Date accessed):.*$', '', raw, flags=re.M)
    body = re.sub(r'^---\n.*?\n---\n', '', body, flags=re.S)
    return f"{pathnote(f)}{strip}<div class='card doc'>{md(body)}</div>"

def panel_research():
    d = course_dir / "research"
    files = sorted(d.glob("*.md")) if d.is_dir() else []
    files = sorted(files, key=lambda p: (p.stem != "candidates", p.stem))
    return sub("res", [(f.stem.replace("-", " "), f) for f in files], render_research)

# ---------------- MATERIALS ----------------
def secs_of(script):
    parts = re.split(r'(\[~[^\]]+\])', str(script or ""))
    beats, cur, total = [], None, 0
    for p in parts:
        if re.match(r'^\[~[^\]]+\]$', p or ""):
            cur = p
            m = re.search(r'(\d+)\s*(s|m)', p, re.I)
            if m: total += int(m.group(1)) * (60 if m.group(2).lower()=="m" else 1)
        elif p and p.strip():
            beats.append((cur, p.strip())); cur = None
    return beats, total

def mmss(sec): return f"{sec//60}:{sec%60:02d}" if sec else ""

ELTAG = re.compile(r"^\[([a-z]+)\]\s*(.*)$")

def elbody(tag, text):
    """One element's body. A [table] element's `|`-separated lines become a real table --
    first line the header, later lines padded or trimmed to its width."""
    if tag == "table":
        rows = [[c.strip() for c in ln.split("|")] for ln in str(text).splitlines() if ln.strip()]
        if len(rows) > 1 and len(rows[0]) > 1:
            w = len(rows[0]); fit = lambda r: (r + [""] * w)[:w]
            head = "".join(f"<th>{E(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{E(c)}</td>" for c in fit(r)) + "</tr>"
                           for r in rows[1:])
            return f"<table class='eltable'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    return E(text)


def els_of(content):
    """Slide Content as (tag, text) pairs. A line opening with [tag] starts an element;
    any other line continues the one above it (a code block, a table's rows)."""
    out = []
    for line in str(content or "").splitlines():
        if not line.strip(): continue
        m = ELTAG.match(line.strip())
        if m: out.append([m.group(1), m.group(2)])
        elif out: out[-1][1] += "\n" + line.rstrip()
        else: out.append(["", line.strip()])
    return out

def render_slides(d):
    f = d / "slide-script.json"
    if not f.is_file(): return missing_note("slide-script.json", "No slide script for this module")
    slides = json.load(open(f, encoding="utf-8"))
    K = lambda s, pre: next((v for k, v in s.items() if k.startswith(pre)), "")
    sid = re.sub(r'\W+', '', d.name)[:10]
    grand = 0; blocks = []
    for i, s in enumerate(slides, 1):
        beats, tot = secs_of(K(s, "Slide Script")); grand += tot
        bh = "".join(f"<p class='beat'>{f'<span class=t>{E(c)}</span>' if c else ''}{E(t)}</p>" for c, t in beats) \
             or "<p class='beat muted'>(no narration in file)</p>"
        st = K(s, "Slide Type")
        els = els_of(K(s, "Slide Content"))
        ch = "".join(f"<p class='el'><span class=eltag>{E(tag or '?')}</span>"
                     f"<span class=eltext>{elbody(tag, txt)}</span></p>" for tag, txt in els) \
             or "<p class='el muted'>(no slide content in file)</p>"
        blocks.append(f"""<section class="slide" id="{sid}-s{i}">
  <header class="sh"><span class="num">{E(s.get('Slide No.', i))}</span>
    <h4>{E(s.get('Slide Title',''))}</h4>
    <span class="stype">{E(st)}</span><span class="dur">{mmss(tot)}</span></header>
  <div class="cols">
    <div class="col onslide"><div class="collabel">On the slide</div>{ch}</div>
    <div class="col script"><div class="collabel">Narration script</div>{bh}</div>
  </div></section>""")
    jump = "".join(f"<a href='#{sid}-s{i+1}'>{i+1}</a>" for i in range(len(slides)))
    bar = (f"<div class='statbar'><span><b>{len(slides)}</b> slides</span>"
           f"<span><b>{mmss(grand)}</b> total narration</span></div>")
    content = f"{pathnote(f)}{bar}<nav class='jump'>{jump}</nav>" + "".join(blocks)
    if args.collect:
        return srow(content, score_block("materials", d.name, "module"))
    return judge_row(content, judge_score_block("materials", d.name))

def render_quiz(d):
    f = d / "assessment.json"
    if not f.is_file(): return missing_note("assessment.json", "No assessment for this module")
    q = json.load(open(f, encoding="utf-8")); qs = q.get("questions", [])
    types = {}
    for x in qs: types[x.get("type","?")] = types.get(x.get("type","?"), 0) + 1
    tb = "".join(f"<span class='chip'>{E(k)} {v}</span>" for k, v in types.items())
    total = sum(x.get("score", 0) or 0 for x in qs)
    bar = (f"<div class='statbar'><span><b>{E(q.get('quiz_id',''))}</b></span><span><b>{len(qs)}</b> questions</span>"
           f"<span><b>{total}</b> points</span><span>pass <b>{E(q.get('pass_score',''))}</b></span>{tb}</div>")
    out = [f"{pathnote(f)}{bar}"]
    for x in qs:
        ans, opts = x.get("answer"), x.get("options")
        pool = opts if opts else ["True", "False"]
        lis = "".join(f"<li class='opt{' ok' if str(o).lower()==str(ans).lower() else ''}'>"
                      f"<span class='obullet'></span><span>{E(o)}</span>"
                      f"{'<span class=key>correct</span>' if str(o).lower()==str(ans).lower() else ''}</li>" for o in pool)
        out.append(f"""<section class="q"><header class="qh"><span class="num">{E(x.get('id',''))}</span>
    <span class="stype">{E(x.get('type',''))}</span><span class="dur">{E(x.get('score',''))} pt</span></header>
  <p class="stem">{E(x.get('question',''))}</p><ul class="opts">{lis}</ul></section>""")
    content = "".join(out)
    if args.collect:
        return srow(content, score_block("quiz", d.name, "module"))
    return judge_row(content, judge_score_block("quiz", d.name))

mods = sorted([d for d in (course_dir/"modules").iterdir() if d.is_dir()], key=lambda p: p.name) if (course_dir/"modules").is_dir() else []
short = lambda n: (n.split(" - ")[0] or n).strip()
panel_materials = sub("mat", [(short(m.name), m) for m in mods], render_slides)
panel_quiz      = sub("quiz", [(short(m.name), m) for m in mods], render_quiz)

title = course_dir.name
ci = course_dir / "course_information.md"
if ci.is_file():
    m = re.search(r'^#\s+(.+)$', ci.read_text(encoding="utf-8"), re.M)
    if m: title = m.group(1).strip()

# Dimension-name prefixes (see evaluation_dimensions/*.yaml's "dimension" field) that
# group individual dimensions into a section for the average-score table -- e.g.
# "assessments-item-craft" and "assessments-answer-accuracy" both roll up into an
# "Assessments" subtotal. Longest-first so "materials-slide-scripts" matches before
# any shorter prefix would. Kept in step with _report_common.py's SECTION_PREFIXES
# (same yaml naming convention), duplicated here rather than imported since this
# script stays import-free.
SECTION_PREFIXES = sorted([
    "assessments",
    "course-information",
    "course-outline",
    "course-package",
    "learner-profile",
    "learning-objectives",
    "materials-slide-scripts",
], key=len, reverse=True)

def _section_for_dim(dim):
    for prefix in SECTION_PREFIXES:
        if dim == prefix or dim.startswith(prefix + "-"):
            return prefix
    return dim

def _dimension_avg_score(entry):
    """JUDGES[tag][dim] is either a bare {"score":...} result, or — for a per_module
    dimension — a dict of module-dir-name -> such a result. Mean across whatever's
    there; None if nothing is scoreable (e.g. every module hit the checklist's
    insufficient-evidence floor)."""
    if not isinstance(entry, dict):
        return None
    entries = [entry] if "score" in entry else [v for v in entry.values() if isinstance(v, dict)]
    scores = [e["score"] for e in entries if isinstance(e.get("score"), (int, float))]
    return sum(scores) / len(scores) if scores else None

# ---------------- SCORES TAB (plain portal only) ----------------
# The inline per-artefact judge cards (judge_card()/judge_score_block()/judge_row())
# live earlier, right after score_block() -- see the comment there for why.
def _avg_td(scores):
    return f"<td>{sum(scores)/len(scores):.2f}</td>" if scores else "<td>–</td>"

def render_judges_average_table(judges):
    """Average score per dimension, one column per judge model/run discovered in
    course_dir, so every candidate judge (see run_llm_judge_openrouter.py's model
    roster) can be eyeballed side by side without leaving the portal."""
    if not judges:
        return ""
    tags = sorted(judges.keys())
    all_dims = sorted({d for j in judges.values() for d in j.keys()})
    rows, current_section = [], None
    section_scores = {t: [] for t in tags}
    overall_scores = {t: [] for t in tags}

    def flush():
        if current_section is None or not any(section_scores.values()):
            return
        cells = "".join(_avg_td(section_scores[t]) for t in tags)
        title = current_section.replace("-", " ").title()
        rows.append(f"<tr class='avgsec'><td>{E(title)} average</td>{cells}</tr>")

    for dim in all_dims:
        section = _section_for_dim(dim)
        if section != current_section:
            flush()
            current_section = section
            section_scores = {t: [] for t in tags}
        cells = []
        for t in tags:
            avg = _dimension_avg_score(judges[t].get(dim))
            if avg is not None:
                overall_scores[t].append(avg)
                section_scores[t].append(avg)
            cells.append(f"<td>{avg:.2f}</td>" if avg is not None else "<td>–</td>")
        rows.append(f"<tr><td>{E(dim)}</td>{''.join(cells)}</tr>")
    flush()
    overall_cells = "".join(_avg_td(overall_scores[t]) for t in tags)
    rows.append(f"<tr class='avgall'><td>Overall average</td>{overall_cells}</tr>")
    head = "".join(f"<th>{E(t)}</th>" for t in tags)
    return f"""<section class="card avgcard">
  <h3>Average scores — LLM judge</h3>
  <div class="tblwrap"><table class="avgtable"><thead><tr><th>Dimension</th>{head}</tr></thead>
  <tbody>{"".join(rows)}</tbody></table></div>
  <p class="muted tiny">One column per judge model/run found in this course directory ({E(", ".join(tags))}) — context, not a substitute for a human score.</p>
</section>"""

def _checklist_compare_table(dim, tag_results, tags):
    """Rows = checklist items, columns = judges -- so item 2's cells sit at the same
    height for every judge, however long any one judge's evidence text runs. A plain
    column-per-judge layout (each judge's answers flowing independently down the
    page) drifts out of row-for-row alignment the moment two judges write a
    different number of lines for the same item; a <table> can't drift, since every
    row's cells share that row's height by construction."""
    present = [t for t in tags if t in tag_results]
    items = DIMS.get(dim, {}).get("checklist") or []
    if not items:
        # No yaml on hand -- fall back to the union of ids any judge answered, in
        # first-seen order, so the table still has rows to key on.
        seen, items = set(), []
        for t in present:
            for a in tag_results[t].get("answers") or []:
                iid = _norm_checklist_id(a.get("id"))
                if iid and iid not in seen:
                    seen.add(iid); items.append({"id": iid})
    head = "".join(f"<th>{E(t)}</th>" for t in present)
    stat_cells = "".join(
        f"<td>{E(tag_results[t]['error'])}</td>" if tag_results[t].get("error")
        else f"<td>{E(_checklist_stat_bits(tag_results[t]))}</td>"
        for t in present)
    rows = [f"<tr class='jstatrow'><td>Result</td>{stat_cells}</tr>"]
    for it in items:
        iid = it.get("id", "")
        crit = "<span class='jcrit'>critical</span>" if it.get("critical") else ""
        qtext = f"<span class='jq'>{inline(it.get('question',''))}</span>" if it.get("question") else ""
        cells = []
        for t in present:
            entry = tag_results[t]
            if entry.get("error"):
                cells.append("<td class='jans none'>—</td>")
                continue
            by_id = {_norm_checklist_id(a.get("id")): a for a in (entry.get("answers") or [])}
            a = by_id.get(_norm_checklist_id(iid))
            if a is None:
                cells.append("<td class='jans none'><span class='jmark'>?</span>"
                              "<div class='jev empty'>no answer</div></td>")
            else:
                ok = a.get("answer") == "pass"
                cells.append(f"<td class='jans {'ok' if ok else 'bad'}'>"
                             f"<span class='jmark'>{'PASS' if ok else 'FAIL'}</span>"
                             f"<div class='jev'>{inline(a.get('evidence',''))}</div></td>")
        rows.append(f"<tr><td class='jqcell'><span class='jid'>[{E(iid)}]</span>{crit}{qtext}</td>{''.join(cells)}</tr>")
    return (f"<div class='tblwrap'><table class='jcomparetable'><thead><tr><th>Item</th>{head}</tr></thead>"
            f"<tbody>{''.join(rows)}</tbody></table></div>")

def _verdict_compare_table(dim, tag_results, tags):
    """Same row-per-question idea as _checklist_compare_table(), reduced to the two
    rows a verdict dimension actually has: Score and Reason."""
    present = [t for t in tags if t in tag_results]
    head = "".join(f"<th>{E(t)}</th>" for t in present)
    score_cells, reason_cells = [], []
    for t in present:
        entry = tag_results[t]
        if entry.get("error"):
            score_cells.append("<td class='jans none'>error</td>")
            reason_cells.append(f"<td>{E(entry['error'])}</td>")
            continue
        badge = {0: "Fail", 0.5: "Partial", 1: "Pass"}.get(entry.get("score"), "unscored")
        score_cells.append(f"<td>{E(badge)}</td>")
        reason_cells.append(f"<td>{md(entry.get('reason',''))}</td>")
    return (f"<div class='tblwrap'><table class='jcomparetable'><thead><tr><th></th>{head}</tr></thead>"
            f"<tbody><tr><td>Score</td>{''.join(score_cells)}</tr>"
            f"<tr><td>Reason</td>{''.join(reason_cells)}</tr></tbody></table></div>")

def dim_score_section(dim, judges, tags):
    """One dimension's card in the Scores tab: description, then every judge's read
    laid out as a comparison table (sub-grouped by module for a per_module
    dimension) -- one row per checklist item (or Score/Reason for a verdict
    dimension), one column per judge, so the same row is directly comparable across
    judges instead of independently flowing columns drifting out of alignment."""
    spec = DIMS.get(dim, {})
    lead, _ = _bullets(spec.get("description_en"))
    sees = _judge_sees(spec)
    by_module = {}
    for tag in tags:
        entry = judges.get(tag, {}).get(dim)
        if not isinstance(entry, dict):
            continue
        if _is_per_module_container(spec, entry):
            for m, r in entry.items():
                if isinstance(r, dict):
                    by_module.setdefault(_canon_module_key(m), {})[tag] = r
        else:
            by_module.setdefault(None, {})[tag] = entry
    if not by_module:
        return ""

    def compare_row(tag_results):
        checklist = any("answers" in tag_results[t] for t in tags if t in tag_results)
        return (_checklist_compare_table if checklist else _verdict_compare_table)(dim, tag_results, tags)

    if None in by_module:
        body = compare_row(by_module[None])
    else:
        body = "".join(
            f"<div class='jmodgroup'><div class='jmodname'>{E(short(m))}</div>{compare_row(by_module[m])}</div>"
            for m in sorted(by_module))
    return f"""<section class="score">
  <header class="scoreh"><span class="sdim">{E(dim)}</span></header>
  {f"<p class='sdesc'>{E(lead)}</p>" if lead else ""}
  {f"<div class='ssees'>{E(sees)}</div>" if sees else ""}
  {body}
</section>"""

def panel_scores():
    """Read-only judge-comparison tab (plain portal only): every dimension found
    across every discovered judge run, grouped into the same slots the content tabs
    use (SLOT_LABEL order), with the multi-judge average table up top."""
    judges = JUDGES
    if not judges:
        return "<p class='muted'>No evaluation-all--&lt;tag&gt;.json (or evaluation-all.json) judge results found in this course directory.</p>"
    tags = sorted(judges.keys())
    all_dims = sorted({d for j in judges.values() for d in j.keys()})
    slot_order = list(DIM_SLOT.keys())
    by_slot = {}
    for d in all_dims:
        by_slot.setdefault(DIM_SLOT.get(d, "_other"), []).append(d)
    for dims in by_slot.values():
        dims.sort(key=lambda d: (slot_order.index(d) if d in slot_order else len(slot_order), d))
    blocks = [render_judges_average_table(judges)]
    for slot in list(SLOT_LABEL) + ["_other"]:
        cards = [c for c in (dim_score_section(d, judges, tags) for d in by_slot.get(slot, [])) if c]
        if not cards:
            continue
        label = SLOT_LABEL.get(slot, "Other dimensions")
        blocks.append(f"<div class='scoreblock'><div class='sblabel'>{E(label)}</div>{''.join(cards)}</div>")
    return "".join(blocks)

def panel_submit():
    """Package-level dimensions can only be judged after every other tab has been read,
    so they live last — together with progress and export."""
    # Derived from SLOT_LABEL rather than a hand-listed tuple: a renamed slot used to leave its
    # dimensions looking unplaced and render them twice — once in place, once here.
    orphans = [d for d in DIMS if DIM_SLOT.get(d) not in SLOT_LABEL]
    orphan_html = ("<div class='scoreblock'><div class='sblabel'>Unplaced dimensions — "
                   "not in the placement map, shown here so nothing is lost</div>"
                   + "".join(score_card(d) for d in orphans) + "</div>") if orphans else ""
    n_course = len([d for d in DIMS if DIM_SLOT.get(d) != "materials"
                    and DIM_SLOT.get(d) not in ("materials","quiz")])
    main = f"""<div class='subhead'>
  <p class='lede'>Package-level dimensions read the whole course at once. Score them after the
  other tabs, then export.</p></div>
{score_block("package")}
{orphan_html}
<section class="card exportcard">
  <h3>Export</h3>
  <div class="frow"><span class="fk">Rater</span>
    <span class="fv"><input id="rater" class="txt" placeholder="your name or initials"></span></div>
  {f'<div class="frow"><span class="fk">Course</span><span class="fv">{E(args.label)}</span></div>' if args.label else ''}
  <div id="progress" class="progress"></div>
  <div id="missing" class="missing"></div>
  <div class="exbtns">
    <button type="button" id="export" class="primary">Export scores (JSON)</button>
    <button type="button" id="reset" class="ghost">Clear all scores</button>
  </div>
  <p class="muted tiny">Scores save in this browser as you go. Unscored dimensions are left out
  of the export rather than written as zero.</p>
</section>"""
    return main

TABS = [("input","Input",panel_input()),("outline","Outline",panel_outline()),
        ("research","Research",panel_research()),("materials","Materials",panel_materials),
        ("quiz","Quiz",panel_quiz)]
if args.collect:
    TABS.append(("submit","Score &amp; export",panel_submit()))
else:
    TABS.append(("scores","Scores",panel_scores()))
nav  = "".join(f"<button class='tbtn {k}{' on' if i==0 else ''}' data-tab='{k}'>{l}</button>" for i,(k,l,_) in enumerate(TABS))
panes= "".join(f"<div class='pane{' on' if i==0 else ''}' id='{k}'>{c}</div>" for i,(k,_,c) in enumerate(TABS))

SCORE_CSS = """
/* ---------- collector layout: full width, sticky tabs, content left / scores right ---------- */
body.collect .wrap{max-width:none;padding:0 30px 90px}
body.collect .top{padding:14px 0 10px}
body.collect .title{font-size:19px}
body.collect .crumb{font-size:11px}
body.collect .tabs{position:sticky;top:0;z-index:40;background:var(--bg);
padding:8px 0 9px;margin:0 0 20px;border-bottom:1px solid var(--line)}
body.collect .pane{padding-top:2px}
/* the read-only portal caps #outline/#research/#quiz at a reading measure with an id
   selector; the two panes that carry a score rail need the full width back, and only a
   selector at least as specific can take it. Research keeps its measure — nothing is
   scored there, so it stays comfortable to read. */
body.collect #outline, body.collect #quiz{max-width:none}
/* the read-only portal caps panes at a reading measure; the collector needs the width for
   the score rail, so the measure is re-applied to the content column instead */
body.collect .srow .scontent{max-width:none}
body.collect .srow .scontent .card,
body.collect .srow .scontent .subhead{max-width:none}

.srow{display:grid;grid-template-columns:minmax(0,1fr) var(--scorew,530px);
gap:26px;align-items:start;margin-bottom:34px}
.srow .scontent{min-width:0}
.srow .sscores{min-width:0}
.srow + .srow{padding-top:26px;border-top:1px solid var(--line)}
.sscores .scoreblock{margin:0}

/* Outline, Materials and Quiz are long reads — the score/judge rail stays put so a
   note (or the judge's read) is there without scrolling back to find it. Applies in
   both modes: --collect's rater rail and the plain portal's judge rail both use
   .sscores (see srow()/judge_row()). The rail scrolls inside itself when its own
   cards outgrow the viewport. */
#outline .sscores,#materials .sscores,#quiz .sscores{position:sticky;top:var(--railtop,58px);
max-height:calc(100vh - var(--railtop,58px) - 16px);overflow-y:auto;
overscroll-behavior:contain;padding-right:5px}
#outline .sscores::-webkit-scrollbar,#materials .sscores::-webkit-scrollbar,
#quiz .sscores::-webkit-scrollbar{width:9px}
#outline .sscores::-webkit-scrollbar-thumb,#materials .sscores::-webkit-scrollbar-thumb,
#quiz .sscores::-webkit-scrollbar-thumb{background:#d1d5db;border-radius:99px}
@media (max-width:1180px){.srow{grid-template-columns:1fr}
 .srow .sscores{margin-top:6px}}

.sscores .score{padding:14px 16px 16px}
.sscores .sdesc{font-size:12.8px}
.sscores .clbtns .ib{padding:5px 13px;font-size:11.8px}

/* ---------- scoring (collector mode) ---------- */
/* Fixed to the viewport (not the header it visually sits near) so the scorer's progress stays
   visible top-right no matter which tab they're on or how far they've scrolled -- the whole
   point is to answer "how much is left" without hunting for the Score & export tab's own bar. */
.headctl{position:fixed;top:14px;right:18px;z-index:60;display:flex;align-items:center;gap:9px;
background:var(--card);border:1px solid var(--line);border-radius:99px;padding:7px 14px 7px 7px;
box-shadow:0 2px 12px rgba(16,24,40,.12);cursor:pointer}
.headctl:hover{border-color:var(--score)}
.headctl.done{border-color:#a7f3d0;background:#f0fdf4}
.hprog{font-size:12.5px;font-weight:700;color:var(--ink);font-variant-numeric:tabular-nums;white-space:nowrap}
.headctl.done .hprog{color:#047857}
.hpbar{width:64px;height:6px;background:var(--soft);border-radius:99px;overflow:hidden}
.hpfill{height:100%;width:0;background:#059669;border-radius:99px;transition:width .2s}
@media(max-width:560px){.headctl{top:8px;right:8px;padding:6px 11px 6px 6px}.hpbar{width:40px}}
.scoreblock{margin:22px 0 8px;padding:16px 18px 18px;background:#eef2ff;border:1px solid #c7d2fe;
border-radius:14px}
.sblabel{font-size:11px;font-weight:800;letter-spacing:.09em;text-transform:uppercase;
color:#4338ca;margin-bottom:12px}
.score{background:var(--card);border:1px solid var(--line);border-radius:11px;
padding:13px 15px 15px;margin-bottom:11px}
.score.done{border-color:#a7f3d0;background:#f7fffb}
.scoreh{display:flex;align-items:center;gap:9px;margin-bottom:7px}
.sdim{font:700 12.5px ui-monospace,SFMono-Regular,Menlo,monospace;color:var(--ink)}
.smod{font-size:11px;color:var(--mut);background:var(--soft);border:1px solid var(--line);
padding:1px 7px;border-radius:99px}
.sstate{margin-left:auto;font-size:11px;font-weight:700;color:var(--mut);
background:var(--soft);padding:2px 9px;border-radius:99px;font-variant-numeric:tabular-nums}
.score.done .sstate{background:#d1fae5;color:#047857}
.sdesc{font-size:13.6px;color:#374151;margin:0 0 8px;line-height:1.5}
.ssees{font-size:11.5px;color:var(--mut);background:var(--soft);border-radius:6px;
padding:5px 9px;margin-bottom:9px;font-style:italic}
/* Scores tab: judges compared column-by-column in a real <table>, one row per
   checklist item (or Score/Reason for a verdict dimension) -- a table row's cells
   share that row's height by construction, so two judges' answers to the same item
   always sit on the same line regardless of how long either one's evidence runs. */
.jcomparetable{table-layout:fixed}
.jcomparetable th,.jcomparetable td{vertical-align:top}
.jcomparetable th:first-child,.jcomparetable td.jqcell{width:220px}
.jcomparetable td.jqcell{background:var(--soft);font-size:12.5px}
.jcomparetable tr.jstatrow td{background:var(--soft);font-size:11.5px;color:var(--mut);font-style:italic}
/* .jans/.jmark/.jev are shared with the single-judge <li> list (see .jans-list) --
   that one lays a row out with flex, which is wrong for a table cell twice over:
   visually (badge should sit above the evidence, not beside it) and structurally
   (display:flex on a <td> strips its table-cell-ness, so the browser stops giving
   it side-by-side layout within the row -- every judge's cell in that row collapses
   to the same x-position and stacks vertically instead, exactly the "opus's answer
   landed under gpt's column" bug this was meant to fix). table-cell is <td>'s own
   default and already stacks block children (the badge span, then the evidence
   div) top-to-bottom on its own, so restore that instead of overriding to block. */
.jcomparetable td.jans{display:table-cell;font-size:12px}
.jcomparetable td.jans .jev{margin-top:4px}
.jcomparetable td.jans.ok{background:#f0fdf4}
.jcomparetable td.jans.bad{background:#fef2f2}
.jcomparetable td.jans.none{color:var(--mut)}
.jmodgroup{margin:0 0 16px}
.jmodgroup:last-child{margin-bottom:0}
.jmodname{display:inline-block;font:700 11px ui-monospace,Menlo,monospace;color:var(--mut);
background:var(--soft);border:1px solid var(--line);border-radius:99px;padding:2px 10px;margin-bottom:8px}
/* Outline/Materials/Quiz rail: one judge's read at a time, flipped everywhere at once
   by the header switcher below -- see the plain-portal-only JS block. */
.jpanel[hidden]{display:none}
.jswitch{display:flex;align-items:center;gap:7px;flex-wrap:wrap;margin:0 0 16px}
.jswitch-label{font-size:11px;font-weight:800;letter-spacing:.06em;text-transform:uppercase;color:var(--mut)}
.jswbtn{font:600 12px inherit;border:1.5px solid var(--line);background:var(--card);color:var(--mut);
border-radius:99px;padding:4px 13px;cursor:pointer}
.jswbtn:hover{border-color:var(--score)}
.jswbtn.on{background:var(--score);border-color:var(--score);color:#fff}
.jstat{font-size:12px;color:#374151;margin-bottom:6px}
.jans-list{list-style:none;margin:0;padding:0;display:flex;flex-direction:column;gap:4px}
.jans{display:flex;gap:7px;align-items:baseline;font-size:12px;flex-wrap:wrap}
.jmark{flex:0 0 auto;font:700 10px ui-monospace,Menlo,monospace;padding:1px 6px;border-radius:5px}
.jans.ok .jmark{background:#d1fae5;color:#047857}
.jans.bad .jmark{background:#fee2e2;color:#b91c1c}
.jid{flex:0 0 auto;font:700 11px ui-monospace,Menlo,monospace;color:#6b7280}
.jq{flex:1 1 100%;color:#1f2937;font-weight:500}
.jcrit{flex:0 0 auto;font-size:10px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;
color:#92400e;background:#fef3c7;border-radius:99px;padding:1px 7px}
.jev.empty{font-style:italic;color:var(--mut)}
.jans.none .jmark{background:var(--soft);color:var(--mut)}
.jev{color:#374151}
.jerr{font-size:12px;color:#b91c1c}
.jreason{font-size:12.5px;color:#374151}
.jreason p{margin:0 0 6px}
.cqtext{color:#374151}
/* --judge-collect: every judge's read of one checklist row, stacked right beside the rater's own
   Pass/Not pass buttons for that same question (see _judge_item_html()), each box carrying its
   provider/model tag. Reuses .jmark/.jev from the plain portal's inline judge rail above for a
   consistent look. */
.cljudge{margin:2px 0 8px;display:flex;flex-direction:column;gap:5px}
.cljudge .jpanel{display:flex;gap:7px;align-items:baseline;flex-wrap:wrap;font-size:12px;
padding:6px 10px;border-radius:8px;background:var(--soft)}
.jtag{flex:0 0 auto;font:700 10px ui-monospace,Menlo,monospace;color:#4338ca;background:#eef2ff;
border:1px solid #c7d2fe;border-radius:99px;padding:1px 8px}
.cljudge .jpanel.ok{background:#f0fdf4}
.cljudge .jpanel.ok .jmark{background:#d1fae5;color:#047857}
.cljudge .jpanel.bad{background:#fef2f2}
.cljudge .jpanel.bad .jmark{background:#fee2e2;color:#b91c1c}
.cljudge .jpanel.none{color:var(--mut)}
.cljudge .jpanel.none .jmark{background:var(--card);color:var(--mut)}
/* Per-checklist-item scoring rows -- the rater's own pass / not-pass answer to the
   exact same question the judge answered, one row per id. */
.cl-score-list{display:flex;flex-direction:column;gap:6px;margin-bottom:9px}
.clrow{border:1px solid var(--line);border-radius:8px;padding:8px 10px;background:var(--card);
transition:border-color .15s ease,background .15s ease}
.clrow.done{border-color:#a7f3d0;background:#f7fffb}
.clq{display:flex;gap:7px;align-items:baseline;flex-wrap:wrap;font-size:12.4px;margin-bottom:6px}
.clbtns{display:flex;gap:6px}
.ib{border:1.5px solid var(--line);background:var(--card);border-radius:7px;padding:4px 13px;
font-size:12px;font-weight:700;color:var(--mut);cursor:pointer}
.ib:hover{border-color:var(--mut)}
.ib.pass.on{background:#ecfdf5;border-color:#059669;color:#047857}
.ib.notpass.on{background:#fef2f2;border-color:#dc2626;color:#b91c1c}
.ibclear{border:0;background:none;color:var(--mut);font-size:11px;cursor:pointer;margin-left:2px}
/* Comment box. Auto-grows with the text (see growTA in the script) — a rater mid-thought
   should never be typing into a scroller. overflow:hidden is what removes the scrollbar;
   the JS keeps the height equal to the content. */
.sreason{width:100%;min-height:96px;border:1px solid var(--line);border-radius:11px;
padding:12px 14px;font:13.6px/1.65 inherit;color:var(--ink);background:var(--soft);
resize:vertical;overflow:hidden;display:block;
transition:border-color .15s ease,box-shadow .15s ease,background .15s ease}
.sreason::placeholder{color:#9aa3af}
.sreason:hover{border-color:#cbd2dc}
.sreason:focus{outline:none;background:var(--card);border-color:#8b93f8;
box-shadow:0 0 0 3px rgba(139,147,248,.18)}
.score.done .sreason{background:var(--card)}
/* On the final tab the package cards and the export card are one column of the same width —
   a rail-width score box floating beside a wider export card reads as two unrelated things. */
#submit{--submitw:760px}
#submit .subhead,#submit .scoreblock,.exportcard{max-width:var(--submitw,760px)}
.avgcard .avgtable{margin-top:2px}
.avgtable{border-collapse:collapse;width:100%;font-size:12.5px}
.avgtable th,.avgtable td{border:1px solid var(--line);padding:6px 9px;text-align:left}
.avgtable th{background:var(--soft);font-weight:650;font-size:11.5px}
.avgtable td:last-child,.avgtable th:last-child{text-align:right;font-variant-numeric:tabular-nums;white-space:nowrap}
.avgtable tbody tr:nth-child(even){background:#fcfcfd}
.avgtable tr.avgsec td{background:var(--soft);font-weight:700}
.avgtable tr.avgall td{background:color-mix(in srgb,var(--acc) 12%,#fff);font-weight:700;color:var(--acc)}
.txt{border:1px solid var(--line);border-radius:7px;padding:6px 10px;font:13px inherit;width:240px}
.progress{margin:14px 0 6px;font-size:14px;font-weight:700}
.progress .bar{height:9px;background:var(--soft);border-radius:99px;overflow:hidden;margin-top:7px}
.progress .fill{height:100%;background:#059669;border-radius:99px;transition:width .2s}
.missing{font-size:12.4px;color:var(--mut);margin-bottom:12px;line-height:1.7}
.missing a{color:var(--acc);cursor:pointer;text-decoration:underline}
.exbtns{display:flex;gap:9px;margin-top:6px}
.primary{background:var(--ink);color:#fff;border:0;border-radius:8px;padding:10px 22px;
font-size:13.5px;font-weight:700;cursor:pointer}
.ghost{background:none;border:1px solid var(--line);border-radius:8px;padding:10px 16px;
font-size:13px;color:var(--mut);cursor:pointer}
.tiny{font-size:11.5px}
.lede{font-size:14px;color:var(--mut);margin:0 0 4px}
"""

CSS = """
*{box-sizing:border-box}
:root{--bg:#f5f6f8;--card:#fff;--ink:#141821;--mut:#6b7280;--line:#e5e7eb;--soft:#f9fafb;
--in:#4f46e5;--out:#0d9488;--res:#c2620a;--mat:#7c3aed;--quiz:#e11d48;--score:#2563eb;--acc:var(--in)}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,"Helvetica Neue",sans-serif}
.wrap{max-width:1360px;margin:0 auto;padding:0 22px 90px}
header.top{padding:26px 0 0}
h1.title{font-size:23px;margin:0 0 3px;letter-spacing:-.02em;font-weight:700}
.crumb{color:var(--mut);font-size:12.5px;font-family:ui-monospace,Menlo,monospace;margin-bottom:18px;word-break:break-all}
nav.tabs{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin-bottom:24px}
.tbtn{font:600 14px/1 inherit;color:var(--mut);background:none;border:none;border-bottom:2.5px solid transparent;
padding:11px 16px;margin-bottom:-1px;cursor:pointer;border-radius:8px 8px 0 0}
.tbtn:hover{background:var(--soft);color:var(--ink)}
.tbtn.on{background:var(--card)}
.tbtn.input.on{color:var(--in);border-bottom-color:var(--in)}
.tbtn.outline.on{color:var(--out);border-bottom-color:var(--out)}
.tbtn.research.on{color:var(--res);border-bottom-color:var(--res)}
.tbtn.materials.on{color:var(--mat);border-bottom-color:var(--mat)}
.tbtn.quiz.on{color:var(--quiz);border-bottom-color:var(--quiz)}
.tbtn.scores.on{color:var(--score);border-bottom-color:var(--score)}
.pane{display:none}.pane.on{display:block}
#input{--acc:var(--in)}#outline{--acc:var(--out)}#research{--acc:var(--res)}
#materials{--acc:var(--mat)}#quiz{--acc:var(--quiz)}#scores{--acc:var(--score)}
/* comfortable reading measure — prose-heavy tabs only; Input keeps its 2-col grid,
   Materials keeps the full width its side-by-side slide/script layout needs */
#outline,#research,#quiz,#scores{max-width:860px;margin-left:auto;margin-right:auto}
/* ...except when a judge-card rail (.srow, plain portal) is actually present next to
   the content -- the rail needs the width back, same as --collect's own override
   further down does for its rater score rail. Quiz's .srow sits inside a .subpane
   (one per module), not as a direct child, so this has to match at any depth. */
#outline:has(.srow),#quiz:has(.srow){max-width:none;margin-left:0;margin-right:0}
.pathnote{font:11.5px/1.5 ui-monospace,Menlo,monospace;color:var(--mut);word-break:break-all;margin:0 0 14px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin-bottom:16px;
box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card h3{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--acc);margin:0 0 14px;font-weight:700}
.grid2{display:grid;grid-template-columns:1fr 1fr;gap:16px;align-items:start}
.grid2 .card{margin-bottom:0}
.frow{display:grid;grid-template-columns:170px 1fr;gap:14px;padding:9px 0;border-top:1px solid var(--line)}
.frow:first-of-type{border-top:none;padding-top:0}
.frow.solo{grid-template-columns:1fr}
.fk{font-size:12px;color:var(--mut);font-weight:600;text-transform:capitalize}
.fv{font-size:14px}
.null{font-size:12px;color:#9aa1ac;background:var(--soft);border:1px dashed var(--line);border-radius:6px;padding:1px 8px}
ol.goals{margin:0;padding-left:18px}ol.goals li{margin:0 0 7px}
.hero{background:linear-gradient(180deg,#fff,var(--soft));border:1px solid var(--line);border-left:4px solid var(--acc);
border-radius:14px;padding:20px 22px;margin-bottom:16px}
.hero h2{margin:0 0 4px;font-size:19px;letter-spacing:-.01em}
.heromet{color:var(--mut);font-size:12.5px}
.prose p{margin:0 0 10px}.prose p:last-child{margin-bottom:0}
ol.objs{list-style:none;margin:0;padding:0}
ol.objs li{display:flex;gap:12px;padding:11px 0;border-top:1px solid var(--line)}
ol.objs li:first-child{border-top:none;padding-top:0}
.onum{flex:0 0 24px;height:24px;border-radius:7px;background:var(--acc);color:#fff;font-size:12px;font-weight:700;
display:grid;place-items:center}
.modh{display:flex;align-items:center;gap:12px;flex-wrap:wrap;margin:-20px -22px 14px;padding:14px 22px;
border-bottom:1px solid var(--line);background:var(--soft);border-radius:14px 14px 0 0}
.modh h3{margin:0;flex:1;font-size:15px;text-transform:none;letter-spacing:0;color:var(--ink);font-weight:650}
.dur{font:600 12px ui-monospace,Menlo,monospace;color:var(--acc);background:color-mix(in srgb,var(--acc) 10%,#fff);
border:1px solid color-mix(in srgb,var(--acc) 25%,#fff);border-radius:99px;padding:3px 10px;white-space:nowrap}
.modjumps{display:flex;gap:6px;flex-wrap:wrap}
.modjump{font:600 11.5px inherit;color:var(--acc);background:var(--card);border:1px solid var(--line);
border-radius:99px;padding:5px 12px;cursor:pointer;white-space:nowrap}
.modjump:hover{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 8%,#fff)}
.moddesc{color:#3d4552;font-size:14px;margin-bottom:14px}
ul.topics{list-style:none;margin:0;padding:0}
li.topic{border:1px solid var(--line);border-radius:10px;margin-bottom:9px;overflow:hidden}
.topich{display:flex;align-items:center;gap:10px;padding:10px 13px;background:var(--soft);flex-wrap:wrap}
.tname{font-weight:600;font-size:14px;flex:1}
.tdur{font:600 11.5px ui-monospace,Menlo,monospace;color:var(--mut)}
.pre{font-size:11px;color:#92400e;background:#fffbeb;border:1px solid #fde68a;border-radius:99px;padding:1px 8px}
ul.els{list-style:none;margin:0;padding:9px 13px}
li.el{display:flex;gap:9px;padding:4px 0;font-size:13.5px;align-items:baseline}
.eltype{flex:0 0 auto;font-size:10.5px;font-weight:700;text-transform:uppercase;letter-spacing:.04em;
border-radius:5px;padding:2px 7px}
.concept{background:#eef2ff;color:#4338ca}.fact{background:#ecfdf5;color:#047857}
.principle{background:#f5f3ff;color:#6d28d9}.procedure{background:#fff7ed;color:#c2410c}
.activity{background:#fdf2f8;color:#be185d}.process{background:#f0f9ff;color:#0369a1}.rule{background:#f8fafc;color:#475569}
.eltext{color:#3d4552}
.reshead{font-size:11px;text-transform:uppercase;letter-spacing:.08em;color:var(--mut);font-weight:700;margin:18px 0 10px}
.src{border:1px solid var(--line);border-radius:11px;padding:13px 15px;margin-bottom:9px;background:var(--soft)}
.src.ref{background:#f0fdfa;border-color:#99f6e4}
.srch{display:flex;gap:10px;align-items:flex-start}
.srch h4{margin:0;font-size:14px;flex:1;font-weight:650}
.tier{font-size:10.5px;font-weight:700;border-radius:99px;padding:2px 8px;white-space:nowrap}
.t1{background:#dcfce7;color:#15803d}.t2{background:#dbeafe;color:#1d4ed8}.t3{background:#fef3c7;color:#a16207}
.srcmeta{display:flex;gap:7px;align-items:center;margin:7px 0;flex-wrap:wrap}
.chip{font-size:11px;background:#eef2f7;color:#475569;border-radius:99px;padding:2px 9px;font-weight:600}
.by{font-size:12px;color:var(--mut)}
.srclink{display:inline-block;font:11.5px ui-monospace,Menlo,monospace;color:#1d4ed8;word-break:break-all;margin-bottom:6px}
nav.subnav{display:flex;gap:6px;flex-wrap:wrap;margin:0 0 18px}
.sbtn{font:600 12.5px/1 inherit;color:var(--mut);background:var(--card);border:1px solid var(--line);
border-radius:8px;padding:8px 13px;cursor:pointer}
.sbtn:hover{border-color:var(--acc);color:var(--acc)}
.sbtn.on{color:#fff;background:var(--acc);border-color:var(--acc)}
.subpane{display:none}.subpane.on{display:block}
.resstrip{display:flex;gap:8px;align-items:center;flex-wrap:wrap;margin-bottom:12px}
.doc h2{font-size:17px;margin:22px 0 10px;padding-bottom:7px;border-bottom:1px solid var(--line)}
.doc h3{font-size:15px;margin:18px 0 8px}.doc h4,.doc h5{font-size:13.5px;margin:14px 0 6px;color:var(--mut)}
.doc p{margin:0 0 10px}.doc li{margin:3px 0}.doc a{color:#1d4ed8}
.doc code{background:var(--soft);border:1px solid var(--line);padding:1px 5px;border-radius:5px;
font:12.5px ui-monospace,Menlo,monospace}
pre.code{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;overflow-x:auto;
font:12.5px/1.6 ui-monospace,Menlo,monospace;white-space:pre-wrap;word-break:break-word}
.tblwrap{overflow-x:auto;margin:0 0 14px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:650;font-size:12px}
tbody tr:nth-child(even){background:#fcfcfd}
.statbar{display:flex;gap:16px;flex-wrap:wrap;align-items:center;background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:10px 15px;margin-bottom:14px;font-size:12.5px;color:var(--mut)}
.statbar b{color:var(--ink);font-size:14px}
nav.jump{display:flex;flex-wrap:wrap;gap:4px;margin:0 0 16px}
nav.jump a{min-width:27px;text-align:center;padding:3px 6px;font:600 11.5px inherit;text-decoration:none;
color:var(--mut);border:1px solid var(--line);border-radius:6px;background:var(--card)}
nav.jump a:hover{color:#fff;background:var(--acc);border-color:var(--acc)}
.slide,.q{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-bottom:14px;overflow:hidden;
scroll-margin-top:14px;box-shadow:0 1px 2px rgba(16,24,40,.04)}
.sh,.qh{display:flex;align-items:center;gap:11px;padding:11px 15px;border-bottom:1px solid var(--line);
background:color-mix(in srgb,var(--acc) 5%,#fff)}
.num{font-weight:700;color:var(--acc);font-size:12.5px;min-width:25px;border:1.5px solid var(--acc);
border-radius:6px;text-align:center;padding:1px 0}
.sh h4{font-size:14.5px;margin:0;flex:1;font-weight:650}
.stype{font-size:11px;font-weight:600;color:var(--acc);background:color-mix(in srgb,var(--acc) 9%,#fff);
border-radius:99px;padding:2px 9px;white-space:nowrap}
.el{margin:0 0 8px;font-size:13.6px;line-height:1.7;display:flex;gap:9px;align-items:flex-start}
.el:last-child{margin-bottom:0}
.eltag{flex:0 0 auto;font:700 10px ui-monospace,Menlo,monospace;text-transform:uppercase;
letter-spacing:.05em;color:#1e40af;background:#dbeafe;padding:2px 7px;border-radius:5px;
min-width:74px;text-align:center;margin-top:2px}
.eltext{flex:1;white-space:pre-wrap;min-width:0}
table.eltable{border-collapse:collapse;width:100%;font-size:12.5px;white-space:normal;margin-top:2px}
table.eltable th,table.eltable td{border:1px solid var(--line);padding:4px 8px;text-align:left;vertical-align:top}
table.eltable th{background:var(--soft);font-weight:700}
.cols{display:grid;grid-template-columns:1fr 1fr}
.col{padding:14px 16px 17px}
.onslide{border-right:1px solid var(--line)}
.script{background:var(--soft)}
.collabel{font-size:10.5px;text-transform:uppercase;letter-spacing:.07em;color:var(--mut);margin-bottom:11px;font-weight:700}
.beat{margin:0 0 10px;font-size:13.6px;line-height:1.7}.beat:last-child{margin-bottom:0}
.t{font:700 11px ui-monospace,Menlo,monospace;color:#7c2d12;background:#ffedd5;padding:1px 6px;
border-radius:5px;margin-right:5px}
.stem{padding:14px 16px 0;margin:0;font-size:14.5px;font-weight:500}
.opts{list-style:none;margin:11px 0 0;padding:0 16px 15px}
.opt{display:flex;gap:9px;align-items:center;padding:8px 12px;border:1px solid var(--line);border-radius:9px;
margin-bottom:7px;font-size:13.5px;background:#fff}
.obullet{flex:0 0 13px;height:13px;border-radius:99px;border:2px solid var(--line)}
.opt.ok{border-color:#16a34a;background:#f0fdf4}
.opt.ok .obullet{border-color:#16a34a;background:#16a34a;box-shadow:inset 0 0 0 2px #f0fdf4}
.key{margin-left:auto;font-size:10.5px;font-weight:700;color:#fff;background:#16a34a;border-radius:99px;padding:2px 9px}
.muted{color:var(--mut)}
@media(max-width:900px){.cols,.grid2{grid-template-columns:1fr}.onslide{border-right:none;border-bottom:1px solid var(--line)}
.frow{grid-template-columns:1fr;gap:2px}}
"""
SCORE_JS = """const COURSE_SLUG=__SLUG__;

(function(){
 const cards=[...document.querySelectorAll('.score')];
 if(!cards.length) return;
 const KEY='course-review:'+document.title;
 let data={};
 try{data=JSON.parse(localStorage.getItem(KEY)||'{}')}catch(e){data={}}

 function save(){try{localStorage.setItem(KEY,JSON.stringify(data))}catch(e){}}

 // Keep every comment box exactly as tall as its text. Height is reset to auto first so the
 // box can shrink again when text is deleted, not only grow.
 function growTA(ta){
  ta.style.height='auto';
  // box-sizing is border-box here, so height must include the borders that scrollHeight omits —
  // without this the box stays one border short and keeps a 2px inner scrollbar.
  const cs=getComputedStyle(ta);
  const bw=(parseFloat(cs.borderTopWidth)||0)+(parseFloat(cs.borderBottomWidth)||0);
  ta.style.height=(ta.scrollHeight+bw)+'px';
 }

 // A card's checklist item ids, in yaml order -- baked into the DOM at build time
 // (data-items) so the JS never has to re-derive "what does full marks look like"
 // from the yaml itself.
 function itemsOf(card){ try{return JSON.parse(card.dataset.items||'[]')}catch(e){return []} }
 function answeredCount(card){
  const answers=(data[card.dataset.key]||{}).answers||{};
  return itemsOf(card).filter(id=>answers[id]!==undefined).length;
 }
 function isDone(card){
  const items=itemsOf(card);
  return items.length>0 && answeredCount(card)===items.length;
 }

 function paint(card){
  const k=card.dataset.key, rec=data[k]||{}, answers=rec.answers||{};
  card.querySelectorAll('.clrow').forEach(row=>{
   const id=row.dataset.item, v=answers[id];
   row.querySelectorAll('.ib').forEach(b=>b.classList.toggle('on',v!==undefined&&v===b.dataset.v));
   row.classList.toggle('done',v!==undefined);
  });
  card.classList.toggle('done',isDone(card));
  card.querySelector('[data-state]').textContent=answeredCount(card)+' / '+itemsOf(card).length;
  const ta=card.querySelector('.sreason');
  if(document.activeElement!==ta){ ta.value=rec.reason||''; growTA(ta); }
 }

 function progress(){
  const done=cards.filter(isDone).length;
  const pct=Math.round(done/cards.length*100);
  const hp=document.getElementById('hprog');
  if(hp) hp.textContent=done+' / '+cards.length+' scored';
  const hf=document.getElementById('hpfill');
  if(hf) hf.style.width=pct+'%';
  const hc=document.getElementById('headctl');
  if(hc) hc.classList.toggle('done',done===cards.length);
  const p=document.getElementById('progress');
  if(p) p.innerHTML=done+' of '+cards.length+' dimensions scored ('+pct+'%)'+
    '<div class="bar"><div class="fill" style="width:'+pct+'%"></div></div>';
  const m=document.getElementById('missing');
  if(m){
   const miss=cards.filter(c=>!isDone(c));
   m.innerHTML=miss.length? 'Still unscored: '+miss.map(c=>{
     const p=c.dataset.key.split('|');
     return '<a data-goto="'+c.dataset.key.replace(/"/g,'&quot;')+'">'+p[1]+(p[2]?' ('+p[2].split(' - ')[0]+')':'')+'</a>';
   }).join(', ') : 'Every dimension has a score.';
   m.querySelectorAll('a[data-goto]').forEach(a=>a.onclick=()=>{
     const t=cards.find(c=>c.dataset.key===a.dataset.goto); if(!t) return;
     const pane=t.closest('.pane'); const sp=t.closest('.subpane');
     if(pane){
document.querySelectorAll('.tbtn').forEach(x=>x.classList.toggle('on',x.dataset.tab===pane.id));
              document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('on',x===pane));}
     if(sp){const g=sp.id.split('-')[0];
            document.querySelectorAll('.sbtn').forEach(x=>x.classList.toggle('on',x.dataset.sub===sp.id));
            document.querySelectorAll('.subpane').forEach(x=>{if(x.id.startsWith(g+'-'))x.classList.toggle('on',x===sp)});}
     t.scrollIntoView({behavior:'smooth',block:'center'});
   });
  }
 }

 cards.forEach(card=>{
  card.querySelectorAll('.clrow').forEach(row=>{
   const id=row.dataset.item;
   row.querySelectorAll('.ib').forEach(b=>b.onclick=()=>{
    const k=card.dataset.key; data[k]=data[k]||{}; data[k].answers=data[k].answers||{};
    data[k].answers[id]=b.dataset.v; save(); paint(card); progress();
   });
   row.querySelector('.ibclear').onclick=()=>{
    const k=card.dataset.key;
    if(data[k]&&data[k].answers) delete data[k].answers[id];
    save(); paint(card); progress();
   };
  });
  card.querySelector('.sreason').oninput=e=>{
   const k=card.dataset.key; data[k]=data[k]||{};
   data[k].reason=e.target.value; growTA(e.target); save(); progress();
  };
  paint(card);
 });

 const rater=document.getElementById('rater');
 if(rater){ rater.value=data.__rater||''; rater.oninput=e=>{data.__rater=e.target.value;save()}; }

 const hc=document.getElementById('headctl');
 if(hc) hc.onclick=()=>{
  document.querySelectorAll('.tbtn').forEach(x=>x.classList.toggle('on',x.dataset.tab==='submit'));
  document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('on',x.id==='submit'));
  window.scrollTo(0,0);
 };

 // A hidden textarea reports scrollHeight 0, so boxes sized while their tab was closed come
 // out collapsed. Re-measure whenever a tab or sub-tab is revealed.
 const regrow=()=>document.querySelectorAll('.sreason').forEach(growTA);
 document.querySelectorAll('.tbtn,.sbtn').forEach(b=>b.addEventListener('click',()=>setTimeout(regrow,0)));
 window.addEventListener('load',regrow);

 const ex=document.getElementById('export');
 if(ex) ex.onclick=()=>{
  const out={};
  cards.forEach(c=>{
   const rec=data[c.dataset.key];
   const answers=rec&&rec.answers?Object.keys(rec.answers).map(id=>({id,answer:rec.answers[id]})):[];
   // A comment with no answers yet is still the rater's work -- export it. Dropping the
   // whole entry when only `answers` is empty silently discarded every card they
   // commented on but had not yet scored.
   if(!rec||(answers.length===0 && !(rec.reason||'').trim())) return;
   const [scope,dim,mod]=c.dataset.key.split('|');
   // Same {id, answer} shape run_llm_judge.py's checklist answers use, so a rater's
   // export and a judge run can be diffed with scripts/evaluation/reliability/score_agreement.py.
   const entry={answers,reason:rec.reason||''};
   if(scope==='module'){ out[dim]=out[dim]||{}; out[dim][mod]=entry; } else { out[dim]=entry; }
  });
  const name=(data.__rater||'rater').replace(/[^A-Za-z0-9_-]+/g,'-');
  const blob=new Blob([JSON.stringify(out,null,2)],{type:'application/json'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);
  a.download=COURSE_SLUG+'--'+name+'-score.json';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
 };

 const rs=document.getElementById('reset');
 if(rs) rs.onclick=()=>{
  if(!confirm('Clear every score and comment for this course?')) return;
  data={}; save(); cards.forEach(paint); progress();
  if(rater) rater.value='';
 };

 progress();
})();
"""

JS = """
document.querySelectorAll('.tbtn').forEach(b=>b.onclick=()=>{
 document.querySelectorAll('.tbtn').forEach(x=>x.classList.remove('on'));
 document.querySelectorAll('.pane').forEach(x=>x.classList.remove('on'));
 b.classList.add('on');document.getElementById(b.dataset.tab).classList.add('on');window.scrollTo(0,0);});
document.querySelectorAll('.sbtn').forEach(b=>b.onclick=()=>{
 const g=b.dataset.sub.split('-')[0];
 b.parentElement.querySelectorAll('.sbtn').forEach(x=>x.classList.remove('on'));
 document.querySelectorAll('.subpane').forEach(x=>{if(x.id.startsWith(g+'-'))x.classList.remove('on')});
 b.classList.add('on');document.getElementById(b.dataset.sub).classList.add('on');});
// Outline module cards' "View slides/assessment" buttons: switch top-level tab and the
// module's own sub-tab in one click, same mechanics as the .tbtn/.sbtn handlers above.
document.querySelectorAll('.modjump').forEach(b=>b.onclick=()=>{
 const tab=b.dataset.tab, sub=b.dataset.sub, g=sub.split('-')[0];
 document.querySelectorAll('.tbtn').forEach(x=>x.classList.toggle('on',x.dataset.tab===tab));
 document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('on',x.id===tab));
 document.querySelectorAll('.sbtn').forEach(x=>x.classList.toggle('on',x.dataset.sub===sub));
 document.querySelectorAll('.subpane').forEach(x=>{if(x.id.startsWith(g+'-'))x.classList.toggle('on',x.id===sub)});
 window.scrollTo(0,0);});
"""
BODYCLS = ' class="collect"' if args.collect else ""
CRUMB = "" if args.collect else f'<div class="crumb">{E(course_dir)}</div>'
LABEL = args.label or course_dir.name
HEADCTL = ("<div id='headctl' class='headctl' title=\"Jump to Score &amp; export\">"
           "<span id='hprog' class='hprog'></span><div class='hpbar'><div id='hpfill' class='hpfill'></div></div>"
           "</div>") if args.collect else ""

# Judge switcher buttons live inline now (see judge_switch_html(), one per rail,
# next to the result it affects) rather than once globally in the header -- but the
# toggle behavior is still one shared script, since a click on any instance must
# flip every .jpanel on the page (including the ones inside other rails) together.
# len(JUDGES) >= 2 mirrors judge_switch_html()'s own threshold for rendering any
# buttons at all; below that there is nothing on the page for this script to wire up.
JUDGE_SWITCH_JS = """
(function(){
 var panels=[].slice.call(document.querySelectorAll('.jpanel'));
 var btns=[].slice.call(document.querySelectorAll('.jswbtn'));
 if(!panels.length || !btns.length) return;
 function apply(tag){
  panels.forEach(function(p){ p.hidden = p.dataset.judge!==tag; });
  btns.forEach(function(b){ b.classList.toggle('on', b.dataset.judge===tag); });
  try{ localStorage.setItem('course-review:judge', tag) }catch(e){}
 }
 var saved=null; try{ saved=localStorage.getItem('course-review:judge') }catch(e){}
 // Default judge model, when nothing's been picked yet this browser -- __DEFAULT_JUDGE__ (see
 // --judge-model, defaults to 'opus') if it's one of the judges discovered for this course,
 // otherwise whichever sorts first (previous behavior).
 var DEFAULT_JUDGE=__DEFAULT_JUDGE__;
 var hasDefault=btns.some(function(b){return b.dataset.judge===DEFAULT_JUDGE});
 var initial = (saved && btns.some(function(b){return b.dataset.judge===saved})) ? saved
             : (hasDefault ? DEFAULT_JUDGE : btns[0].dataset.judge);
 apply(initial);
 btns.forEach(function(b){ b.onclick=function(){ apply(b.dataset.judge) }; });
})();
""" if len(JUDGES) >= 2 else ""

# --judge-collect lists every judge under each checklist item (see _judge_item_html()) -- no
# in-page switcher, so JUDGE_SWITCH_JS (the plain portal's judge-model toggle script) has
# nothing to wire up there and is left out.
if args.collect:
    PAGE_JS = JS + SCORE_JS
else:
    PAGE_JS = JS + JUDGE_SWITCH_JS

out_path.parent.mkdir(parents=True, exist_ok=True)
out_path.write_text(f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(title)} — Course Review</title><style>{CSS}{SCORE_CSS}</style></head><body{BODYCLS}><div class="wrap">
<header class="top"><h1 class="title">{E(title)}</h1>
{CRUMB}{HEADCTL}</header>
<nav class="tabs">{nav}</nav>{panes}</div><script>{PAGE_JS.replace('__SLUG__', json.dumps(LABEL)).replace('__DEFAULT_JUDGE__', json.dumps(args.judge_model))}</script></body></html>""", encoding="utf-8")
print(f"wrote {out_path} ({out_path.stat().st_size:,} bytes) · modules={len(mods)}")
