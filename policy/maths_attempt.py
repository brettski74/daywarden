"""A maths attempt's page (S050.6): its runs, each question in order with every try he made.

The same data answers the MCP attempt tool, so every maths expression is LaTeX, as it was stored. A question has the
question itself, the right answers, each try, and the worked solution the child would have seen. A try has the answers
he gave, what the marker said (``right``, ``form`` for the right value in the wrong form, or ``wrong``), its hint, and the
points it earned or that it ran out of time.

A word problem's try holds his variables (the letter and the quantity it stands for), his equations, and his answers. A
formula problem's holds his isolated equation and his answer. Every other type's holds the answers as typed.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping

from policy.attempt_figures import MATHS_TYPES, figures
from policy.maths_marking import FORM, RIGHT, WRONG
from policy.parts_of_speech import POINTS
from policy.quiz import CORRECT, INCORRECT, TIMEOUT
from policy.tasks import Attempt

OUTCOMES = {CORRECT: "Correct", INCORRECT: "Incorrect", TIMEOUT: "Timed out"}
VERDICTS = {RIGHT: "Right", FORM: "Right value, wrong form", WRONG: "Wrong"}


def maths_runs(attempt: Attempt, stamp: Callable[[str], str]) -> dict | None:
    """Return a maths attempt's runs for its page: the last run, then each earlier run in order.

    None when the attempt is not a maths attempt or holds no record of one.
    """
    detail = attempt.detail if isinstance(attempt.detail, Mapping) else {}
    questions, runs = detail.get("questions"), detail.get("runs")
    if attempt.task_type not in MATHS_TYPES or not isinstance(questions, list) or not isinstance(runs, list) or not runs:
        return None
    shown = []
    for run in runs:
        if not isinstance(run, Mapping):
            continue
        number = run.get("run")
        mine = [item for item in questions if isinstance(item, Mapping) and item.get("run") == number]
        found = figures(attempt.task_type, detail, number)
        expired = run.get("expired")
        shown.append(
            {
                "run": number,
                "expired": stamp(expired) if isinstance(expired, str) else None,
                "figures": None if found is None else found.as_json(),
                "questions": [_question(item) for item in mine],
            }
        )
    if not shown:
        return None
    return {"last": shown[-1], "expired": shown[:-1]}


def _list(value: object) -> list:
    return value if isinstance(value, list) else []


def _text(value: object) -> str:
    return value if isinstance(value, str) else ""


def _ms(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, round(value))


def _question(question: Mapping) -> dict:
    outcome = question.get("outcome")
    kind = question.get("kind")
    layout = kind if kind in ("word", "formula") else "maths"
    tries = [each for each in _list(question.get("tries")) if isinstance(each, Mapping)]
    shown = [_try(question, layout, each, number, outcome, number == len(tries)) for number, each in enumerate(tries, 1)]
    if outcome == TIMEOUT and not tries:
        # The question closed with no try sent, so the only thing to show is that he ran out of time.
        shown.append(_empty_try(question, layout))
    asked = [item for item in _list(question.get("quantities")) if isinstance(item, Mapping) and item.get("asked")]
    expected = [_text(item) for item in _list(question.get("shown") or question.get("answers"))]
    made = {
        "layout": layout,
        "pattern": _text(question.get("pattern")),
        "latex": _text(question.get("latex")),
        "prompt": _text(question.get("prompt")),
        "outcome": outcome if outcome in OUTCOMES else None,
        "outcome_label": OUTCOMES.get(outcome, "Not answered yet"),
        "points": question.get("points") if isinstance(question.get("points"), (int, float)) else 0,
        "allowed_ms": _ms(question.get("allowed_ms")),
        "answers": [{"label": _answer_label(layout, question, asked, at), "latex": text} for at, text in enumerate(expected)],
        "tries": shown,
        "steps": [{"note": _text(step.get("note")), "latex": _text(step.get("latex"))} for step in _list(question.get("steps")) if isinstance(step, Mapping)],
    }
    if layout == "word":
        made["text"] = _text(question.get("text"))
        made["right_model"] = _reference(question)
    elif layout == "formula":
        made["text"] = _text(question.get("text"))
        made["formulas"] = [_text(item) for item in _list(question.get("formulas"))]
        made["right_model"] = {"isolated": _text(question.get("isolated"))}
    return made


def _answer_label(layout: str, question: Mapping, asked: list, at: int) -> str:
    if layout == "word" and at < len(asked):
        unit = _text(asked[at].get("unit"))
        return f"{_text(asked[at].get('name'))}{f' ({unit})' if unit else ''}"
    if layout == "formula":
        return _text(question.get("isolate")) or ""
    fields = _list(question.get("fields"))
    if at < len(fields) and isinstance(fields[at], str):
        return fields[at]
    letter = question.get("letter")
    return f"{letter} =" if isinstance(letter, str) and letter else ""


def _reference(question: Mapping) -> dict:
    """Return the variables, and the equations, of the problem's own solution."""
    quantities = [item for item in _list(question.get("quantities")) if isinstance(item, Mapping)]
    names = {}
    for letter in question.get("variables") or {}:
        for item in quantities:
            if _text(item.get("value")).strip() == letter:
                names[letter] = _text(item.get("name"))
                break
    return {
        "variables": [{"letter": letter, "name": names.get(letter, "")} for letter in (question.get("variables") or {})],
        "equations": [_text(item) for item in _list(question.get("equations"))],
    }


def _try(question: Mapping, layout: str, sent: Mapping, number: int, outcome: object, last: bool) -> dict:
    verdict = sent.get("verdict") if sent.get("verdict") in VERDICTS else WRONG
    timeout = last and outcome == TIMEOUT
    points = POINTS[min(number, len(POINTS)) - 1] if verdict == RIGHT and not timeout else 0
    shown = {
        "verdict": verdict,
        "verdict_label": VERDICTS[verdict],
        "hint": _text(sent.get("hint")),
        "points": points,
        "timeout": timeout,
        "taken_ms": _ms(sent.get("received_ms")),
    }
    given = sent.get("answers")
    if layout == "word" and isinstance(given, Mapping):
        asked = [item for item in _list(question.get("quantities")) if isinstance(item, Mapping)]
        quantities = [_text(item.get("name")) for item in asked]
        shown["variables"] = [
            {"letter": _text(row.get("letter")), "name": quantities[row["quantity"]] if _index(row.get("quantity"), len(quantities)) else ""}
            for row in _list(given.get("variables"))
            if isinstance(row, Mapping)
        ]
        shown["equations"] = [_text(item) for item in _list(given.get("equations"))]
        shown["answers"] = [{"label": "", "latex": _text(item)} for item in _list(given.get("answers"))]
    elif layout == "formula" and isinstance(given, Mapping):
        shown["isolated"] = _text(given.get("isolated"))
        shown["answers"] = [{"label": _text(question.get("isolate")), "latex": _text(given.get("answer"))}]
    else:
        shown["answers"] = [{"label": "", "latex": _text(item)} for item in _list(given)]
    return shown


def _index(value: object, size: int) -> bool:
    return isinstance(value, int) and not isinstance(value, bool) and 0 <= value < size


def _empty_try(question: Mapping, layout: str) -> dict:
    shown = {
        "verdict": WRONG,
        "verdict_label": "No answer",
        "hint": "",
        "points": 0,
        "timeout": True,
        "taken_ms": _ms(question.get("allowed_ms")),
        "answers": [],
    }
    if layout == "word":
        shown.update(variables=[], equations=[])
    return shown
