"""S050.7: word problem pool pages, through the portal's data endpoints, and the live check the editor uses."""

import copy
import json
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asgi import call  # noqa: E402
from test_task_admin import HOUSE, House  # noqa: E402
from word_pools import COINS, SPHERE, pool, write_pool  # noqa: E402

from policy import check  # noqa: E402
from policy.sentence_pools import WORD_PROBLEMS_DIR, pools_directory  # noqa: E402

API = "/parent/api/word-problem-pools"
TASKS = """\
  word_problems:
    word:
      group: younger
      body:
        pools: [Grade 9]
"""
EXTRA = {
    "text": "The sum of three consecutive even integers is 138. Determine the integers.",
    "variables": {"n": 44},
    "equations": ["n + (n + 2) + (n + 4) = 138"],
    "quantities": [{"name": "First", "value": "n", "asked": True}],
    "steps": [{"note": "Let n be the first integer"}],
}


def _pools(config: Path) -> None:
    write_pool(config, pool(COINS, SPHERE, name="Grade 9"), "grade-9.yaml")


class Words(House):
    def pool(self, pool_id: str) -> dict:
        status, body = self.get(f"{API}/{pool_id}")
        assert status == 200, body
        return body

    def post(self, path: str, body: dict) -> tuple[int, dict]:
        status, answer, _headers = call(self.app, "POST", path, json_body=body, cookie=self.cookie)
        return status, json.loads(answer)

    def save_pool(self, pool_id: str, **changes) -> tuple[int, dict]:
        changes.setdefault("version", self.pool(pool_id)["version"])
        return self.post(f"{API}/{pool_id}", changes)

    def text(self, pool_id: str) -> str:
        return (pools_directory(self.config, WORD_PROBLEMS_DIR) / f"{pool_id}.yaml").read_text(encoding="utf-8")


@pytest.fixture
def house(tmp_path, monkeypatch):
    return Words(tmp_path, monkeypatch, text=HOUSE + TASKS, before=_pools)


@pytest.fixture
def kept(tmp_path, monkeypatch):
    return Words(tmp_path, monkeypatch, history=True, text=HOUSE + TASKS, before=_pools)


def _kept(page: dict) -> list[dict]:
    return [{"origin": index, "problem": problem} for index, problem in enumerate(page["problems"])]


def test_the_data_addresses_answer_401_without_a_session(house):
    for method, path in (("GET", API), ("GET", f"{API}/grade-9"), ("POST", API), ("POST", f"{API}/grade-9"),
                         ("POST", f"{API}/check"), ("POST", f"{API}/grade-9/rename"), ("POST", f"{API}/grade-9/delete")):
        status, _body, headers = call(house.app, method, path, json_body={} if method == "POST" else None, cookie=None)
        assert status == 401
        assert "location" not in headers


def test_the_list_counts_problems(house):
    status, body = house.get(API)
    assert status == 200
    assert [(entry["id"], entry["level_of_difficulty"], entry["sentences"]) for entry in body["pools"]] == [("grade-9", "3", 2)]


def test_the_page_shows_each_problem_as_the_file_writes_it(house):
    page = house.pool("grade-9")
    assert page["name"] == "Grade 9" and page["level_of_difficulty"] == "3"
    assert page["problems"][0]["variables"] == {"d": 10}
    assert page["problems"][1]["isolate"] == "h"
    assert page["issues"] == [] and page["tasks"] == ["word"]
    assert house.get(f"{API}/nothing")[0] == 404


def test_a_save_with_nothing_changed_writes_nothing(house):
    before = house.text("grade-9")
    status, body = house.save_pool("grade-9", problems=_kept(house.pool("grade-9")))
    assert status == 200 and "Nothing has changed" in body["message"]
    assert house.text("grade-9") == before


def test_a_new_problem_is_written_as_block_yaml_and_the_others_keep_their_text(kept):
    before = kept.text("grade-9")
    status, body = kept.save_pool("grade-9", problems=_kept(kept.pool("grade-9")) + [{"origin": None, "problem": EXTRA}])
    assert status == 200, body
    after = kept.text("grade-9")
    assert after.startswith(before)
    assert yaml.safe_load(after)["problems"][2] == EXTRA
    assert "\n- text: The sum of three consecutive even integers" in after
    assert "\\frac" in after  # LaTeX is not mangled
    assert kept.log()[0].endswith(" ada: saved word problem pool Grade 9")
    assert check.main(["--quiet"]) == 0


def test_a_changed_problem_is_written_again_and_problems_can_be_put_in_a_new_order(house):
    page = house.pool("grade-9")
    changed = copy.deepcopy(page["problems"][0])
    changed["text"] = changed["text"] + " Show your work."
    status, body = house.save_pool("grade-9", problems=[{"origin": 0, "problem": changed}, {"origin": 1, "problem": page["problems"][1]}])
    assert status == 200, body
    assert yaml.safe_load(house.text("grade-9"))["problems"][0]["text"].endswith("Show your work.")
    page = house.pool("grade-9")
    status, body = house.save_pool("grade-9", problems=[{"origin": 1, "problem": page["problems"][1]}, {"origin": 0, "problem": page["problems"][0]}])
    assert status == 200, body
    assert [item["text"] for item in yaml.safe_load(house.text("grade-9"))["problems"]] == [SPHERE["text"], page["problems"][0]["text"]]
    assert check.main(["--quiet"]) == 0


