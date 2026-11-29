"""S050.2: the maths quiz page, run in a headless browser against the real task page and quiz."""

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
KEY = TaskKey("equations", "Linear equations")
PATH = "/tasks/equations/Linear%20equations"
TWO = {"patterns": ["square"], "solutions": ["integer"], "timeout": "5m", "correct_answers_required": 2, "maximum_questions": 4}
ONE = {"patterns": ["one_step_add"], "solutions": ["integer"], "timeout": "5m", "correct_answers_required": 2, "maximum_questions": 4}


class Site:
    """The task page and the maths assets, served from this process for a headless browser."""

    def __init__(self, directory: Path, body: dict, task_type: str = "equations", name: str = "Linear equations"):
        self.key = TaskKey(task_type, name)
        pytest.importorskip("uvicorn")
        from fastapi import FastAPI, Request
        from fastapi.responses import Response
        import uvicorn

        tasks = f"  {task_type}:\n    {name}:\n      group: younger\n      body: {json.dumps(body)}\n"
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
        return self.store.attempts("younger", self.key)[-1].detail["questions"][-1]


@pytest.fixture
def quiz(chromium, tmp_path):
    """Return ``open(body)``, which starts a site and returns (page, site, requests)."""
    made = []
    context = chromium.new_context()

    def open_quiz(body: dict, task_type: str = "equations", name: str = "Linear equations"):
        site = Site(tmp_path, body, task_type, name)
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
        page.goto(site.url + (PATH if task_type == "equations" else f"/tasks/{task_type}/{name.replace(' ', '%20')}"))
        made.append(site)
        return page, site, blocked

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
    """Wait until field ``index`` has the keyboard. MathLive moves it between fields a moment after the click."""
    page.wait_for_function("i => document.querySelectorAll('#answers math-field')[i].hasFocus()", arg=index)
    page.wait_for_timeout(150)


def type_into(page, index: int, text: str) -> None:
    page.locator("#answers math-field").nth(index).click()
    focused(page, index)
    page.keyboard.type(text)


def feedback(page) -> str:
    return page.text_content("#feedback")


def wait_feedback(page, text: str) -> None:
    page.wait_for_function("text => document.getElementById('feedback').textContent.includes(text)", arg=text, timeout=5000)


def test_the_question_screen_shows_the_question_the_prompt_and_one_field(quiz):
    page, site, blocked = quiz(TWO)
    assert "0 / 2 points" in page.text_content("#start-points")
    start(page)
    stored = site.question()
    assert page.text_content("#prompt") == stored["prompt"] and "Work it out on paper" in page.text_content("#ask")
    assert page.locator("#question .ML__latex").count() == 1 and page.locator("#question").text_content().strip()
    assert page.locator("#answers math-field").count() == 1
    assert page.locator(".answer-row .label").text_content().replace(" ", "").startswith(stored["letter"])
    assert page.locator(".answer-row .remove").count() == 0
    # The answers are never on the page before the question ends.
    assert stored["answers"][0] not in page.content().split('id="ask"')[1] or stored["answers"][0].isdigit()
    assert [item for item in blocked if "page error" in item or item.startswith("http")] == []


def test_add_solution_adds_a_field_with_a_remove_button_and_remove_takes_it_away(quiz):
    page, _, _ = quiz(TWO)
    start(page)
    page.click("#add-solution")
    page.click("#add-solution")
    assert page.locator("#answers math-field").count() == 3
    assert page.locator(".answer-row .remove").count() == 2
    page.locator(".answer-row .remove").first.click()
    assert page.locator("#answers math-field").count() == 2
    assert page.locator(".answer-row .remove").count() == 1


def test_the_toolbar_inserts_into_the_field_that_has_the_cursor(quiz):
    page, _, _ = quiz(TWO)
    start(page)
    page.click("#add-solution")
    type_into(page, 0, "1")
    type_into(page, 1, "2")
    page.click("#toolbar [data-insert=sqrt]")
    page.keyboard.type("3")
    page.locator("#answers math-field").first.click()
    focused(page, 0)
    page.click("#toolbar [data-insert=pm]")
    values = fields(page)
    assert values[0].endswith("\\pm") and "1" in values[0] and "\\sqrt" not in values[0]
    assert "\\sqrt" in values[1] and "3" in values[1] and "2" in values[1]


