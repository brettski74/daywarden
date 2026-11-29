"""S050.5: word problem pools, the task body, how a try is marked, and the quiz the server judges and times."""

import copy
import json
import random
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from policy import maths_quiz_page, sentence_pools, word_problems  # noqa: E402
from policy.hierarchy import ConfigError, load  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402
from word_pools import COINS, EXAMPLE, POOL, SPHERE, YOUNGER, house, pool, write_pool  # noqa: E402

ZONE = ZoneInfo("America/Toronto")
START = datetime(2026, 11, 2, 16, 0, tzinfo=ZONE)
KEY = TaskKey("word_problems", "Word problems")
PATH = "/tasks/word_problems/Word%20problems"
ONE = {"pools": [POOL]}


def _load(directory: Path, body: dict | None = None):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "policy.yaml"
    path.write_text(house(body or ONE), encoding="utf-8")
    return load(path)


def _problems(directory: Path, body: dict | None = None) -> str:
    with pytest.raises(ConfigError) as raised:
        _load(directory, body)
    return "\n".join(raised.value.problems)


def _settings(directory: Path, body: dict | None = None):
    token = sentence_pools.use_config_root(directory)
    try:
        return word_problems.parse_settings(body or ONE)
    finally:
        sentence_pools.reset_config_root(token)


def _changed(problem: dict, **changes) -> dict:
    made = copy.deepcopy(problem)
    for key, value in changes.items():
        if value is None:
            made.pop(key, None)
        else:
            made[key] = value
    return made


# ---------------------------------------------------------------------------------------------
# Pools and the task body


def test_the_example_pool_loads_and_a_level_three_problem_has_nine_minutes(tmp_path):
    write_pool(tmp_path, EXAMPLE)
    assert [task.key for task in _load(tmp_path).tasks] == [KEY]
    settings = _settings(tmp_path)
    problems = settings.fields["problems"]
    assert [item["kind"] for item in problems] == ["word", "formula"]
    assert [item["level"] for item in problems] == [3.0, 2.0]
    assert settings.timeout == 180_000  # defaults to 3m
    assert sentence_pools.allowed_ms(problems[0]["level"], settings.timeout) == 9 * 60 * 1000
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (2, 2, 2)


def test_only_the_pools_a_word_problems_task_names_are_loaded(tmp_path):
    write_pool(tmp_path, EXAMPLE)
    write_pool(tmp_path, pool(_changed(COINS, equations=["d ="]), name="Broken"), "broken.yaml")
    assert [task.key for task in _load(tmp_path).tasks] == [KEY]
    assert "Broken" in _problems(tmp_path, {"pools": ["Broken"]})


def test_two_pools_with_the_same_name_fail_the_load_naming_both_files(tmp_path):
    write_pool(tmp_path, EXAMPLE, "one.yaml")
    write_pool(tmp_path, EXAMPLE, "two.yaml")
    problems = _problems(tmp_path)
    assert "one.yaml" in problems and "two.yaml" in problems and "word problem pool" in problems


def test_a_task_naming_a_missing_pool_or_a_pool_of_sentences_is_refused(tmp_path):
    write_pool(tmp_path, EXAMPLE)
    assert "unknown pool 'Nowhere'" in _problems(tmp_path, {"pools": ["Nowhere"]})


QUANTITIES = COINS["quantities"]


