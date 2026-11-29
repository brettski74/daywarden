"""S050.7: the MCP tools for word problem pools, and for maths tasks, through /mcp."""

import copy
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from test_mcp_writes import house  # noqa: E402,F401

from word_pools import COINS, SPHERE  # noqa: E402

CONSECUTIVE = {
    "text": "The sum of three consecutive even integers is 138. Determine the integers.",
    "variables": {"n": 44},
    "equations": ["n + (n + 2) + (n + 4) = 138"],
    "quantities": [{"name": "First", "value": "n", "asked": True}, {"name": "Last", "value": "n + 4", "asked": True}],
    "steps": [{"note": "Let n be the first integer"}],
}


def broken_coins() -> dict:
    problem = copy.deepcopy(COINS)
    problem["variables"] = {"d": 9}
    return problem


def test_list_and_get_a_word_problem_pool(house):
    found = house.ok("list_word_problem_pools", {})
    assert found["pools"] == [{"id": "grade-9", "name": "Grade 9", "problems": 2, "tasks": ["problems"]}]
    pool = house.ok("get_word_problem_pool", {"id": "grade-9"})
    assert pool["name"] == "Grade 9" and pool["level_of_difficulty"] == "3"
    assert [problem["text"] for problem in pool["problems"]] == [COINS["text"], SPHERE["text"]]
    assert pool["problems"][0]["variables"] == {"d": 10}


def test_create_a_pool_with_problems_in_the_files_form(house):
    found = house.ok("create_word_problem_pool", {"name": "Ages", "problems": [CONSECUTIVE, SPHERE], "level_of_difficulty": 2})
    assert found["pool"]["name"] == "Ages"
    written = yaml.safe_load(house.text("word_problem_pools/ages.yaml"))
    assert written == {"name": "Ages", "level_of_difficulty": 2, "problems": [CONSECUTIVE, SPHERE]}
    assert house.commit().endswith("ada via Claude Code: made word problem pool Ages\n")


def test_a_pool_with_a_failing_problem_is_refused_with_every_problems_errors(house):
    before = house.files()
    text = house.refused("create_word_problem_pool", {"name": "Bad", "problems": [broken_coins(), CONSECUTIVE, {**CONSECUTIVE, "equations": ["n = 3", "n = 4"]}]})
    assert "problems entry 1: variables: The equations' solution is d = 10." in text
    assert "problems entry 3" in text and "problems entry 2" not in text
    text = house.refused("update_word_problem_pool", {"id": "grade-9", "add": [broken_coins()]})
    assert "The equations' solution is d = 10." in text
    assert house.files() == before


def test_update_adds_and_removes_problems_and_keeps_the_others_text(house):
    before = house.text("word_problem_pools/grade-9.yaml")
    found = house.ok("update_word_problem_pool", {"id": "grade-9", "add": [CONSECUTIVE], "remove": [SPHERE["text"]]})
    assert [problem["text"] for problem in found["pool"]["problems"]] == [COINS["text"], CONSECUTIVE["text"]]
    after = house.text("word_problem_pools/grade-9.yaml")
    assert before.split("- text:")[1] in after  # the first problem is written as it was
    text = house.refused("update_word_problem_pool", {"id": "grade-9", "remove": ["No such problem"]})
    assert "No problem in Grade 9 has exactly this text" in text


def test_a_dry_run_changes_nothing(house):
    before = house.files()
    found = house.ok("update_word_problem_pool", {"id": "grade-9", "add": [CONSECUTIVE], "dry_run": True})
    assert found["dry_run"] is True and found["changes"]
    assert house.files() == before


def test_rename_and_delete_a_pool(house):
    house.ok("rename_word_problem_pool", {"id": "grade-9", "name": "Grade Nine"})
    assert "pools: [\"Grade Nine\"]" in house.text("tasks.d/word.yaml")
    assert "cannot be deleted while a task uses it: problems" in house.refused("delete_word_problem_pool", {"id": "grade-9"})
    house.ok("create_word_problem_pool", {"name": "Spare", "problems": [CONSECUTIVE]})
    assert house.ok("delete_word_problem_pool", {"id": "spare"})["deleted"] == {"id": "spare", "name": "Spare"}


def test_check_a_problem_passes_or_gives_the_errors_without_saving(house):
    before = house.files()
    assert house.ok("check_word_problem", {"problem": COINS}) == {"passes": True, "errors": []}
    found = house.ok("check_word_problem", {"problem": broken_coins()})
    assert found["passes"] is False
    assert found["errors"] == ["variables: The equations' solution is d = 10."]
    assert "problem" in house.refused("check_word_problem", {"problem": "not a mapping"}).lower()
    assert house.files() == before


def test_a_word_problems_task_chooses_word_problem_pools_by_id(house):
    found = house.ok("create_task", {"type": "word_problems", "name": "more", "settings": {"groups": ["younger"], "pools": ["grade-9"], "timeout": "5m"}})
    assert found["task"]["word_problems"]["pools"] == ["Grade 9"]
    assert found["task"]["word_problems"]["settings"]["timeout"] == "5m"
    assert [pool["id"] for pool in found["task"]["word_problems"]["available"]] == ["grade-9"]
    text = house.refused("update_task", {"type": "word_problems", "name": "problems", "settings": {"pools": ["places"]}})
    assert "places is not a pool id" in text
    text = house.refused("update_task", {"type": "capitalisation", "name": "caps", "settings": {"pools": ["grade-9"]}})
    assert "grade-9 is not a pool id" in text


