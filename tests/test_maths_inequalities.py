"""S050.4: the inequality patterns make true questions with true worked solutions, answers are marked in either form, and the quiz serves them."""

import json
import random
import sys
from datetime import datetime
from fractions import Fraction
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import sympy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conftest import merge_task_types  # noqa: E402
from policy import maths, maths_inequalities, maths_quiz_page  # noqa: E402
from policy.hierarchy import ConfigError, load  # noqa: E402
from policy.maths_inequalities import KIND, PATTERNS, mark, mark_inequality, mark_interval  # noqa: E402
from policy.maths_quiz import parse_settings  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

DRAWS = 40
SOLVABLE = [(name, kind) for name, pattern in PATTERNS.items() for kind in pattern.kinds]


def _draw(name: str, kind: str, seed: int) -> dict:
    rng = random.Random(seed)
    letter = rng.choice(maths_inequalities.LETTERS)
    made = PATTERNS[name].build(rng, kind, letter)
    return {**made, "letter": letter}


def _holds(latex: str, letter: str, value) -> bool:
    """Return whether every relation in ``latex`` (a chain is two) is true when the letter is ``value``."""
    symbol = sympy.Symbol(letter)
    for _, op, left, right in maths_inequalities._chain_nodes(latex):
        a = maths.value_of(left).subs(symbol, value)
        b = maths.value_of(right).subs(symbol, value)
        if not {"<": a < b, "<=": a <= b, ">": a > b, ">=": a >= b, "=": a == b}[op]:
            return False
    return True


def _points(lower, upper) -> list:
    """Values around and on the end points, inside and outside the solution."""
    ends = [sympy.nsimplify(maths.value_of(maths.parse(end[0])[0])) for end in (lower, upper) if end]
    points = []
    for end in ends:
        points += [end - 1, end - sympy.Rational(1, 100), end, end + sympy.Rational(1, 100), end + 1]
    points += [min(ends) - 50, max(ends) + 50]
    return points


@pytest.mark.parametrize(("name", "kind"), SOLVABLE)
def test_the_answer_is_exactly_the_questions_solution_and_every_step_keeps_it(name, kind):
    for seed in range(DRAWS):
        draft = _draw(name, kind, seed)
        letter, lower, upper = draft["letter"], draft["lower"], draft["upper"]
        answer = maths_inequalities.inequality_text(letter, lower, upper)
        interval = maths_inequalities.interval_text(lower, upper)
        assert draft["steps"], draft["latex"]
        for point in _points(lower, upper):
            truth = _holds(draft["latex"], letter, point)
            assert truth == _holds(answer, letter, point), (draft["latex"], answer, point)
            for item in draft["steps"]:
                # Every step shows the whole inequality as it stands after that step.
                assert item["note"].strip()
                line = item["latex"]
                assert letter in line, (draft["latex"], item)
                assert _holds(line, letter, point) == truth, (draft["latex"], line, point)
        # Both ways of writing the answer are marked right, and the interval agrees with the inequality.
        question = {"ask": "both", "variable": letter, "form": "exact", "answers": [answer, interval]}
        assert mark(question, [answer, interval]).kind == "right", (draft["latex"], answer, interval)


def test_a_root_is_worked_out_in_the_inequality_before_both_sides_are_divided():
    rng = random.Random(2)
    fields = KIND.parse_fields({"patterns": ["root"], "solutions": ["integer"]})
    made = next(q for q in (maths_inequalities.generate(fields, rng) for _ in range(200)) if q["latex"].startswith("\\sqrt[3]{64}"))
    first, second, third = made["steps"][:3]
    assert first["note"] == "Work out the cube root of 64" and first["latex"].startswith("4")
    assert second["note"].startswith("Divide both sides by") and second["latex"].startswith("\\frac{4}")
    assert third["note"] == "Simplify"


def test_the_end_points_have_the_kind_the_task_asks_for():
    for seed in range(DRAWS):
        for name, kind in SOLVABLE:
            draft = _draw(name, kind, seed)
            ends = [maths.value_of(maths.parse(end[0])[0]) for end in (draft["lower"], draft["upper"]) if end]
            if kind == "integer":
                assert all(value.is_integer for value in ends), draft["latex"]
            elif kind == "fraction":
                assert any(value.is_rational and not value.is_integer for value in ends), draft["latex"]
            else:
                assert all(value.is_irrational for value in ends), draft["latex"]
            if name != "compound":
                assert all(abs(value) not in (0, 1) for value in ends) or name == "root", draft["latex"]


