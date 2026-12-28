# Candidates Log Template

Adapted from conduct-research's `report-template.md` for course-research's `candidates.md` — a running log that grows across Phases 1–3, not a finished narrative report. Use this format for `<output_directory>/research/candidates.md`, appending as each phase logs new candidates rather than rewriting the file.

---

## Frontmatter

```yaml
---
task: ""                     # the research task as resolved in Phase 0
output_directory: ""
date_created: YYYY-MM-DD
date_updated: YYYY-MM-DD
source_tiers_applied: []     # use-case tier(s) from source-preference.md
---
```

If the repository already defines its own frontmatter convention, follow that and add `task`, `output_directory`, and `source_tiers_applied` on top of it.

---

## Body

```markdown
# Candidates — {task}

## Core Reference Candidates

Logged in Phase 1. One row per candidate — logging is not picking a winner.

| # | Title | URL | Tier (guessed) | Why plausible | Status |
|---|-------|-----|----------------|----------------|--------|
| 1 | {Title} | [link]({url}) | 2 | {one-line note} | logged |

## Supporting Source Candidates

Logged in Phase 2, grouped by the topic/claim each candidate would back.

### {Topic/claim cluster}

| # | Title | URL | Tier (guessed) | Why plausible | Status |
|---|-------|-----|----------------|----------------|--------|
| 1 | {Title} | [link]({url}) | 1 | {one-line note} | logged |

## Recheck Log

Phase 3's single recheck pass on the selected core reference — competing candidates considered against it, and why the pick held or was swapped.

- {Candidate compared} — {comparison note} — {kept / swapped}

If the core reference came from the input's `user_reference` (instructor-supplied, mandatory), no recheck runs — write a single line instead: `user-provided reference (user_reference) — mandatory, no recheck performed`.

## Premise Flags

Anything Phase 4 found that contradicts the task's premises, confirmed by a second source before being listed here.

- {Flag, or "none" if Phase 4 found nothing}
```

---

## Status key

Update a row's `Status` in place as it moves through the phases — don't duplicate the row.

- `logged` — considered in Phase 1/2, not yet fetched
- `selected` — chosen in Phase 3's filter, queued to fetch
- `fetched` — confirmed; full content saved verbatim to its own file in `<output_directory>/research/`
- `out of scope` — left logged, never selected — an interesting tangent the task didn't ask for
