"""S050.3: exponent questions are true, their worked solutions are true, and the task body is checked."""

import itertools
import json
import random
import re
import sys
from pathlib import Path

import pytest
import sympy

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conftest import merge_task_types  # noqa: E402
from policy import maths, maths_exponents, maths_marking  # noqa: E402
from policy.hierarchy import ConfigError, load  # noqa: E402
from policy.maths_quiz import parse_settings, snapshot  # noqa: E402

KIND = maths_exponents.KIND
RULES = maths_exponents.RULES
# These always need a power of a power on top of their three laws, which would make four, so a task never asks them.
LAW_NOTES = {"Product of powers", "Quotient of powers", "Power of a power", "Power of a product", "Power of a quotient", "Zero exponent"}
TOO_MANY_LAWS = [
    ["product", "power_of_product", "power_of_quotient"],
    ["product", "power_of_quotient", "zero"],
    ["quotient", "power_of_quotient", "zero"],
    ["power_of_product", "power_of_quotient", "zero"],
]
SUBSETS = [
    list(combo)
    for size in (1, 2, 3)
    for combo in itertools.combinations(RULES, size)
    if list(combo) not in TOO_MANY_LAWS
]
DRAWS = 6


def _value(latex: str):
    items = maths.parse(latex)
    assert len(items) == 1, latex
    return maths.value_of(items[0])


def _question(rules: list[str], letters: bool, seed: int) -> dict:
    rng = random.Random(seed)
    for _ in range(maths_exponents.DRAWS):
        try:
            return maths_exponents.draw_question(rng, letters, rules)
        except maths_exponents.Reject:
            continue
    pytest.fail(f"no question for {rules} letters={letters}")


def _same(left, right) -> bool:
    return sympy.simplify(left - right) == 0


@pytest.mark.parametrize("rules", SUBSETS, ids="+".join)
@pytest.mark.parametrize("letters", [True, False], ids=["letters", "numbers"])
def test_every_combination_of_laws_makes_questions_whose_answer_and_steps_are_true(rules, letters):
    for seed in range(DRAWS):
        made = _question(rules, letters, seed)
        question, [answer] = _value(made["latex"]), [_value(item) for item in made["answers"]]
        assert _same(question, answer), made["latex"]
        assert made["steps"], made["latex"]
        for line in made["steps"]:
            # A step is a chain of equal things, and every link of it is true.
            links = [_value(piece) for piece in line["latex"].split("=")]
            assert all(_same(links[0], other) for other in links[1:]), (made["latex"], line)
        assert made["form"] == "exponent" and made["prompt"] == "Simplify. Write your answer in exponent form."
        laws = {line["note"] for line in made["steps"]} & LAW_NOTES
        assert made["level"] == {1: 0.5, 2: 1.0, 3: 1.5}[len(laws)] and made["pattern"] == "+".join(rules)
        # The child is marked right for the answer given as it is shown.
        assert maths_marking.mark_answers("exponent", made["answers"], made["answers"], None).kind == maths_marking.RIGHT


@pytest.mark.parametrize("rules", SUBSETS, ids="+".join)
def test_exponents_stay_from_0_to_20_and_no_letter_is_left_to_the_power_0_under_a_fraction(rules):
    for letters in (True, False):
        for seed in range(DRAWS):
            made = _question(rules, letters, seed)
            written = made["latex"] + " ".join(made["answers"]) + " ".join(step["latex"] for step in made["steps"])
            assert all(int(power) <= 20 for power in re.findall(r"\^\{(\d+)\}", written)), made["latex"]
            assert not re.search(r"\\frac\{[^{}]*\}\{[^{}]*\^\{0\}", made["answers"][0])


def test_the_laws_used_are_the_ones_chosen_and_each_chosen_law_is_named_in_the_steps():
    names = {
        "product": "Product of powers",
        "quotient": "Quotient of powers",
        "power_of_power": "Power of a power",
        "power_of_product": "Power of a product",
        "power_of_quotient": "Power of a quotient",
        "zero": "Zero exponent",
    }
    for rules in SUBSETS:
        for letters in (True, False):
            made = _question(rules, letters, 1)
            notes = {step["note"] for step in made["steps"]}
            assert {names[rule] for rule in rules} <= notes, (rules, made["latex"])
            extra = notes - {names[rule] for rule in rules}
            assert extra <= {"Power of a power", "Work out the number", "Put the parts together"}, (rules, extra)


