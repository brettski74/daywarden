"""S050.6: the maths task pages' data and saves, through the portal's data endpoints."""

import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_task_admin import HOUSE, House  # noqa: E402
from test_task_create import Creating  # noqa: E402
from word_pools import EXAMPLE, write_pool  # noqa: E402

from policy import maths_admin  # noqa: E402

TASKS = """\
  equations:
    Linear:
      group: younger
      body:
        patterns:
          - { pattern: brackets, weight: 3 }
          - fractions
        solutions: [integer, fraction]
        timeout: 2m
    Plain:
      group: younger
  exponents:
    Laws:
      group: younger
      body:
        rules: [product, quotient]
  inequalities:
    Signs:
      group: younger
      body: { patterns: [one_step], answer_form: mixed }
  word_problems:
    Problems:
      group: younger
      body:
        pools: [Grade 9 word problems]
"""


def _pools(config: Path) -> None:
    write_pool(config, EXAMPLE)
    write_pool(config, {**EXAMPLE, "name": "Spare", "problems": EXAMPLE["problems"][:1]}, "spare.yaml")


@pytest.fixture
def house(tmp_path, monkeypatch):
    return House(tmp_path, monkeypatch, text=HOUSE.replace("tasks:\n", "tasks:\n" + TASKS, 1), before=_pools)


def _text(house: House) -> str:
    return house.policy.read_text(encoding="utf-8")


def _body(house: House, kind: str, name: str) -> dict:
    return yaml.safe_load(_text(house))["tasks"][kind][name].get("body", {})


def _chosen(page: dict) -> dict[str, int]:
    return {item["id"]: item["weight"] for item in page["maths"]["list"]["chosen"]}


# Reading


def test_an_equations_page_lists_every_pattern_with_an_example_and_what_it_can_give(house):
    page = house.page("equations/Linear")["maths"]
    items = {item["id"]: item for item in page["list"]["items"]}
    assert page["list"]["field"] == "patterns" and list(items) == list(maths_admin.SHAPES["equations"].names)
    assert items["cube"]["kinds"] == ["integer", "root", "decimal"] and items["brackets"]["label"] == "Brackets"
    assert all(item["example"] for item in items.values())
    assert page["list"]["chosen"] == [{"id": "brackets", "weight": 3}, {"id": "fractions", "weight": 1}]
    assert page["choices"][0]["field"] == "solutions" and page["choices"][0]["chosen"] == ["integer", "fraction"]
    assert [option["id"] for option in page["choices"][0]["options"]] == ["integer", "fraction", "root", "decimal"]
    assert page["settings"] == {"timeout": "2m", "correct_answers_required": "", "minimum_questions": "", "maximum_questions": ""}
    assert page["default_timeout"] == "3m"


def test_a_task_with_no_body_shows_every_pattern_chosen_with_weight_one(house):
    page = house.page("equations/Plain")["maths"]
    assert [item["id"] for item in page["list"]["chosen"]] == list(maths_admin.SHAPES["equations"].names)
    assert {item["weight"] for item in page["list"]["chosen"]} == {1}
    assert page["choices"][0]["chosen"] == ["integer", "fraction"]


def test_an_exponents_page_has_rules_with_examples_bases_and_max_rules(house):
    page = house.page("exponents/Laws")["maths"]
    assert page["list"]["field"] == "rules" and [item["id"] for item in page["list"]["chosen"]] == ["product", "quotient"]
    assert [item["id"] for item in page["list"]["items"]] == list(maths_admin.SHAPES["exponents"].names)
    assert all(item["example"] for item in page["list"]["items"]) and "kinds" not in page["list"]["items"][0]
    assert page["choices"] == [
        {"field": "bases", "options": [{"id": "numbers", "label": "Numbers"}, {"id": "letters", "label": "Letters"}], "chosen": ["numbers", "letters"]}
    ]
    assert page["max_rules"] == {"default": 2, "least": 1, "most": 3} and page["settings"]["max_rules"] == ""


