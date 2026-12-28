---
name: research-instruction
description: Reference for how to write research results into a module's resources, mapped to the output schema's module.resources field. For the research process itself (how to find and vet sources), see the course-research skill.
---

# Research Instruction

## Related output schema

- `module.resources` — List / Links. Reference sources and supplementary media for the module — e.g. reference books/papers, best-practice articles, tutorial links, and videos.

Written into `course_information.md`, as part of that module's entry in the `course.modules` list alongside `module.outline` — not into the module's own directory.

## Definition

**`module resources`** — the reference sources and supplementary media backing a module: the books/papers, articles, tutorials, and videos a learner or reviewer can check the module's content against. It's evidence the module's content is grounded, not invented on the spot.

## Resource Format

Each entry in `module resources` should capture enough for a reader to judge it without opening the link — and enough for teaching-faculty to know what to actually do with it when building the module's slide script and assessment, not just what the source is about.

Write every entry as one line, with these seven fields in this exact order, each prefixed by its label and separated by ` | ` — this is what lets a validation script split on `|` then match each field by its label, mechanically instead of by prose-scanning:

```
Title: <value> | Type: <value> | Source/Author: <value> | Tier: <value> | Link/Citation: <value> | Relevance note: <value> | Intended use: <value>
```

Field-by-field:

- **Title** — the resource's title, as published.
- **Type** — e.g. paper, book / book chapter, official docs, best-practice article, tutorial, video.
- **Source/Author** — who published or wrote it, so credibility can be judged at a glance.
- **Tier** — the label `Tier:` followed by the bare integer `1`, `2`, or `3` (see course-research's tier definitions) — no other text in this field, so a script can strip the label and validate the remainder with a simple integer check.
- **Link/Citation** — a resolvable URL, or a full citation if there's no stable link.
- **Relevance note** — ties the resource to the specific topic in `module.outline` (or the objective) it supports — what this source contributes, not a restatement of the topic itself.
- **Intended use** — the concrete job this source does when teaching-faculty builds materials, not a second description of its content. Lead with exactly one of these four labels, followed by the concrete job:
  - *Cite directly* — backs a specific claim, definition, or figure the narration or assessment rationale states outright.
  - *Adapt example/case study* — the source of a worked example, scenario, or dataset to build into a slide or practice item, reworked rather than copied.
  - *Visual reference* — the basis for a diagram, chart, or figure to recreate as a slide's key visual — a reference to redraw from, not an image to lift verbatim.
  - *Background reading* — grounds teaching-faculty's own understanding of the topic; not meant to be cited, quoted, or surfaced directly in the material.

  Pick whichever actually matches how the source gets used — don't default to "cite directly" for something that's really just background context, and don't mark something "background reading" if the module leans on it for a specific claim.

None of the seven field values may itself contain a `|` character — write around it (e.g. "and" instead of "|") so the delimiter stays unambiguous for a splitting script.

In `course_information.md`, each resource is one `- ` bullet line under that module's `module resources:` label — same list style as `module.outline` uses one level up. No wrapping quotes around the line:

```
    module resources:
        - Title: <value> | Type: <value> | Source/Author: <value> | Tier: <value> | Link/Citation: <value> | Relevance note: <value> | Intended use: <value>
        - Title: <value> | Type: <value> | Source/Author: <value> | Tier: <value> | Link/Citation: <value> | Relevance note: <value> | Intended use: <value>
```

## Quality Dimensions

- **Completeness** — every entry includes all seven `|`-separated fields (Title, Type, Source/Author, Tier, Link/Citation, Relevance note, Intended use), in that order; no bare links dropped in without context. *Ask: does this entry give a reader everything needed to judge it without opening the link?*
- **Alignment** — every entry should provide information directly related and necessary to the module's content. *Ask: does this entry support a specific topic in the module outline, or is it just loosely related?*
- **Accessibility** — every entry's resource should be genuinely accessible — no broken or fake URL. *Ask: does this link actually resolve to the claimed information?*
- **Reliability** — each entry's tier is justified by its type and source, and no claim central to the module's teaching rests on a Tier 3 source alone. *Ask: is the tier justified by what this source actually is, and does any central claim depend on it alone?*
- **Usability** — the intended use names a concrete job (cite directly, adapt example/case study, visual reference, background reading) that actually matches how the source is meant to be drawn on, not a restatement of the relevance note or a default guess. *Ask: if teaching-faculty read only this line, would they know whether to quote it, adapt it, redraw from it, or just read it for their own understanding?*

## Examples

### module resource
```
Title: Database System Concepts, ch. 7 | Type: Book | Source/Author: Silberschatz, A., Korth, H., & Sudarshan, S. (2020) | Tier: 1 | Link/Citation: https://example.com/database-system-concepts-ch7 | Relevance note: Supports the 'การทำ Normalization ถึง 3NF' topic in module 2's outline. | Intended use: Visual reference — redraw the functional-dependency diagram (fig. 7.3) as the slide's key visual.
```

### module resource, denser subject (relevance note still brief)
```
Title: Brewer's Conjecture and the Feasibility of Consistent, Available, Partition-Tolerant Web Services | Type: Paper | Source/Author: Gilbert, S., & Lynch, N. (2002). ACM SIGACT News, 33(2). | Tier: 1 | Link/Citation: https://dl.acm.org/doi/10.1145/564585.564601 | Relevance note: Proves the CAP theorem. | Intended use: Cite directly — back the slide narration's statement of the CAP tradeoff and the assessment item testing it.
```
Not, for the relevance note field: "proves the CAP theorem, which states that a distributed system can provide at most two of consistency, availability, and partition tolerance, a foundational result this module uses to explain the trade-offs between..." — the relevance note points at what the source contributes; it doesn't re-teach the concept the module itself already covers.

### module resource, background reading
```
Title: Designing Data-Intensive Applications, ch. 9 | Type: Book | Source/Author: Kleppmann, M. (2017) | Tier: 2 | Link/Citation: https://example.com/ddia-ch9 | Relevance note: Broader consistency-model background behind the module's simplified CAP explanation. | Intended use: Background reading — grounds teaching-faculty's framing of the tradeoff; not cited or quoted in the slide script or assessment.
```