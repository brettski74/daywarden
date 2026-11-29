"""S050.3: the exponents question screen in a headless browser: one answer field, no Add solution, marking, and the worked solution."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from maths_browser import chromium  # noqa: E402,F401  (fixture)
from policy import maths  # noqa: E402
from test_maths_quiz_page import fields, quiz, start, wait_feedback  # noqa: E402,F401  (quiz is a fixture)

NAME = "Exponent laws"
BODY = {"rules": ["product"], "bases": ["numbers"], "max_rules": 1, "timeout": "5m", "correct_answers_required": 2, "maximum_questions": 4}


def open_quiz(quiz, body=BODY):
    return quiz(body, "exponents", NAME)


def fill(page, latex: str) -> None:
    page.eval_on_selector("#answers math-field", "(field, value) => { field.value = value; }", latex)


def test_an_exponents_question_has_one_answer_field_with_no_label_and_no_add_solution_button(quiz):
    page, site, blocked = open_quiz(quiz)
    start(page)
    stored = site.question()
    assert page.text_content("#prompt") == "Simplify. Write your answer in exponent form."
    assert page.locator("#question .ML__latex").count() == 1
    assert page.locator("#answers math-field").count() == 1
    assert page.locator(".answer-row .label").text_content() == ""
    assert page.is_hidden("#add-solution")
    assert stored["form"] == "exponent" and stored["letter"] is None
    assert [item for item in blocked if "page error" in item or item.startswith("http")] == []


def test_the_right_value_in_the_wrong_form_says_to_write_a_power_and_the_power_is_then_right(quiz):
    page, site, _ = open_quiz(quiz)
    start(page)
    stored = site.question()
    value = int(maths.value_of(maths.parse(stored["answers"][0])[0]))
    fill(page, str(value))
    page.click("#submit")
    wait_feedback(page, "Right value. Write it as a power.")
    assert site.question()["outcome"] is None and page.is_enabled("#submit")
    fill(page, stored["answers"][0])
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert site.question()["points"] == 0.5
    page.click("#show-solution")
    assert page.locator("#solution-steps li").count() == len(stored["steps"])
    assert page.locator("#solution-steps .note").first.text_content() == "Product of powers"


def test_a_wrong_third_try_shows_the_power_and_the_law_at_each_step(quiz):
    page, site, _ = open_quiz(quiz)
    start(page)
    for _ in range(3):
        fill(page, "3")
        page.click("#submit")
        page.wait_for_function("document.getElementById('submit').disabled === false || !document.getElementById('solution').hidden")
    page.wait_for_selector("#solution:not([hidden])")
    assert site.question()["outcome"] == "incorrect"
    assert page.locator("#solution-answers .ML__latex").count() == 1
    assert page.locator("#solution-steps li").count() >= 1
