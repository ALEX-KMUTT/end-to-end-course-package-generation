#!/usr/bin/env python3
"""Blind preference-ranking dashboard: renders one course's three pipeline outputs
(val, simpleprompt, simpleprompt_json) side by side, labelled only "Sample A / B / C"
in an order shuffled once per build. No directory name, file path, or pipeline name
appears in the page; the real mapping goes to a separate key file (see Output).

Read-only and un-scored: the rater gives a holistic 1st/2nd/3rd preference ranking,
not a checklist. Shares build_portal.py's design theme, duplicated in miniature.

Usage:
  python scripts/report/build_blind_compare.py --repo /path/to/results
  python scripts/report/build_blind_compare.py --repo /path/to/repo --sample <sample>
  python scripts/report/build_blind_compare.py \\
      --dir val=/path/to/val --dir simpleprompt=/path/to/simpleprompt \\
      --dir simpleprompt_json=/path/to/simpleprompt_json -o /path/to/blind-compare.html

Output (per sample):
  <sample_dir>/<filename>                     the blind dashboard -- no pipeline name in it.
  <repo>/.blind-compare-keys/<slug>--<build_id>--*.key.json
                                                the reveal key (Sample A/B/C -> real pipeline).
                                                Keep this yourself. Hand only the .html file to
                                                whoever does the ranking -- if they have
                                                filesystem access to the same repo, the key
                                                sitting in a sibling folder defeats the blind.
"""
import argparse, html, json, re, secrets, sys, time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from _exp_repo import PIPELINES, PIPELINE_LABELS, discover_sample_slugs  # noqa: E402

E = lambda s: html.escape(str(s), quote=False)
A = lambda s: html.escape(str(s), quote=True)

BLIND_LABELS = ["Sample A", "Sample B", "Sample C", "Sample D"]  # room to grow past 3 if ever needed

# ---------------------------------------------------------------------------
# Rendering helpers -- kept in manual sync with build_portal.py's inline()/md()/source_card()/
# render_outline_block()/secs_of()/elbody()/els_of(). Scoring, judge output, and file-path
# notes are dropped entirely: none of that belongs in front of a blind rater.
# ---------------------------------------------------------------------------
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

def tier_badge(t):
    t = str(t).strip()
    cls = {"1": "t1", "2": "t2", "3": "t3"}.get(t, "t2")
    return f"<span class='tier {cls}'>Tier {E(t)}</span>"

def pipe_fields(line):
    d = {}
    for part in line.split(" | "):
        if ":" in part:
            k, v = part.split(":", 1); d[k.strip()] = v.strip()
        elif part.strip(): d[part.strip()] = ""
    return d

def source_card(line, kind="resource"):
    f = pipe_fields(line)
    title = f.pop("Title", "") or f.pop("title", "")
    link = f.pop("Link/Citation", "")
    tier = f.pop("Tier", "")
    typ = f.pop("Type", "")
    src = f.pop("Source/Author", "")
    rows = "".join(f"<div class='frow'><span class='fk'>{E(k)}</span><span class='fv'>{inline(v)}</span></div>"
                   for k, v in f.items() if v)
    linkhtml = (f"<a class='srclink' href='{E(link)}' target='_blank' rel='noopener'>{E(link)}</a>"
                if link.startswith("http") else (f"<span class='fv'>{E(link)}</span>" if link else ""))
    return f"""<article class="src {kind}">
      <header class="srch"><h4>{E(title)}</h4>{tier_badge(tier) if tier else ''}</header>
      <div class="srcmeta">{f"<span class='chip'>{E(typ)}</span>" if typ else ''}{f"<span class='by'>{E(src)}</span>" if src else ''}</div>
      {linkhtml}{rows}</article>"""

ELEM_TYPES = ["concept", "fact", "principle", "procedure", "activity", "process", "rule"]

def render_outline_block(lines):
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

def secs_of(script):
    parts = re.split(r'(\[~[^\]]+\])', str(script or ""))
    beats, cur, total = [], None, 0
    for p in parts:
        if re.match(r'^\[~[^\]]+\]$', p or ""):
            cur = p
            m = re.search(r'(\d+)\s*(s|m)', p, re.I)
            if m: total += int(m.group(1)) * (60 if m.group(2).lower() == "m" else 1)
        elif p and p.strip():
            beats.append((cur, p.strip())); cur = None
    return beats, total