@pytest.mark.parametrize(
    ("pool_data", "says"),
    [
        ({"name": POOL, "problems": []}, "problems: must be a list of one or more problems"),
        ({"name": POOL, "level_of_difficulty": 11, "problems": [COINS]}, "level_of_difficulty"),
        ({"name": POOL, "level_of_difficulty": 0.4, "problems": [COINS]}, "level_of_difficulty"),
        (pool(_changed(COINS, level_of_difficulty=10.5)), "level_of_difficulty"),
        (pool(_changed(COINS, equations=[r"10d + 25(16 - d) = \frac{"])), "cannot be read"),
        (pool(_changed(COINS, equations=["d^2 = 100"], variables={"d": 10})), "more than one solution"),
        (pool(_changed(COINS, equations=["d = d"])), "do not have exactly one solution"),
        (pool(_changed(COINS, variables={"d": 9})), "The equations' solution is d = 10."),
        (pool(_changed(COINS, equations=["z = 3"])), "uses z"),
        (pool(_changed(COINS, quantities=QUANTITIES + [{"name": "Odd", "value": "d + z"}])), "uses z"),
        (pool(_changed(COINS, quantities=QUANTITIES + [{"name": "Odd", "value": r"\frac{1}{d - 10}"}])), "single number"),
        (pool(_changed(COINS, quantities=[dict(q, asked=False) for q in QUANTITIES])), "no quantity is asked"),
        (pool(_changed(COINS, quantities=QUANTITIES + [{"name": "eason's DIMES", "value": "d"}])), "is the same as entry 1"),
        (pool(_changed(COINS, steps=[{"note": "Wrong", "maths": "16 - d = 7"}])), "does not hold for the solution"),
        (pool(_changed(COINS, steps=[{"note": "Chain", "maths": r"d = 10 = \frac{20}{2} = 11"}])), "does not hold"),
        (pool(_changed(COINS, steps=[{"note": "Letter", "maths": "q = 6"}])), "uses q"),
        (pool(_changed(COINS, steps=[{"note": "Open", "maths": "2d +"}])), "cannot be read"),
        (pool(_changed(COINS, steps=None)), "steps: required"),
        (pool(_changed(COINS, extra=1)), "extra: unknown setting"),
        (pool(_changed(SPHERE, isolated=r"h = \frac{4r_s^3}{r_c^3}")), "is not equal to the equation"),
        (pool(_changed(SPHERE, isolated=r"h = \frac{4r_s^3}{r_c^2}h")), "must not be on the right"),
        (pool(_changed(SPHERE, known={"r_s": 10})), "r_c has no value in known"),
        (pool(_changed(SPHERE, steps=[{"note": "Slip", "maths": r"h = \frac{4(1000)}{196} = \frac{1000}{50}"}])), "does not hold"),
        (pool(_changed(SPHERE, answer={"value": "h", "unit": "cm"})), "places: required"),
        (pool(_changed(SPHERE, formulas=["V ="])), "cannot be read"),
        (pool({"text": "Both", "variables": {"d": 1}, "equation": "d = 1"}), "must be a word problem"),
    ],
)
def test_a_bad_pool_or_problem_fails_the_load_naming_the_pool_and_the_problem(tmp_path, pool_data, says):
    write_pool(tmp_path, pool_data)
    problems = _problems(tmp_path)
    assert says in problems
    assert POOL in problems or "word.yaml" in problems
    if "problems entry" in problems:
        assert "problems entry 1" in problems


def test_a_pool_with_no_name_fails_the_load(tmp_path):
    write_pool(tmp_path, {"problems": [COINS]})
    assert "name: required" in _problems(tmp_path)


@pytest.mark.parametrize(
    ("extra", "says"),
    [
        ({"timeout": "soon"}, "timeout"),
        ({"sentences": ["x"]}, "sentences: unknown setting"),
        ({"correct_answers_required": 3}, "correct_answers_required: must be a whole number from 1 to 2"),
        ({"minimum_questions": 0}, "minimum_questions"),
        ({"maximum_questions": 3}, "maximum_questions"),
        ({"problems": ["x"]}, "problems: unknown setting"),
    ],
)
def test_the_task_body_checks_its_fields_as_other_pooled_tasks_do(tmp_path, extra, says):
    write_pool(tmp_path, EXAMPLE)
    assert says in _problems(tmp_path, {**ONE, **extra})


