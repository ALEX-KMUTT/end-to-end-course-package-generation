#!/usr/bin/env python
"""Render perturbation-seed JSON files as one self-contained HTML review page: a
git-style diff of good vs. bad content per defect, with the targeted checklist
item flagged, to eyeball whether each injected defect reads as a natural
mistake before judging it.

Accepts either JSON shape, and any mix across input files:

  "flat" (extract_perturbation_seed.py output, e.g. round1_defects.json):
    {"dimensions": {"<dim>": {
        "per_module": bool, "checklist": [...],
        "target": {"good": str, "bad": str|null}, "context": {"good": str, "bad": str|null},
        "modules": {"<module>": {"target": {...}, "context": {...}}}   # if per_module
    }}}

  "defects list" (round2_defects.json and later rounds):
    {"dimensions": {"<dim>": {
        "per_module": bool, "module": str|null, "checklist": [...],
        "target_good": str, "context_good": str,
        "defects": [{"item_id": str, "note": str, "target_bad": str, "context_bad": str|null}, ...]
    }}}

An entry with no "bad" content set (still-blank perturbation seed) is skipped.

Usage:
  python scripts/evaluation/reliability/generate_review_html.py round1_defects.json -o review.html
  python scripts/evaluation/reliability/generate_review_html.py round1_defects.json round2_defects.json -o review.html
"""

import argparse
import json
from pathlib import Path

LABEL = "generate_review_html"


def _records_from_flat(name, entry, source_label):
    """Yield defect records from the extract_perturbation_seed.py-shaped entry."""
    checklist = entry.get("checklist", [])
    if entry.get("per_module"):
        for module, node in (entry.get("modules") or {}).items():
            target = node.get("target") or {}
            if not target.get("bad"):
                continue
            context = node.get("context") or {}
            yield {
                "dimension": name, "module": module, "items": [], "note": None,
                "checklist": checklist, "source": source_label,
                "target_good": target.get("good"), "target_bad": target.get("bad"),
                "context_good": context.get("good"), "context_bad": context.get("bad"),
            }
    else:
        target = entry.get("target") or {}
        if not target.get("bad"):
            return
        context = entry.get("context") or {}
        yield {
            "dimension": name, "module": None, "items": [], "note": None,
            "checklist": checklist, "source": source_label,
            "target_good": target.get("good"), "target_bad": target.get("bad"),
            "context_good": context.get("good"), "context_bad": context.get("bad"),
        }


def _records_from_defects_list(name, entry, source_label):
    """Yield defect records from the round2-shaped entry (a "defects" array)."""
    checklist = entry.get("checklist", [])
    module = entry.get("module")
    target_good = entry.get("target_good")
    context_good = entry.get("context_good")
    for defect in entry.get("defects") or []:
        if not defect.get("target_bad"):
            continue
        yield {
            "dimension": name, "module": module,
            "items": [defect["item_id"]] if defect.get("item_id") else [],
            "note": defect.get("note"), "checklist": checklist, "source": source_label,
            "target_good": target_good, "target_bad": defect.get("target_bad"),
            "context_good": context_good, "context_bad": defect.get("context_bad"),
        }


def load_records(paths):
    records = []
    for path in paths:
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        dimensions = data.get("dimensions")
        if not isinstance(dimensions, dict):
            raise ValueError("{}: no top-level \"dimensions\" object.".format(path))
        source_label = Path(path).stem
        for name, entry in dimensions.items():
            if "defects" in entry:
                records.extend(_records_from_defects_list(name, entry, source_label))
            elif "target" in entry or "modules" in entry:
                records.extend(_records_from_flat(name, entry, source_label))
            else:
                print("[{}] {}: dimension '{}' matches neither known shape -- skipped.".format(LABEL, path, name))
    return records


def build_entries(records):
    """One nav/detail entry per record, each given a stable unique key."""
    seen = {}
    entries = []
    for rec in records:
        base = rec["dimension"] + ("::" + rec["module"] if rec["module"] else "") + (
            "::" + "-".join(rec["items"]) if rec["items"] else ""
        )
        seen[base] = seen.get(base, 0) + 1
        key = base if seen[base] == 1 else "{}::{}".format(base, seen[base])
        entries.append({
            "key": key,
            "dimension": rec["dimension"],
            "module": rec["module"],
            "items": rec["items"],
            "note": rec["note"] or "",
            "source": rec["source"],
            "checklist": rec["checklist"],
            "target_good": rec["target_good"] or "",
            "target_bad": rec["target_bad"] or "",
            "context_good": rec["context_good"],
            "context_bad": rec["context_bad"],
        })
    return entries


