I'm putting together a course. The full brief is in course-input.txt in this folder — it's a
short plain-text note with just three labeled fields (labels may be in English or Thai):

- **target learner** — who they are, their background/experience level, and what they
  already know coming in
- **tools** — what tooling or setup the course should assume or stay agnostic to
- **pain point** — the specific problem or gap they're struggling with right now

Read the three fields and design the rest of the course yourself from that context: work
out the subject/domain, the learning objectives, and how long the course should run from what
the target learner, tools, and pain point actually imply, not from any assumption of your own
that isn't grounded in those three fields.

The note may not state an output language explicitly. If it doesn't, write the course in
whatever language the body of the note itself is written in (ignore the language of the field
labels — a Thai label like "กลุ่มผู้เรียน:" in front of an English sentence doesn't mean write
in Thai, it means the field it's labeling is in English). If the note's body mixes languages,
go with whichever one carries most of the actual content. If the note does state a language
outright, use that instead.

Can you build the whole package for me? I need the course overview, the module breakdown,
the slides with what I should say on each one, and a quiz for each module.

Give the course a real name at the top, and a proper description under it — a paragraph
that tells someone browsing it what the course actually covers, how it's laid out, and who
it's for. Not one line.

Also tell me what course (or book, or syllabus) you used as your reference point for the
overall structure — name it, say where it's from, and what you kept vs. changed for this
course. Not a from-scratch design with nothing to compare it to.

Build the slides on real sources. Where a slide says something someone would want to check
— a number, a rule of thumb, a "best practice" — link the doc or the book you got it from
right there in the narration. Separately, at the end of each module's write-up (not buried
inside the slides), give me a proper source list for that module — full citation, which
tier it is (1 = primary/official docs, 2 = solid secondary, 3 = general), one line on why
it's relevant to this module specifically, and what you actually used it for. A couple of
solid ones per module is fine. Please don't make any up; if you can't point to something
real, say it plainly instead of inventing a citation.

And make the script long enough to actually fill the time. If a module says 60 minutes, I
need roughly 60 minutes of talking, not fifteen. Check the beat timings add up before you
hand it over.

Please write it out as these files so it drops straight into our template:

**course_information.md** — with these sections, in this order: Learner Profile,
Learning Objectives, Course Basics, Reference Course, Course Outline.

Under Course Basics, give me `**Course Name:**` and `**Course Description:**` as their own
labeled lines (on top of the course name already sitting at the very top of the document as
its title) — don't make me infer the description from prose elsewhere.

Under Reference Course, one line with these fields: `Title: ... | Type: course/book/syllabus
| Source/Author: ... | Tier: 1/2/3 | Link/Citation: ... | Adaptation note: ...`. If you
genuinely couldn't find anything worth adapting from, say so plainly instead of forcing a
weak match.

Under Course Outline put one `### Module N: <title>` per module, and inside each a
`**Duration:**` line, a short paragraph on what the module does, and an `**Outline:**`
bullet list of its topics with rough timings. For each topic, don't just name it — break
down what it's actually built from, one sub-bullet per piece, each tagged with what kind of
thing it is: `fact`, `concept`, `principle`, `rule`, `procedure`, `interpersonal skill`,
`attitude`, or `activity`. A topic that only teaches one bare fact probably belongs folded
into a neighboring topic, not its own entry. Where a topic depends on something outside the
topic right above it — something the learner's supposed to already have coming in, or
something taught in an earlier module — say so on that topic with a `prereq:` note, and say
which kind of dependency it is (already-has vs. taught-earlier-elsewhere). Skip the note
when the only dependency is whatever topic is immediately above it — that's implied by the
order already. Then, right after each module's outline, give me that module's source list
as its own labeled block (see the sourcing paragraph above) — don't fold it into the slide
script, I want it sitting next to the outline it backs.

**modules/<module folder name>/slide-script.json** — an array, one object per slide,
with exactly these keys, no others:

    "Slide No.", "Slide Title", "Slide Type",
    "Slide Content (เนื้อหาบนสไลด์)",
    "Slide Script (บทบรรยาย)"

"Slide Content" is what actually appears on the slide, one element per line starting with
a tag — [heading], [bullet], [code], [table] for text, [image], [diagram], [chart],
[screenshot] for anything visual (and for those, spell out in words what the visual
actually shows — I need to be able to picture it without seeing the deck). Don't invent
any tag outside that list. "Slide Script" is the narration, broken into beats that each
start with a rough duration like [~30s].

**modules/<module folder name>/assessment.json** — an object with "quiz_id", "module",
"pass_score" and "questions", where each question has id, type, question, options, answer,
score. Use "single_choice" as the type string for a multiple-choice question, and
"true_false" for a true/false one — those exact strings, so it matches our grader. For
"single_choice", "options" is the list of choices the learner picks from — four of them —
and "answer" has to match one of those choices exactly. For "true_false", drop "options"
entirely and make "answer" a real boolean (`true`/`false`), not the string "true". Please
don't hand me a multiple-choice question with no choices under it; I can't put that in
front of a class. "pass_score" is always a percentage from 1 to 100, never a raw point
total.

Size the module count to the course's stated total duration rather than a fixed number —
enough modules to cover the ground without any single one running long, each roughly
15-20 slides, 10 questions per quiz. Thanks!