def test_about_half_of_the_negative_coefficient_and_compound_questions_divide_by_a_negative():
    for name in ("negative_coefficient", "compound"):
        flips = sum(
            any(maths_inequalities.REVERSES in item["note"] for item in _draw(name, "integer", seed)["steps"])
            for seed in range(200)
        )
        assert 70 <= flips <= 130, (name, flips)


def test_the_worked_solution_names_the_negative_divisor_and_the_reversal():
    notes = [item["note"] for seed in range(30) for item in _draw("negative_coefficient", "integer", seed)["steps"]]
    assert any(note.startswith("Divide both sides by -") and note.endswith("Dividing by a negative reverses the inequality.") for note in notes)


def test_a_generated_question_asks_what_the_task_says_and_gives_the_answer_in_both_forms():
    rng = random.Random(3)
    for ask, prompt, fields in (
        ("inequality", "Solve. Write your answer as an inequality.", [""]),
        ("interval", "Solve. Write your answer in interval notation.", [""]),
        ("both", "Solve. Write your answer as an inequality and in interval notation.", ["Inequality", "Interval"]),
    ):
        made = maths_inequalities.generate(KIND.parse_fields({"answer_form": ask}), rng)
        simplest = " Give the end points in simplest form." if made["kind"] in ("fraction", "root") else ""
        assert made["prompt"] == prompt + simplest and made["fields"] == fields and made["ask"] == ask
        assert len(made["answers"]) == len(fields) and made["letter"] is None
        assert [item["note"] for item in made["steps"][-2:]] == ["The answer as an inequality", "The answer in interval notation"] or (
            made["steps"][-1]["note"] == "The answer in interval notation"
        )
        assert made["steps"][-1]["latex"] == made["shown"][1] and made["shown"][0] in [item["latex"] for item in made["steps"]]
        assert {tool["label"] for tool in made["tools"]} == {"≤", "≥", "∞", "(", ")", "[", "]"}


def test_an_exact_decimal_end_point_is_right_because_the_prompt_never_asks_for_a_fraction():
    rng = random.Random(4)
    made = next(
        draft
        for draft in (maths_inequalities.generate(KIND.parse_fields({"patterns": ["one_step"], "solutions": ["fraction"]}), rng) for _ in range(200))
        if draft["kind"] == "fraction" and draft["ask"] == "both" and "\\frac{3}{2}" in draft["answers"][0]
    )
    assert "fraction" not in made["prompt"] and made["prompt"].endswith("Give the end points in simplest form.")
    letter = made["variable"]
    inequality = made["answers"][0].replace("\\frac{3}{2}", "1.5")
    interval = made["answers"][1].replace("\\frac{3}{2}", "1.5")
    marked = maths_inequalities.mark_inequality(made["answers"][0], inequality, letter, made["form"])
    assert marked.kind == "right", inequality
    assert maths_inequalities.mark_interval(made["answers"][1], interval, made["form"]).kind == "right", interval
    assert maths_inequalities.mark_inequality(made["answers"][0], made["answers"][0].replace("\\frac{3}{2}", "1.4"), letter, made["form"]).kind == "wrong"


def test_mixed_asks_an_inequality_or_an_interval_at_random():
    rng = random.Random(5)
    fields = KIND.parse_fields({"answer_form": "mixed"})
    asked = {maths_inequalities.generate(fields, rng)["ask"] for _ in range(40)}
    assert asked == {"inequality", "interval"}


def test_the_time_for_a_question_follows_its_pattern_level():
    assert {name: pattern.level for name, pattern in PATTERNS.items()} == {
        "one_step": 0.5, "negative_coefficient": 1.0, "brackets": 1.0, "root": 1.0, "compound": 1.5,
    }


# Marking


