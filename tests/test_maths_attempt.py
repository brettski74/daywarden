"""S050.6: a maths attempt's page data (and the MCP attempt tool's), worked from attempts the real quizzes stored."""

import dataclasses
import sys
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import test_maths_quiz as equations  # noqa: E402
import test_word_problems as words  # noqa: E402

from policy.maths_attempt import maths_runs  # noqa: E402
from policy.review import attempt_report  # noqa: E402

START = equations.START


def _runs(quiz, key):
    attempt = quiz.store.attempts("younger", key)[-1]
    return maths_runs(attempt, lambda stamp: f"at {stamp}")


def _report(quiz, key):
    attempt = quiz.store.attempts("younger", key)[-1]
    return attempt_report(quiz.store, str(attempt.id), now=START)


def test_an_equations_question_shows_each_try_with_its_verdict_hint_and_points(tmp_path):
    quiz, question = equations._first(tmp_path)
    quiz.answer(START, question, quiz.wrong())
    quiz.answer(START + timedelta(seconds=20), question, quiz.not_simplified())
    quiz.answer(START + timedelta(seconds=45), question, quiz.right())
    shown = _runs(quiz, equations.KEY)["last"]
    item = shown["questions"][0]
    assert item["layout"] == "maths" and item["latex"] and item["pattern"] == "one_step_add"
    assert [each["verdict"] for each in item["tries"]] == ["wrong", "form", "right"]
    assert [each["verdict_label"] for each in item["tries"]] == ["Wrong", "Right value, wrong form", "Right"]
    assert [each["points"] for each in item["tries"]] == [0, 0, 0.25]
    assert all(each["hint"] for each in item["tries"][:2]) and item["tries"][2]["hint"] == ""
    assert item["tries"][2]["answers"] == [{"label": "", "latex": quiz.right()[0]}]
    assert item["tries"][1]["taken_ms"] == 20000
    assert item["outcome"] == "correct" and item["outcome_label"] == "Correct" and item["points"] == 0.25
    assert item["answers"][0]["latex"] == quiz.right()[0] and item["answers"][0]["label"].endswith("=")
    assert item["steps"] and all(step["latex"] for step in item["steps"])
    assert shown["figures"]["points"] == 0.25 and shown["figures"]["pass_mark"] == 2 and shown["figures"]["maximum"] == 3


def test_a_try_that_ran_out_of_time_shows_a_timeout_and_a_question_with_no_try_shows_one_too(tmp_path):
    quiz, question = equations._first(tmp_path)
    quiz.answer(START, question, quiz.wrong())
    quiz.answer(START + timedelta(minutes=3), question, quiz.wrong(), expired=True)
    first = _runs(quiz, equations.KEY)["last"]["questions"][0]
    assert first["outcome"] == "timeout" and [each["timeout"] for each in first["tries"]] == [False, True]
    assert first["tries"][1]["points"] == 0

    quiz, question = equations._first(tmp_path / "again")
    quiz.answer(START + timedelta(minutes=3), question, [], expired=True)
    only = _runs(quiz, equations.KEY)["last"]["questions"][0]
    assert only["tries"] == [{**only["tries"][0], "timeout": True, "answers": [], "points": 0}]
    assert only["tries"][0]["verdict_label"] == "No answer"


def test_the_report_has_the_maths_runs_for_the_portal_and_the_mcp_tool_and_nothing_else_has_them(tmp_path):
    quiz, question = equations._first(tmp_path)
    quiz.answer(START, question, quiz.right())
    report = _report(quiz, equations.KEY)
    assert report["maths"]["last"]["questions"][0]["tries"][0]["verdict"] == "right"
    assert report["capitalisation"] is None and report["arithmetic"] is None
    assert report["maths"]["expired"] == []
    assert report["record"]["questions"], "the stored record is still there"


def test_a_word_problem_try_shows_his_variables_with_their_quantities_equations_and_answers(tmp_path):
    quiz, question = words._first(tmp_path)
    quiz.answer(START, question, words.WRONG_WORD)
    quiz.answer(START + timedelta(seconds=10), question, words.RIGHT_WORD)
    item = _runs(quiz, words.KEY)["last"]["questions"][0]
    assert item["layout"] == "word" and item["text"].startswith("Eason has 16 coins")
    wrong, right = item["tries"]
    assert wrong["variables"] == [{"letter": "d", "name": "Eason's dimes"}]
    assert wrong["equations"] == ["d = 9"] and wrong["answers"] == [{"label": "", "latex": "22"}]
    assert wrong["verdict"] == "wrong" and "Zoe's coins" not in wrong["hint"] and wrong["hint"]
    assert right["points"] == 0.5 and right["verdict_label"] == "Right"
    assert item["answers"] == [{"label": "Zoe's coins (coins)", "latex": "22"}]
    assert item["right_model"]["variables"] == [{"letter": "d", "name": "Eason's dimes"}]
    assert item["right_model"]["equations"] == [words.COINS["equations"][0]]
    assert item["steps"][0]["note"].startswith("Let d be")


def test_a_formula_problem_try_shows_the_isolated_equation_and_the_answer(tmp_path):
    quiz, question = words._first(tmp_path, words.SPHERE)
    quiz.answer(START, question, words.WRONG_FORMULA)
    quiz.answer(START, question, words.RIGHT_FORMULA)
    item = _runs(quiz, words.KEY)["last"]["questions"][0]
    assert item["layout"] == "formula" and item["formulas"] == words.SPHERE["formulas"]
    assert item["tries"][0]["isolated"] == words.WRONG_FORMULA["isolated"]
    assert item["tries"][1]["answers"] == [{"label": "h", "latex": "20.41"}]
    assert item["right_model"] == {"isolated": words.SPHERE["isolated"]}
    assert item["answers"][0]["latex"]


def test_the_figures_of_every_maths_type_carry_the_pass_mark_and_the_maximum(tmp_path):
    quiz, question = words._first(tmp_path)
    quiz.answer(START, question, words.RIGHT_WORD)
    figures = _runs(quiz, words.KEY)["last"]["figures"]
    assert figures["points"] == 1 and figures["pass_mark"] == 1 and figures["maximum"] == 1 and figures["questions"] == 1


@pytest.mark.parametrize("detail", [None, {}, {"questions": [], "runs": []}])
def test_an_attempt_with_no_maths_record_has_no_maths_runs(tmp_path, detail):
    quiz, question = equations._first(tmp_path)
    attempt = quiz.store.attempts("younger", equations.KEY)[-1]
    attempt = dataclasses.replace(attempt, detail=detail)
    assert maths_runs(attempt, str) is None