def test_the_counts_default_against_the_runnable_size_and_a_timeout_overrides_the_default(tmp_path):
    write_pool(tmp_path, pool(*[_changed(COINS, text=f"Problem {n}") for n in range(10)]))
    settings = _settings(tmp_path, {**ONE, "timeout": "90s"})
    assert settings.timeout == 90_000
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (7, 7, 10)


def test_a_word_problem_may_use_two_variables_and_a_fractional_answer(tmp_path):
    data = _changed(
        COINS,
        variables={"d": 10, "q": 6},
        equations=["q = 16 - d", r"10d + 25q = 20d + 25\cdot\frac{q}{3}"],
        quantities=[{"name": "Quarters", "value": "q", "asked": True, "places": 1}],
        steps=[{"note": "Quarters", "maths": "q = 16 - 10"}],
    )
    write_pool(tmp_path, pool(data))
    question = word_problems.build_question(_settings(tmp_path).fields["problems"][0])
    assert (question["answers"], question["shown"], question["forms"]) == (["6"], ["6.0"], ["decimal:1"])


# ---------------------------------------------------------------------------------------------
# Marking


def _word(problem: dict = COINS) -> dict:
    return word_problems.build_question(word_problems._word_problem(problem, 3.0, "test"))


def _sphere() -> dict:
    return word_problems.build_question(word_problems._formula_problem(SPHERE, 2.0, "test"))


def _try(variables, equations, answers) -> dict:
    return {
        "variables": [{"letter": letter, "quantity": at} for letter, at in variables],
        "equations": equations,
        "answers": answers,
    }


DIMES, QUARTERS, ZOE_COINS = 0, 1, 4
ONE_VARIABLE = r"10d + 25(16 - d) = 20d + 25\cdot\frac{16 - d}{3}"


def test_the_question_stores_the_reference_and_the_answers_as_the_child_sees_them():
    question = _word()
    assert question["answers"] == ["22"] and question["forms"] == ["exact"] and question["pattern"] == "word_problem"
    assert [item["note"] for item in question["steps"]][0].startswith("Let d be")
    sphere = _sphere()
    assert sphere["answers"] == [r"\frac{1000}{49}"] and sphere["shown"] == ["20.41"] and sphere["form"] == "decimal:2"


@pytest.mark.parametrize(
    "tried",
    [
        _try([("d", DIMES)], [ONE_VARIABLE], ["22"]),
        _try([("d", DIMES)], [r"10d+25(16-d)=20d+\frac{25(16-d)}{3}"], ["22"]),
        _try([("d", DIMES), ("q", QUARTERS)], ["q = 16 - d", r"10d + 25q = 20d + 25\cdot\frac{q}{3}"], ["22"]),
        _try([("w", DIMES)], [r"10w + 25(16 - w) = 20w + 25\cdot\frac{16 - w}{3}"], ["22"]),
    ],
)
def test_equations_that_give_each_variable_its_quantitys_value_are_right(tried):
    assert word_problems.mark_word(_word(), tried).kind == "right"


def test_a_variable_mapped_to_the_wrong_quantity_gets_the_wrong_value_hint():
    marked = word_problems.mark_word(_word(), _try([("d", ZOE_COINS)], [ONE_VARIABLE], ["22"]))
    assert (marked.kind, marked.hint) == ("wrong", "Your equations give the wrong value for Zoe's coins.")
    marked = word_problems.mark_word(_word(), _try([("d", DIMES), ("q", ZOE_COINS)], ["q = 16 - d", ONE_VARIABLE], ["22"]))
    assert marked.hint == "Your equations give the wrong value for Zoe's coins."


def test_the_hint_names_the_first_wrong_variable_in_his_order():
    marked = word_problems.mark_word(
        _word(), _try([("q", QUARTERS), ("d", 2)], ["q = 16 - d", ONE_VARIABLE], ["22"])
    )
    assert marked.hint == "Your equations give the wrong value for Zoe's dimes."