def _mark(expected: str, given: str, *, letter="x", form="exact", kind="inequality"):
    if kind == "inequality":
        return mark_inequality(expected, given, letter, form)
    return mark_interval(expected, given, form)


@pytest.mark.parametrize(
    ("expected", "given"),
    [
        ("x\\ge -1", "x\\ge -1"),
        ("x\\ge -1", "-1\\le x"),
        ("x\\ge -1", "-1 \\leq x"),
        ("x<-\\frac{22}{3}", "-\\frac{22}{3}>x"),
        ("\\frac{26}{5}<x\\le 18", "\\frac{26}{5}<x\\le 18"),
        ("\\frac{26}{5}<x\\le 18", "18\\ge x>\\frac{26}{5}"),
        ("-\\frac{\\sqrt[3]{2}}{2}<x", "x>-\\frac{\\sqrt[3]{2}}{2}"),
    ],
)
def test_any_way_of_writing_the_same_inequality_is_right(expected, given):
    assert _mark(expected, given).kind == "right"


@pytest.mark.parametrize(
    ("expected", "given"),
    [
        ("[-1,\\infty)", "[-1,\\infty)"),
        ("(\\frac{26}{5}, 18]", "(\\frac{26}{5}, 18]"),
        ("(-\\infty, 3)", "(-\\infty,3)"),
        ("(-\\infty, 3)", "\\left(-\\infty,3\\right)"),
        ("(-\\infty, 3]", "\\left(-\\infty,3\\right]"),
    ],
)
def test_intervals_are_marked_right(expected, given):
    assert _mark(expected, given, kind="interval").kind == "right"


@pytest.mark.parametrize(
    ("expected", "given", "hint"),
    [
        ("x\\ge -1", "x\\ge -2", "Check the end point."),
        ("x\\ge -1", "x\\le -1", "Check which way the inequality points."),
        ("x\\ge -1", "x>-1", "Check whether the end point is included."),
        ("x<-\\frac{22}{3}", "x>-\\frac{22}{3}", "Check which way the inequality points."),
        ("\\frac{26}{5}<x\\le 18", "\\frac{26}{5}<x<18", "Check whether the end point is included."),
        ("\\frac{26}{5}<x\\le 18", "\\frac{25}{5}<x\\le 18", "Check the end point."),
        ("\\frac{26}{5}<x\\le 18", "x\\le 18", "Check the end point."),
        ("x\\ge -1", "x^2\\ge -1", "Check the end point."),
        # Right end points with the wrong letter: the hint is about the letter.
        ("x\\ge -1", "y\\ge -1", "Check the letter. The question uses x."),
        ("\\frac{26}{5}<x\\le 18", "\\frac{26}{5}<t\\le 18", "Check the letter. The question uses x."),
    ],
)
def test_a_wrong_inequality_gets_one_hint_for_the_first_thing_wrong(expected, given, hint):
    marked = _mark(expected, given)
    assert (marked.kind, marked.hint) == ("wrong", hint)


@pytest.mark.parametrize(
    ("expected", "given", "hint"),
    [
        ("[-1,\\infty)", "[-1,\\infty]", "∞ always takes a round bracket."),
        ("(-\\infty, 3]", "[-\\infty, 3]", "∞ always takes a round bracket."),
        ("[-1,\\infty)", "(-1,\\infty)", "Check whether the end point is included."),
        ("[-1,\\infty)", "[-2,\\infty)", "Check the end point."),
        ("[-1,\\infty)", "(-\\infty,-1]", "Check which way the inequality points."),
        ("(\\frac{26}{5}, 18]", "(\\frac{26}{5}, 18)", "Check whether the end point is included."),
    ],
)
def test_a_wrong_interval_gets_one_hint_for_the_first_thing_wrong(expected, given, hint):
    marked = _mark(expected, given, kind="interval")
    assert (marked.kind, marked.hint) == ("wrong", hint)


def test_an_unsolved_or_unsimplified_inequality_is_the_right_value_in_the_wrong_form():
    marked = _mark("x\\ge \\frac{7}{2}", "2x\\ge 7")
    assert marked.kind == "form" and marked.hint.startswith("Right value. ")
    marked = _mark("x>\\frac{7}{2}", "x>\\frac{14}{4}")
    assert marked.kind == "form" and marked.hint.startswith("Right value. ")
    assert _mark("x>\\frac{7}{2}", "x>3.5", form="fraction").kind == "form"
    assert _mark("[\\frac{7}{2},\\infty)", "[\\frac{14}{4},\\infty)", kind="interval").kind == "form"