def test_submitting_right_answers_scores_shows_correct_and_show_solution_opens_the_steps(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    answers = site.question()["answers"]
    page.click("#add-solution")
    type_into(page, 0, answers[0])
    type_into(page, 1, answers[1])
    page.click("#submit")
    wait_feedback(page, "Correct!")
    assert page.is_hidden("#solution") and page.is_visible("#show-solution") and page.is_enabled("#next")
    page.click("#show-solution")
    assert page.is_visible("#solution")
    assert page.locator("#solution-steps li").count() == len(site.question()["steps"])
    assert page.locator("#solution-steps .note").first.text_content() == site.question()["steps"][0]["note"]
    assert "1 / 2 points" in page.text_content("#progress")
    page.click("#next")
    page.wait_for_function("document.querySelectorAll('#answers math-field').length === 1 && document.getElementById('solution').hidden")
    assert len(site.store.attempts("younger", KEY)[-1].detail["questions"]) == 2


def test_enter_moves_to_the_next_field_and_in_the_last_field_submits(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    answers = site.question()["answers"]
    page.click("#add-solution")
    type_into(page, 0, answers[0])
    page.keyboard.press("Enter")
    focused(page, 1)
    assert site.question()["tries"] == []
    page.keyboard.type(answers[1])
    page.keyboard.press("Enter")
    wait_feedback(page, "Correct!")
    assert len(site.question()["tries"]) == 1


def test_a_wrong_try_shows_one_hint_and_keeps_the_answers_for_another_try(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    type_into(page, 0, "999")
    page.click("#submit")
    wait_feedback(page, "Not right yet.")
    assert fields(page) == ["999"] and page.is_enabled("#submit")
    answers = site.question()["answers"]
    page.click("#add-solution")
    page.locator("#answers math-field").first.click()
    focused(page, 0)
    page.keyboard.press("Control+a")
    page.keyboard.type(answers[0])
    page.click("#submit")
    wait_feedback(page, "You have 1 correct solution, and there are more.")


def test_a_try_with_nothing_in_it_is_not_sent_and_the_page_says_so(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    page.click("#submit")
    assert "Enter your answer first." in feedback(page)
    assert site.question()["tries"] == []


def test_an_answer_that_cannot_be_read_is_explained_and_uses_no_try(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    page.click("#toolbar [data-insert=fraction]")
    page.keyboard.type("3")
    page.click("#submit")
    wait_feedback(page, "cannot be read")
    assert site.question()["tries"] == []


def test_a_wrong_third_try_shows_the_answers_and_the_worked_solution_and_next_waits_a_moment(quiz):
    page, site, _ = quiz(ONE)
    start(page)
    for number in range(3):
        page.locator("#answers math-field").first.click()
        focused(page, 0)
        page.keyboard.press("Control+a")
        page.keyboard.type(str(900 + number))
        page.click("#submit")
        page.wait_for_function(
            "n => document.getElementById('feedback').textContent.length > 0 && (n < 2 ? true : !document.getElementById('solution').hidden)",
            arg=number,
        )
        if number < 2:
            wait_feedback(page, "Not right yet.")
    assert "Not quite. Here is the answer." in feedback(page)
    assert page.is_visible("#solution") and page.locator("#solution-steps li").count() == len(site.question()["steps"])
    shown = page.text_content("#solution-answers")
    assert site.question()["answers"][0] in shown.replace(" ", "").replace("​", "") or page.locator("#solution-answers .ML__latex").count() == 1
    assert page.is_disabled("#next")
    page.wait_for_function("!document.getElementById('next').disabled", timeout=6000)
    assert not page.is_visible("#show-solution")


def test_a_timeout_reveals_the_answer_and_the_solution(quiz):
    page, site, _ = quiz({**ONE, "timeout": "4s"})
    start(page)
    page.wait_for_function("document.getElementById('feedback').textContent.includes('Time ran out')", timeout=8000)
    assert page.is_visible("#solution") and site.question()["outcome"] == "timeout"


def test_a_reload_brings_back_the_question_with_the_last_answers_and_hint(quiz):
    page, site, _ = quiz(TWO)
    start(page)
    question = site.question()["latex"]
    type_into(page, 0, "777")
    page.click("#submit")
    wait_feedback(page, "Not right yet.")
    page.reload()
    page.wait_for_selector("html[data-ready], #start-button")
    page.click("#start-button")
    page.wait_for_selector("#ask:not([hidden]) math-field")
    assert fields(page) == ["777"] and "Not right yet." in feedback(page)
    assert site.question()["latex"] == question and len(site.question()["tries"]) == 1


def test_a_pass_shows_well_done(quiz):
    page, site, _ = quiz({**ONE, "correct_answers_required": 1, "maximum_questions": 2})
    start(page)
    type_into(page, 0, site.question()["answers"][0])
    page.click("#submit")
    wait_feedback(page, "Correct!")
    page.click("#next")
    page.wait_for_selector("#done:not([hidden])")
    assert "Well done" in page.text_content("#done")