@pytest.mark.parametrize(
    "equations",
    [["d = d"], ["d^2 = 100"], ["0 = 1"], ["d = 10", "d = 11"]],
)
def test_equations_without_exactly_one_solution_are_wrong_and_say_so(equations):
    marked = word_problems.mark_word(_word(), _try([("d", DIMES)], equations, ["22"]))
    assert (marked.kind, marked.hint) == ("wrong", "Your equations don't have exactly one solution.")


def test_a_defined_variable_the_equations_leave_free_is_not_one_solution():
    marked = word_problems.mark_word(_word(), _try([("d", DIMES), ("q", QUARTERS)], [ONE_VARIABLE], ["22"]))
    assert marked.hint == "Your equations don't have exactly one solution."


def test_right_equations_with_a_wrong_answer_say_to_check_the_answer():
    marked = word_problems.mark_word(_word(), _try([("d", DIMES)], [ONE_VARIABLE], ["21"]))
    assert (marked.kind, marked.hint) == ("wrong", "Your equations are right. Check your answer.")
    marked = word_problems.mark_word(_word(), _try([("d", DIMES)], [ONE_VARIABLE], [""]))
    assert marked.hint == "Your equations are right. Check your answer."


def test_wrong_equations_are_wrong_even_when_the_answer_is_right():
    marked = word_problems.mark_word(_word(), _try([("d", DIMES)], ["d = 9"], ["22"]))
    assert marked.kind == "wrong" and "equations" in marked.hint


def test_an_answer_that_is_the_right_value_in_the_wrong_form_never_ends_the_question():
    marked = word_problems.mark_word(_word(), _try([("d", DIMES)], [ONE_VARIABLE], [r"\frac{44}{2}"]))
    assert marked.kind == "form" and marked.hint.startswith("Right value. ")


@pytest.mark.parametrize(
    ("tried", "says"),
    [
        (_try([("d", DIMES)], ["x + d = 3"], ["22"]), "the letter x is in your equations"),
        (_try([("d", DIMES)], ["d ="], ["22"]), "equation 1 cannot be read"),
        (_try([("d", DIMES)], ["d + 3"], ["22"]), "equation 1 needs an = sign"),
        (_try([("d", DIMES)], [ONE_VARIABLE], [r"\frac{1"]), "your answer for Zoe's coins cannot be read"),
        (_try([("d", None)], [ONE_VARIABLE], ["22"]), "choose what d stands for"),
        (_try([("", DIMES)], [ONE_VARIABLE], ["22"]), "type a letter"),
        (_try([("d", DIMES), ("d", QUARTERS)], [ONE_VARIABLE], ["22"]), "d is defined more than once"),
        (_try([("1+", DIMES)], [ONE_VARIABLE], ["22"]), "cannot be a variable"),
        (_try([], [ONE_VARIABLE], ["22"]), "define at least one variable"),
        (_try([("d", DIMES)], [], ["22"]), "write at least one equation"),
    ],
)
def test_a_try_with_a_gap_or_an_unreadable_part_is_refused_and_names_the_problem(tried, says):
    with pytest.raises(ValueError) as refused:
        word_problems.mark_word(_word(), tried)
    assert says in str(refused.value)


def _formula(isolated: str, answer: str):
    return word_problems.mark_formula(_sphere(), {"isolated": isolated, "answer": answer})


@pytest.mark.parametrize(
    "isolated",
    [r"\frac{4r_s^3}{r_c^2}", r"h=\frac{4r_s^3}{r_c^2}", r"\frac{4}{r_c^2}r_s^3", r"4r_s^3\cdot\frac{1}{r_c^2}", r"\frac{8r_s^3}{2r_c^2}"],
)
def test_an_isolated_expression_is_right_when_it_equals_the_reference_for_every_value_of_the_other_letters(isolated):
    assert _formula(isolated, "20.41").kind == "right"