@pytest.mark.parametrize(
    ("kind", "given"),
    [("interval", "-1,\\infty"), ("interval", "x\\ge -1"), ("inequality", "[-1,\\infty)"), ("inequality", "x=3"), ("interval", "[-1,")],
)
def test_an_answer_in_the_wrong_shape_or_unfinished_is_refused_and_not_marked(kind, given):
    expected = "x\\ge -1" if kind == "inequality" else "[-1,\\infty)"
    with pytest.raises(maths.MathError):
        _mark(expected, given, kind=kind)


def test_both_fields_must_be_right_and_the_first_wrong_one_gives_the_hint():
    question = {"ask": "both", "variable": "x", "form": "exact", "answers": ["x\\ge -1", "[-1,\\infty)"]}
    assert mark(question, ["x\\ge -1", "[-1,\\infty)"]).kind == "right"
    assert mark(question, ["-1\\le x", "[-1,\\infty)"]).kind == "right"
    bad = mark(question, ["x\\ge -1", "[-1,\\infty]"])
    assert (bad.kind, bad.hint) == ("wrong", "∞ always takes a round bracket.")
    bad = mark(question, ["x\\le -1", "[-1,\\infty)"])
    assert (bad.kind, bad.hint) == ("wrong", "Check which way the inequality points.")
    # A right value in the wrong form in one field and a wrong value in the other is wrong, not form.
    question["answers"] = ["x\\ge \\frac{7}{2}", "[\\frac{7}{2},\\infty)"]
    assert mark(question, ["2x\\ge 7", "[3,\\infty)"]).kind == "wrong"
    assert mark(question, ["2x\\ge 7", "[\\frac{7}{2},\\infty)"]).kind == "form"
    with pytest.raises(maths.MathError, match="enter both answers"):
        mark(question, ["x\\ge \\frac{7}{2}", ""])
    with pytest.raises(maths.MathError, match="the interval cannot be read"):
        mark(question, ["x\\ge \\frac{7}{2}", "[3,"])


# The task body


def _settings(body: dict):
    return parse_settings(KIND, body)


def test_the_body_defaults_to_every_pattern_integer_and_fraction_solutions_and_both_forms():
    fields = _settings({}).fields
    assert [item["pattern"] for item in fields["patterns"]] == list(PATTERNS) and fields["solutions"] == ["integer", "fraction"]
    assert fields["answer_form"] == "both"
    assert fields == KIND.parse_fields(fields)  # a run stores these and reads them back


def test_with_only_root_solutions_only_the_root_pattern_is_used():
    assert [item["pattern"] for item in _settings({"solutions": ["root"]}).fields["patterns"]] == ["root"]


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"answer_form": "number_line"}, "answer_form: 'number_line' is not an answer form"),
        ({"patterns": ["cube"]}, "'cube' is not a pattern"),
        ({"patterns": [{"pattern": "brackets", "weight": 0}]}, "weight must be a whole number"),
        ({"patterns": [{"pattern": "brackets", "weight": 1.5}]}, "weight must be a whole number"),
        ({"solutions": ["decimal"]}, "'decimal' is not a solution kind"),
        ({"patterns": ["compound"], "solutions": ["root"]}, "compound cannot give root"),
        ({"patterns": ["brackets", "brackets"]}, "listed more than once"),
        ({"maximum_questions": 51}, "maximum_questions"),
    ],
)
def test_a_bad_body_is_refused_naming_the_field(body, says):
    with pytest.raises(ValueError) as raised:
        _settings(body)
    assert says in str(raised.value)


# The task through the child's page

ZONE = ZoneInfo("America/Toronto")
YOUNGER = "192.0.2.40"
NOW = datetime(2026, 11, 2, 16, 0, tzinfo=ZONE)
KEY = TaskKey("inequalities", "Inequalities")
PATH = "/tasks/inequalities/Inequalities"


