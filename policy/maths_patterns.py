"""Maths patterns across attempts (S050.8): how each pattern, rule, or problem has gone for one type.

One row is one pattern for equations and inequalities, one rule for exponents, and one problem for word problems
(a word problem or a formula problem, named by its text). An exponent question counts once for each rule it used.

Every finished question of every chosen attempt of the type counts: questions in expired runs, and in abandoned,
unfinished, and in-progress attempts. A question still showing has no outcome and waits until it has one.

For each row:

- ``asked``: the questions.
- ``first``: right on the first try. ``later``: right on a later try, after a wrong try or a right value in the wrong form.
- ``form``: tries that had the right value in the wrong form, in any question.
- ``missed``: questions that ended with no points, wrong or timed out.
- ``median_ms``: the median time, from issue to the answer that was right, of the questions he got right.
"""

from __future__ import annotations

import statistics
from collections.abc import Callable, Mapping, Sequence
from datetime import date

from policy.attempt_figures import MATHS_TYPES
from policy.attempt_trends import Period, View, chosen
from policy.maths_admin import label
from policy.maths_marking import FORM
from policy.quiz import CORRECT, INCORRECT, OUTCOMES, TIMEOUT
from policy.tasks import Attempt

OUTCOME_WORDS = {CORRECT: "Right", INCORRECT: "Wrong", TIMEOUT: "Timeout"}
TYPE_WORDS = {"equations": "equations", "exponents": "exponents", "inequalities": "inequalities", "word_problems": "word problems"}


def _ms(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return max(0, round(value))


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def keys_of(task_type: str, question: Mapping) -> list[tuple[str, str]]:
    """Return the ``(key, label)`` of each row a question counts in."""
    if task_type == "word_problems":
        text = " ".join(_text(question.get("text")).split())
        return [(text, text)] if text else []
    pattern = _text(question.get("pattern"))
    names = pattern.split("+") if task_type == "exponents" else [pattern]
    return [(name, label(name)) for name in names if name]


def _right_time(question: Mapping) -> int | None:
    tries = [each for each in question.get("tries", []) if isinstance(each, Mapping)] if isinstance(question.get("tries"), list) else []
    return _ms(tries[-1].get("received_ms")) if tries else None


def _first_try(question: Mapping, tries: list) -> bool:
    found = question.get("correct_try")
    if isinstance(found, int) and not isinstance(found, bool):
        return found == 1
    return len(tries) == 1


def patterns(
    attempts: Sequence[Attempt],
    task_type: str,
    view: View,
    period: Period,
    today: date,
    started: Callable[[Attempt], str],
) -> dict:
    """Return the rows of one maths type over the chosen attempts, each with its questions newest first.

    A question lists its attempt, its text as LaTeX (or the problem's words), its outcome, its tries, and how many of
    them were the right value in the wrong form. ``attempts`` describes each attempt listed by id.
    """
    found: dict[str, dict] = {}
    described: dict[str, dict] = {}
    newest_first = sorted(attempts, key=lambda each: (each.started_at.replace(tzinfo=None), each.id), reverse=True)
    for attempt in newest_first:
        if attempt.task_type != task_type or task_type not in MATHS_TYPES or not chosen(attempt, view, period, today):
            continue
        detail = attempt.detail if isinstance(attempt.detail, Mapping) else {}
        questions = detail.get("questions")
        if not isinstance(questions, list):
            continue
        for number, question in reversed(list(enumerate(questions))):
            if not isinstance(question, Mapping) or question.get("outcome") not in OUTCOMES:
                continue
            outcome = question["outcome"]
            tries = [each for each in question.get("tries", []) if isinstance(each, Mapping)] if isinstance(question.get("tries"), list) else []
            form = sum(1 for each in tries if each.get("verdict") == FORM)
            shown = {
                "attempt": attempt.id,
                "number": number + 1,
                "layout": "maths" if question.get("kind") not in ("word", "formula") else question["kind"],
                "latex": _text(question.get("latex")),
                "text": _text(question.get("text")),
                "outcome": outcome,
                "outcome_label": OUTCOME_WORDS[outcome],
                "tries": len(tries),
                "form_tries": form,
            }
            for key, name in keys_of(task_type, question):
                row = found.setdefault(
                    key,
                    {"key": key, "label": name, "asked": 0, "first": 0, "later": 0, "form": 0, "missed": 0, "times": [], "questions": []},
                )
                row["asked"] += 1
                row["form"] += form
                if outcome == CORRECT:
                    row["first" if _first_try(question, tries) else "later"] += 1
                    taken = _right_time(question)
                    if taken is not None:
                        row["times"].append(taken)
                else:
                    row["missed"] += 1
                row["questions"].append(shown)
            described.setdefault(str(attempt.id), {"started": started(attempt), "task": attempt.task})
    rows = []
    for key in sorted(found, key=lambda each: found[each]["label"].lower()):
        row = found[key]
        times = row.pop("times")
        row["missed_percent"] = round(100 * row["missed"] / row["asked"])
        row["median_ms"] = statistics.median(times) if times else None
        rows.append(row)
    return {"rows": rows, "attempts": described}


def no_questions(task_type: str, client: str) -> str:
    return f"No {TYPE_WORDS.get(task_type, task_type)} questions for {client} in this period."