def test_a_formula_problems_hint_says_which_of_the_two_is_wrong():
    assert _formula(r"\frac{4r_s^3}{r_c^3}", "20.41").hint == "Your expression for h is not right yet."
    assert _formula(r"\frac{4r_s^3}{r_c^2}", "20.5").hint == "Your expression is right. Check your answer."
    assert _formula(r"\frac{4r_s^3}{r_c^3}", "20.5").hint == "Neither your expression for h nor your answer is right yet."
    assert _formula("", "20.41").hint == "Your expression for h is not right yet."
    assert _formula(r"\frac{4r_s^3}{r_c^2}", "").hint == "Your expression is right. Check your answer."
    assert _formula(r"h = 3", "20.41").kind == "wrong"
    assert _formula(r"x = \frac{4r_s^3}{r_c^2}", "20.41").kind == "wrong"


def test_a_formula_answer_to_the_wrong_number_of_places_does_not_count():
    marked = _formula(r"\frac{4r_s^3}{r_c^2}", "20.4")
    assert marked.kind in ("form", "wrong") and marked.kind != "right"


def test_a_formula_try_that_cannot_be_read_or_is_empty_is_refused():
    for given, answer, says in [(r"\frac{4", "20.41", "cannot be read"), (r"\frac{4r_s^3}{r_c^2}", r"\frac{1", "cannot be read"), ("", "", "enter an answer")]:
        with pytest.raises(ValueError) as refused:
            _formula(given, answer)
        assert says in str(refused.value)


# ---------------------------------------------------------------------------------------------
# The quiz


