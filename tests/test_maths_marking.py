"""S050.2: marking a set of answers, and the one hint a wrong try gets."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from policy import maths  # noqa: E402
from policy.maths_marking import mark_answers  # noqa: E402


def mark(expected, given, form="exact", letter="x"):
    return mark_answers(form, expected, given, letter)


def test_the_set_of_answers_is_right_in_any_order_and_a_leading_letter_is_dropped():
    assert mark(["6", "-16"], ["6", "-16"]).kind == "right"
    assert mark(["6", "-16"], ["-16", "6"]).kind == "right"
    assert mark(["6", "-16"], ["x=-16", "6"]).kind == "right"
    assert mark(["6", "-16"], ["6, -16"]).kind == "right"
    assert mark(["6", "-16"], ["", " 6", "-16", ""]).kind == "right"


def test_a_single_solution_with_nothing_else_is_right_and_extra_answers_are_not():
    assert mark(["\\frac{3}{2}"], ["\\frac{3}{2}"], "fraction").kind == "right"
    marked = mark(["5"], ["5", "7"])
    assert marked.kind == "wrong" and marked.hint == "1 of your solutions is correct and 1 is not."


@pytest.mark.parametrize(
    ("expected", "given", "hint"),
    [
        (["6", "-16"], ["3"], "Not right yet."),
        (["6", "-16"], ["3", "4"], "Not right yet."),
        (["5"], ["7"], "Not right yet."),
        (["6", "-16"], ["6"], "You have 1 correct solution, and there are more."),
        (["1", "2", "3"], ["1", "2"], "You have 2 correct solutions, and there are more."),
        (["6", "-16"], ["6", "9"], "1 of your solutions is correct and 1 is not."),
        (["1", "2", "3"], ["1", "2", "9", "8"], "2 of your solutions are correct and 2 are not."),
        (["1", "2", "3"], ["1", "9", "8"], "1 of your solutions is correct and 2 are not."),
        (["5"], ["-5"], "Check your signs."),
        (["6", "-16"], ["16", "-6"], "Check your signs."),
        (["6", "-16"], ["6", "16"], "Check your signs."),
    ],
)
def test_a_wrong_try_gets_one_hint_that_never_says_which_answer_is_right(expected, given, hint):
    marked = mark(expected, given)
    assert marked.kind == "wrong" and marked.hint == hint


def test_a_right_value_in_the_wrong_form_says_what_to_fix_and_is_not_wrong():
    marked = mark(["\\frac{1}{2}"], ["\\frac{2}{4}"], "fraction")
    assert marked.kind == "form" and marked.hint.startswith("Right value. ") and "lowest terms" in marked.hint
    marked = mark(["\\frac{1}{2}"], ["0.5"], "fraction")
    assert marked.kind == "form" and "fraction" in marked.hint
    marked = mark(["2\\sqrt{3}", "-2\\sqrt{3}"], ["2\\sqrt{3}", "-\\sqrt{12}"])
    assert marked.kind == "form" and marked.hint.endswith(".")
    marked = mark(["\\frac{1000}{49}"], ["20.4"], "decimal:2")
    assert marked.kind == "form" and "2 decimal places" in marked.hint


def test_a_decimal_is_right_with_the_stated_places_within_half_a_unit():
    assert mark(["\\frac{1000}{49}"], ["20.41"], "decimal:2").kind == "right"
    assert mark(["\\sqrt{12}", "-\\sqrt{12}"], ["3.46", "-3.46"], "decimal:2").kind == "right"
    assert mark(["\\frac{1000}{49}"], ["20.42"], "decimal:2").kind == "wrong"


def test_an_answer_for_another_letter_says_to_check_the_letter():
    assert mark(["6"], ["y=6"], letter="x").hint == "Check the letter. The question uses x."
    assert mark(["6", "-16"], ["x=6", "t=-16"], letter="x").hint == "Check the letter. The question uses x."
    assert mark(["6"], ["x=7"], letter="x").hint == "Not right yet."


def test_an_expression_in_other_letters_is_marked_by_value():
    assert mark(["-\\frac{a}{2}"], ["\\frac{-a}{2}"], letter="x").kind == "right"
    assert mark(["-\\frac{a}{2}"], ["x=-\\frac{a}{2}"], letter="x").kind == "right"
    assert mark(["-\\frac{a}{2}"], ["\\frac{a}{2}"], letter="x").hint == "Check your signs."
    assert mark(["\\frac{c-b}{a}"], ["\\frac{c}{a}-\\frac{b}{a}"]).kind == "right"


@pytest.mark.parametrize("given", [["\\frac{1}{"], ["5+"], ["\\placeholder{}"]])
def test_an_answer_that_cannot_be_read_is_an_error_naming_which_one(given):
    with pytest.raises(maths.MathError) as raised:
        mark(["5"], ["5", *given])
    assert "answer 2" in str(raised.value)


def test_nothing_to_mark_is_an_error():
    with pytest.raises(maths.MathError):
        mark(["5"], ["", "  "])