def mmss(sec): return f"{sec//60}:{sec%60:02d}" if sec else ""

ELTAG = re.compile(r"^\[([a-z]+)\]\s*(.*)$")

def elbody(tag, text):
    if tag == "table":
        rows = [[c.strip() for c in ln.split("|")] for ln in str(text).splitlines() if ln.strip()]
        if len(rows) > 1 and len(rows[0]) > 1:
            w = len(rows[0]); fit = lambda r: (r + [""] * w)[:w]
            head = "".join(f"<th>{E(c)}</th>" for c in rows[0])
            body = "".join("<tr>" + "".join(f"<td>{E(c)}</td>" for c in fit(r)) + "</tr>" for r in rows[1:])
            return f"<table class='eltable'><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"
    return E(text)

def els_of(content):
    out = []
    for line in str(content or "").splitlines():
        if not line.strip(): continue
        m = ELTAG.match(line.strip())
        if m: out.append([m.group(1), m.group(2)])
        elif out: out[-1][1] += "\n" + line.rstrip()
        else: out.append(["", line.strip()])
    return out

def sub(group, items, render):
    """Same subnav-of-panes mechanic build_portal.py uses for Research/Materials/Quiz --
    the tab-switching JS (below) is generic enough to be reused verbatim for it."""
    if not items: return "<p class='muted'>No files</p>"
    nav = "".join(f"<button class='sbtn{' on' if i==0 else ''}' data-sub='{group}-{i}'>{E(l)}</button>"
                  for i, (l, _) in enumerate(items))
    panes = "".join(f"<div class='subpane{' on' if i==0 else ''}' id='{group}-{i}'>{render(p)}</div>"
                    for i, (_, p) in enumerate(items))
    return f"<nav class='subnav'>{nav}</nav>{panes}"

# ---------------------------------------------------------------------------
# Per-pipeline parsing -- structured pieces (not one flat HTML blob), so build_blind_compare()
# can interleave module N of every sample into one comparison row instead of one long page per
# sample.
# ---------------------------------------------------------------------------
def parse_course(course_dir):
    f = course_dir / "course_information.md"
    overview_html = "<p class='muted'>Course information not found</p>"
    modules_meta = []
    if f.is_file():
        raw = f.read_text(encoding="utf-8")
        secs, cur, buf = {}, None, []
        for ln in raw.split("\n"):
            m = re.match(r'^##\s+(.+)$', ln)
            if m and not ln.startswith("###"):
                if cur: secs[cur] = buf
                cur, buf = m.group(1).strip(), []
            elif cur is not None: buf.append(ln)
        if cur: secs[cur] = buf

        P = []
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
        overview_html = "".join(P) if P else "<p class='muted'>No overview sections found</p>"

        if "Course Outline" in secs:
            txt = "\n".join(secs["Course Outline"])
            mchunks = re.split(r'(?m)^###\s+', txt)
            for chunk in mchunks[1:]:
                lines = chunk.split("\n")
                mname = lines[0].strip()
                dur = next((re.sub(r'^\*\*Duration:\*\*\s*', '', l).strip() for l in lines if l.startswith("**Duration:")), "")
                desc, ol, res, mode = [], [], [], "desc"
                for l in lines[1:]:
                    if l.startswith("**Duration:"): continue
                    if l.startswith("**Outline:"): mode = "ol"; continue
                    if re.match(r'^####\s', l): mode = "res"; continue
                    (desc if mode == "desc" else ol if mode == "ol" else res).append(l)
                resources = "".join(source_card(r.lstrip("- ").strip()) for r in res if r.strip().startswith("- "))
                modules_meta.append({
                    "name": mname,
                    "dur": dur,
                    "html": (f"<div class='prose moddesc'>{md(chr(10).join(desc))}</div>"
                             f"{render_outline_block([l for l in ol if l.strip()])}"
                             + (f"<div class='reshead'>Module resources</div>{resources}" if resources else "")),
                })

    module_dirs = (sorted([d for d in (course_dir / "modules").iterdir() if d.is_dir()], key=lambda p: p.name)
                   if (course_dir / "modules").is_dir() else [])
    return {"overview_html": overview_html, "modules_meta": modules_meta, "module_dirs": module_dirs}