def test_a_problem_that_fails_the_load_checks_is_refused_with_every_problems_errors(house):
    before = house.text("grade-9")
    broken = copy.deepcopy(COINS)
    broken["variables"] = {"d": 9}
    other = copy.deepcopy(EXTRA)
    other["quantities"][0]["value"] = "m"
    problems = _kept(house.pool("grade-9")) + [{"origin": None, "problem": broken}, {"origin": None, "problem": other}]
    status, body = house.save_pool("grade-9", problems=problems)
    assert status == 400
    errors = "\n".join(body["errors"])
    assert "problems entry 3: variables: The equations' solution is d = 10." in errors
    assert "problems entry 4: quantities entry 1: value: uses m, which is not one of the problem's variables" in errors
    assert house.text("grade-9") == before


def test_an_empty_pool_and_a_problem_that_is_not_a_mapping_are_refused(house):
    assert "no word problems" in house.save_pool("grade-9", problems=[])[1]["error"]
    assert house.save_pool("grade-9", problems=[{"origin": None, "problem": "text"}])[0] == 400
    assert house.save_pool("grade-9", problems=[{"origin": 7, "problem": COINS}])[0] == 400


def test_a_pool_level_change_is_saved_with_the_problems(house):
    status, body = house.save_pool("grade-9", level_of_difficulty="4", problems=_kept(house.pool("grade-9")))
    assert status == 200, body
    assert yaml.safe_load(house.text("grade-9"))["level_of_difficulty"] == 4


def test_a_hand_edit_since_the_page_opened_refuses_the_save(house):
    version = house.pool("grade-9")["version"]
    path = pools_directory(house.config, WORD_PROBLEMS_DIR) / "grade-9.yaml"
    path.write_text(path.read_text(encoding="utf-8") + "# edited\n", encoding="utf-8")
    status, body = house.save_pool("grade-9", version=version, problems=_kept(house.pool("grade-9")))
    assert status == 409 and body["stale"] is True


def test_create_makes_an_empty_pool_in_the_word_problem_folder(kept):
    status, body = kept.post(API, {"name": "Ages"})
    assert status == 200, body
    assert body["pool"] == {"id": "ages", "name": "Ages"}
    assert kept.text("ages") == "name: Ages\nproblems: []\n"
    assert kept.log()[0].endswith(" ada: made word problem pool Ages")


def test_rename_changes_the_word_problems_tasks_that_list_it(kept):
    status, body = kept.post(f"{API}/grade-9/rename", {"name": "Grade Nine", "version": kept.pool("grade-9")["version"]})
    assert status == 200, body
    tasks = yaml.safe_load(kept.policy.read_text(encoding="utf-8"))["tasks"]["word_problems"]
    assert tasks["word"]["body"]["pools"] == ["Grade Nine"]
    assert check.main(["--quiet"]) == 0


def test_delete_is_refused_while_a_task_names_the_pool_and_allowed_after(house):
    status, body = house.post(f"{API}/grade-9/delete", {"version": house.pool("grade-9")["version"]})
    assert status == 400 and "word" in body["error"]
    write_pool(house.config, pool(EXTRA, name="Spare"), "spare.yaml")
    assert house.post(f"{API}/spare/delete", {"version": house.pool("spare")["version"]})[0] == 200


def test_the_live_check_says_where_each_problem_fails(house):
    broken = copy.deepcopy(COINS)
    broken["variables"] = {"d": 9}
    bad_row = copy.deepcopy(EXTRA)
    bad_row["quantities"].append({"name": "Second", "value": "n +"})
    status, body = house.post(f"{API}/check", {"level_of_difficulty": "3", "problems": [COINS, broken, bad_row, {"text": "No fields"}]})
    assert status == 200, body
    assert body["pool"] == []
    first, second, third, fourth = body["problems"]
    assert first == []
    assert second == [{"field": "variables", "row": None, "message": "The equations' solution is d = 10."}]
    assert third[0]["field"] == "quantities" and third[0]["row"] == 1 and "cannot be read" in third[0]["message"]
    assert fourth[0]["field"] == "" and "must be a word problem" in fourth[0]["message"]


def test_the_live_check_reports_a_bad_pool_level_and_refuses_a_bad_request(house):
    status, body = house.post(f"{API}/check", {"level_of_difficulty": "11", "problems": [COINS]})
    assert status == 200 and "level_of_difficulty" in body["pool"][0]
    assert house.post(f"{API}/check", {"problems": "no"})[0] == 400
    # Another kind of pool has no problems to check.
    assert house.post("/parent/api/capitalisation-pools/check", {"problems": []})[0] in (400, 404, 405)
    status, _answer, _headers = call(house.app, "POST", f"{API}/check", json_body={"problems": []}, cookie=house.cookie)
    assert status == 200
