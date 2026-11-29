"""S050.2: the equation patterns make true questions with true worked solutions, and the task body is checked."""

import json
import random
import sys
from fractions import Fraction
from pathlib import Path

import pytest
import sympy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conftest import merge_task_types  # noqa: E402
from policy import maths, maths_equations, maths_marking  # noqa: E402
from policy.hierarchy import ConfigError, load  # noqa: E402
from policy.maths_equations import PATTERNS  # noqa: E402
from policy.maths_quiz import parse_settings  # noqa: E402

KINDS = maths_equations.KIND
DRAWS = 60
SOLVABLE = [(name, kind) for name, pattern in PATTERNS.items() for kind in pattern.kinds]


def _value(latex: str):
    items = maths.parse(latex)
    assert len(items) == 1, latex
    return maths.value_of(items[0])


def _relations(latex: str):
    """Return the equations a step or question states, as (left, right) pairs of SymPy expressions."""
    return [(maths.value_of(item[2]), maths.value_of(item[3])) for item in maths.parse(latex.replace("\\approx", "="))]


def _holds(left, right, approx: bool) -> bool:
    difference = sympy.simplify(left - right)
    if approx:
        return abs(float(difference)) <= 0.0051
    return difference == 0


def _draw(name: str, kind: str, seed: int) -> dict:
    rng = random.Random(seed)
    pattern = PATTERNS[name]
    return pattern.build(rng, kind, rng.choice(maths_equations.LETTERS))


@pytest.mark.parametrize(("name", "kind"), SOLVABLE)
def test_the_answers_solve_the_question_and_are_all_of_its_solutions(name, kind):
    for seed in range(DRAWS):
        draft = _draw(name, kind, seed)
        letter = draft["letter"]
        symbol = sympy.Symbol(letter)
        [(left, right)] = _relations(draft["latex"])
        answers = [_value(answer) for answer in draft["answers"]]
        if name == "isolate":
            assert sympy.simplify(left.subs(symbol, answers[0]) - right.subs(symbol, answers[0])) == 0, draft["latex"]
            continue
        for found in answers:
            assert sympy.simplify(left.subs(symbol, found) - right.subs(symbol, found)) == 0, draft["latex"]
        real = sympy.solveset(sympy.expand(left - right), symbol, domain=sympy.S.Reals)
        assert {sympy.nsimplify(item) for item in real} == {sympy.nsimplify(item) for item in answers}, draft["latex"]


@pytest.mark.parametrize(("name", "kind"), SOLVABLE)
def test_every_step_of_the_worked_solution_holds_for_the_solutions(name, kind):
    for seed in range(DRAWS):
        draft = _draw(name, kind, seed)
        symbol = sympy.Symbol(draft["letter"])
        answers = [_value(answer) for answer in draft["answers"]]
        assert draft["steps"], draft["latex"]
        for item in draft["steps"]:
            assert item["note"].strip(), draft["latex"]
            approx = "\\approx" in item["latex"]
            relations = _relations(item["latex"])
            # Every solution satisfies at least one of the equations the step states (a step may state a pair: x = a, x = b).
            for found in answers:
                assert any(
                    _holds(left.subs(symbol, found), right.subs(symbol, found), approx) for left, right in relations
                ), f"{draft['latex']}: step {item['latex']!r} is false for {found}"


@pytest.mark.parametrize(("name", "kind"), SOLVABLE)
def test_the_answers_are_of_the_asked_kind_and_the_child_would_be_marked_right_for_giving_them(name, kind):
    for seed in range(DRAWS):
        draft = _draw(name, kind, seed)
        values = [_value(answer) for answer in draft["answers"]]
        if name != "isolate":
            if kind == "integer":
                assert all(value.is_integer and abs(value) <= 20 for value in values), draft["latex"]
            elif kind == "fraction":
                assert all(value.is_rational and not value.is_integer for value in values), draft["latex"]
            elif kind == "root":
                assert all(value.is_irrational for value in values), draft["latex"]
            else:
                assert all(not sympy.Rational(value).is_integer if value.is_rational else True for value in values)
                assert all(len(shown.split(".")[1]) == 2 for shown in draft["shown"]), draft["latex"]
                assert all(abs(float(value) - float(shown)) <= 0.005 for value, shown in zip(values, draft["shown"]))
            if name not in ("square", "square_of_binomial", "cube") and kind in ("integer", "fraction"):
                assert all(abs(value) not in (0, 1) for value in values), draft["latex"]
        marked = maths_marking.mark_answers(draft["form"], draft["answers"], draft["shown"], draft["letter"])
        assert marked.kind == "right", (draft["latex"], draft["shown"], marked)
        assert draft["prompt"].endswith(".")


