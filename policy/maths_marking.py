"""Mark a set of maths answers against a set of expected ones, and say how far off a wrong try is.

``policy.maths`` marks one answer, or a whole set at once with a single verdict. A quiz question
holds several answers (the solutions of an equation) in separate fields and needs more: which
given answers are right, which have the right value in the wrong form, and one hint for a wrong
try. Every maths task type uses ``mark_answers``, so the hints and their wording are the same in
all of them.

The hint is one of "Not right yet.", "You have 1 correct solution, and there are more.", "1 of your
solutions is correct and 1 is not.", or "Check your signs." It never says which answer is right.
A right value in the wrong form says what to fix, using the hint from ``policy.maths``.
"""

from __future__ import annotations

from dataclasses import dataclass

import sympy

from policy import maths
from policy.maths import MathError

RIGHT = "right"
FORM = "form"
WRONG = "wrong"

NOT_YET = "Not right yet."
CHECK_SIGNS = "Check your signs."
MAX_ANSWERS = 12


@dataclass(frozen=True)
class Marked:
    """The verdict on one try: ``kind`` is right, form (right value, wrong form), or wrong, and the one hint."""

    kind: str
    hint: str = ""


def hint_letter(letter: str) -> str:
    """The hint for an answer written with a letter the question does not use, as in y = 6 for x."""
    return f"Check the letter. The question uses {letter}."


def read_answers(given: list[str], letter: str | None = None) -> list:
    """Return the nodes of the answers in ``given``, leaving out empty fields.

    A field may hold several answers (a set). ``letter =`` at the front of an answer is dropped, so
    typing ``x=6`` in the field marked ``x =`` is read as 6. Raises ``MathError`` naming the answer
    that cannot be read.
    """
    nodes = []
    for number, text in enumerate(given, start=1):
        if not isinstance(text, str) or not text.strip():
            continue
        try:
            items = maths.parse(text)
        except MathError as problem:
            raise MathError(f"answer {number} cannot be read: {problem}") from None
        for item in items:
            if (
                letter is not None
                and item[0] == "rel"
                and item[1] == "="
                and item[2] == ("sym", letter)
            ):
                item = item[3]
            nodes.append(item)
    if len(nodes) > MAX_ANSWERS:
        raise MathError(f"there are more than {MAX_ANSWERS} answers")
    return nodes


def mark_answers(form: str, expected: list[str], given: list[str], letter: str | None = None) -> Marked:
    """Mark ``given`` (the contents of the answer fields, as LaTeX) against ``expected``.

    The answers are right when each expected answer has its own given answer and there are no
    others. Order does not matter. Raises ``MathError`` for a given answer that cannot be read, or
    an expected one (which is a bug in the question).
    """
    maths._check_form(form)
    wanted = []
    for text in expected:
        try:
            wanted.extend(maths.parse(text))
        except MathError as problem:
            raise MathError(f"the expected answer cannot be read: {problem}") from None
    got = read_answers(given, letter)
    if not got:
        raise MathError("there is no answer to mark")
    if letter is not None and any(
        item[0] == "rel" and item[1] == "=" and item[2][0] == "sym" and item[2] != ("sym", letter) for item in got
    ):
        # y = 6 in the x = field: the hint is about the letter, not the value.
        return Marked(WRONG, hint_letter(letter))
    verdicts = [[_verdict(want, have, form) for have in got] for want in wanted]
    taken: dict[int, int] = {}  # given index -> expected index
    kinds: dict[int, str] = {}
    for want_index in range(len(wanted)):
        for wanted_kind in (RIGHT, FORM):
            choice = next(
                (
                    index
                    for index, verdict in enumerate(verdicts[want_index])
                    if verdict.kind == wanted_kind and index not in taken
                ),
                None,
            )
            if choice is not None:
                taken[choice] = want_index
                kinds[want_index] = wanted_kind
                break
    matched = len(taken)
    if matched == len(wanted) and len(got) == len(wanted):
        for want_index in range(len(wanted)):
            if kinds[want_index] == FORM:
                choice = next(index for index, owner in taken.items() if owner == want_index)
                return Marked(FORM, _form_hint(verdicts[want_index][choice].hint))
        return Marked(RIGHT)
    return Marked(WRONG, _wrong_hint(wanted, got, taken, matched))


def _verdict(want, have, form: str) -> maths.Verdict:
    try:
        return maths._item_verdict(want, have, form)
    except MathError:
        return maths.WRONG


def _form_hint(hint: str) -> str:
    text = hint.strip()
    text = text[:1].upper() + text[1:]
    return f"Right value. {text.rstrip('.')}."


def _wrong_hint(wanted: list, got: list, taken: dict[int, int], matched: int) -> str:
    missing = [index for index in range(len(wanted)) if index not in taken.values()]
    stray = [index for index in range(len(got)) if index not in taken]
    if _negates(wanted, got, missing, stray):
        return CHECK_SIGNS
    if matched == 0:
        return NOT_YET
    if not stray:
        noun = "solution" if matched == 1 else "solutions"
        return f"You have {matched} correct {noun}, and there are more."
    is_are = "is" if matched == 1 else "are"
    wrong_is = "is" if len(stray) == 1 else "are"
    return f"{matched} of your solutions {is_are} correct and {len(stray)} {wrong_is} not."


def _negates(wanted: list, got: list, missing: list[int], stray: list[int]) -> bool:
    """Return whether a stray answer is the negative of a solution that has no answer yet."""
    for have_index in stray:
        try:
            have = maths.value_of(got[have_index])
        except (MathError, TypeError):
            continue
        if have == 0:
            continue
        for want_index in missing:
            try:
                want = maths.value_of(wanted[want_index])
            except (MathError, TypeError):
                continue
            if sympy.simplify(have + want) == 0:
                return True
    return False