def test_an_inequalities_page_has_its_answer_form(house):
    page = house.page("inequalities/Signs")["maths"]
    assert page["answer_form"] == "mixed" and page["settings"]["answer_form"] == "mixed"
    assert [item["id"] for item in page["answer_forms"]] == ["inequality", "interval", "both", "mixed"]
    assert {item["id"] for item in page["list"]["items"]} == {"one_step", "negative_coefficient", "brackets", "root", "compound"}


def test_a_word_problems_page_has_its_settings_pools_and_the_pools_it_could_name(house):
    page = house.page("word_problems/Problems")["word_problems"]
    assert page["pools"] == ["Grade 9 word problems"]
    assert page["available"] == [
        {"id": "word", "name": "Grade 9 word problems", "sentences": 2},
        {"id": "spare", "name": "Spare", "sentences": 1},
    ]
    assert set(page["settings"]) == set(maths_admin.SETTINGS)


# Saving


def test_saving_the_settings_and_the_patterns_writes_only_what_changed(house):
    status, body = house.save(
        "equations/Linear",
        settings={"timeout": "90s", "maximum_questions": "12"},
        patterns=[{"id": "brackets", "weight": "5"}, {"id": "fractions", "weight": "1"}, {"id": "square", "weight": ""}],
    )
    assert status == 200, body
    written = _body(house, "equations", "Linear")
    assert written["patterns"] == [
        {"pattern": "brackets", "weight": 5},
        {"pattern": "fractions", "weight": 1},
        {"pattern": "square", "weight": 1},
    ]
    assert written["timeout"] == "90s" and written["maximum_questions"] == 12 and written["solutions"] == ["integer", "fraction"]
    assert "weight: 5 }" in _text(house)
    assert house.task("equations/Linear") is not None


def test_a_list_as_the_file_has_it_leaves_the_file_alone(house):
    before = _text(house)
    status, body = house.save(
        "equations/Linear",
        patterns=[{"id": "brackets", "weight": 3}, {"id": "fractions", "weight": "1"}],
        solutions=["integer", "fraction"],
    )
    assert status == 200 and "Nothing has changed" in body["message"]
    assert _text(house) == before


def test_every_pattern_with_weight_one_on_a_task_that_names_none_writes_nothing(house):
    chosen = [{"id": item["id"], "weight": "1"} for item in house.page("equations/Plain")["maths"]["list"]["chosen"]]
    status, body = house.save("equations/Plain", patterns=chosen)
    assert status == 200 and "Nothing has changed" in body["message"]


def test_choosing_other_solution_kinds_writes_them_and_the_default_removes_the_field(house):
    status, _ = house.save("equations/Linear", solutions=["integer", "root", "decimal"], patterns=[{"id": "square", "weight": 2}])
    assert status == 200
    assert _body(house, "equations", "Linear")["solutions"] == ["integer", "root", "decimal"]
    status, _ = house.save("equations/Linear", solutions=["integer", "fraction"])
    assert status == 200 and "solutions" not in _body(house, "equations", "Linear")


def test_a_set_of_patterns_that_gives_none_of_the_solution_kinds_is_refused_with_the_load_error(house):
    before = _text(house)
    status, body = house.save("equations/Linear", patterns=[{"id": "cube", "weight": 1}], solutions=["fraction"])
    assert status == 400
    assert "cube cannot give fraction solutions" in " ".join([body["error"], *body.get("errors", [])])
    assert _text(house) == before


def test_exponent_rules_bases_and_max_rules_save(house):
    status, body = house.save(
        "exponents/Laws",
        rules=[{"id": "product", "weight": 2}, {"id": "zero", "weight": 1}],
        bases=["letters"],
        settings={"max_rules": "3", "timeout": "4m"},
    )
    assert status == 200, body
    written = _body(house, "exponents", "Laws")
    assert written["rules"] == [{"rule": "product", "weight": 2}, {"rule": "zero", "weight": 1}]
    assert written["bases"] == ["letters"] and written["max_rules"] == 3 and written["timeout"] == "4m"


