"""S050.4: the inequalities question screen, run in a headless browser against the real task page and quiz."""

import re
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

from conftest import merge_task_types  # noqa: E402
from maths_browser import _free_port, chromium  # noqa: E402,F401  (fixtures)
from policy import maths_page, maths_quiz_page  # noqa: E402
from policy.hierarchy import load  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

ZONE = ZoneInfo("America/Toronto")
YOUNGER = "192.0.2.40"
KEY = TaskKey("inequalities", "Inequalities")
PATH = "/tasks/inequalities/Inequalities"
BASE = {"patterns": ["one_step"], "solutions": ["integer"], "timeout": "5m", "correct_answers_required": 2, "maximum_questions": 4}


class Site:
    """The task page and the maths assets, served from this process for a headless browser."""

    def __init__(self, directory: Path, body: dict):
        pytest.importorskip("uvicorn")
        from fastapi import FastAPI, Request
        from fastapi.responses import Response
        import uvicorn

        tasks = f"  inequalities:\n    Inequalities:\n      group: younger\n      body: {json.dumps(body)}\n"
        policy_file = directory / "policy.yaml"
        policy_file.write_text(
            f"""\
entry: gate
timezone: America/Toronto
hostname: tasks.example
port: 443
client_groups:
  younger:
    addresses: ["{YOUNGER}"]
tasks:
{merge_task_types(tasks)}rule_sets:
  gate:
    - condition: always
      when_true: {{ action: allow }}
""",
            encoding="utf-8",
        )
        self.policy = load(policy_file)
        self.store = AttemptStore(connection=PolicyStore(":memory:", check_same_thread=False).connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        self.rng = random.Random(5)
        app = FastAPI()
        maths_page.register(app)

        @app.api_route("/tasks/{task_type}/{task_name}", methods=["GET", "POST"])
        async def task(request: Request, task_type: str, task_name: str) -> Response:
            raw = await request.body() if request.method == "POST" else b""
            saved = maths_quiz_page._RNG
            maths_quiz_page._RNG = self.rng
            try:
                page = respond_task(
                    self.policy, self.store, method=request.method, path=request.url.path, client_ip=YOUNGER,
                    now=datetime.now(ZONE), query={"do": request.query_params["do"]} if "do" in request.query_params else None,
                    body=raw, sounds=self.sounds,
                )
            finally:
                maths_quiz_page._RNG = saved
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
    """Return ``open(body)``, which starts a site and returns (page, site, errors)."""
    made = []
    context = chromium.new_context()

    def open_quiz(body: dict):
        site = Site(tmp_path, body)
        problems = []
        page = context.new_page()
        page.on("pageerror", lambda error: problems.append(f"page error: {error}"))

        def route(handler):
            if handler.request.url.startswith(site.url) or handler.request.url.startswith("data:"):
                handler.continue_()
            else:
                problems.append(handler.request.url)
                handler.abort()

        page.route("**/*", route)
        page.goto(site.url + PATH)
        made.append(site)
        return page, site, problems

    yield open_quiz
    context.close()
    for site in made:
        site.stop()


def start(page):
    page.click("#start-button")
    page.wait_for_selector("#ask:not([hidden]) math-field")
    page.wait_for_function("document.activeElement.tagName === 'MATH-FIELD'")


def fields(page) -> list[str]:
    return page.eval_on_selector_all("#answers math-field", "items => items.map(item => item.value)")


def focused(page, index: int) -> None:
    page.wait_for_function("i => document.querySelectorAll('#answers math-field')[i].hasFocus()", arg=index)
    page.wait_for_timeout(150)


def type_into(page, index: int, text: str) -> None:
    page.locator("#answers math-field").nth(index).click()
    focused(page, index)
    page.keyboard.type(text)


def tool(page, label: str) -> None:
    page.locator("#toolbar button.extra", has_text=label).first.click()


def wait_feedback(page, text: str) -> None:
    page.wait_for_function("text => document.getElementById('feedback').textContent.includes(text)", arg=text, timeout=5000)


def enter(page, latex: str) -> None:
    """Type an answer written as LaTeX into the field that has the cursor: signs and ∞ from the toolbar, the rest as keys."""
    rest = latex
    while rest:
        for text, label in (("\\le ", "≤"), ("\\ge ", "≥"), ("\\infty", "∞")):
            if rest.startswith(text):
                tool(page, label)
                rest = rest[len(text):]
                break
        else:
            if rest[0] != " ":
                page.keyboard.type(rest[0])
            rest = rest[1:]


def fill(page, index: int, latex: str) -> None:
    page.locator("#answers math-field").nth(index).click()
    focused(page, index)
    page.keyboard.press("Control+a")
    page.keyboard.press("Backspace")
    enter(page, latex)


def answers(site) -> list[str]:
    return site.question()["answers"]


def test_an_inequality_question_has_one_unlabelled_field_no_add_solution_and_the_sign_and_bracket_buttons(quiz):
    page, site, problems = quiz({**BASE, "answer_form": "inequality"})
    start(page)
    assert page.text_content("#prompt") == "Solve. Write your answer as an inequality."
    assert page.locator("#answers math-field").count() == 1 and page.locator(".answer-row .label").is_hidden()
    assert page.is_hidden("#add-solution") and page.locator(".answer-row .remove").count() == 0
    assert page.locator("#toolbar button.extra").all_text_contents() == ["≤", "≥", "∞", "(", ")", "[", "]"]
    assert page.locator("#toolbar button[data-insert]").count() == 5  # the sandbox's buttons stay
    assert [item for item in problems if "page error" in item or item.startswith("http")] == []


def test_every_toolbar_button_names_its_keys_and_typing_them_does_what_the_button_does(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "inequality"})
    start(page)
    field = "#answers math-field"
    buttons = page.locator("#toolbar button")
    assert buttons.count() == 12
    for at in range(buttons.count()):
        button = buttons.nth(at)
        title = button.get_attribute("title")
        found = re.fullmatch(r".+ \(type (.+)\)", title or "")
        assert found, title
        if found.group(1) in "()[]":
            continue  # a bracket button adds the one bracket, where typing it may pair it up; both read the same
        results = []
        for use_button in (True, False):
            # A power raises what is before the cursor, so it starts from an x. The rest start from an empty field.
            page.eval_on_selector(field, "(box, start) => { box.value = start; }", "x" if found.group(1) == "^" else "")
            page.click(field)
            page.keyboard.press("End")
            if use_button:
                button.click()
            else:
                page.keyboard.type(found.group(1))
            # An empty box is written \\placeholder{} after a button and as nothing after typing; both are empty.
            results.append(page.eval_on_selector(field, "box => box.value").replace("\\placeholder{}", ""))
        assert results[0] == results[1], (title, results)


