"""S050.2: the maths quiz the server judges and times, run through the child's task page."""

import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conftest import merge_task_types  # noqa: E402
from policy import maths_quiz_page  # noqa: E402
from policy.hierarchy import load  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

ZONE = ZoneInfo("America/Toronto")
YOUNGER = "192.0.2.40"
START = datetime(2026, 11, 2, 16, 0, tzinfo=ZONE)
KEY = TaskKey("equations", "Linear equations")
PATH = "/tasks/equations/Linear%20equations"
# One integer answer per question, so a test can name a wrong answer and a right one in the wrong form.
SIMPLE = {"patterns": ["one_step_add"], "solutions": ["integer"], "correct_answers_required": 2, "maximum_questions": 3}


def _house(body: dict) -> str:
    tasks = f"  equations:\n    Linear equations:\n      group: younger\n      body: {json.dumps(body)}\n"
    return f"""\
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
"""


class Quiz:
    """One child working through the equations task, on a clock the test sets."""

    def __init__(self, directory: Path, body: dict | None = None, seed: int = 1):
        self.directory = directory
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / "policy.yaml"
        self.path.write_text(_house(body or SIMPLE), encoding="utf-8")
        self.policy = load(self.path)
        saved = PolicyStore(":memory:")
        self.store = AttemptStore(connection=saved.connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        self.rng = random.Random(seed)

    def reload(self, body: dict) -> None:
        self.path.write_text(_house(body), encoding="utf-8")
        self.policy = load(self.path)

    def _respond(self, now, method, query=None, body=b""):
        saved = maths_quiz_page._RNG
        maths_quiz_page._RNG = self.rng
        try:
            return respond_task(
                self.policy, self.store, method=method, path=PATH, client_ip=YOUNGER, now=now,
                query=query, body=body, sounds=self.sounds,
            )
        finally:
            maths_quiz_page._RNG = saved

    def open(self, now):
        page = self._respond(now, "GET")
        self.post(now, "visit", {})
        return page

    def give_up(self, now):
        return self._respond(now, "POST")

    def post(self, now, action, payload):
        page = self._respond(now, "POST", {"do": action}, json.dumps(payload).encode())
        return page.status, json.loads(page.body)

    def ask(self, now) -> dict:
        status, payload = self.post(now, "question", {})
        assert status == 200, payload
        return payload

    def send(self, now, question, answers, *, expired=False) -> tuple[int, dict]:
        return self.post(now, "answer", {"id": question["id"], "answers": answers, "expired": expired})

    def answer(self, now, question, answers, *, expired=False) -> dict:
        status, payload = self.send(now, question, answers, expired=expired)
        assert status == 200, payload
        assert "refused" not in payload, payload
        return payload

    def stored(self) -> dict:
        return self.store.attempts("younger", KEY)[-1].detail["questions"][-1]

    def right(self) -> list[str]:
        return list(self.stored()["answers"])

    def wrong(self) -> list[str]:
        return [str(int(self.stored()["answers"][0]) + 100)]

    def not_simplified(self) -> list[str]:
        """The answer's value as a fraction that is not a whole number."""
        return [f"\\frac{{{2 * int(self.stored()['answers'][0])}}}{{2}}"]


def _first(directory: Path, body: dict | None = None, seed: int = 1, now=START) -> tuple[Quiz, dict]:
    quiz = Quiz(directory, body, seed)
    quiz.open(now)
    return quiz, quiz.ask(now)


def test_the_question_has_its_text_prompt_and_letter_but_never_the_answer(tmp_path):
    quiz, question = _first(tmp_path)
    assert question["letter"] in "xythpqnm" and question["prompt"] == f"Solve for {question['letter']}. Give exact answers."
    assert question["latex"] == quiz.stored()["latex"] and question["try"] == 1
    assert question["allowed_ms"] == 90_000  # 3m timeout, level 0.5
    assert question["answers"] is None and not {"steps", "shown", "form", "solution"} & set(question)
    page = quiz.open(START).body
    assert "0 / 2 points" in page and "2 points to pass" in page and "Try a different task" in page
    assert "Work it out on paper" in page and "Add solution" in page and 'id="toolbar"' in page
    assert "/maths/assets/mathlive.min.js" in page


def test_each_question_gets_the_timeout_times_its_pattern_level(tmp_path):
    quiz, question = _first(tmp_path, {"patterns": ["fractions"], "solutions": ["integer"]})
    assert question["allowed_ms"] == 270_000
    quiz, question = _first(tmp_path / "b", {"patterns": ["isolate"], "timeout": "90s"})
    assert question["allowed_ms"] == 180_000


def test_the_question_is_stored_with_its_answers_and_worked_solution(tmp_path):
    quiz, question = _first(tmp_path)
    stored = quiz.stored()
    assert stored["pattern"] == "one_step_add" and stored["answers"] and stored["steps"] and stored["form"] == "exact"
    assert stored["latex"] == question["latex"] and stored["type"] == "equations"


@pytest.mark.parametrize(("tries", "scored"), [(0, 1), (1, 0.5), (2, 0.25)])
def test_a_right_answer_scores_by_the_try_it_comes_on(tmp_path, tries, scored):
    quiz, question = _first(tmp_path)
    for number in range(tries):
        result = quiz.answer(START, question, quiz.wrong())
        assert result["outcome"] == "wrong" and result["try"] == number + 1
    result = quiz.answer(START, question, quiz.right())
    assert result["outcome"] == "correct" and result["scored"] == scored and result["sound"]
    assert result["solution"]["steps"] and result["solution"]["answers"][0].endswith(quiz.right()[0])


def test_a_wrong_value_on_the_third_try_ends_the_question_with_no_points_and_shows_the_solution(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, quiz.wrong())
    quiz.answer(START, question, quiz.wrong())
    result = quiz.answer(START, question, ["5000"])
    assert result["outcome"] == "incorrect" and result["scored"] == 0 and result["try"] == 3
    assert result["solution"]["answers"] == [f"{question['letter']}={quiz.right()[0]}"]
    assert [step["note"] for step in result["solution"]["steps"]] == [step["note"] for step in quiz.stored()["steps"]]
    assert quiz.stored()["outcome"] == "incorrect" and quiz.stored()["points"] == 0


def test_a_wrong_try_says_only_how_far_off_it_is(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START, question, quiz.wrong())
    assert result["hint"] == "Not right yet." and result["form"] is False and result["solution"] is None
    assert quiz.right()[0] not in json.dumps(result)
    result = quiz.answer(START, question, [f"-{quiz.right()[0]}".replace("--", "")])
    assert result["hint"] == "Check your signs."


def test_a_right_value_in_the_wrong_form_uses_a_try_and_says_what_to_fix(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START, question, quiz.not_simplified())
    assert result["outcome"] == "wrong" and result["form"] is True and result["try"] == 1
    assert result["hint"].startswith("Right value. ") and result["solution"] is None
    result = quiz.answer(START, question, quiz.right())
    assert result["outcome"] == "correct" and result["scored"] == 0.5


def test_wrong_wrong_then_two_wrong_forms_then_right_scores_a_quarter(tmp_path):
    quiz, question = _first(tmp_path)
    assert quiz.answer(START, question, quiz.wrong())["outcome"] == "wrong"
    assert quiz.answer(START, question, quiz.wrong())["outcome"] == "wrong"
    for number in (3, 4):
        result = quiz.answer(START, question, quiz.not_simplified())
        assert (result["outcome"], result["form"], result["try"]) == ("wrong", True, number)
    result = quiz.answer(START, question, quiz.right())
    assert (result["outcome"], result["scored"], result["try"]) == ("correct", 0.25, 5)
    assert len(quiz.stored()["tries"]) == 5


def test_a_right_value_in_the_wrong_form_never_ends_the_question_until_the_time_runs_out(tmp_path):
    quiz, question = _first(tmp_path)
    for _ in range(6):
        assert quiz.answer(START, question, quiz.not_simplified())["outcome"] == "wrong"
    result = quiz.answer(START + timedelta(seconds=89), question, quiz.not_simplified(), expired=True)
    assert result["outcome"] == "timeout" and result["scored"] == 0 and result["solution"]["steps"]
    assert result["sound"]


def test_a_wrong_value_after_the_third_try_ends_it_too(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, quiz.not_simplified())
    quiz.answer(START, question, quiz.not_simplified())
    assert quiz.answer(START, question, quiz.not_simplified())["outcome"] == "wrong"
    assert quiz.answer(START, question, quiz.wrong())["outcome"] == "incorrect"


@pytest.mark.parametrize("answers", [[], [""], ["  ", ""], "5", None, [5], [["5"]]])
def test_a_try_with_no_answer_is_refused_and_is_not_a_try(tmp_path, answers):
    quiz, question = _first(tmp_path)
    status, payload = quiz.send(START, question, answers)
    assert status == 200 and "refused" in payload and "outcome" not in payload
    assert quiz.stored()["tries"] == []


@pytest.mark.parametrize("answer", ["\\frac{1}{", "5+", "\\placeholder{}", "\\sqrt[4]{2}"])
def test_an_answer_that_cannot_be_read_is_refused_and_is_not_a_try(tmp_path, answer):
    quiz, question = _first(tmp_path)
    status, payload = quiz.send(START, question, ["", answer])
    assert status == 200 and "answer 2 cannot be read" in payload["refused"].lower()
    assert quiz.stored()["tries"] == []
    assert quiz.answer(START, question, quiz.right())["outcome"] == "correct"


def test_empty_fields_are_ignored_and_a_leading_letter_is_dropped(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START, question, ["", f"{question['letter']}={quiz.right()[0]}", ""])
    assert result["outcome"] == "correct"


def test_the_timer_running_out_with_nothing_typed_is_a_timeout_with_no_try(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START + timedelta(seconds=89), question, [], expired=True)
    assert result["outcome"] == "timeout" and result["scored"] == 0 and result["solution"]["steps"]
    assert quiz.stored()["tries"] == []


def test_a_try_after_the_deadline_is_a_timeout_even_when_right(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START + timedelta(seconds=91), question, quiz.right())
    assert result["outcome"] == "timeout" and result["scored"] == 0


def test_a_try_for_a_question_that_is_not_open_reloads_the_page(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, quiz.right())
    status, payload = quiz.send(START, question, ["1"])
    assert status == 409 and payload == {"reload": True}


def test_a_reload_brings_back_the_question_with_the_try_used_the_last_answers_and_their_hint(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, ["7", "8"])
    again = quiz.ask(START + timedelta(seconds=20))
    assert again["id"] == question["id"] and again["latex"] == question["latex"]
    assert again["try"] == 2 and again["answers"] == ["7", "8"] and again["hint"] == "Not right yet."
    assert again["left_ms"] == 70_000
    assert quiz.stored()["tries"][0]["answers"] == ["7", "8"]


def test_a_question_left_showing_when_the_page_is_reloaded_past_its_deadline_is_a_timeout(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.open(START + timedelta(seconds=120))
    assert quiz.stored()["outcome"] == "timeout"


def test_no_question_repeats_within_an_attempt(tmp_path):
    quiz = Quiz(tmp_path, {"patterns": ["one_step_add"], "solutions": ["integer"], "correct_answers_required": 50, "maximum_questions": 50})
    quiz.open(START)
    seen = []
    for number in range(50):
        question = quiz.ask(START)
        seen.append(question["latex"])
        quiz.answer(START, question, quiz.right())
    assert len(set(seen)) == 50


def test_a_run_passes_on_enough_points_and_records_it(tmp_path):
    quiz = Quiz(tmp_path)
    quiz.open(START)
    result = {}
    for _ in range(2):
        question = quiz.ask(START)
        result = quiz.answer(START, question, quiz.right())
    assert result["finished"] and result["result"] == "pass" and result["points"] == 2
    assert quiz.store.attempts("younger", KEY)[-1].outcome == "pass"


def test_a_run_fails_at_the_maximum_questions_or_when_the_pass_mark_is_out_of_reach(tmp_path):
    body = {**SIMPLE, "correct_answers_required": 3, "minimum_questions": 3, "maximum_questions": 4}
    quiz = Quiz(tmp_path, body)
    quiz.open(START)
    results = []
    for _ in range(4):
        question = quiz.ask(START)
        for _try in range(3):
            result = quiz.answer(START, question, quiz.wrong())
        results.append(result)
        if result["finished"]:
            break
    # Three questions answered wrong already put 3 points out of reach with only one left.
    assert results[-1]["finished"] and results[-1]["result"] == "failure"
    assert quiz.store.attempts("younger", KEY)[-1].outcome == "failure"


def test_the_start_and_question_progress_follow_points_minimum_and_maximum(tmp_path):
    quiz, question = _first(tmp_path, {**SIMPLE, "minimum_questions": 3, "maximum_questions": 5, "correct_answers_required": 2})
    assert (question["points"], question["required"], question["number"], question["minimum"], question["maximum"]) == (0, 2, 0, 3, 5)
    result = quiz.answer(START, question, quiz.wrong())
    quiz.answer(START, question, quiz.right())
    page = quiz.open(START).body
    assert "0.5 / 2 points" in page and "Question 2 · 3 minimum · 5 maximum" in page


def test_a_run_keeps_its_settings_and_questions_when_the_policy_is_edited(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.reload({"patterns": ["isolate"], "maximum_questions": 10, "correct_answers_required": 7})
    again = quiz.ask(START + timedelta(seconds=1))
    assert again["latex"] == question["latex"] and again["required"] == 2 and again["maximum"] == 3
    quiz.answer(START, again, quiz.right())
    assert quiz.ask(START)["prompt"].startswith("Solve for")  # still the pattern the run started with
    stored = quiz.store.attempts("younger", KEY)[-1].detail["settings"]
    assert stored["patterns"] == [{"pattern": "one_step_add", "weight": 1}]


def test_giving_up_abandons_the_attempt_and_times_out_the_open_question(tmp_path):
    quiz, question = _first(tmp_path)
    page = quiz.give_up(START + timedelta(seconds=5))
    assert page.status == 302
    attempt = quiz.store.attempts("younger", KEY)[-1]
    assert attempt.outcome == "abandoned" and attempt.detail["questions"][0]["outcome"] == "timeout"


def test_sounds_are_chosen_for_right_wrong_and_timeout(tmp_path):
    quiz, question = _first(tmp_path)
    wrong = quiz.answer(START, question, quiz.wrong())
    right = quiz.answer(START, question, quiz.right())
    assert "incorrect" in wrong["sound"] and "correct" in right["sound"] and "/correct/" in right["sound"]
    assert "/incorrect/" in wrong["sound"]
    question = quiz.ask(START)
    late = quiz.answer(START + timedelta(seconds=95), question, [], expired=True)
    assert "/timeout/" in late["sound"]


def test_the_attempt_report_can_show_an_equations_attempt(tmp_path):
    from policy.review import attempt_report

    quiz, question = _first(tmp_path)
    quiz.answer(START, question, quiz.wrong())
    attempt = quiz.store.attempts("younger", KEY)[-1]
    report = attempt_report(quiz.store, str(attempt.id), now=START)
    assert report["type"] == "equations" and "answers" in json.dumps(report)
