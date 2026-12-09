"""Sentence types confusions across attempts, and one sentence types attempt's runs (S051.2).

A choice is the type he chose on one try. It belongs to the sentence's type as
the attempt recorded it. Every try that chose a type counts, whatever run it
was in and however its attempt ended. A try that sent no choice, such as the
one the timer sends when the bar empties, and a sentence that timed out with no
try, count nothing.
"""

from __future__ import annotations

import math
from collections import Counter
from collections.abc import Callable, Iterable, Mapping, Sequence
from dataclasses import dataclass
from datetime import date, datetime

from policy.attempt_figures import figures
from policy.attempt_trends import NONE, Period, View, chosen
from policy.quiz import CORRECT, INCORRECT, TIMEOUT
from policy.sentence_pools import SENTENCE_KINDS
from policy.sentence_types import NAMES, POINTS, SENTENCE_TYPES, TRIES
from policy.tasks import Attempt

TRY_CHOICES = tuple(range(1, TRIES + 1))
OUTCOMES = {CORRECT: "Correct", INCORRECT: "Incorrect", TIMEOUT: "Timed out"}


@dataclass(frozen=True)
class Choices:
    """The confusions page's own filter: the tries to count."""

    tries: tuple[int, ...] = TRY_CHOICES


def read_choices(pairs: Iterable[tuple[str, str]]) -> tuple[Choices, list[str]]:
    """Read the Try filter from a page address. Missing, every try is chosen. ``none`` alone chooses nothing."""
    picked = {value.strip() for key, value in pairs if key == "try"}
    if not picked:
        return Choices(), []
    words = {str(number) for number in TRY_CHOICES}
    notes = [f"{value} is not a try, so it is left out." for value in sorted(picked - words - {NONE, ""})]
    return Choices(tuple(number for number in TRY_CHOICES if str(number) in picked)), notes


@dataclass
class Ask:
    """One counted sentence: its attempt, text, type, and the type chosen on each try, or None for a try that chose none."""

    ref: int
    attempt: Attempt
    text: str
    kind: str
    tries: list[str | None]


def asks_of(attempts: Sequence[Attempt], view: View, period: Period, today: date, task_names: Iterable[str]) -> list[Ask]:
    """Return every sentence with at least one choice in the chosen sentence types attempts, oldest first."""
    names = set(task_names)
    found: list[Ask] = []
    for attempt in sorted(attempts, key=lambda each: (_wall(each.started_at), each.id)):
        if attempt.task_type != SENTENCE_TYPES or attempt.task not in names or not chosen(attempt, view, period, today):
            continue
        detail = attempt.detail if isinstance(attempt.detail, Mapping) else {}
        questions = detail.get("questions")
        for question in questions if isinstance(questions, list) else ():
            ask = _ask(len(found), attempt, question)
            if ask is not None:
                found.append(ask)
    return found


def _ask(ref: int, attempt: Attempt, question: object) -> Ask | None:
    if not isinstance(question, Mapping) or question.get("type") not in SENTENCE_KINDS or not isinstance(question.get("sentence"), str):
        return None
    sent = [each for each in question.get("tries", []) if isinstance(each, Mapping)] if isinstance(question.get("tries"), list) else []
    tries = [each.get("choice") if each.get("choice") in SENTENCE_KINDS else None for each in sent]
    if not any(tries):
        return None
    return Ask(ref, attempt, question["sentence"], question["type"], tries)


def confusions(asks: Sequence[Ask], choices: Choices, started: Callable[[Attempt], str]) -> dict:
    """Return the grid, each row's Right, and the sentences behind it, over the asks and tries chosen."""
    counted = [
        (ask, number, ask.tries[number - 1])
        for ask in asks
        for number in range(1, len(ask.tries) + 1)
        if number in choices.tries and ask.tries[number - 1] is not None
    ]
    counts = Counter((ask.kind, put) for ask, _number, put in counted)
    rows = [kind for kind in SENTENCE_KINDS if any(ask.kind == kind for ask, _n, _p in counted)]
    columns = [kind for kind in SENTENCE_KINDS if any(put == kind for _a, _n, put in counted)]
    grid = []
    for kind in rows:
        total = sum(counts[(kind, put)] for put in SENTENCE_KINDS)
        grid.append(
            {
                "part": kind,
                "label": NAMES[kind],
                "placements": total,
                "right": _percent(counts[(kind, kind)], total),
                "cells": [counts[(kind, put)] for put in columns],
            }
        )
    used = {ask.ref for ask, _n, _p in counted}
    return {
        "columns": [{"part": kind, "label": NAMES[kind]} for kind in columns],
        "rows": grid,
        "asks": {str(ask.ref): _ask_json(ask, choices.tries, started) for ask in asks if ask.ref in used},
    }


