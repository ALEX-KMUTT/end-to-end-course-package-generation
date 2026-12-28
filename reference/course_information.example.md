---
course_name: null
module_count: 0
updated: null
---

<!--
USAGE — this is the fixed structure for course_information.md. Any skill writing to
that file follows this exactly, never re-wording a heading or restructuring a section.
Sections and modules are identified purely by heading text/level below -- no HTML
anchor comments -- so headings must match byte-for-byte and never be renamed or reordered.

- If course_information.md doesn't exist yet, create it as a copy of everything in this
  file BELOW this USAGE comment block (frontmatter + every heading present, `{placeholder}`
  text still in sections you don't own) -- never copy this comment block itself into
  course_information.md -- then fill in only the sections you own.
- Replace `{placeholder}` text with real content; keep every `## Heading` / `### Heading`
  / `#### Heading` string byte-for-byte as shown here.
- Revising a section: replace only the content under that section's own heading, up to
  the next heading of the same or higher level; leave every other section's existing
  text untouched.
- Module N's outline (plain markdown bullets) and its resources both live under that
  module's own `### Module N: {module name}` heading — never a separate top-level
  resources section.
- Add more `### Module N: {module name}` blocks following the same shape for courses
  with more than 2 modules; delete unused ones for courses with fewer.
- If `course-research` found no adequate core reference to adapt, replace the
  `Reference Course` section's fields line with the single line:
  `None found — outline drafted directly from cleared objectives, using course-research's supporting sources instead.`
- How it reads: this file is the finished course document and its reader is a learner or a
  colleague — write every section as content for that reader. Describe the course, never the
  work of producing it:
  - No cross-reference to another section's numbering. An objective states what the learner
    will be able to do; it does not cite "Objective 3". Keep any objective-to-module mapping as your own working record.
  - An input that arrived empty is written by leaving it out -- never state that a
    constraint, requirement, or preference was absent.
  - No note-taking shorthand: no counts, arrows, or "+" joining two ideas where a sentence
    belongs.
  - Nothing in the file but the document itself -- no markers, tags, or scaffolding left
    over from producing it.
-->

# {course name}

## Learner Profile

{learner profile prose}

## Learning Objectives

{learning objective prose}

## Course Basics

**Course Name:** {course name}
**Course Description:** {course description}

## Reference Course

Title: {reference title} | Type: {course/book/syllabus/ToC} | Source/Author: {source} | Tier: {1/2/3} | Link/Citation: {link or citation} | Adaptation note: {what was kept, dropped, added, or recalibrated to fit this course's cleared objectives and learner profile}

## Course Outline

### Module 1: {module name}

**Duration:** {module duration}

{module description}

**Outline:**

- {topic name} ({~duration}; prereq: none)
  - concept: {element text}
  - fact: {element text}

#### Module 1 Resources

- {citation} — Tier {1/2/3}. {relevance note}. Intended use: {use}.

### Module 2: {module name}

**Duration:** {module duration}

{module description}

**Outline:**

- {topic name} ({~duration}; prereq: module 1 topic 1, {name} — in-program dependency)
  - procedure: {element text}

#### Module 2 Resources

- {citation} — Tier {1/2/3}. {relevance note}. Intended use: {use}.