TEMPLATE = r"""<title>__TITLE__</title>
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="https://fonts.googleapis.com/css2?family=Fraunces:opsz,wght@9..144,500;9..144,600;9..144,700&family=IBM+Plex+Sans+Thai:wght@400;500;600&family=IBM+Plex+Mono:wght@400;500;600&display=swap">
<style>
  :root {
    --bg: #f3f6f7;
    --surface: #ffffff;
    --surface-2: #eaf0f1;
    --border: #d5dee1;
    --ink: #16232a;
    --ink-dim: #55676f;
    --ink-faint: #90a0a6;
    --accent: #2c6e74;
    --accent-soft: #e3eeee;
    --flag: #a6631a;
    --flag-bg: #fdf1de;
    --flag-border: #e6c48f;
    --add-ink: #1e6b3e;
    --add-bg: #e6f4ea;
    --add-strong-bg: #b9e4c6;
    --del-ink: #a3283f;
    --del-bg: #fbeaee;
    --del-strong-bg: #f3c3cf;
    --shadow: 0 1px 2px rgba(20, 30, 35, .06), 0 6px 20px -8px rgba(20, 30, 35, .18);
    --radius: 10px;
  }
  @media (prefers-color-scheme: dark) {
    :root:not([data-theme="light"]) {
      --bg: #10171b; --surface: #161f24; --surface-2: #1c272d; --border: #2b3a41;
      --ink: #e8eef0; --ink-dim: #a2b4bb; --ink-faint: #64767e;
      --accent: #6cc2c4; --accent-soft: #1c3336;
      --flag: #e2a355; --flag-bg: #2e2313; --flag-border: #4a381c;
      --add-ink: #7fdb9d; --add-bg: #16291d; --add-strong-bg: #1f4a2e;
      --del-ink: #f293a4; --del-bg: #2c151a; --del-strong-bg: #522430;
      --shadow: 0 1px 2px rgba(0, 0, 0, .3), 0 8px 24px -10px rgba(0, 0, 0, .5);
    }
  }
  :root[data-theme="dark"] {
    --bg: #10171b; --surface: #161f24; --surface-2: #1c272d; --border: #2b3a41;
    --ink: #e8eef0; --ink-dim: #a2b4bb; --ink-faint: #64767e;
    --accent: #6cc2c4; --accent-soft: #1c3336;
    --flag: #e2a355; --flag-bg: #2e2313; --flag-border: #4a381c;
    --add-ink: #7fdb9d; --add-bg: #16291d; --add-strong-bg: #1f4a2e;
    --del-ink: #f293a4; --del-bg: #2c151a; --del-strong-bg: #522430;
    --shadow: 0 1px 2px rgba(0, 0, 0, .3), 0 8px 24px -10px rgba(0, 0, 0, .5);
  }

  * { box-sizing: border-box; }
  html, body { height: 100%; }
  body {
    margin: 0; background: var(--bg); color: var(--ink);
    font-family: "IBM Plex Sans Thai", "IBM Plex Sans", system-ui, sans-serif;
    font-size: 14.5px; line-height: 1.6;
  }
  ::selection { background: var(--accent-soft); }

  .shell { display: grid; grid-template-columns: 300px 1fr; min-height: 100vh; }

  .sidebar {
    border-right: 1px solid var(--border); background: var(--surface);
    padding: 22px 16px 24px; display: flex; flex-direction: column; gap: 18px;
    overflow-y: auto; max-height: 100vh; position: sticky; top: 0;
  }
  .brand { padding: 0 4px; }
  .brand .eyebrow {
    font-family: "IBM Plex Mono", monospace; font-size: 10.5px; letter-spacing: .09em;
    text-transform: uppercase; color: var(--accent); font-weight: 600;
  }
  .brand h1 { font-family: "Fraunces", Georgia, serif; font-weight: 600; font-size: 20px; margin: 4px 0 6px; text-wrap: balance; }
  .brand p { margin: 0; color: var(--ink-dim); font-size: 12px; line-height: 1.55; }

  .group-label {
    font-family: "IBM Plex Mono", monospace; font-size: 10px; letter-spacing: .09em;
    text-transform: uppercase; color: var(--ink-faint); padding: 0 8px; margin: 2px 0 -6px;
  }
  nav.entries { display: flex; flex-direction: column; gap: 4px; }
  .entry-btn {
    all: unset; cursor: pointer; display: flex; flex-direction: column; gap: 3px;
    padding: 9px 10px; border-radius: 8px; border: 1px solid transparent;
  }
  .entry-btn:hover { background: var(--surface-2); }
  .entry-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
  .entry-btn[aria-current="true"] { background: var(--accent-soft); border-color: var(--accent); }
  .entry-btn .name { font-size: 12.6px; font-weight: 600; color: var(--ink); }
  .entry-btn .sub { font-size: 11px; color: var(--ink-dim); }
  .entry-btn .tag {
    display: inline-flex; width: fit-content; font-family: "IBM Plex Mono", monospace; font-size: 10px;
    color: var(--flag); background: var(--flag-bg); border: 1px solid var(--flag-border);
    padding: 1px 6px; border-radius: 5px; margin-top: 1px;
  }

  .sidebar-foot { margin-top: auto; padding: 10px 8px 0; border-top: 1px solid var(--border); font-size: 11px; color: var(--ink-faint); }
  .legend { display: flex; flex-wrap: wrap; gap: 8px 14px; margin-top: 8px; }
  .legend span { display: inline-flex; align-items: center; gap: 5px; }
  .legend i { width: 10px; height: 10px; border-radius: 2px; display: inline-block; }
  .legend .i-del { background: var(--del-strong-bg); }
  .legend .i-add { background: var(--add-strong-bg); }
  .legend .i-flag { background: var(--flag-bg); border: 1px solid var(--flag-border); }

  main { padding: 30px 40px 60px; max-width: 980px; }
  .panel-head { display: flex; flex-direction: column; gap: 10px; padding-bottom: 20px; margin-bottom: 24px; border-bottom: 1px solid var(--border); }
  .panel-head .kicker { font-family: "IBM Plex Mono", monospace; font-size: 11px; letter-spacing: .07em; text-transform: uppercase; color: var(--ink-dim); }
  .panel-head h2 { font-family: "Fraunces", Georgia, serif; font-weight: 600; font-size: 26px; margin: 0; text-wrap: balance; }
  .module-pill {
    display: inline-flex; width: fit-content; align-items: center; gap: 6px; font-size: 12px; color: var(--ink-dim);
    background: var(--surface-2); border: 1px solid var(--border); padding: 3px 10px; border-radius: 999px;
  }
  .note-row { display: flex; gap: 10px; align-items: flex-start; background: var(--flag-bg); border: 1px solid var(--flag-border); border-radius: var(--radius); padding: 12px 14px; }
  .note-row .icon { color: var(--flag); font-family: "IBM Plex Mono", monospace; font-weight: 700; font-size: 13px; margin-top: 1px; }
  .note-row .txt { font-size: 13px; color: var(--ink); }
  .note-row .txt b { font-family: "IBM Plex Mono", monospace; color: var(--flag); font-weight: 600; }

  section.block { margin-bottom: 30px; }
  .block-title { display: flex; align-items: baseline; justify-content: space-between; gap: 12px; margin-bottom: 10px; }
  .block-title h3 { font-size: 13px; text-transform: uppercase; letter-spacing: .06em; color: var(--ink-dim); margin: 0; font-weight: 600; }
  .block-title .hint { font-size: 11.5px; color: var(--ink-faint); }

  .checklist { display: flex; flex-direction: column; gap: 6px; }
  .cl-item { display: flex; gap: 10px; align-items: flex-start; padding: 8px 10px; border-radius: 8px; border: 1px solid var(--border); background: var(--surface); }
  .cl-item.flagged { border-color: var(--flag-border); background: var(--flag-bg); }
  .cl-id { font-family: "IBM Plex Mono", monospace; font-size: 11px; color: var(--ink-faint); white-space: nowrap; padding-top: 1px; }
  .cl-item.flagged .cl-id { color: var(--flag); font-weight: 600; }
  .cl-q { font-size: 12.8px; color: var(--ink-dim); }
  .cl-item.flagged .cl-q { color: var(--ink); }
  details.checklist-wrap summary { cursor: pointer; font-size: 12px; color: var(--accent); margin-bottom: 8px; width: fit-content; }

  .diffbox { border: 1px solid var(--border); border-radius: var(--radius); background: var(--surface); box-shadow: var(--shadow); overflow: hidden; }
  .diff-scroll { overflow-x: auto; }
  .row {
    display: grid; grid-template-columns: 34px 1fr; font-family: "IBM Plex Mono", "IBM Plex Sans Thai", monospace;
    font-size: 12.6px; line-height: 1.65; white-space: pre-wrap; word-break: break-word;
  }
  .row .gutter { text-align: center; color: var(--ink-faint); user-select: none; border-right: 1px solid var(--border); padding: 1px 0; }
  .row .content { padding: 1px 12px 1px 10px; }
  .row.equal .content { color: var(--ink-dim); }
  .row.del { background: var(--del-bg); } .row.del .gutter { color: var(--del-ink); } .row.del .content { color: var(--del-ink); }
  .row.add { background: var(--add-bg); } .row.add .gutter { color: var(--add-ink); } .row.add .content { color: var(--add-ink); }
  .tok-del { background: var(--del-strong-bg); border-radius: 3px; padding: 0 1px; }
  .tok-add { background: var(--add-strong-bg); border-radius: 3px; padding: 0 1px; }

  .collapse-row {
    display: flex; align-items: center; gap: 8px; padding: 7px 12px 7px 34px; font-family: "IBM Plex Mono", monospace;
    font-size: 11.5px; color: var(--ink-faint); cursor: pointer; background: var(--surface-2);
    border-top: 1px solid var(--border); border-bottom: 1px solid var(--border);
  }
  .collapse-row:hover { color: var(--accent); }
  .collapse-row .chevron { transition: transform .15s ease; }
  .collapse-row.open .chevron { transform: rotate(90deg); }

  .context-body { padding: 14px 16px; font-size: 12.8px; line-height: 1.75; color: var(--ink-dim); white-space: pre-wrap; max-height: 260px; overflow-y: auto; }
  .empty-note { padding: 14px 16px; font-size: 12.5px; color: var(--ink-faint); font-style: italic; }

  .stat-row { display: flex; gap: 14px; font-family: "IBM Plex Mono", monospace; font-size: 11px; color: var(--ink-faint); margin-top: 8px; }
  .stat-row b.add { color: var(--add-ink); font-weight: 600; }
  .stat-row b.del { color: var(--del-ink); font-weight: 600; }

  @media (max-width: 860px) {
    .shell { grid-template-columns: 1fr; }
    .sidebar { border-right: none; border-bottom: 1px solid var(--border); position: static; max-height: none; }
    main { padding: 24px 18px 50px; }
  }
</style>

<div class="shell">
  <aside class="sidebar">
    <div class="brand">
      <div class="eyebrow">Judge validation &middot; perturbation review</div>
      <h1>__TITLE__</h1>
      <p>__SUBTITLE__</p>
    </div>
    <div>
      <div class="group-label">Course-level</div>
      <nav class="entries" id="nav-course"></nav>
    </div>
    <div>
      <div class="group-label">Module-level</div>
      <nav class="entries" id="nav-module"></nav>
    </div>
    <div class="sidebar-foot">
      <div id="count-line"></div>
      <div class="legend">
        <span><i class="i-del"></i> removed</span>
        <span><i class="i-add"></i> added</span>
        <span><i class="i-flag"></i> targeted item</span>
      </div>
    </div>
  </aside>
  <main id="main"></main>
</div>

<script id="review-data" type="application/json">__DATA__</script>
<script>
(function () {
  "use strict";
  var DATA = JSON.parse(document.getElementById("review-data").textContent);

  function titleCase(key) {
    return String(key).split("-").map(function (w) { return w.charAt(0).toUpperCase() + w.slice(1); }).join(" ");
  }
  function escapeHTML(s) { return s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;"); }

  function splitLines(text) { return text == null ? [] : text.split("\n"); }

  function lcsOps(a, b, eq) {
    var n = a.length, m = b.length;
    var dp = new Array(n + 1);
    for (var i = 0; i <= n; i++) dp[i] = new Int32Array(m + 1);
    for (i = n - 1; i >= 0; i--) {
      for (var j = m - 1; j >= 0; j--) {
        dp[i][j] = eq(a[i], b[j]) ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    var ops = []; i = 0; j = 0;
    while (i < n && j < m) {
      if (eq(a[i], b[j])) { ops.push({ t: "eq", a: a[i], b: b[j] }); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { ops.push({ t: "del", a: a[i] }); i++; }
      else { ops.push({ t: "add", b: b[j] }); j++; }
    }
    while (i < n) { ops.push({ t: "del", a: a[i] }); i++; }
    while (j < m) { ops.push({ t: "add", b: b[j] }); j++; }
    return ops;
  }
  function strictEq(x, y) { return x === y; }
  function tokenize(text) { return text.split(/(\s+)/).filter(function (s) { return s.length > 0; }); }

  function wordDiffRows(oldLines, newLines) {
    var ops = lcsOps(tokenize(oldLines.join("\n")), tokenize(newLines.join("\n")), strictEq);
    var oldToks = [], newToks = [];
    ops.forEach(function (op) {
      if (op.t === "eq") { oldToks.push({ t: "eq", s: op.a }); newToks.push({ t: "eq", s: op.b }); }
      else if (op.t === "del") { oldToks.push({ t: "del", s: op.a }); }
      else { newToks.push({ t: "add", s: op.b }); }
    });
    return { oldRows: tokensToRows(oldToks), newRows: tokensToRows(newToks) };
  }

  function tokensToRows(toks) {
    var rows = [[]];
    toks.forEach(function (tok) {
      if (tok.s === "\n") { rows.push([]); }
      else if (tok.s.indexOf("\n") !== -1) {
        var parts = tok.s.split("\n");
        parts.forEach(function (p, idx) {
          if (idx > 0) rows.push([]);
          if (p.length) rows[rows.length - 1].push({ t: tok.t, s: p });
        });
      } else { rows[rows.length - 1].push(tok); }
    });
    return rows;
  }

  function rowsToHTML(rows, rowClass, tokClass) {
    return rows.map(function (spans) {
      var inner = spans.map(function (sp) {
        var esc = escapeHTML(sp.s);
        return sp.t === "eq" ? esc : '<span class="' + tokClass + '">' + esc + "</span>";
      }).join("");
      var gutter = rowClass === "del" ? "−" : "+";
      return '<div class="row ' + rowClass + '"><div class="gutter">' + gutter + '</div><div class="content">' + (inner || "&nbsp;") + "</div></div>";
    }).join("");
  }

  function plainRows(lines, rowClass) {
    return lines.map(function (line) {
      var gutter = rowClass === "del" ? "−" : rowClass === "add" ? "+" : "·";
      return '<div class="row ' + rowClass + '"><div class="gutter">' + gutter + '</div><div class="content">' + (escapeHTML(line) || "&nbsp;") + "</div></div>";
    }).join("");
  }

  var uidCounter = 0;

  function renderDiff(oldText, newText) {
    var lineOps = lcsOps(splitLines(oldText), splitLines(newText), strictEq);
    var blocks = []; var i = 0;
    while (i < lineOps.length) {
      if (lineOps[i].t === "eq") {
        var eqLines = [];
        while (i < lineOps.length && lineOps[i].t === "eq") { eqLines.push(lineOps[i].a); i++; }
        blocks.push({ kind: "eq", lines: eqLines });
      } else {
        var delLines = [], addLines = [];
        while (i < lineOps.length && lineOps[i].t === "del") { delLines.push(lineOps[i].a); i++; }
        while (i < lineOps.length && lineOps[i].t === "add") { addLines.push(lineOps[i].b); i++; }
        blocks.push({ kind: "chg", del: delLines, add: addLines });
      }
    }
    var addCount = 0, delCount = 0;
    var html = blocks.map(function (block) {
      if (block.kind === "eq") {
        if (block.lines.length > 6) {
          var head = block.lines.slice(0, 2), tail = block.lines.slice(-2);
          var hiddenId = "hid" + (uidCounter++);
          var hiddenCount = block.lines.length - 4;
          return (
            plainRows(head, "equal") +
            '<div class="collapse-row" data-target="' + hiddenId + '" role="button" tabindex="0">' +
            '<span class="chevron">›</span><span>' + hiddenCount + " unchanged line" + (hiddenCount === 1 ? "" : "s") + "</span></div>" +
            '<div id="' + hiddenId + '" style="display:none">' + plainRows(block.lines.slice(2, -2), "equal") + "</div>" +
            plainRows(tail, "equal")
          );
        }
        return plainRows(block.lines, "equal");
      }
      delCount += block.del.length; addCount += block.add.length;
      if (block.del.length && block.add.length && (block.del.length + block.add.length) <= 60) {
        var wd = wordDiffRows(block.del, block.add);
        return rowsToHTML(wd.oldRows, "del", "tok-del") + rowsToHTML(wd.newRows, "add", "tok-add");
      }
      return plainRows(block.del, "del") + plainRows(block.add, "add");
    }).join("");
    return { html: html, addCount: addCount, delCount: delCount };
  }

  function renderChecklist(entry) {
    var flagged = {};
    entry.items.forEach(function (id) { flagged[id] = true; });
    var rows = (entry.checklist || []).map(function (c) {
      var isFlag = !!flagged[c.id];
      return (
        '<div class="cl-item' + (isFlag ? " flagged" : "") + '">' +
        '<span class="cl-id">[' + c.id + "]" + (isFlag ? " ◆" : "") + "</span>" +
        '<span class="cl-q">' + escapeHTML(c.question) + "</span></div>"
      );
    }).join("");
    var count = (entry.checklist || []).length;
    return '<details class="checklist-wrap" open><summary>Checklist (' + count + " items" + (entry.items.length ? ", " + entry.items.length + " targeted)" : ")") + '</summary><div class="checklist">' + rows + "</div></details>";
  }

  function entryTitle(e) {
    var t = titleCase(e.dimension);
    return e.items.length ? t + " — " + e.items.join(", ") : t;
  }

  function render(key) {
    var entry = DATA.filter(function (e) { return e.key === key; })[0];
    var main = document.getElementById("main");
    var head =
      '<div class="panel-head">' +
      '<div class="kicker">' + entry.dimension + (entry.source ? " · " + entry.source : "") + "</div>" +
      "<h2>" + entryTitle(entry) + "</h2>" +
      (entry.module ? '<div class="module-pill">▤ ' + escapeHTML(entry.module) + "</div>" : "") +
      (entry.note ? '<div class="note-row"><span class="icon">◆</span><div class="txt">' + (entry.items.length ? "<b>" + entry.items.join(", ") + ":</b> " : "") + escapeHTML(entry.note) + "</div></div>" : "") +
      "</div>";

    var checklistBlock = entry.checklist && entry.checklist.length ? '<section class="block">' + renderChecklist(entry) + "</section>" : "";

    var diff = renderDiff(entry.target_good, entry.target_bad);
    var targetBlock =
      '<section class="block">' +
      '<div class="block-title"><h3>Target Content — good → bad</h3><span class="hint">what the judge scores</span></div>' +
      '<div class="diffbox"><div class="diff-scroll">' + diff.html + "</div></div>" +
      '<div class="stat-row"><span><b class="del">−' + diff.delCount + "</b> removed</span><span><b class=\"add\">+" + diff.addCount + "</b> added</span></div>" +
      "</section>";

    var contextBlock;
    if (entry.context_good) {
      contextBlock =
        '<section class="block"><div class="block-title"><h3>Context Content</h3><span class="hint">background only — unchanged unless noted</span></div>' +
        '<div class="diffbox"><div class="context-body">' + escapeHTML(entry.context_good) + "</div></div></section>";
    } else {
      contextBlock = '<section class="block"><div class="block-title"><h3>Context Content</h3></div><div class="diffbox"><div class="empty-note">(none — target content is self-contained)</div></div></section>';
    }

    main.innerHTML = head + checklistBlock + targetBlock + contextBlock;
    main.querySelectorAll(".collapse-row").forEach(function (row) {
      row.addEventListener("click", function () { toggleCollapse(row); });
      row.addEventListener("keydown", function (ev) { if (ev.key === "Enter" || ev.key === " ") { ev.preventDefault(); toggleCollapse(row); } });
    });
  }

  function toggleCollapse(row) {
    var target = document.getElementById(row.getAttribute("data-target"));
    var open = target.style.display !== "none";
    target.style.display = open ? "none" : "block";
    row.classList.toggle("open", !open);
  }

  function buildNav(containerId, list) {
    var el = document.getElementById(containerId);
    el.innerHTML = list.map(function (e) {
      var subParts = [];
      if (e.module) subParts.push(e.module);
      if (e.source) subParts.push(e.source);
      return (
        '<button class="entry-btn" data-key="' + e.key + '">' +
        '<span class="name">' + entryTitle(e) + "</span>" +
        (subParts.length ? '<span class="sub">' + escapeHTML(subParts.join(" · ")) + "</span>" : "") +
        "</button>"
      );
    }).join("");
    el.querySelectorAll(".entry-btn").forEach(function (btn) {
      btn.addEventListener("click", function () { select(btn.getAttribute("data-key")); });
    });
  }

  function select(key) {
    document.querySelectorAll(".entry-btn").forEach(function (btn) {
      btn.setAttribute("aria-current", btn.getAttribute("data-key") === key ? "true" : "false");
    });
    render(key);
    if (history.replaceState) history.replaceState(null, "", "#" + key);
  }

  var courseList = DATA.filter(function (e) { return !e.module; });
  var moduleList = DATA.filter(function (e) { return !!e.module; });
  buildNav("nav-course", courseList);
  buildNav("nav-module", moduleList);
  document.getElementById("count-line").textContent = DATA.length + " defect" + (DATA.length === 1 ? "" : "s") + " across " +
    (new Set(DATA.map(function (e) { return e.dimension; }))).size + " dimension" + ((new Set(DATA.map(function (e) { return e.dimension; }))).size === 1 ? "" : "s");

  var initial = (location.hash || "").replace("#", "");
  if (!DATA.some(function (e) { return e.key === initial; })) initial = DATA[0] ? DATA[0].key : null;
  if (initial) select(initial);
})();
</script>
"""