def test_an_interval_question_takes_an_interval_and_marks_it_right(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "interval"})
    start(page)
    assert page.text_content("#prompt") == "Solve. Write your answer in interval notation."
    enter(page, answers(site)[0])
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert "1 / 2 points" in page.text_content("#progress")


def test_both_shows_two_labelled_fields_and_is_right_only_when_both_are(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "both"})
    start(page)
    assert page.locator("#answers math-field").count() == 2 and page.is_hidden("#add-solution")
    assert page.locator(".answer-row .label").all_text_contents() == ["Inequality", "Interval"]
    inequality, interval = answers(site)
    page.keyboard.type("x")
    page.click("#submit")
    wait_feedback(page, "Enter both answers.")
    assert site.question()["tries"] == []
    fill(page, 0, inequality)
    fill(page, 1, "(900,901)")
    page.click("#submit")
    wait_feedback(page, "Check the end point.")
    assert len(site.question()["tries"]) == 1 and len(fields(page)) == 2
    fill(page, 1, interval)
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert "0.5 / 2 points" in page.text_content("#progress")
    page.click("#show-solution")
    notes = page.locator("#solution-steps .note").all_text_contents()
    assert notes[-1] == "The answer in interval notation"


def test_enter_moves_to_the_second_field_and_submits_from_the_last(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "both"})
    start(page)
    inequality, interval = answers(site)
    fill(page, 0, inequality)
    page.keyboard.press("Enter")
    focused(page, 1)
    assert site.question()["tries"] == []
    enter(page, interval)
    page.keyboard.press("Enter")
    wait_feedback(page, "Correct!")


def test_infinity_in_a_square_bracket_says_it_takes_a_round_one(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "interval", "patterns": ["brackets"]})
    start(page)
    fill(page, 0, "[0,\\infty]")
    page.click("#submit")
    wait_feedback(page, "∞ always takes a round bracket.")


def test_an_answer_in_the_wrong_shape_is_explained_and_uses_no_try(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "interval"})
    start(page)
    fill(page, 0, "x\\ge 3")
    page.click("#submit")
    wait_feedback(page, "bracket at each end")
    assert site.question()["tries"] == []


def test_a_wrong_third_try_shows_the_worked_solution_ending_with_both_forms(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "inequality"})
    start(page)
    for number in range(3):
        fill(page, 0, f"x>{900 + number}")
        page.click("#submit")
        if number < 2:
            wait_feedback(page, "Check the end point.")
    page.wait_for_function("!document.getElementById('solution').hidden")
    assert "Not quite. Here is the answer." in page.text_content("#feedback")
    shown = page.locator("#solution-answers > div").count()
    assert shown == 2  # the inequality and the interval, whichever was asked
    assert page.locator("#solution-steps li").count() == len(site.question()["steps"])
    assert site.question()["outcome"] == "incorrect"


def test_a_reload_brings_back_both_fields_with_the_last_answers(quiz):
    page, site, _ = quiz({**BASE, "answer_form": "both"})
    start(page)
    fill(page, 0, "x<900")
    fill(page, 1, "(900,901)")
    page.click("#submit")
    wait_feedback(page, "Check")
    page.reload()
    page.wait_for_selector("#start-button")
    page.click("#start-button")
    page.wait_for_selector("#ask:not([hidden]) math-field")
    restored = fields(page)
    assert restored[0] == "x<900" and "900,901" in restored[1]
    assert page.locator(".answer-row .label").all_text_contents() == ["Inequality", "Interval"]
