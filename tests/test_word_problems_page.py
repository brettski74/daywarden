"""S050.5: the word problem and formula problem question screens, run in a headless browser against the real task page."""

import json
import random
import sys
import threading
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from maths_browser import _free_port, chromium  # noqa: E402,F401  (fixtures)
from policy import maths_page, maths_quiz_page, sentence_pools  # noqa: E402
from policy.hierarchy import load  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402
from word_pools import COINS, SPHERE, YOUNGER, house, pool, write_pool  # noqa: E402

ZONE = ZoneInfo("America/Toronto")
KEY = TaskKey("word_problems", "Word problems")
PATH = "/tasks/word_problems/Word%20problems"
BODY = {"pools": ["Grade 9 word problems"], "timeout": "5m", "correct_answers_required": 1, "maximum_questions": 1}
EQUATION = r"10d + 25(16 - d) = 20d + 25\cdot\frac{16 - d}{3}"


class Site:
    """The task page and the maths assets, served from this process for a headless browser."""

    def __init__(self, directory: Path, problem: dict, body: dict):
        pytest.importorskip("uvicorn")
        from fastapi import FastAPI, Request
        from fastapi.responses import Response
        import uvicorn

        self.directory = directory
        write_pool(directory, pool(problem))
        policy_file = directory / "policy.yaml"
        policy_file.write_text(house(body), encoding="utf-8")
        self.policy = load(policy_file)
        self.store = AttemptStore(connection=PolicyStore(":memory:", check_same_thread=False).connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        app = FastAPI()
        maths_page.register(app)

        @app.api_route("/tasks/{task_type}/{task_name}", methods=["GET", "POST"])
        async def task(request: Request, task_type: str, task_name: str) -> Response:
            raw = await request.body() if request.method == "POST" else b""
            token = sentence_pools.use_config_root(self.directory)
            try:
                page = respond_task(
                    self.policy, self.store, method=request.method, path=request.url.path, client_ip=YOUNGER,
                    now=datetime.now(ZONE), query={"do": request.query_params["do"]} if "do" in request.query_params else None,
                    body=raw, sounds=self.sounds,
                )
            finally:
                sentence_pools.reset_config_root(token)
            response = Response(page.body, status_code=page.status, media_type="text/html; charset=utf-8")
            for name, value in page.headers:
                response.headers[name] = value
            return response

        port = _free_port()
        self.url = f"http://127.0.0.1:{port}"
        self.server = uvicorn.Server(uvicorn.Config(app, host="127.0.0.1", port=port, log_level="error"))
        self.thread = threading.Thread(target=self.server.run, daemon=True)
        self.thread.start()
        for _ in range(100):
            if self.server.started:
                break
            time.sleep(0.05)

    def stop(self):
        self.server.should_exit = True
        self.thread.join(timeout=5)

    def question(self) -> dict:
        return self.store.attempts("younger", KEY)[-1].detail["questions"][-1]


@pytest.fixture
def quiz(chromium, tmp_path):
    """Return ``open(problem, body)``, which starts a site and returns (page, site, blocked requests)."""
    made = []
    context = chromium.new_context()

    def open_quiz(problem: dict = COINS, body: dict | None = None):
        site = Site(tmp_path, problem, body or BODY)
        blocked = []
        page = context.new_page()
        page.on("pageerror", lambda error: blocked.append(f"page error: {error}"))

        def route(handler):
            if handler.request.url.startswith(site.url) or handler.request.url.startswith("data:"):
                handler.continue_()
            else:
                blocked.append(handler.request.url)
                handler.abort()

        page.route("**/*", route)
        page.goto(site.url + PATH)
        made.append(site)
        return page, site, blocked

    yield open_quiz
    context.close()
    for site in made:
        site.stop()


def start(page, selector="#ask:not([hidden]) math-field"):
    page.click("#start-button")
    page.wait_for_selector(selector)


def set_field(page, selector: str, index: int, latex: str) -> None:
    page.locator(f"{selector} math-field").nth(index).evaluate("(field, value) => { field.value = value; }", latex)


def choose(page, row: int, letter: str, quantity: int | None) -> None:
    page.locator("#variables .variable-row input").nth(row).fill(letter)
    page.locator("#variables .variable-row select").nth(row).select_option("" if quantity is None else str(quantity))


def feedback(page) -> str:
    return page.text_content("#feedback")


def wait_feedback(page, text: str) -> None:
    page.wait_for_function("text => document.getElementById('feedback').textContent.includes(text)", arg=text, timeout=5000)


def right_model(page) -> None:
    choose(page, 0, "d", 0)
    set_field(page, "#equations", 0, EQUATION)
    set_field(page, "#answers", 0, "22")


def test_the_word_problem_screen_has_the_text_variables_equations_and_one_answer_for_each_asked_quantity(quiz):
    page, site, blocked = quiz()
    assert "0 / 1 points" in page.text_content("#start-points")
    start(page)
    assert page.text_content("#problem") == COINS["text"]
    names = page.locator("#variables .variable-row select").first.locator("option").all_text_contents()
    assert names == ["Choose what it stands for"] + [item["name"] for item in COINS["quantities"]]
    assert page.locator("#variables .variable-row").count() == 1 and page.locator("#equations math-field").count() == 1
    assert page.locator("#answers math-field").count() == 1
    label = page.locator("#answers .label").text_content()
    assert "Zoe's coins" in label and "in coins" in label
    assert page.is_hidden("#isolate-area") and page.is_visible("#toolbar")
    page.click("#add-variable")
    page.click("#add-variable")
    page.click("#add-equation")
    assert page.locator("#variables .variable-row").count() == 3 and page.locator("#variables .remove").count() == 2
    assert page.locator("#equations math-field").count() == 2 and page.locator("#equations .remove").count() == 1
    page.locator("#variables .remove").first.click()
    page.locator("#equations .remove").first.click()
    assert page.locator("#variables .variable-row").count() == 2 and page.locator("#equations math-field").count() == 1
    # Nothing of the reference is on the page before the question ends.
    ask = page.content().split('id="ask"')[1]
    assert "800 = 80d" not in ask and "Multiply by 3" not in ask
    assert [item for item in blocked if "page error" in item or item.startswith("http")] == []


def test_a_right_model_is_marked_correct_and_show_solution_opens_the_steps(quiz):
    page, site, _ = quiz()
    start(page)
    right_model(page)
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert site.question()["tries"][0]["answers"] == {
        "variables": [{"letter": "d", "quantity": 0}], "equations": [EQUATION], "answers": ["22"],
    }
    assert "1 / 1 points" in page.text_content("#progress")
    page.click("#show-solution")
    assert page.locator("#solution li").count() == len(COINS["steps"])
    assert "d is Eason's dimes" in page.text_content("#solution")


def test_two_variables_with_a_second_equation_are_right_too(quiz):
    page, _, _ = quiz()
    start(page)
    choose(page, 0, "d", 0)
    page.click("#add-variable")
    choose(page, 1, "q", 1)
    page.click("#add-equation")
    set_field(page, "#equations", 0, "q = 16 - d")
    set_field(page, "#equations", 1, r"10d + 25q = 20d + 25\cdot\frac{q}{3}")
    set_field(page, "#answers", 0, "22")
    page.click("#submit")
    wait_feedback(page, "Correct!")


def test_a_wrong_model_shows_one_hint_and_keeps_every_row_for_another_try(quiz):
    page, site, _ = quiz()
    start(page)
    choose(page, 0, "d", 4)
    set_field(page, "#equations", 0, EQUATION)
    set_field(page, "#answers", 0, "22")
    page.click("#submit")
    wait_feedback(page, "Your equations give the wrong value for Zoe's coins.")
    assert page.locator("#variables .variable-row input").first.input_value() == "d"
    assert page.locator("#variables .variable-row select").first.input_value() == "4"
    assert page.locator("#equations math-field").first.evaluate("f => f.value") == EQUATION
    assert page.is_enabled("#submit")
    choose(page, 0, "d", 0)
    set_field(page, "#answers", 0, "21")
    page.click("#submit")
    wait_feedback(page, "Your equations are right. Check your answer.")
    set_field(page, "#answers", 0, "22")
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert [item["verdict"] for item in site.question()["tries"]] == ["wrong", "wrong", "right"]


def test_a_try_with_nothing_or_a_gap_in_it_is_refused_and_uses_no_try(quiz):
    page, site, _ = quiz()
    start(page)
    page.click("#submit")
    assert "Enter your answer first." in feedback(page)
    set_field(page, "#equations", 0, "x = 3")
    choose(page, 0, "d", 0)
    page.click("#submit")
    wait_feedback(page, "The letter x is in your equations but is not one of your variables.")
    set_field(page, "#equations", 0, "d =")
    page.click("#submit")
    wait_feedback(page, "Equation 1 cannot be read")
    choose(page, 0, "d", None)
    page.click("#submit")
    wait_feedback(page, "Choose what d stands for.")
    assert site.question()["tries"] == []


def test_a_wrong_third_try_shows_the_right_equations_the_answer_and_the_steps(quiz):
    page, site, _ = quiz(body={**BODY, "maximum_questions": 1})
    start(page)
    choose(page, 0, "d", 0)
    set_field(page, "#equations", 0, "d = 9")
    for number in range(3):
        page.click("#submit")
        page.wait_for_function(
            "n => document.getElementById('feedback').textContent.length > 0 && (n < 2 || !document.getElementById('solution').hidden)",
            arg=number,
        )
        if number < 2:
            wait_feedback(page, "wrong value for Eason's dimes")
    assert "Not quite. Here is the answer." in feedback(page)
    solution = page.text_content("#solution")
    assert "Equations" in solution and "Zoe's coins" in solution and "coins" in solution and "Worked solution" in solution
    assert page.locator("#solution li").count() == len(COINS["steps"]) and page.is_disabled("#next")
    page.wait_for_function("!document.getElementById('next').disabled", timeout=6000)


def test_a_reload_brings_back_the_problem_with_every_row_he_had(quiz):
    page, site, _ = quiz()
    start(page)
    choose(page, 0, "d", 0)
    page.click("#add-variable")
    choose(page, 1, "q", 1)
    page.click("#add-equation")
    set_field(page, "#equations", 0, "q = 16 - d")
    set_field(page, "#equations", 1, "d = 9")
    set_field(page, "#answers", 0, "22")
    page.click("#submit")
    wait_feedback(page, "wrong value")
    page.reload()
    page.click("#start-button")
    page.wait_for_selector("#ask:not([hidden]) math-field")
    assert page.locator("#variables .variable-row").count() == 2
    assert page.locator("#variables .variable-row select").nth(1).input_value() == "1"
    assert page.locator("#variables .variable-row input").nth(1).input_value() == "q"
    assert [page.locator("#equations math-field").nth(i).evaluate("f => f.value").replace(" ", "") for i in (0, 1)] == ["q=16-d", "d=9"]
    assert page.locator("#answers math-field").first.evaluate("f => f.value") == "22"
    assert "wrong value" in feedback(page) and len(site.question()["tries"]) == 1


def test_typing_in_the_fields_works_with_the_keyboard_and_enter_moves_on_then_submits(quiz):
    page, site, _ = quiz()
    start(page)
    page.wait_for_function("document.activeElement.tagName === 'INPUT'")
    page.keyboard.type("d")
    page.keyboard.press("Enter")
    page.wait_for_function("document.activeElement.tagName === 'SELECT'")
    page.keyboard.press("Enter")
    page.wait_for_function("document.activeElement.tagName === 'MATH-FIELD'")
    page.wait_for_timeout(200)
    page.keyboard.type("d=9")
    page.keyboard.press("Enter")
    page.wait_for_function("document.querySelectorAll('#answers math-field')[0].hasFocus()")
    page.wait_for_timeout(200)
    page.keyboard.type("5")
    page.keyboard.press("Enter")
    wait_feedback(page, "choose what d stands for".capitalize())
    assert site.question()["tries"] == []


def test_the_toolbar_inserts_into_the_equation_or_answer_field_that_has_the_cursor(quiz):
    page, _, _ = quiz()
    start(page)
    page.locator("#equations math-field").first.click()
    page.wait_for_function("document.querySelector('#equations math-field').hasFocus()")
    page.wait_for_timeout(150)
    page.click("#toolbar [data-insert=sqrt]")
    page.keyboard.type("4")
    assert "\\sqrt" in page.locator("#equations math-field").first.evaluate("f => f.value")


def test_the_formula_screen_shows_the_formulas_the_isolated_field_and_the_answer_with_its_unit(quiz):
    page, site, blocked = quiz(SPHERE)
    start(page)
    assert page.text_content("#problem") == SPHERE["text"]
    assert page.locator("#formulas .ML__latex").count() == 2
    assert page.is_hidden("#variables-area") and page.is_hidden("#equations-area") and page.is_visible("#isolate-area")
    assert page.locator("#isolated math-field").count() == 1 and page.locator("#answers math-field").count() == 1
    assert page.locator("#isolated .label").text_content().replace(" ", "").replace("​", "").startswith("h")
    label = page.locator("#answers .label").text_content()
    assert "in cm" in label and "2 decimal places" in label
    set_field(page, "#isolated", 0, r"\frac{4r_s^3}{r_c^3}")
    set_field(page, "#answers", 0, "20.41")
    page.click("#submit")
    wait_feedback(page, "Your expression for h is not right yet.")
    set_field(page, "#isolated", 0, r"\frac{4r_s^3}{r_c^2}")
    set_field(page, "#answers", 0, "20.5")
    page.click("#submit")
    wait_feedback(page, "Your expression is right. Check your answer.")
    set_field(page, "#answers", 0, "20.41")
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert site.question()["points"] == 0.25
    assert [item for item in blocked if "page error" in item or item.startswith("http")] == []


def test_a_pass_shows_well_done(quiz):
    page, _, _ = quiz()
    start(page)
    right_model(page)
    page.click("#submit")
    wait_feedback(page, "Correct!")
    page.click("#next")
    page.wait_for_selector("#done:not([hidden])")
    assert "Well done" in page.text_content("#done")