def _house(body: dict) -> str:
    tasks = f"  inequalities:\n    Inequalities:\n      group: younger\n      body: {json.dumps(body)}\n"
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
    def __init__(self, directory: Path, body: dict):
        directory.mkdir(parents=True, exist_ok=True)
        path = directory / "policy.yaml"
        path.write_text(_house(body), encoding="utf-8")
        self.policy = load(path)
        self.store = AttemptStore(connection=PolicyStore(":memory:").connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        self.rng = random.Random(2)

    def _respond(self, method, query=None, body=b""):
        saved = maths_quiz_page._RNG
        maths_quiz_page._RNG = self.rng
        try:
            return respond_task(
                self.policy, self.store, method=method, path=PATH, client_ip=YOUNGER, now=NOW, query=query, body=body, sounds=self.sounds
            )
        finally:
            maths_quiz_page._RNG = saved

    def post(self, action, payload):
        page = self._respond("POST", {"do": action}, json.dumps(payload).encode())
        return json.loads(page.body)

    def start(self) -> dict:
        self._respond("GET")
        self.post("visit", {})
        return self.post("question", {})

    def send(self, question, answers) -> dict:
        return self.post("answer", {"id": question["id"], "answers": answers, "expired": False})

    def stored(self) -> dict:
        return self.store.attempts("younger", KEY)[-1].detail["questions"][-1]


def test_the_policy_load_accepts_an_inequalities_task_and_refuses_an_unknown_answer_form(tmp_path):
    body = {"patterns": ["brackets", "negative_coefficient", "compound"], "solutions": ["integer", "fraction"], "answer_form": "mixed"}
    policy = load_text(tmp_path, body)
    assert [(task.type, task.name) for task in policy.tasks] == [("inequalities", "Inequalities")]
    with pytest.raises(ConfigError) as raised:
        load_text(tmp_path, {"answer_form": "number_line"})
    problems = "\n".join(raised.value.problems)
    assert "Inequalities" in problems and "answer_form" in problems


def load_text(directory: Path, body: dict):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "policy.yaml"
    path.write_text(_house(body), encoding="utf-8")
    return load(path)


def test_the_page_gets_the_field_labels_and_toolbar_buttons_but_never_the_answers(tmp_path):
    quiz = Quiz(tmp_path, {"patterns": ["brackets"], "answer_form": "both", "maximum_questions": 3, "correct_answers_required": 2})
    question = quiz.start()
    assert question["prompt"].startswith("Solve. Write your answer as an inequality and in interval notation.")
    assert question["fields"] == ["Inequality", "Interval"] and question["letter"] is None
    assert [tool["label"] for tool in question["tools"]] == ["≤", "≥", "∞", "(", ")", "[", "]"]
    assert question["answers"] is None and "steps" not in question


def test_a_both_try_is_right_only_when_both_fields_are_and_the_solution_shows_both_forms(tmp_path):
    quiz = Quiz(tmp_path, {"patterns": ["brackets"], "answer_form": "both", "maximum_questions": 3, "correct_answers_required": 2})
    question = quiz.start()
    inequality, interval = quiz.stored()["answers"]
    wrong = quiz.send(question, [inequality, "(900,901)"])
    assert wrong["outcome"] == "wrong" and wrong["hint"] == "Check the end point." and wrong["solution"] is None
    refused = quiz.send(question, ["x", ""])
    assert refused["refused"] == "Enter both answers."
    done = quiz.send(question, [inequality, interval])
    assert done["outcome"] == "correct" and done["scored"] == 0.5
    assert done["solution"]["answers"] == quiz.stored()["shown"]
    assert done["solution"]["steps"][-1]["latex"] == quiz.stored()["shown"][1]


def test_an_interval_in_the_inequality_field_is_refused_without_using_a_try(tmp_path):
    quiz = Quiz(tmp_path, {"patterns": ["one_step"], "answer_form": "inequality"})
    question = quiz.start()
    refused = quiz.send(question, ["[-1,\\infty)"])
    assert "inequality" in refused["refused"]
    assert quiz.stored()["tries"] == []
    assert quiz.send(question, [quiz.stored()["answers"][0]])["outcome"] == "correct"