def test_inequalities_save_their_answer_form(house):
    status, body = house.save("inequalities/Signs", settings={"answer_form": "interval"})
    assert status == 200, body
    assert _body(house, "inequalities", "Signs")["answer_form"] == "interval"


@pytest.mark.parametrize(
    "request_body, says",
    [
        ({"patterns": [{"id": "brackets", "weight": "0"}]}, "weight must be a whole number"),
        ({"patterns": [{"id": "brackets", "weight": "1.5"}]}, "weight must be a whole number"),
        ({"patterns": [{"id": "nope", "weight": 1}]}, "is not a pattern"),
        ({"patterns": [{"id": "brackets", "weight": 1}, {"id": "brackets", "weight": 1}]}, "more than once"),
        ({"patterns": []}, "one or more"),
        ({"solutions": []}, "one or more"),
        ({"solutions": ["integer", "imaginary"]}, "is not one of"),
        ({"settings": {"maximum_questions": "51"}}, "maximum_questions"),
        ({"settings": {"timeout": "5"}}, "timeout"),
        ({"settings": {"minimum_questions": "11"}}, "minimum_questions"),
    ],
)
def test_a_save_the_load_would_refuse_changes_nothing(house, request_body, says):
    before = _text(house)
    status, body = house.save("equations/Linear", **request_body)
    assert status == 400
    assert says in " ".join([body["error"], *body.get("errors", [])])
    assert _text(house) == before


def test_a_field_that_is_not_the_types_is_refused(house):
    status, body = house.save("equations/Linear", settings={"max_rules": "2"})
    assert status == 400 and "cannot be changed" in body["error"]


def test_a_word_problems_task_saves_its_settings_and_pools(house):
    status, body = house.save("word_problems/Problems", settings={"timeout": "4m", "maximum_questions": "3"}, pools=["Grade 9 word problems", "Spare"])
    assert status == 200, body
    written = _body(house, "word_problems", "Problems")
    assert written["pools"] == ["Grade 9 word problems", "Spare"] and written["timeout"] == "4m" and written["maximum_questions"] == 3


def test_a_word_problems_task_with_no_pool_is_refused(house):
    status, body = house.save("word_problems/Problems", pools=[])
    assert status == 400 and "Choose at least one pool" in body["error"]


# Creating


@pytest.fixture
def creating(tmp_path, monkeypatch):
    return Creating(tmp_path, monkeypatch, text=HOUSE, before=_pools)


def test_the_new_task_page_offers_the_four_maths_types(creating):
    status, body = creating.get("/parent/api/new-task")
    assert status == 200 and {"equations", "exponents", "inequalities", "word_problems"} <= set(body["types"])


@pytest.mark.parametrize("kind, area", [("equations", "maths"), ("exponents", "maths"), ("inequalities", "maths"), ("word_problems", "word_problems")])
def test_locking_in_a_new_maths_task_gives_its_page(creating, kind, area):
    status, page = creating.lock(kind, "Fresh")
    assert status == 200 and area in page and page["type"] == kind


def test_a_new_equations_task_is_written_with_the_patterns_and_settings_the_page_sends(creating):
    status, body = creating.create(
        "equations", "Fresh", groups=["younger"], settings={"timeout": "2m"},
        patterns=[{"id": "two_step", "weight": 2}], solutions=["integer"],
    )
    assert status == 200, body
    written = yaml.safe_load((creating.config / "tasks.d").joinpath(next(p.name for p in (creating.config / "tasks.d").iterdir())).read_text())
    task = written["tasks"]["equations"]["Fresh"]
    assert task["body"]["patterns"] == [{"pattern": "two_step", "weight": 2}] and task["body"]["solutions"] == ["integer"]
    assert "equations/Fresh" in creating.catalogue()


def test_a_new_word_problems_task_names_its_pools(creating):
    status, body = creating.create("word_problems", "Fresh", groups=["younger"], pools=["Spare"])
    assert status == 200, body
    assert creating.task("word_problems/Fresh") is not None