def _ask_json(ask: Ask, tries: Sequence[int], started: Callable[[Attempt], str]) -> dict:
    return {
        "attempt": ask.attempt.id,
        "started": started(ask.attempt),
        "day": _wall(ask.attempt.started_at).date().isoformat(),
        "task": ask.attempt.task,
        "text": ask.text,
        "belongs": ask.kind,
        "tries": ask.tries,
        "kept": [number for number in range(1, len(ask.tries) + 1) if number in tries and ask.tries[number - 1] is not None],
    }


def pair_placements(data: Mapping, belongs: str, put: str) -> list[dict]:
    """The choices of one cell, newest first: each sentence with its end mark, its attempt, and the try."""
    found = []
    for ref, ask in sorted(data["asks"].items(), key=lambda item: -int(item[0])):
        if ask["belongs"] != belongs:
            continue
        for number in ask["kept"]:
            if ask["tries"][number - 1] == put:
                found.append({"attempt": ask["attempt"], "started": ask["started"], "task": ask["task"], "sentence": ask["text"], "try": number})
    return found


def no_choices(client: str) -> str:
    return f"No sentence types choices for {client} in this period."


# A sentence types attempt's page.


def sentence_type_runs(attempt: Attempt, stamp: Callable[[str], str]) -> dict | None:
    """Return a sentence types attempt's runs for its page: the last run, then each expired run in order.

    Each run has its figures, as S035.1 works them out, and its sentences in
    order, each with its end mark and type and every try's chosen type, judged
    as the quiz judged it. None when the attempt holds no sentence types record.
    """
    detail = attempt.detail if isinstance(attempt.detail, Mapping) else {}
    questions, runs = detail.get("questions"), detail.get("runs")
    if attempt.task_type != SENTENCE_TYPES or not isinstance(questions, list) or not isinstance(runs, list):
        return None
    shown = []
    for run in runs:
        if not isinstance(run, Mapping):
            continue
        number = run.get("run")
        mine = [item for item in questions if isinstance(item, Mapping) and item.get("run") == number]
        found = figures(SENTENCE_TYPES, detail, number)
        expired = run.get("expired")
        shown.append(
            {
                "run": number,
                "expired": stamp(expired) if isinstance(expired, str) else None,
                "figures": None if found is None else found.as_json(),
                "sentences": [_sentence(item) for item in mine],
            }
        )
    if not shown:
        return None
    return {"last": shown[-1], "expired": shown[:-1]}


def _sentence(question: Mapping) -> dict:
    outcome = question.get("outcome")
    kind = question.get("type") if question.get("type") in SENTENCE_KINDS else None
    tries = [each for each in question.get("tries", []) if isinstance(each, Mapping)] if isinstance(question.get("tries"), list) else []
    shown = [_try(each, kind, number, outcome, number == len(tries)) for number, each in enumerate(tries, 1)]
    if outcome == TIMEOUT and not tries:
        # The sentence closed with no try sent, so the only thing to show is the timeout.
        shown.append({"choice": None, "label": None, "right": None, "points": 0, "timeout": True, "taken_ms": _ms(question.get("allowed_ms"))})
    return {
        "text": question.get("sentence") if isinstance(question.get("sentence"), str) else "",
        "type": kind,
        "type_label": NAMES.get(kind, "") if kind else "",
        "outcome": outcome if outcome in OUTCOMES else None,
        "outcome_label": OUTCOMES.get(outcome, "Not answered yet"),
        "points": question.get("points") if isinstance(question.get("points"), (int, float)) and not isinstance(question.get("points"), bool) else 0,
        "tries": shown,
    }


def _try(sent: Mapping, kind: str | None, number: int, outcome: object, last: bool) -> dict:
    choice = sent.get("choice") if sent.get("choice") in SENTENCE_KINDS else None
    timeout = last and outcome == TIMEOUT
    right = None if choice is None else choice == kind
    points = POINTS[number - 1] if right and not timeout and number <= len(POINTS) else 0
    return {
        "choice": choice,
        "label": None if choice is None else NAMES[choice],
        "right": right,
        "points": points,
        "timeout": timeout,
        "taken_ms": _ms(sent.get("received_ms")),
    }


def _percent(part: int, whole: int) -> int | None:
    return math.floor(100 * part / whole + 0.5) if whole else None


def _ms(value: object) -> int:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return 0
    return max(0, round(value))


def _wall(moment: datetime) -> datetime:
    return moment.replace(tzinfo=None, microsecond=0)