def test_a_pattern_asks_the_form_its_kind_needs():
    forms = {kind: _draw("brackets", kind, 1)["form"] for kind in ("integer", "fraction", "decimal")}
    assert forms == {"integer": "exact", "fraction": "fraction", "decimal": "decimal:2"}
    assert _draw("brackets", "integer", 1)["prompt"].startswith("Solve for ")
    assert _draw("isolate", "integer", 1)["prompt"].startswith("Isolate ")


def test_the_example_shapes_can_be_generated():
    # Spot checks on the shape of what each pattern writes.
    assert "\\frac" in _draw("fractions", "integer", 2)["latex"]
    assert "^2" in _draw("squares_cancel", "integer", 2)["steps"][0]["latex"]
    assert "^3" in _draw("cube", "integer", 2)["latex"]
    assert _draw("square_of_binomial", "integer", 2)["latex"].count("^2") == 1
    assert len(_draw("square", "integer", 3)["answers"]) == 2
    assert len(_draw("cube", "root", 3)["answers"]) == 1


def test_the_time_for_a_question_is_the_task_timeout_times_the_pattern_level():
    rng = random.Random(4)
    fields = KINDS.parse_fields({"patterns": ["fractions"]})
    assert maths_equations.generate(fields, rng)["level"] == 1.5
    assert {name: pattern.level for name, pattern in PATTERNS.items()} == {
        "one_step_add": 0.5, "one_step_multiply": 0.5, "fraction_coefficient": 0.75, "two_step": 0.75,
        "brackets": 1.0, "both_sides": 1.0, "fractions": 1.5, "squares_cancel": 1.5, "square": 1.0,
        "square_of_binomial": 1.5, "cube": 1.0, "isolate": 2.0,
    }


def test_questions_are_drawn_by_weight_and_a_kind_the_pattern_can_give():
    fields = KINDS.parse_fields(
        {"patterns": [{"pattern": "brackets", "weight": 3}, {"pattern": "two_step", "weight": 1}], "solutions": ["integer", "decimal"]}
    )
    rng = random.Random(9)
    drawn = [maths_equations.generate(fields, rng) for _ in range(400)]
    share = sum(1 for item in drawn if item["pattern"] == "brackets") / len(drawn)
    assert 0.65 < share < 0.85
    assert {item["kind"] for item in drawn} == {"integer", "decimal"}


# The task body


def _settings(body):
    return parse_settings(KINDS, body)


def test_a_bare_equations_task_uses_every_pattern_integers_and_fractions_and_the_default_counts():
    settings = _settings({})
    assert [item["pattern"] for item in settings.fields["patterns"]] == list(PATTERNS)
    assert {item["weight"] for item in settings.fields["patterns"]} == {1}
    assert settings.fields["solutions"] == ["integer", "fraction"]
    assert (settings.timeout, settings.required, settings.minimum_questions, settings.maximum_questions) == (180_000, 7, 7, 10)


def test_the_example_body_is_accepted():
    settings = _settings(
        {
            "patterns": [{"pattern": "brackets", "weight": 3}, {"pattern": "fractions", "weight": 2}, {"pattern": "square_of_binomial", "weight": 1}],
            "solutions": ["integer", "fraction"],
            "timeout": "3m",
            "correct_answers_required": 7,
            "maximum_questions": 10,
        }
    )
    assert [item["weight"] for item in settings.fields["patterns"]] == [3, 2, 1]