def test_number_powers_stay_powers_and_a_coefficient_is_multiplied_out():
    body = {"rules": ["power_of_product"], "bases": ["numbers"]}
    for seed in range(15):
        made = maths_exponents.generate(KIND.parse_fields(body), random.Random(seed))
        assert re.fullmatch(r"(\\left\(-\d+\\right\)|\d+)\^\{\d+\}(\\cdot (\\left\(-\d+\\right\)|\d+)\^\{\d+\})*", made["answers"][0])
        assert not re.search(r"[a-z]", made["latex"].replace("\\left", "").replace("\\right", "").replace("\\cdot", "").replace("\\frac", ""))
    made = _question(["power_of_product"], True, 3)
    assert re.fullmatch(r"\d*([abxy]\^\{\d+\}|[abxy])+", made["answers"][0]), made["answers"]


def test_the_worked_solution_names_the_law_and_shows_it_applied():
    made = maths_exponents.draw_question(random.Random(0), True, ["power_of_product"])
    assert made["steps"][0]["note"] == "Power of a product"
    assert re.search(r"\\left\(.*\\right\)\^\{\d\}=", made["steps"][0]["latex"])


def test_questions_use_between_one_and_max_rules_laws_and_the_first_is_drawn_by_weight():
    fields = KIND.parse_fields({"rules": [{"rule": "product", "weight": 1000}, "quotient", "zero"], "max_rules": 3})
    counts, first = set(), 0
    for seed in range(200):
        chosen = maths_exponents.choose_rules(fields, random.Random(seed))
        counts.add(len(chosen))
        first += chosen[0] == "product" or "product" in chosen
    assert counts == {1, 2, 3} and first > 190
    one = KIND.parse_fields({"max_rules": 1})
    assert {len(maths_exponents.choose_rules(one, random.Random(seed))) for seed in range(50)} == {1}
    only = KIND.parse_fields({"rules": ["zero"], "max_rules": 3})
    assert maths_exponents.choose_rules(only, random.Random(1)) == ["zero"]


@pytest.mark.parametrize("rules", TOO_MANY_LAWS, ids="+".join)
def test_three_rules_that_would_need_a_fourth_law_are_never_asked(rules):
    rng = random.Random(1)
    for _ in range(500):
        with pytest.raises(maths_exponents.Reject):
            maths_exponents.draw_question(rng, rng.random() < 0.5, rules, 3)


@pytest.mark.parametrize("most", [1, 2, 3])
def test_no_question_needs_more_laws_than_max_rules_counting_a_power_of_a_power_inside(most):
    fields = KIND.parse_fields({"max_rules": most})
    rng = random.Random(most)
    for _ in range(300):
        made = maths_exponents.generate(fields, rng)
        laws = {step["note"] for step in made["steps"]} & LAW_NOTES
        assert len(laws) <= most, (made["latex"], laws)
        assert made["level"] == maths_exponents.LEVELS[len(laws)]


@pytest.mark.parametrize("rule", RULES)
def test_one_rule_at_a_time_still_makes_questions_for_every_rule(rule):
    fields = KIND.parse_fields({"rules": [rule], "max_rules": 1})
    made = maths_exponents.generate(fields, random.Random(7))
    assert made["pattern"] == rule
    assert len({step["note"] for step in made["steps"]} & LAW_NOTES) == 1, made["latex"]


def test_bases_limit_a_question_to_numbers_or_letters():
    for bases, letters in ((["numbers"], False), (["letters"], True)):
        fields = KIND.parse_fields({"bases": bases})
        for seed in range(40):
            latex = maths_exponents.generate(fields, random.Random(seed))["latex"]
            stripped = latex.replace("\\left", "").replace("\\right", "").replace("\\cdot", "").replace("\\frac", "")
            assert bool(re.search(r"[abxy]", stripped)) == letters, latex


def test_the_time_for_a_question_follows_its_level_and_a_question_is_not_repeated_by_the_session():
    from policy import sentence_pools

    made = _question(["product", "quotient", "zero"], True, 2)
    assert sentence_pools.allowed_ms(made["level"], 180_000) == 270_000
    assert sentence_pools.allowed_ms(_question(["product"], True, 2)["level"], 180_000) == 90_000
    seen = {maths_exponents.generate(KIND.parse_fields({}), random.Random(seed))["latex"] for seed in range(60)}
    assert len(seen) > 40


# Marking


