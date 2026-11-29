"""The maths quiz every grade 9 maths task type shares: generated questions, tries, points, and the run.

A maths task type is one ``Kind``. It says which body fields it has beyond the shared ones, and how
to generate one question. Everything else is here and in ``policy.maths_quiz_page``: the timer, the
tries, the points, marking, pass and fail, the stored record, resuming after a reload. To add a task
type, write a ``Kind`` and register it in ``policy.maths_kinds``. The equations task is the first
(``policy.maths_equations``).

A question is generated when it is issued and stored whole on the attempt, with its answers and
worked solution, so a reload brings back the same question and the attempt page can show it without
generating anything. ``Kind.generate`` returns a mapping with:

``latex``     the question as LaTeX. No question repeats in an attempt, judged by this text.
``prompt``    the line saying what is asked and in what answer form.
``letter``    the letter on the answer fields (``x =``).
``form``      the answer form for ``policy.maths_marking`` (exact, fraction, decimal:2, exponent).
``answers``   the expected answers, as LaTeX, one per solution.
``shown``     the answers as the child should see them (decimals rounded), when they differ.
``steps``     the worked solution: a list of ``{"note": text, "latex": maths}``.
``level``     the time multiplier. The time allowed is ``level`` times the task's ``timeout``.
``pattern``   the name of the pattern that made it.
``fields``    optional: a label for each answer field. The page then shows exactly those fields, with no
              Add solution button, and the question's ``letter`` is not used.
``tools``     optional: extra toolbar buttons, each ``{label, text, typed, title}``. ``typed`` buttons are
              pressed like keys, the others insert their LaTeX.

Tries and points: three tries are worth 1, 0.5 and 0.25 points. A try is one submit of the whole set
of answers. A wrong value on the third try or later ends the question with 0 points. A right value in
the wrong form never ends it, and from the third try on it gives another try worth 0.25 until the
time runs out. The run, its pass and fail, and its timer are the parts of speech ones, in
``policy.parts_of_speech``, with ``maximum_questions`` in place of the runnable size.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from policy import maths, maths_marking, parts_of_speech, sentence_pools
from policy.quiz import CORRECT, INCORRECT, TIMEOUT, StaleQuestion, duration, is_whole, stamp

WRONG = parts_of_speech.WRONG
FORM = "form"
POINTS = parts_of_speech.POINTS
TRIES_FOR_POINTS = len(POINTS)
DEFAULT_REQUIRED = 7
DEFAULT_MAXIMUM = 10
LONGEST_RUN = 50

COUNT_KEYS = frozenset({"timeout", "correct_answers_required", "minimum_questions", "maximum_questions"})
NOTHING_TO_SUBMIT = "enter an answer before submitting"


@dataclass(frozen=True)
class Kind:
    """What one maths task type adds to the shared quiz.

    ``parse_fields`` checks the body's own fields and returns them in the form a run stores. It
    raises ``ValueError`` naming the field. Parsing what it returned gives the same fields back.
    ``generate`` takes those fields and a random generator and returns the question. A type whose
    answer is not a set of values (inequalities and intervals) gives ``mark``, which takes the stored
    question and the contents of the answer fields and returns a ``maths_marking.Marked``.
    """

    type: str
    label: str
    keys: frozenset[str]
    default_timeout: str
    parse_fields: Callable[[Mapping], dict]
    generate: Callable[[Mapping, random.Random], dict]
    mark: Callable[[Mapping, list[str]], maths_marking.Marked] | None = None
    # A type that draws its questions from pools of its own (word problems) differs in four ways.
    # ``settings`` reads a whole body, pools included, or a run's stored settings, and returns
    # ``Settings``. ``fields`` checks the body's fields with no pool files read. ``session`` is the
    # ``Session`` subclass that issues and marks its questions. ``page`` names the module whose
    # ``document(label, session, config, note, line)`` is the question page.
    settings: Callable[[Mapping], "Settings"] | None = None
    fields: Callable[[Mapping], object] | None = None
    session: type | None = None
    page: str | None = None


@dataclass(frozen=True)
class Settings:
    """One run's settings: the task type's own fields, and the shared timer and targets. ``timeout`` is in milliseconds."""

    fields: Mapping
    timeout: int
    required: int
    minimum_questions: int
    maximum_questions: int


def parse_settings(kind: Kind, body: object) -> Settings:
    """Check a task body for ``kind`` and return its settings. Raises ``ValueError`` naming the task field."""
    if not isinstance(body, Mapping):
        raise ValueError("body must be a mapping")
    if kind.settings is not None:
        return kind.settings(body)
    unknown = sorted(set(body) - COUNT_KEYS - kind.keys)
    if unknown:
        raise ValueError(f"{unknown[0]}: unknown setting")
    fields = kind.parse_fields(body)
    timeout = duration(body.get("timeout", kind.default_timeout), "timeout")
    maximum = body.get("maximum_questions", DEFAULT_MAXIMUM)
    if not is_whole(maximum) or not 1 <= maximum <= LONGEST_RUN:
        raise ValueError(f"maximum_questions: must be a whole number from 1 to {LONGEST_RUN}")
    required = body.get("correct_answers_required", min(DEFAULT_REQUIRED, maximum))
    least = body.get("minimum_questions", required)
    for field, value in (("correct_answers_required", required), ("minimum_questions", least)):
        if not is_whole(value) or not 1 <= value <= maximum:
            raise ValueError(f"{field}: must be a whole number from 1 to {maximum} (maximum_questions)")
    return Settings(fields, timeout, int(required), int(least), int(maximum))


def snapshot(kind: Kind, settings: Settings, body: Mapping) -> dict:
    """Return the settings stored on a run, which ``parse_settings`` reads back."""
    timeout = body.get("timeout", kind.default_timeout)
    return {
        **settings.fields,
        "timeout": timeout if isinstance(timeout, str) else kind.default_timeout,
        "correct_answers_required": settings.required,
        "minimum_questions": settings.minimum_questions,
        "maximum_questions": settings.maximum_questions,
    }


@dataclass(frozen=True)
class Judged:
    """What the server decided about one try.

    ``outcome`` is ``wrong`` while the question is waiting for another try, whether the value was
    wrong or only the form was (``form`` is true then). ``verdict`` is ``pass`` or ``failure`` when
    this try ends the run.
    """

    outcome: str
    attempt: int
    hint: str
    form: bool
    question: Mapping
    verdict: str | None


class Session(parts_of_speech.Session):
    """The maths record on one attempt, for one task type."""

    def __init__(
        self,
        kind: Kind,
        detail: Mapping,
        body: Mapping,
        rng: random.Random | None = None,
        root: Path | None = None,
    ) -> None:
        self.kind = kind
        super().__init__(detail, body, rng, root)

    def parse(self, body: object) -> Settings:
        return parse_settings(self.kind, body)

    def snapshot(self, settings: Settings) -> dict:
        return snapshot(self.kind, settings, self.body)

    def remaining(self) -> list[int]:
        """Return the numbers of the questions this run may still ask, which is all there is room for."""
        asked = self.detail["runs"][-1].get("asked") or []
        return list(range(self.settings.maximum_questions - len(asked)))

    def issue(self, now: datetime) -> dict:
        """Return the open question, or generate the next one."""
        self.visit(now)
        pending = self.pending
        if pending is not None:
            return pending
        if self.verdict() is not None or not self.remaining():
            raise ValueError("this run is finished")
        seen = {item["latex"] for item in self.questions if item.get("type") == self.kind.type}
        for _ in range(200):
            made = self.kind.generate(self.settings.fields, self.rng)
            if made["latex"] not in seen:
                break
        else:
            raise RuntimeError("could not generate a question that was not asked before")
        asked = self.detail["runs"][-1].setdefault("asked", [])
        asked.append(len(asked))
        question = {
            "run": self.run,
            "index": len(asked) - 1,
            "type": self.kind.type,
            **made,
            "tries": [],
            "outcome": None,
            "correct_try": None,
            "points": None,
            "allowed_ms": sentence_pools.allowed_ms(made["level"], self.settings.timeout),
            "issued": stamp(now),
        }
        self.questions.append(question)
        self.touch(now)
        return question

    def read_fields(self, sent: object) -> list[str]:
        """Return the contents of the answer fields, trimmed and in order, empty ones included.

        The numbers in a refusal ("answer 2 cannot be read") are the fields' own, so the empty ones stay
        until marking. Raises ``ValueError`` to refuse the try.
        """
        if not isinstance(sent, list) or not all(isinstance(item, str) for item in sent):
            raise ValueError("a try lists the contents of the answer fields as text")
        fields = [item.strip() for item in sent]
        if len([item for item in fields if item]) > maths_marking.MAX_ANSWERS or len(fields) > 4 * maths_marking.MAX_ANSWERS:
            raise ValueError(f"there are more than {maths_marking.MAX_ANSWERS} answers")
        if any(len(item) > maths.MAX_LENGTH for item in fields):
            raise ValueError("an answer is too long")
        return fields

    def typed(self, fields):
        """Return what a try holds of what he typed, which is empty when he typed nothing."""
        return [item for item in fields if item]

    def question_view(self, question: Mapping) -> dict:
        """Return what the page is sent of an open question: never its answers or steps."""
        return {
            "latex": question["latex"],
            "prompt": question["prompt"],
            "letter": question["letter"],
            "single": bool(question.get("single")),
            "fields": question.get("fields"),
            "tools": question.get("tools"),
        }

    def solution(self, question: Mapping) -> dict:
        """Return what the page shows once a question has ended."""
        return solution(question)

    def mark(self, question: Mapping, fields: list[str]) -> maths_marking.Marked:
        """Mark the contents of the answer fields. Raises ``ValueError`` when one cannot be read, which refuses the try."""
        try:
            if self.kind.mark is not None:
                return self.kind.mark(question, fields)
            return maths_marking.mark_answers(question["form"], question["answers"], fields, question.get("letter"))
        except maths.MathError as problem:
            raise ValueError(str(problem)) from None

    def answer(self, now: datetime, number: object, answers: object, *, expired: bool) -> Judged:  # type: ignore[override]
        """Judge a try the server received now.

        ``answers`` is the contents of the answer fields. ``expired`` means the page's timer ran out
        and it sent what the fields held. A try that arrives after the deadline is a timeout
        whatever it holds. A try with no answer, or one that cannot be read, is refused without
        using a try unless the timer sent it or it is late.
        """
        self.resume(now)
        pending = self.pending
        if pending is None or number != len(self.questions) - 1:
            raise StaleQuestion("that question is no longer waiting for an answer")
        fields = self.read_fields(answers)
        typed = self.typed(fields)
        late = self.late(pending, now)
        tries = pending["tries"]
        forced = late or expired
        if not forced and not typed:
            raise ValueError(NOTHING_TO_SUBMIT)
        marked = maths_marking.Marked(maths_marking.WRONG)
        if typed:
            try:
                marked = self.mark(pending, fields)
            except ValueError:
                if not forced:
                    raise
        attempt = len(tries) + 1
        if typed:
            tries.append(
                {
                    "answers": typed,
                    "verdict": marked.kind,
                    "hint": marked.hint,
                    "expired": expired,
                    "received_ms": self.taken_ms(pending, now),
                }
            )
        if late or (expired and marked.kind != maths_marking.RIGHT):
            outcome = TIMEOUT
        elif marked.kind == maths_marking.RIGHT:
            outcome = CORRECT
        elif marked.kind == maths_marking.WRONG and attempt >= TRIES_FOR_POINTS:
            outcome = INCORRECT
        else:
            outcome = WRONG
        if outcome != WRONG:
            pending.update(
                outcome=outcome,
                correct_try=attempt if outcome == CORRECT else None,
                points=POINTS[min(attempt, TRIES_FOR_POINTS) - 1] if outcome == CORRECT else 0,
            )
        self.touch(now)
        verdict = None if outcome == WRONG else self.verdict()
        return Judged(outcome, attempt, marked.hint, marked.kind == maths_marking.FORM, pending, verdict)


def solution(question: Mapping) -> dict:
    """Return what the page shows once a question has ended: the answers, and the worked solution."""
    letter = question.get("letter") or ""
    shown = question.get("shown") or question["answers"]
    return {
        "answers": [f"{letter}={item}" if letter else item for item in shown],
        "steps": [dict(step) for step in question["steps"]],
    }