def test_a_root_only_task_leaves_out_the_patterns_that_cannot_give_roots():
    names = [item["pattern"] for item in _settings({"solutions": ["root"]}).fields["patterns"]]
    assert set(names) == {"square", "square_of_binomial", "cube", "isolate"}


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"patterns": [{"pattern": "nope"}]}, "patterns entry 1: 'nope' is not a pattern"),
        ({"patterns": ["brackets", "brackets"]}, "listed more than once"),
        ({"patterns": []}, "patterns: must be a list"),
        ({"patterns": [{"pattern": "brackets", "weight": 0}]}, "weight must be a whole number, 1 or more"),
        ({"patterns": [{"pattern": "brackets", "weight": 1.5}]}, "weight must be a whole number"),
        ({"patterns": [{"pattern": "brackets", "weight": "2"}]}, "weight must be a whole number"),
        ({"patterns": [{"pattern": "brackets", "extra": 1}]}, "extra: unknown setting"),
        ({"patterns": [{"pattern": "cube"}], "solutions": ["fraction"]}, "patterns entry 1: cube cannot give fraction solutions"),
        ({"patterns": ["one_step_add", "cube"], "solutions": ["root"]}, "one_step_add cannot give root"),
        ({"solutions": ["whole"]}, "solutions: 'whole' is not a solution kind"),
        ({"solutions": []}, "solutions: must be a list"),
        ({"solutions": ["integer", "integer"]}, "solutions: a kind is listed more than once"),
        ({"timeout": 5}, "timeout"),
        ({"timeout": "0s"}, "timeout"),
        ({"correct_answers_required": 11}, "correct_answers_required: must be a whole number from 1 to 10"),
        ({"correct_answers_required": 0}, "correct_answers_required"),
        ({"minimum_questions": 11}, "minimum_questions: must be a whole number from 1 to 10"),
        ({"maximum_questions": 51}, "maximum_questions: must be a whole number from 1 to 50"),
        ({"maximum_questions": 0}, "maximum_questions"),
        ({"maximum_questions": 4, "correct_answers_required": 5}, "correct_answers_required: must be a whole number from 1 to 4"),
        ({"pools": ["x"]}, "pools: unknown setting"),
    ],
)
def test_a_bad_body_is_refused_naming_the_field(body, says):
    with pytest.raises(ValueError) as raised:
        _settings(body)
    assert says in str(raised.value)


def test_the_counts_default_to_each_other_and_a_short_run():
    settings = _settings({"maximum_questions": 5})
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (5, 5, 5)
    settings = _settings({"correct_answers_required": 4})
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (4, 4, 10)
    settings = _settings({"correct_answers_required": 4, "minimum_questions": 6, "maximum_questions": 50})
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (4, 6, 50)


def test_a_settings_snapshot_reads_back_to_the_same_settings():
    from policy.maths_quiz import snapshot

    body = {"patterns": [{"pattern": "cube", "weight": 2}], "solutions": ["root"], "timeout": "90s", "maximum_questions": 12}
    settings = _settings(body)
    stored = snapshot(KINDS, settings, body)
    assert _settings(stored) == settings
    assert json.loads(json.dumps(stored)) == stored


# The policy file

YOUNGER = "192.0.2.40"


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


def _load(directory: Path, body: dict):
    path = directory / "policy.yaml"
    path.write_text(_house(body), encoding="utf-8")
    return load(path)


def test_the_policy_load_accepts_an_equations_task(tmp_path):
    policy = _load(tmp_path, {"patterns": [{"pattern": "brackets", "weight": 3}], "solutions": ["integer", "fraction"]})
    assert [(task.type, task.name) for task in policy.tasks] == [("equations", "Linear equations")]


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"patterns": [{"pattern": "cube"}], "solutions": ["fraction"]}, "cube cannot give fraction"),
        ({"patterns": ["brackets"], "solutions": ["many"]}, "'many' is not a solution kind"),
        ({"maximum_questions": 51}, "maximum_questions"),
    ],
)
def test_the_policy_load_refuses_a_bad_equations_task_naming_the_task_and_field(tmp_path, body, says):
    with pytest.raises(ConfigError) as raised:
        _load(tmp_path, body)
    problems = "\n".join(raised.value.problems)
    assert says in problems and "Linear equations" in problems and "body." in problems