@pytest.mark.parametrize(
    ("expected", "given", "kind", "hint"),
    [
        ("2^{7}", "2^7", maths_marking.RIGHT, ""),
        ("2^{7}", "128", maths_marking.FORM, "Right value. Write it as a power."),
        ("(-2)^{7}", "(-2)^7", maths_marking.RIGHT, ""),
        ("(-2)^{3}\\cdot 5^{2}", "(-2)^3\\cdot5^2", maths_marking.RIGHT, ""),
        ("2^{3}\\cdot 3^{2}", "2^33^2", maths_marking.RIGHT, ""),
        ("6a^{5}b^{2}", "6a^5b^2", maths_marking.RIGHT, ""),
        ("6a^{5}b^{2}", "2\\cdot 3a^5b^2", maths_marking.FORM, "Right value. Multiply the numbers into one coefficient."),
        ("\\frac{x^{6}}{27}", "\\frac{x^6}{27}", maths_marking.RIGHT, ""),
        ("2^{7}", "2^6", maths_marking.WRONG, "Not right yet."),
        ("1", "1", maths_marking.RIGHT, ""),
    ],
)
def test_answers_are_marked_in_exponent_form(expected, given, kind, hint):
    marked = maths_marking.mark_answers("exponent", [expected], [given], None)
    assert (marked.kind, marked.hint) == (kind, hint)


# The task body


def _settings(body: dict):
    return parse_settings(KIND, body)


def test_a_bare_exponents_task_uses_every_rule_and_both_bases_with_two_rules_at_most():
    settings = _settings({})
    assert [item["rule"] for item in settings.fields["rules"]] == list(RULES)
    assert {item["weight"] for item in settings.fields["rules"]} == {1}
    assert settings.fields["bases"] == ["numbers", "letters"] and settings.fields["max_rules"] == 2
    assert (settings.timeout, settings.required, settings.maximum_questions) == (180_000, 7, 10)


def test_the_example_body_is_accepted_and_read_back_to_the_same_settings():
    body = {
        "rules": [{"rule": "product", "weight": 2}, {"rule": "quotient", "weight": 2}, {"rule": "power_of_product", "weight": 1}],
        "bases": ["numbers", "letters"],
        "max_rules": 2,
        "timeout": "90s",
    }
    settings = _settings(body)
    assert settings.fields["rules"][0] == {"rule": "product", "weight": 2}
    stored = snapshot(KIND, settings, body)
    assert _settings(stored) == settings and json.loads(json.dumps(stored)) == stored


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"rules": ["cube"]}, "rules entry 1: 'cube' is not a rule"),
        ({"rules": [{"rule": "product", "weight": 0}]}, "rules entry 1: weight"),
        ({"rules": [{"rule": "product", "weight": 1.5}]}, "weight must be a whole number"),
        ({"rules": ["product", "product"]}, "listed more than once"),
        ({"rules": []}, "rules: must be a list"),
        ({"bases": ["fractions"]}, "bases: 'fractions' is not a kind of base"),
        ({"bases": []}, "bases: must be a list"),
        ({"max_rules": 0}, "max_rules"),
        ({"max_rules": 4}, "max_rules"),
        ({"max_rules": 1.5}, "max_rules"),
        ({"timeout": 5}, "timeout"),
        ({"maximum_questions": 51}, "maximum_questions"),
        ({"patterns": ["x"]}, "patterns: unknown setting"),
    ],
)
def test_a_bad_body_is_refused_naming_the_field(body, says):
    with pytest.raises(ValueError) as raised:
        _settings(body)
    assert says in str(raised.value)


# The policy file

YOUNGER = "192.0.2.40"


def _load(directory: Path, body: dict):
    tasks = f"  exponents:\n    Exponent laws:\n      group: younger\n      body: {json.dumps(body)}\n"
    path = directory / "policy.yaml"
    path.write_text(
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
    return load(path)


def test_the_policy_load_accepts_an_exponents_task(tmp_path):
    policy = _load(tmp_path, {"rules": [{"rule": "product", "weight": 2}, "zero"], "max_rules": 2})
    assert [(task.type, task.name) for task in policy.tasks] == [("exponents", "Exponent laws")]


@pytest.mark.parametrize(
    ("body", "says"),
    [
        ({"rules": ["cube"]}, "'cube' is not a rule"),
        ({"max_rules": 4}, "max_rules"),
    ],
)
def test_the_policy_load_refuses_a_bad_exponents_task_naming_the_task_and_field(tmp_path, body, says):
    with pytest.raises(ConfigError) as raised:
        _load(tmp_path, body)
    problems = "\n".join(raised.value.problems)
    assert says in problems and "Exponent laws" in problems and "body." in problems