class Quiz:
    """One child working through a word problems task, on a clock the test sets."""

    def __init__(self, directory: Path, data: dict, body: dict | None = None, seed: int = 1):
        self.directory = directory
        self.body = body or ONE
        write_pool(directory, data)
        self.path = directory / "policy.yaml"
        self.path.write_text(house(self.body), encoding="utf-8")
        self.policy = load(self.path)
        self.store = AttemptStore(connection=PolicyStore(":memory:").connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        self.rng = random.Random(seed)

    def _respond(self, now, method, query=None, body=b""):
        saved = maths_quiz_page._RNG
        maths_quiz_page._RNG = self.rng
        token = sentence_pools.use_config_root(self.directory)
        try:
            return respond_task(
                self.policy, self.store, method=method, path=PATH, client_ip=YOUNGER, now=now,
                query=query, body=body, sounds=self.sounds,
            )
        finally:
            sentence_pools.reset_config_root(token)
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

    def detail(self) -> dict:
        return self.store.attempts("younger", KEY)[-1].detail


RIGHT_WORD = _try([("d", DIMES)], [ONE_VARIABLE], ["22"])
WRONG_WORD = _try([("d", DIMES)], ["d = 9"], ["22"])
RIGHT_FORMULA = {"isolated": r"\frac{4r_s^3}{r_c^2}", "answer": "20.41"}
WRONG_FORMULA = {"isolated": r"\frac{4r_s^3}{r_c^3}", "answer": "20.41"}


def _first(directory: Path, problem: dict = COINS, body: dict | None = None, **options) -> tuple[Quiz, dict]:
    quiz = Quiz(directory, pool(problem), body, **options)
    quiz.open(START)
    return quiz, quiz.ask(START)


def test_a_word_problem_question_sends_its_text_and_quantities_but_never_the_reference(tmp_path):
    quiz, question = _first(tmp_path)
    assert question["kind"] == "word" and question["text"] == COINS["text"] and question["try"] == 1
    assert [item["name"] for item in question["quantities"]][:2] == ["Eason's dimes", "Eason's quarters"]
    assert [item["asked"] for item in question["quantities"]] == [False, False, False, False, True, False]
    assert question["allowed_ms"] == 540_000 and question["answers"] is None
    text = json.dumps(question)
    assert "variables" not in question and "equations" not in question and "steps" not in question and "800" not in text
    page = quiz.open(START).body
    assert "Add variable" in page and "Add equation" in page and 'id="variables"' in page and "Try a different task" in page


def test_a_formula_problem_question_sends_the_text_the_formulas_and_the_letter_to_isolate(tmp_path):
    _, question = _first(tmp_path, SPHERE)
    assert question["kind"] == "formula" and question["isolate"] == "h" and question["formulas"] == SPHERE["formulas"]
    assert (question["unit"], question["places"], question["allowed_ms"]) == ("cm", 2, 360_000)
    assert "isolated" not in question and "answers" not in json.dumps({k: v for k, v in question.items() if k != "answers"})


def test_the_question_is_stored_whole_on_the_attempt_with_its_reference(tmp_path):
    quiz, _ = _first(tmp_path)
    stored = quiz.stored()
    assert stored["type"] == "word_problems" and stored["pattern"] == "word_problem" and stored["index"] == 0
    assert stored["variables"] == {"d": "10"} and stored["answers"] == ["22"] and stored["steps"]


@pytest.mark.parametrize(("tries", "scored"), [(0, 1), (1, 0.5), (2, 0.25)])
def test_a_right_try_scores_by_the_try_it_comes_on(tmp_path, tries, scored):
    quiz, question = _first(tmp_path)
    for number in range(tries):
        result = quiz.answer(START, question, WRONG_WORD)
        assert result["outcome"] == "wrong" and result["try"] == number + 1
    result = quiz.answer(START, question, RIGHT_WORD)
    assert result["outcome"] == "correct" and result["scored"] == scored and result["sound"]
    assert result["solution"]["equations"] == [COINS["equations"][0]]
    assert quiz.stored()["tries"][-1]["answers"] == RIGHT_WORD


def test_a_wrong_try_says_one_hint_and_a_wrong_third_try_shows_equations_answers_and_steps(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START, question, WRONG_WORD)
    assert result["hint"] == "Your equations give the wrong value for Eason's dimes." and result["solution"] is None
    quiz.answer(START, question, WRONG_WORD)
    result = quiz.answer(START, question, WRONG_WORD)
    assert result["outcome"] == "incorrect" and result["scored"] == 0 and result["try"] == 3
    solution = result["solution"]
    assert solution["equations"] == [COINS["equations"][0]]
    assert solution["answers"] == [{"name": "Zoe's coins", "latex": "22", "unit": "coins"}]
    assert [step["note"] for step in solution["steps"]] == [step["note"] for step in COINS["steps"]]
    assert solution["steps"][2]["latex"] == "800 = 80d"
    assert {"letter": "d", "name": "Eason's dimes"} in solution["variables"]


def test_a_formula_problem_is_marked_and_shows_its_isolated_equation_when_it_ends(tmp_path):
    quiz, question = _first(tmp_path, SPHERE)
    result = quiz.answer(START, question, WRONG_FORMULA)
    assert result["hint"] == "Your expression for h is not right yet."
    result = quiz.answer(START, question, RIGHT_FORMULA)
    assert result["outcome"] == "correct" and result["scored"] == 0.5
    assert result["solution"]["equations"] == [SPHERE["isolated"]]
    assert result["solution"]["answers"] == [{"name": "h", "latex": "20.41", "unit": "cm"}]


def test_a_right_value_in_the_wrong_form_uses_a_try_and_never_ends_the_question(tmp_path):
    quiz, question = _first(tmp_path)
    form = _try([("d", DIMES)], [ONE_VARIABLE], [r"\frac{44}{2}"])
    quiz.answer(START, question, WRONG_WORD)
    quiz.answer(START, question, WRONG_WORD)
    for _ in range(2):
        result = quiz.answer(START, question, form)
        assert result["outcome"] == "wrong" and result["form"] is True and result["hint"].startswith("Right value. ")
    result = quiz.answer(START, question, RIGHT_WORD)
    assert result["outcome"] == "correct" and result["scored"] == 0.25


def test_a_try_with_nothing_in_it_or_a_gap_is_refused_and_uses_no_try(tmp_path):
    quiz, question = _first(tmp_path)
    nothing = _try([], [], [""])
    for sent, says in [
        (nothing, "enter an answer"),
        (_try([("d", None)], [ONE_VARIABLE], ["22"]), "choose what d stands for"),
        (_try([("d", DIMES)], ["x = 3"], ["22"]), "The letter x is in your equations"),
        (_try([("d", DIMES)], [ONE_VARIABLE], [r"\frac{1"]), "cannot be read"),
    ]:
        status, result = quiz.send(START, question, sent)
        assert status == 200 and says.lower() in result["refused"].lower()
    assert quiz.stored()["tries"] == []
    assert quiz.answer(START, question, RIGHT_WORD)["scored"] == 1


def test_a_try_that_is_not_the_right_shape_is_refused(tmp_path):
    quiz, question = _first(tmp_path)
    for sent in (["22"], {"variables": "d", "equations": [], "answers": [""]}, {"variables": [], "equations": [], "answers": []},
                 {"variables": [{"letter": "d", "quantity": 99}], "equations": [], "answers": ["1"]}):
        status, result = quiz.send(START, question, sent)
        assert status == 200 and "refused" in result
    assert quiz.stored()["tries"] == []


def test_a_timeout_closes_the_question_with_no_points_and_shows_the_solution(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START + timedelta(minutes=9, seconds=20), question, _try([], [], [""]), expired=True)
    assert result["outcome"] == "timeout" and result["scored"] == 0 and result["solution"]["steps"]


def test_a_reload_brings_back_the_same_question_with_his_last_try(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, WRONG_WORD)
    again = quiz.ask(START + timedelta(seconds=30))
    assert again["id"] == question["id"] and again["try"] == 2
    assert again["answers"] == WRONG_WORD and again["hint"].startswith("Your equations give the wrong value")


def test_no_problem_repeats_and_the_run_passes_or_fails_as_other_quizzes_do(tmp_path):
    second = _changed(COINS, text="Another coins problem")
    quiz = Quiz(tmp_path, pool(COINS, second), {**ONE, "correct_answers_required": 2})
    quiz.open(START)
    first = quiz.ask(START)
    quiz.answer(START, first, RIGHT_WORD)
    other = quiz.ask(START)
    assert other["text"] != first["text"]
    result = quiz.answer(START, other, RIGHT_WORD)
    assert result["finished"] is True and result["result"] == "pass" and result["points"] == 2


def test_the_run_fails_when_the_points_cannot_be_reached(tmp_path):
    second = _changed(COINS, text="Another coins problem")
    quiz = Quiz(tmp_path, pool(COINS, second), {**ONE, "correct_answers_required": 2})
    quiz.open(START)
    question = quiz.ask(START)
    for _ in range(2):
        for _ in range(3):
            result = quiz.answer(START, question, WRONG_WORD)
        assert result["outcome"] == "incorrect"
        if not result["finished"]:
            question = quiz.ask(START)
    assert result["finished"] is True and result["result"] != "pass"


def test_a_run_keeps_its_problems_when_the_pool_is_edited_and_the_policy_reloaded(tmp_path):
    quiz, question = _first(tmp_path)
    write_pool(tmp_path, pool(_changed(COINS, text="A different problem")))
    quiz.policy = load(quiz.path)
    again = quiz.ask(START)
    assert again["id"] == question["id"] and again["text"] == COINS["text"]
    assert quiz.answer(START, again, RIGHT_WORD)["outcome"] == "correct"


def test_giving_up_abandons_the_attempt(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.give_up(START)
    assert quiz.store.attempts("younger", KEY)[-1].detail["questions"][-1]["outcome"] is not None
