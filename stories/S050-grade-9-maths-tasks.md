Ticket: S050
Title: Grade 9 Maths Tasks
Status: In Progress
Story Points: 121
Last Updated: 2026-11-29 06:14:21
---

# User Voice

As a parent, I want a set of tasks to help my grade 9 child practise the mathematics he is learning in school, so that
he understands it better, performs better on tests, and can build on it as the subject becomes more complex.

As a child, I want to work each question out on paper, enter only what it asks for, and see a worked solution when I
get it wrong, so that I learn the method rather than just the answer.

The work follows the Ontario grade 9 course, MTH1W
(https://www.dcp.edu.gov.on.ca/en/curriculum/secondary-mathematics/courses/mth1w), with JensenMath
(https://www.jensenmath.ca/math9-unit-1) as a further source of question shapes. The question shapes for each task
type, taken from his worksheets and tests, are in the child story for that type.

# Behaviour

## Done

- [x] S050.1 to S050.8 are done, and the full test suite passes on the epic branch.
- [ ] One client group can be given an `equations`, an `exponents`, an `inequalities`, and a `word_problems` task, set
      up and reviewed only through the portal, with no pool or policy file edited by hand.

# Child stories

| Ticket | Title | Points | Depends on |
| --- | --- | --- | --- |
| S050.1 | Maths answer spike | 8 | none |
| S050.2 | Maths quiz and equations | 21 | S050.1 |
| S050.3 | Exponents | 8 | S050.2 |
| S050.4 | Inequalities | 13 | S050.2 |
| S050.5 | Word problem pools and quiz | 21 | S050.2 |
| S050.6 | Maths task and attempt pages | 21 | S050.3, S050.4, S050.5 |
| S050.7 | Word problem pool editor, MCP tools, and samples | 21 | S050.3, S050.4, S050.5 |
| S050.8 | Maths pattern summary | 8 | S050.6 |

# Notes

## Orchestration

This epic is built by a coordinating agent (Opus, medium effort) that hands each child story to a subagent (Sonnet,
medium effort). Asking the coordinator to implement S050 is the permission to commit described here. It overrides the
"never commit" rule in AGENTS.md for this epic only.

- The coordinator creates the branch `s050-grade-9-maths` from `main`. Each child gets a branch from the current tip
  of the epic branch, named after its file, such as `s050.3-exponents`, in its own git worktree.
- A child starts only when every story it depends on has been squash-merged onto the epic branch and the full suite
  has passed there. S050.3, S050.4, and S050.5 run in parallel, then S050.6 and S050.7, then S050.8.
- Each subagent reads AGENTS.md, `GLOSSARY.md`, this epic, its own story, and the stories it depends on. It may
  commit as often as it likes on its own branch. It runs the tests for its area, with node-only and browser tests
  included, and writes its story's Implementation section. It does not run the whole Docker suite.
- The coordinator reviews each finished branch against its story's Behaviour, then squash-merges it onto the epic
  branch as one commit named after the story, such as `S050.3 Exponents`. Branches that finish together are merged one
  at a time. The later one is rebased onto the new tip and retested by its subagent first. The coordinator then runs
  the full suite on the epic branch, outside the sandbox and in the background, and fixes or sends back any failure
  before starting dependent stories.
- Nothing is pushed. Merging the epic branch onto `main` is done by the parent after acceptance testing, as one
  `--no-ff` merge. If `main` has moved, merge `main` into the epic branch first and resolve conflicts there.
- If a subagent fails twice on the same problem, the coordinator fixes it itself.
- The coordinator may decide anything this epic leaves open, without asking, including the spike's choices and its
  fallback in S050.1. A decision that changes what the parent sees is recorded in the child's Behaviour as
  *Changed in implementation:* or *Added in implementation:*, so the parent reviews it at acceptance.
- Each child's status moves Refined → In Progress → Done as it is merged. The epic is Done after acceptance.

## Out of scope

- Help lessons on the rules and methods. That is a later epic, like S045 and S049.
- A large word problem pool. S050.7 provides the tools and a few examples. Writing a full pool is configuration work
  for later, done with the MCP tools.
- Practice and required-practice modes (S039, S042), number-line answers for inequalities, negative exponents, and any
  check of a word problem's wording. Pool checks are algebraic only.
- Marking the child's working. He works on paper and enters only what each question asks for.

## Sizing

121 points, well past 21, so this is an epic. The spike (S050.1) carries the risk the rest does not: a structured maths
field that has to run offline, be testable, and convert reliably into something the server can mark. It is accepted
first so that a fallback costs one story, not seven. The quiz page and the first task type (S050.2) are one story,
because neither can be accepted without the other. The task types then split along features the child sees, so three
subagents can build them at once. The portal work is split between task and attempt pages (S050.6) and the pool
editor with the MCP tools (S050.7), so those two can also run in parallel.