def test_the_maths_task_tools_create_read_and_change_a_task_of_each_type(house):
    made = house.ok("create_task", {"type": "equations", "name": "eq", "settings": {"groups": ["younger"], "solutions": ["integer"], "patterns": ["one_step_multiply", {"pattern": "cube", "weight": 2}]}})
    assert made["task"]["maths"]["choices"][0]["chosen"] == ["integer"]
    written = yaml.safe_load(house.text("tasks.d/eq.yaml"))["tasks"]["equations"]["eq"]["body"]
    assert written["patterns"] == [{"pattern": "one_step_multiply", "weight": 1}, {"pattern": "cube", "weight": 2}]
    changed = house.ok("update_task", {"type": "equations", "name": "eq", "settings": {"timeout": "5m"}})
    assert changed["task"]["maths"]["settings"]["timeout"] == "5m"
    house.ok("create_task", {"type": "exponents", "name": "ex", "settings": {"groups": ["younger"], "max_rules": 2}})
    house.ok("create_task", {"type": "inequalities", "name": "ineq", "settings": {"groups": ["younger"], "answer_form": "interval"}})
    assert house.ok("get_task", {"type": "inequalities", "name": "ineq"})["maths"]["answer_form"] == "interval"
    kinds = {task["type"] for task in house.ok("list_tasks", {})["tasks"]}
    assert {"equations", "exponents", "inequalities", "word_problems"} <= kinds
    assert house.in_force().tasks  # the policy still loads


def test_a_maths_task_with_a_bad_field_is_refused_with_the_loads_error(house):
    text = house.refused("create_task", {"type": "exponents", "name": "bad", "settings": {"groups": ["younger"], "max_rules": 99}})
    assert "max_rules" in text
    text = house.refused("update_task", {"type": "equations", "name": "nothing", "settings": {"timeout": "3m"}})
    assert "no equations task" in text.lower() or "nothing" in text
    text = house.refused("create_task", {"type": "equations", "name": "wrong", "settings": {"groups": ["younger"], "rules": ["x"]}})
    assert "rules is not a setting of a equations task" in text


def test_preview_gives_sample_questions_with_answers_and_worked_solutions(house):
    found = house.ok("preview_maths_task", {"type": "equations", "body": {"solutions": ["integer"]}, "count": 4, "seed": 3})
    assert len(found["samples"]) == 4
    sample = found["samples"][0]
    assert sample["question"] and sample["answers"] and sample["answer_form"] and sample["worked_solution"]
    assert sample["worked_solution"][0]["note"] and sample["worked_solution"][0]["latex"]
    again = house.ok("preview_maths_task", {"type": "equations", "body": {"solutions": ["integer"]}, "count": 4, "seed": 3})
    assert again == found
    both = house.ok("preview_maths_task", {"type": "inequalities", "body": {"answer_form": "both"}, "count": 1})["samples"][0]
    assert len(both["answers"]) == 2 and both["answer_fields"] == ["Inequality", "Interval"]


def test_preview_a_word_problems_body_draws_from_the_pools_by_id(house):
    found = house.ok("preview_maths_task", {"type": "word_problems", "body": {"pools": ["grade-9"]}, "count": 20})
    assert len(found["samples"]) == 2
    texts = {sample["question"] for sample in found["samples"]}
    assert texts == {COINS["text"], SPHERE["text"]}
    coins = next(sample for sample in found["samples"] if sample["question"] == COINS["text"])
    assert coins["answers"][0]["name"] == "Zoe's coins" and coins["answers"][0]["latex"] == "22"
    assert coins["worked_solution"] and coins["variables"] == [{"letter": "d", "name": "Eason's dimes"}]


def test_preview_refuses_a_body_that_fails_the_load_and_a_bad_count(house):
    text = house.refused("preview_maths_task", {"type": "exponents", "body": {"max_rules": 99}})
    assert "max_rules" in text
    assert "unknown setting" in house.refused("preview_maths_task", {"type": "equations", "body": {"bogus": 1}})
    assert "from 1 to 20" in house.refused("preview_maths_task", {"type": "equations", "body": {}, "count": 21})
    assert "not a maths task type" in house.refused("preview_maths_task", {"type": "arithmetic", "body": {}})


def test_the_tools_need_their_permissions():
    from policy.mcp_server import ALL_TOOLS
    from policy.mcp_settings import McpSettings
    from policy.mcp_tools import visible

    def names(**held):
        return [tool.name for tool in visible(McpSettings(permissions={key: frozenset(value) for key, value in held.items()}), ALL_TOOLS)]

    pools = names(word_problem_pools=["read"])
    assert {"list_word_problem_pools", "get_word_problem_pool", "check_word_problem"} <= set(pools)
    assert not [name for name in pools if name.endswith("word_problem_pool") and name.split("_")[0] in ("create", "update", "rename", "delete")]
    assert "preview_maths_task" not in pools
    assert "preview_maths_task" in names(tasks=["read"]) and "check_word_problem" not in names(tasks=["read"])
    assert "create_word_problem_pool" not in names(word_problem_pools=["read", "update"])