def render_slide_deck(d):
    f = d / "slide-script.json"
    if not f.is_file():
        return "<p class='muted'>No slide script for this module</p>"
    try:
        slides = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "<p class='muted'>No slide script for this module</p>"
    K = lambda s, pre: next((v for k, v in s.items() if k.startswith(pre)), "")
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
        blocks.append(f"""<section class="slide">
  <header class="sh"><span class="num">{E(s.get('Slide No.', i))}</span>
    <h4>{E(s.get('Slide Title',''))}</h4>
    <span class="stype">{E(st)}</span><span class="dur">{mmss(tot)}</span></header>
  <div class="cols">
    <div class="col onslide"><div class="collabel">On the slide</div>{ch}</div>
    <div class="col script"><div class="collabel">Narration script</div>{bh}</div>
  </div></section>""")
    bar = (f"<div class='statbar'><span><b>{len(slides)}</b> slides</span>"
           f"<span><b>{mmss(grand)}</b> total narration</span></div>")
    return bar + "".join(blocks)

def render_quiz_set(d):
    f = d / "assessment.json"
    if not f.is_file():
        return "<p class='muted'>No assessment for this module</p>"
    try:
        q = json.loads(f.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return "<p class='muted'>No assessment for this module</p>"
    qs = q.get("questions", [])
    types = {}
    for x in qs: types[x.get("type", "?")] = types.get(x.get("type", "?"), 0) + 1
    tb = "".join(f"<span class='chip'>{E(k)} {v}</span>" for k, v in types.items())
    total = sum(x.get("score", 0) or 0 for x in qs)
    bar = (f"<div class='statbar'><span><b>{len(qs)}</b> questions</span>"
           f"<span><b>{total}</b> points</span><span>pass <b>{E(q.get('pass_score',''))}</b></span>{tb}</div>")
    out = [bar]
    for x in qs:
        ans, opts = x.get("answer"), x.get("options")
        pool = opts if opts else ["True", "False"]
        lis = "".join(f"<li class='opt{' ok' if str(o).lower()==str(ans).lower() else ''}'>"
                      f"<span class='obullet'></span><span>{E(o)}</span>"
                      f"{'<span class=key>correct</span>' if str(o).lower()==str(ans).lower() else ''}</li>" for o in pool)
        out.append(f"""<section class="q"><header class="qh"><span class="stype">{E(x.get('type',''))}</span>
    <span class="dur">{E(x.get('score',''))} pt</span></header>
  <p class="stem">{E(x.get('question',''))}</p><ul class="opts">{lis}</ul></section>""")
    return "".join(out)

# ---------------------------------------------------------------------------
# Assembly -- interleaves the blind-labelled columns into comparison rows.
# ---------------------------------------------------------------------------
def col_header(lbl):
    return f"<div class='blindhead'>{E(lbl)}</div>"

def blind_row(n, cols_html):
    cols = "".join(f"<div class='blindcol'>{col_header(lbl)}{body}</div>" for lbl, body in cols_html)
    return f"<div class='blindrow' style='--ncols:{n}'>{cols}</div>"

def outline_tab(parsed, blind_labels, n):
    overview = blind_row(n, [(lbl, parsed[lbl]["overview_html"]) for lbl in blind_labels])
    max_mods = max((len(parsed[l]["modules_meta"]) for l in blind_labels), default=0)
    # Materials/Quiz index their subnav by this same positional module number (see
    # module_indexed_tab()'s "mat-{mi}"/"quiz-{mi}" subpane ids) -- a jump button only renders
    # when that index actually exists over there, so it never points at an empty subpane.
    max_dirs = max((len(parsed[l]["module_dirs"]) for l in blind_labels), default=0)
    sections = []
    for mi in range(max_mods):
        cols = []
        for lbl in blind_labels:
            meta = parsed[lbl]["modules_meta"]
            if mi < len(meta):
                m = meta[mi]
                body = (f"<section class='card mod'><header class='modh'><h3>{E(m['name'])}</h3>"
                        f"<span class='dur'>{E(m['dur'])}</span></header>{m['html']}</section>")
            else:
                body = "<p class='muted'>(no module here)</p>"
            cols.append((lbl, body))
        # One shared pair of jump buttons per module row (not one per column) -- clicking takes
        # you to that module's slide/quiz comparison across all samples at once, same as the row
        # above it, rather than to just one column's content.
        jump = (f"""<div class="modjumps">
            <button type="button" class="modjump" data-tab="materials" data-sub="mat-{mi}">View slides &rarr;</button>
            <button type="button" class="modjump" data-tab="quiz" data-sub="quiz-{mi}">View assessment &rarr;</button>
          </div>""" if mi < max_dirs else "")
        sections.append(f"<div class='modsection'><div class='modsection-title'>"
                         f"<span>Module {mi+1}</span>{jump}</div>{blind_row(n, cols)}</div>")
    return overview + "".join(sections)

def module_indexed_tab(parsed, blind_labels, n, renderer, dirs_key, group):
    max_mods = max((len(parsed[l][dirs_key]) for l in blind_labels), default=0)
    if max_mods == 0:
        return "<p class='muted'>No modules found</p>"
    items = []
    for mi in range(max_mods):
        cols = []
        for lbl in blind_labels:
            dirs = parsed[lbl][dirs_key]
            body = renderer(dirs[mi]) if mi < len(dirs) else "<p class='muted'>(no module here)</p>"
            cols.append((lbl, body))
        items.append((f"Module {mi+1}", blind_row(n, cols)))
    # group must be distinct per tab ("mat"/"quiz") -- sub()'s subpane/button ids are
    # "{group}-{i}", so two tabs sharing one group name would collide on the same DOM ids.
    return sub(group, items, lambda x: x)

def rank_tab(blind_labels):
    rows = "".join(f"""<div class="rankrow" data-sample="{A(lbl)}">
  <span class="rankpos"></span><span class="ranklabel">{E(lbl)}</span>
  <div class="rankbtns"><button type="button" class="rankup" title="Move up">&#9650;</button>
  <button type="button" class="rankdown" title="Move down">&#9660;</button></div>
</div>""" for lbl in blind_labels)
    return f"""<div class="subhead"><p class="lede">Rank these samples from the one you'd ship to the one you'd
send back for another pass. Use the arrows to reorder — top is most preferred.</p></div>
<div id="ranklist" class="ranklist">{rows}</div>
<section class="card exportcard">
  <h3>Export</h3>
  <div class="frow"><span class="fk">Rater</span>
    <span class="fv"><input id="rater" class="txt" placeholder="your name or initials"></span></div>
  <div class="frow"><span class="fk">Notes</span>
    <span class="fv"><textarea id="ranknotes" class="sreason" rows="2" placeholder="Why this order? (optional)"></textarea></span></div>
  <div class="exbtns">
    <button type="button" id="export" class="primary">Export ranking (JSON)</button>
    <button type="button" id="reset" class="ghost">Reset order</button>
  </div>
  <p class="muted tiny">Your ranking is saved in this browser as you go. Nothing here reveals which
  sample came from which pipeline — that mapping stays with whoever built this page.</p>
</section>"""

def build_blind_compare(sources, sample_slug, seed=None):
    """sources: {real_pipeline_name: course_dir}. Returns (html, key_map, build_id). key_map is
    {"Sample A": real_pipeline_name, ...} -- for the key file only, never embedded in the html.
    build_id is a random per-build token embedded in the html, the rater's export, and the key
    file, so a ranking can be matched to the exact key of the build it came from (a rebuild
    reshuffles A/B/C, so the sample slug alone is ambiguous)."""
    import random
    real_names = list(sources.keys())
    n = len(real_names)
    if n < 2:
        raise ValueError("need at least 2 sources to compare")
    shuffled = real_names[:]
    (random.Random(seed) if seed is not None else random.Random()).shuffle(shuffled)
    blind_labels = BLIND_LABELS[:n]
    key_map = dict(zip(blind_labels, shuffled))
    build_id = secrets.token_hex(4)
    parsed = {lbl: parse_course(sources[key_map[lbl]]) for lbl in blind_labels}

    tabs = [
        ("outline", "Outline", outline_tab(parsed, blind_labels, n)),
        ("materials", "Materials", module_indexed_tab(parsed, blind_labels, n, render_slide_deck, "module_dirs", "mat")),
        ("quiz", "Quiz", module_indexed_tab(parsed, blind_labels, n, render_quiz_set, "module_dirs", "quiz")),
        ("rank", "Rank", rank_tab(blind_labels)),
    ]
    nav = "".join(f"<button class='tbtn {k}{' on' if i==0 else ''}' data-tab='{k}'>{l}</button>"
                  for i, (k, l, _) in enumerate(tabs))
    panes = "".join(f"<div class='pane{' on' if i==0 else ''}' id='{k}'>{c}</div>" for i, (k, _, c) in enumerate(tabs))

    blind_note = (f"<div class='blindnote'>Samples are unlabeled and shown in an order chosen at random for this "
                  f"page — {', '.join(E(l) for l in blind_labels)} carry no meaning beyond it, and no meaning "
                  f"across a different blind-compare page.</div>")

    html_doc = f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{E(sample_slug)} — blind comparison</title><style>{CSS}</style></head><body><div class="wrap">
<header class="top"><h1 class="title">{E(sample_slug)}</h1>{blind_note}</header>
<nav class="tabs">{nav}</nav>{panes}</div>
<script>{JS.replace('__SLUG__', json.dumps(sample_slug)).replace('__BUILD__', json.dumps(build_id))}</script></body></html>"""
    return html_doc, key_map, build_id

# ---------------------------------------------------------------------------
# CSS / JS -- same design tokens and tab/subnav mechanics as build_portal.py, plus the
# comparison grid and ranking control this script adds.
# ---------------------------------------------------------------------------
CSS = """
*{box-sizing:border-box}
:root{--bg:#f5f6f8;--card:#fff;--ink:#141821;--mut:#6b7280;--line:#e5e7eb;--soft:#f9fafb;
--out:#0d9488;--mat:#7c3aed;--quiz:#e11d48;--rank:#059669;--acc:var(--out)}
body{margin:0;background:var(--bg);color:var(--ink);
font:15px/1.65 -apple-system,BlinkMacSystemFont,"Segoe UI",Inter,"Helvetica Neue",sans-serif}
.wrap{max-width:1360px;margin:0 auto;padding:0 22px 90px}
header.top{padding:26px 0 0}
h1.title{font-size:23px;margin:0 0 3px;letter-spacing:-.02em;font-weight:700}
.blindnote{font-size:12.5px;color:var(--mut);background:var(--soft);border:1px solid var(--line);
border-radius:8px;padding:8px 12px;margin:8px 0 18px;max-width:760px}
nav.tabs{display:flex;gap:4px;flex-wrap:wrap;border-bottom:1px solid var(--line);margin-bottom:24px}
.tbtn{font:600 14px/1 inherit;color:var(--mut);background:none;border:none;border-bottom:2.5px solid transparent;
padding:11px 16px;margin-bottom:-1px;cursor:pointer;border-radius:8px 8px 0 0}
.tbtn:hover{background:var(--soft);color:var(--ink)}
.tbtn.on{background:var(--card)}
.tbtn.outline.on{color:var(--out);border-bottom-color:var(--out)}
.tbtn.materials.on{color:var(--mat);border-bottom-color:var(--mat)}
.tbtn.quiz.on{color:var(--quiz);border-bottom-color:var(--quiz)}
.tbtn.rank.on{color:var(--rank);border-bottom-color:var(--rank)}
.pane{display:none}.pane.on{display:block}
#outline{--acc:var(--out)}#materials{--acc:var(--mat)}#quiz{--acc:var(--quiz)}#rank{--acc:var(--rank)}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:20px 22px;margin-bottom:16px;
box-shadow:0 1px 2px rgba(16,24,40,.04)}
.card h3{font-size:12px;text-transform:uppercase;letter-spacing:.08em;color:var(--acc);margin:0 0 14px;font-weight:700}
.frow{display:grid;grid-template-columns:120px 1fr;gap:14px;padding:9px 0;border-top:1px solid var(--line)}
.frow:first-of-type{border-top:none;padding-top:0}
.fk{font-size:12px;color:var(--mut);font-weight:600;text-transform:capitalize}
.fv{font-size:14px}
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
.tblwrap{overflow-x:auto;margin:0 0 14px}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{border:1px solid var(--line);padding:8px 10px;text-align:left;vertical-align:top}
th{background:var(--soft);font-weight:650;font-size:12px}
tbody tr:nth-child(even){background:#fcfcfd}
pre.code{background:#0f172a;color:#e2e8f0;border-radius:10px;padding:14px 16px;overflow-x:auto;
font:12.5px/1.6 ui-monospace,Menlo,monospace;white-space:pre-wrap;word-break:break-word}
.statbar{display:flex;gap:16px;flex-wrap:wrap;align-items:center;background:var(--card);border:1px solid var(--line);
border-radius:10px;padding:10px 15px;margin-bottom:14px;font-size:12.5px;color:var(--mut)}
.statbar b{color:var(--ink);font-size:14px}
.slide,.q{background:var(--card);border:1px solid var(--line);border-radius:12px;margin-bottom:14px;overflow:hidden;
box-shadow:0 1px 2px rgba(16,24,40,.04)}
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
/* ---------- comparison grid ---------- */
.blindrow{display:grid;grid-template-columns:repeat(var(--ncols,3),minmax(0,1fr));gap:18px;align-items:start;
margin-bottom:20px}
.blindcol{min-width:0}
.blindhead{font:700 11px ui-monospace,Menlo,monospace;letter-spacing:.04em;text-transform:uppercase;
color:#fff;background:var(--acc);border-radius:8px;padding:6px 12px;margin-bottom:10px;display:inline-block}
.modsection{margin-bottom:28px;padding-top:14px;border-top:1px solid var(--line)}
.modsection:first-of-type{border-top:none;padding-top:0}
.modsection-title{display:flex;align-items:center;gap:14px;flex-wrap:wrap;font-size:12px;font-weight:800;
letter-spacing:.06em;text-transform:uppercase;color:var(--mut);margin-bottom:12px}
.modjumps{display:flex;gap:6px;flex-wrap:wrap;text-transform:none;letter-spacing:normal}
.modjump{font:600 11.5px inherit;color:var(--acc);background:var(--card);border:1px solid var(--line);
border-radius:99px;padding:5px 12px;cursor:pointer;white-space:nowrap}
.modjump:hover{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 8%,#fff)}
@media(max-width:1100px){.blindrow{grid-template-columns:1fr}}
@media(max-width:900px){.cols{grid-template-columns:1fr}.onslide{border-right:none;border-bottom:1px solid var(--line)}
.frow{grid-template-columns:1fr;gap:2px}}
/* ---------- rank tab ---------- */
.subhead{margin-bottom:16px}
.lede{font-size:14px;color:var(--mut);margin:0}
.ranklist{display:flex;flex-direction:column;gap:10px;max-width:640px;margin-bottom:22px}
.rankrow{display:flex;align-items:center;gap:14px;background:var(--card);border:1px solid var(--line);
border-radius:12px;padding:14px 16px;transition:border-color .15s ease}
.rankpos{flex:0 0 auto;min-width:34px;height:34px;border-radius:9px;background:var(--soft);color:var(--acc);
font-weight:800;font-size:13px;display:grid;place-items:center;font-variant-numeric:tabular-nums}
.ranklabel{flex:1;font-weight:700;font-size:14.5px}
.rankbtns{display:flex;flex-direction:column;gap:3px}
.rankup,.rankdown{border:1px solid var(--line);background:var(--card);border-radius:6px;width:26px;height:20px;
font-size:10px;color:var(--mut);cursor:pointer;line-height:1}
.rankup:hover:not(:disabled),.rankdown:hover:not(:disabled){border-color:var(--acc);color:var(--acc)}
.rankup:disabled,.rankdown:disabled{opacity:.3;cursor:default}
.rankrow:first-child{border-color:var(--acc);background:color-mix(in srgb,var(--acc) 5%,#fff)}
.exportcard{max-width:640px}
.txt{border:1px solid var(--line);border-radius:7px;padding:6px 10px;font:13px inherit;width:240px}
.sreason{width:100%;min-height:64px;border:1px solid var(--line);border-radius:11px;padding:12px 14px;
font:13.6px/1.65 inherit;color:var(--ink);background:var(--soft);resize:vertical}
.exbtns{display:flex;gap:9px;margin-top:6px}
.primary{background:var(--ink);color:#fff;border:0;border-radius:8px;padding:10px 22px;
font-size:13.5px;font-weight:700;cursor:pointer}
.ghost{background:none;border:1px solid var(--line);border-radius:8px;padding:10px 16px;
font-size:13px;color:var(--mut);cursor:pointer}
.tiny{font-size:11.5px}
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
// Outline module rows' "View slides/assessment" buttons: switch top-level tab and that
// module's own subnav pick in one click, instead of switching tabs by hand and then hunting
// for the same module index over there.
document.querySelectorAll('.modjump').forEach(b=>b.onclick=()=>{
 const tab=b.dataset.tab, sub=b.dataset.sub, g=sub.split('-')[0];
 document.querySelectorAll('.tbtn').forEach(x=>x.classList.toggle('on',x.dataset.tab===tab));
 document.querySelectorAll('.pane').forEach(x=>x.classList.toggle('on',x.id===tab));
 document.querySelectorAll('.sbtn').forEach(x=>x.classList.toggle('on',x.dataset.sub===sub));
 document.querySelectorAll('.subpane').forEach(x=>{if(x.id.startsWith(g+'-'))x.classList.toggle('on',x.id===sub)});
 window.scrollTo(0,0);});

(function(){
 const SAMPLE_SLUG=__SLUG__;
 const BUILD_ID=__BUILD__;
 const list=document.getElementById('ranklist');
 if(!list) return;
 const rows=[...list.children];
 const initial=rows.map(r=>r.dataset.sample);
 const KEY='blind-compare:'+SAMPLE_SLUG+':'+BUILD_ID;
 let order, meta={};
 try{order=JSON.parse(localStorage.getItem(KEY+':order')||'null')}catch(e){order=null}
 if(!order||order.length!==rows.length) order=initial.slice();
 try{meta=JSON.parse(localStorage.getItem(KEY+':meta')||'{}')}catch(e){meta={}}

 function save(){
  try{
   localStorage.setItem(KEY+':order',JSON.stringify(order));
   localStorage.setItem(KEY+':meta',JSON.stringify(meta));
  }catch(e){}
 }
 function byId(id){ return rows.find(r=>r.dataset.sample===id) }
 function ordinal(i,total){
  if(i===0) return '1st';
  if(i===total-1) return (i+1)+'th';
  return (i+1)+(i===1?'nd':'rd');
 }
 function render(){
  order.forEach((id,i)=>{
   const row=byId(id);
   row.querySelector('.rankpos').textContent=ordinal(i,order.length);
   list.appendChild(row);
  });
  const ups=list.querySelectorAll('.rankup'), downs=list.querySelectorAll('.rankdown');
  ups.forEach((b,i)=>b.disabled=(i===0));
  downs.forEach((b,i)=>b.disabled=(i===order.length-1));
  save();
 }
 function move(id,delta){
  const i=order.indexOf(id), j=i+delta;
  if(j<0||j>=order.length) return;
  [order[i],order[j]]=[order[j],order[i]];
  render();
 }
 rows.forEach(row=>{
  const id=row.dataset.sample;
  row.querySelector('.rankup').onclick=()=>move(id,-1);
  row.querySelector('.rankdown').onclick=()=>move(id,1);
 });
 render();

 const rater=document.getElementById('rater');
 if(rater){ rater.value=meta.rater||''; rater.oninput=e=>{meta.rater=e.target.value; save()}; }
 const notes=document.getElementById('ranknotes');
 if(notes){ notes.value=meta.notes||''; notes.oninput=e=>{meta.notes=e.target.value; save()}; }

 const ex=document.getElementById('export');
 if(ex) ex.onclick=()=>{
  const out={sample:SAMPLE_SLUG, build_id:BUILD_ID, rater:meta.rater||'', notes:meta.notes||'', rank:order,
             exported_at:new Date().toISOString()};
  const name=(meta.rater||'rater').replace(/[^A-Za-z0-9_-]+/g,'-');
  const blob=new Blob([JSON.stringify(out,null,2)],{type:'application/json'});
  const a=document.createElement('a');
  a.href=URL.createObjectURL(blob);
  a.download=SAMPLE_SLUG+'--'+BUILD_ID+'--'+name+'-blindrank.json';
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  URL.revokeObjectURL(a.href);
 };

 const rs=document.getElementById('reset');
 if(rs) rs.onclick=()=>{
  if(!confirm('Reset the ranking back to its starting order?')) return;
  order=initial.slice(); meta={}; if(rater) rater.value=''; if(notes) notes.value=''; render();
 };
})();
"""

# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------
def write_key_file(key_dir, sample_slug, key_map, build_id):
    key_dir.mkdir(parents=True, exist_ok=True)
    ts = time.strftime("%Y%m%d-%H%M%S")
    out = key_dir / f"{sample_slug}--{build_id}--{ts}.key.json"
    payload = {
        "sample": sample_slug,
        "build_id": build_id,
        "built_at": ts,
        "map": {blind: {"pipeline": real, "label": PIPELINE_LABELS.get(real, real)}
                for blind, real in key_map.items()},
    }
    out.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")
    return out

def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    default_repo = Path(__file__).resolve().parents[2] / "data"
    ap.add_argument("--repo", type=Path, default=default_repo,
                     help=f"Path to the experiment data folder (default: {default_repo}). "
                          f"Auto-discovers each sample's {'/'.join(PIPELINES)} subdirectories.")
    ap.add_argument("--sample", action="append", default=None,
                     help="Only build for this sample slug (repeatable). Default: every sample under --repo "
                          "that has 2+ of the pipeline subdirectories.")
    ap.add_argument("--dir", action="append", default=None, metavar="PIPELINE=PATH",
                     help="Explicit course_dir for one pipeline (repeatable, e.g. --dir val=/path/to/val). "
                          "Overrides --repo/--sample discovery for a one-off comparison outside the data repo's "
                          "layout; give 2 or more.")
    ap.add_argument("-o", "--output", type=Path, default=None,
                     help="Output HTML path. With --dir, defaults to ./blind-compare.html. With --repo, use "
                          "--filename instead (this writes inside each sample's own directory).")
    ap.add_argument("--filename", default="blind-compare.html",
                     help="Output filename written inside each sample directory. Only used with --repo/--sample.")
    ap.add_argument("--key-dir", type=Path, default=None,
                     help="Where to write the reveal key file. Default: <repo>/.blind-compare-keys/ (with "
                          "--repo), or beside the output file (with --dir). Keep this out of anywhere the rater "
                          "can browse to.")
    ap.add_argument("--seed", type=int, default=None,
                     help="Seed the Sample A/B/C shuffle for a reproducible build -- testing only. Default: a "
                          "fresh random shuffle every run.")
    args = ap.parse_args()

    if args.dir:
        sources = {}
        for item in args.dir:
            if "=" not in item:
                ap.error(f"--dir must be PIPELINE=PATH, got: {item}")
            name, path = item.split("=", 1)
            d = Path(path).expanduser().resolve()
            if not d.is_dir():
                ap.error(f"--dir {name}: not a directory: {d}")
            sources[name] = d
        if len(sources) < 2:
            ap.error("need at least 2 --dir entries to compare")
        sample_slug = args.output.stem if args.output else "blind-compare"
        html_doc, key_map, build_id = build_blind_compare(sources, sample_slug, seed=args.seed)
        out_path = args.output or Path("blind-compare.html")
        out_path = out_path if out_path.suffix else out_path / "blind-compare.html"
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(html_doc, encoding="utf-8")
        key_dir = args.key_dir or out_path.parent
        key_path = write_key_file(key_dir, sample_slug, key_map, build_id)
        print(f"[build_blind_compare] wrote {out_path}")
        print(f"[build_blind_compare] wrote reveal key {key_path} -- keep this away from the rater")
        return

    repo = args.repo.resolve()
    if not repo.is_dir():
        ap.error(f"repo not found: {repo}")
    output_dir = repo / "output"
    if not output_dir.is_dir():
        ap.error(f"no output/ directory under {repo}")
    key_dir = args.key_dir or (repo / ".blind-compare-keys")

    slugs = args.sample if args.sample else discover_sample_slugs(repo)
    written, skipped = 0, 0
    for slug in slugs:
        sample_dir = output_dir / slug
        sources = {p: sample_dir / p for p in PIPELINES if (sample_dir / p / "course_information.md").is_file()}
        if len(sources) < 2:
            print(f"[build_blind_compare] skip {slug}: fewer than 2 pipeline outputs found")
            skipped += 1
            continue
        html_doc, key_map, build_id = build_blind_compare(sources, slug, seed=args.seed)
        out_path = sample_dir / args.filename
        out_path.write_text(html_doc, encoding="utf-8")
        key_path = write_key_file(key_dir, slug, key_map, build_id)
        print(f"[build_blind_compare] wrote {out_path} ({len(sources)} samples, build {build_id}) -- key: {key_path}")
        written += 1
    print(f"[build_blind_compare] {written} written, {skipped} skipped")
    if written:
        print(f"[build_blind_compare] reveal keys are under {key_dir} -- hand the rater ONLY the .html files, "
              f"never this folder.")

if __name__ == "__main__":
    sys.exit(main())