def render_html(entries, title, subtitle):
    data_json = json.dumps(entries, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("__TITLE__", title).replace("__SUBTITLE__", subtitle).replace("__DATA__", data_json)
    return html


def _build_parser():
    parser = argparse.ArgumentParser(
        description="Render one or more perturbation-seed JSON files (good/bad content) as a "
        "self-contained HTML diff-review page.",
    )
    parser.add_argument("inputs", nargs="+", help="Perturbation-seed JSON file(s) (flat or defects-list shape).")
    parser.add_argument("-o", "--output", default=None, help="Output HTML path (default: <first input>.review.html).")
    parser.add_argument("--title", default="Perturbation Diff Review", help="Page title.")
    return parser


def main(argv=None):
    parser = _build_parser()
    args = parser.parse_args(argv)

    records = load_records(args.inputs)
    if not records:
        print("[{}] no defects with \"bad\" content set were found in: {}".format(LABEL, ", ".join(args.inputs)))
        return 1
    entries = build_entries(records)

    names = ", ".join(Path(p).name for p in args.inputs)
    n_dims = len({e["dimension"] for e in entries})
    subtitle = "Good vs. bad content per defect, from {} -- {} defects across {} dimension{}. Verify each reads as a natural mistake before running it through the judge.".format(
        names, len(entries), n_dims, "" if n_dims == 1 else "s",
    )
    html = render_html(entries, args.title, subtitle)

    out_path = Path(args.output) if args.output else Path(args.inputs[0]).with_suffix("").with_suffix(".review.html")
    out_path.write_text(html, encoding="utf-8")
    print("[{}] wrote {} ({} defects, {} dimensions)".format(LABEL, out_path, len(entries), n_dims))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
