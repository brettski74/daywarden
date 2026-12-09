"""S051.2: the sentence type pool pages and task page through the portal's data endpoints, and what the attempts pages say of sentence types."""

import json
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from asgi import call  # noqa: E402
from test_task_admin import HOUSE, House, _git  # noqa: E402

from policy import check, sentence_pools  # noqa: E402
from policy.review import attempt_report, sentence_type_confusions_report  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

API = "/parent/api/sentence-type-pools"
HAT = "Where is my hat?"
BUS = "The bus is late."
BOOTS = "Put on your boots."
POOL_FILE = """\
# Winter sentences.
name: Winter
sentences:
  declarative:
    - The bus is late.
  interrogative:
    - Where is my hat?
    - sentence: Is it snowing?
      level_of_difficulty: 2
  imperative:
    - Put on your boots.
"""
TASKS = """\
  sentence_types:
    types:
      group: younger
      body:
        pools: [Winter]
"""


def _pools(config: Path) -> None:
    folder = sentence_pools.pools_directory(config, sentence_pools.SENTENCE_TYPES_DIR)
    folder.mkdir(parents=True)
    (folder / "winter.yaml").write_text(POOL_FILE, encoding="utf-8")


class Pools(House):
    def pool(self, pool_id: str = "winter") -> dict:
        status, body = self.get(f"{API}/{pool_id}")
        assert status == 200, body
        return body

    def post(self, path: str, body: dict) -> tuple[int, dict]:
        status, answer, _headers = call(self.app, "POST", path, json_body=body, cookie=self.cookie)
        return status, json.loads(answer)

    def save_pool(self, pool_id: str = "winter", **changes) -> tuple[int, dict]:
        changes.setdefault("version", self.pool(pool_id)["version"])
        return self.post(f"{API}/{pool_id}", changes)

    def text(self, pool_id: str = "winter") -> str:
        return (sentence_pools.pools_directory(self.config, sentence_pools.SENTENCE_TYPES_DIR) / f"{pool_id}.yaml").read_text(encoding="utf-8")


@pytest.fixture
def house(tmp_path, monkeypatch):
    return Pools(tmp_path, monkeypatch, text=HOUSE + TASKS, before=_pools)


@pytest.fixture
def kept(tmp_path, monkeypatch):
    return Pools(tmp_path, monkeypatch, history=True, text=HOUSE + TASKS, before=_pools)


def _sent(page: dict) -> dict:
    """The sentences as the page has them, in the form a save sends them back."""
    return {kind: [{"origin": index, **sentence} for index, sentence in enumerate(page["sentences"][kind])] for kind in page["sentences"]}


# The pool pages


def test_the_pool_page_has_each_types_sentences_with_their_end_marks_and_own_levels(house):
    page = house.pool()
    assert page["name"] == "Winter" and page["tasks"] == ["types"]
    assert page["sentences"] == {
        "declarative": [{"text": BUS, "level_of_difficulty": ""}],
        "interrogative": [{"text": HAT, "level_of_difficulty": ""}, {"text": "Is it snowing?", "level_of_difficulty": "2"}],
        "exclamatory": [],
        "imperative": [{"text": BOOTS, "level_of_difficulty": ""}],
    }
    status, body = house.get(API)
    assert (status, body["pools"]) == (200, [{"id": "winter", "name": "Winter", "level_of_difficulty": "", "sentences": 4}])


def test_a_save_with_nothing_changed_writes_nothing(house):
    before = house.text()
    status, body = house.save_pool(level_of_difficulty="", sentences=_sent(house.pool()))
    assert (status, body["message"]) == (200, "Nothing has changed, so nothing was saved.")
    assert house.text() == before


def test_a_sentence_with_no_level_of_its_own_is_saved_as_a_plain_string_under_its_type(kept):
    sentences = _sent(kept.pool())
    sentences["exclamatory"] = [{"origin": None, "text": "  What a   cold day! ", "level_of_difficulty": ""}]
    sentences["declarative"].append({"origin": None, "text": "It is dark.", "level_of_difficulty": ""})
    sentences["imperative"][0]["text"] = "Put on your hat."
    status, body = kept.save_pool(sentences=sentences)
    assert status == 200, body
    written = kept.text()
    assert written.startswith("# Winter sentences.\n")
    assert yaml.safe_load(written)["sentences"] == {
        "declarative": [BUS, "It is dark."],
        "interrogative": [HAT, {"sentence": "Is it snowing?", "level_of_difficulty": 2}],
        "exclamatory": ["What a cold day!"],
        "imperative": ["Put on your hat."],
    }
    assert kept.log()[0].endswith(" ada: saved sentence type pool Winter")
    assert _git(kept.config, "status", "--porcelain") == ""
    assert check.main(["--quiet"]) == 0


def test_a_sentence_moved_to_another_type_is_written_there_and_removed_from_its_old_type(house):
    sentences = _sent(house.pool())
    sentences["declarative"] = []
    sentences["exclamatory"] = [{"origin": None, "text": "The bus is late!", "level_of_difficulty": ""}]
    status, body = house.save_pool(sentences=sentences)
    assert status == 200, body
    written = yaml.safe_load(house.text())["sentences"]
    assert "declarative" not in written and written["exclamatory"] == ["The bus is late!"]


@pytest.mark.parametrize(
    ("kind", "text", "says"),
    [
        ("declarative", HAT, "ends in '?'"),
        ("interrogative", "Where is my hat", "no end mark"),
        ("exclamatory", "", "must not be empty"),
        ("imperative", BUS.upper(), None),
    ],
)
def test_a_sentence_that_does_not_fit_its_type_is_refused_and_nothing_is_written(house, kind, text, says):
    before = house.text()
    sentences = _sent(house.pool())
    sentences[kind] = [{"origin": None, "text": text, "level_of_difficulty": ""}]
    status, body = house.save_pool(sentences=sentences)
    if says is None:
        # The same sentence in another type is a repeat, which the load refuses.
        assert status == 400 and any("is the same as entry" in problem for problem in body["errors"])
    else:
        assert status == 400 and says in body["error"]
    assert house.text() == before


def test_a_level_out_of_range_is_refused(house):
    sentences = _sent(house.pool())
    sentences["declarative"][0]["level_of_difficulty"] = "11"
    status, body = house.save_pool(sentences=sentences)
    assert status == 400 and "0.5" in body["error"]


def test_a_pool_cannot_be_emptied(house):
    status, body = house.save_pool(sentences={kind: [] for kind in ("declarative", "interrogative", "exclamatory", "imperative")})
    assert status == 400 and "at least one" in body["error"]


def test_a_hand_edit_since_the_page_opened_refuses_the_save(house):
    version = house.pool()["version"]
    path = sentence_pools.pools_directory(house.config, sentence_pools.SENTENCE_TYPES_DIR) / "winter.yaml"
    path.write_text(house.text().replace("The bus is late.", "The bus is early."), encoding="utf-8")
    status, _body = house.save_pool(version=version, level_of_difficulty="2")
    assert status == 409
    assert "The bus is early." in house.text()


def test_create_rename_and_delete_work_as_on_other_pools(kept):
    status, body = kept.post(API, {"name": "Summer"})
    assert (status, body["pool"]) == (200, {"id": "summer", "name": "Summer"})
    assert kept.text("summer") == "name: Summer\nsentences: []\n"
    status, body = kept.post(f"{API}/winter/rename", {"name": "Cold days", "version": kept.pool()["version"]})
    assert status == 200, body
    assert "Cold days" in kept.policy.read_text()
    status, body = kept.post(f"{API}/winter/delete", {"version": kept.pool()["version"]})
    assert status == 400 and "cannot be deleted while a task uses it: types" in body["error"]
    status, body = kept.post(f"{API}/summer/delete", {"version": kept.pool("summer")["version"]})
    assert status == 200, body


def test_the_data_addresses_answer_401_without_a_session_and_never_redirect(house):
    for method, path in (("GET", API), ("GET", f"{API}/winter"), ("POST", API), ("POST", f"{API}/winter")):
        status, _body, headers = call(house.app, method, path, json_body={} if method == "POST" else None, cookie=None)
        assert status == 401, (method, path)
        assert "location" not in headers


# The task page


def test_the_task_page_has_the_settings_and_pools_and_saves_them(house):
    page = house.page("sentence_types/types")
    area = page["sentence_types"]
    assert area["pools"] == ["Winter"]
    assert area["settings"] == {"timeout": "", "correct_answers_required": "", "minimum_questions": "", "maximum_questions": ""}
    assert [(pool["id"], pool["sentences"]) for pool in area["available"]] == [("winter", 4)]
    status, body = house.save("sentence_types/types", settings={"timeout": "20s", "correct_answers_required": "2"}, pools=["Winter"])
    assert status == 200, body
    assert house.page("sentence_types/types")["sentence_types"]["settings"]["timeout"] == "20s"


def test_a_task_page_save_does_not_edit_sentences(house):
    status, body = house.save("sentence_types/types", sentences=[])
    assert status == 400 and "sentence type pool's page" in body["error"]


# What the attempts pages say


ZONE = ZoneInfo("America/Toronto")
NOW = datetime(2026, 11, 17, 18, 0, tzinfo=ZONE)


def _question(run, sentence, kind, choices, outcome, points=0):
    tries = [{"choice": choice, "expired": choice is None, "received_ms": 3000 * number} for number, choice in enumerate(choices, 1)]
    return {"run": run, "sentence": sentence, "type": kind, "tries": tries, "outcome": outcome, "points": points, "allowed_ms": 30_000, "correct_try": None}


def _store(tmp_path, attempts: list[tuple[str, str, list[dict]]]) -> AttemptStore:
    store = AttemptStore(tmp_path / "attempts.sqlite3")
    for number, (task, outcome, questions) in enumerate(attempts):
        started = NOW - timedelta(days=1, hours=number)
        runs = sorted({question["run"] for question in questions})
        detail = {"settings": {"maximum_questions": 8, "correct_answers_required": 5}, "runs": [{"run": run} for run in runs], "questions": questions}
        key = TaskKey("sentence_types", task)
        if outcome == "in_progress":
            store.save(store.begin("younger", key, started, task_set="required").id, detail)
        else:
            store.record("younger", key, outcome, started, started_at=started, detail=detail)
    return store


def _report(store, **more) -> dict:
    pairs = [("client", "younger"), ("range", "past-week"), *more.get("pairs", [])]
    return sentence_type_confusions_report(store, ["younger"], now=NOW, pairs=pairs)


def _grid(report: dict) -> dict:
    return {row["part"]: (row["cells"], row["right"]) for row in report["confusions"]["rows"]}


def test_every_try_counts_in_expired_runs_and_unfinished_attempts_but_a_timeout_with_no_try_counts_nothing(tmp_path):
    store = _store(
        tmp_path,
        [
            (
                "types",
                "abandoned",
                [
                    _question(1, BOOTS, "imperative", ["exclamatory", "imperative"], "correct", 0.5),
                    _question(1, HAT, "interrogative", ["interrogative"], "correct", 1),
                    _question(2, "What a big dog!", "exclamatory", ["declarative", None], "timeout"),
                    _question(2, BUS, "declarative", [], "timeout"),
                ],
            ),
            ("types", "in_progress", [_question(1, BUS, "declarative", ["interrogative"], "incorrect")]),
        ],
    )
    report = _report(store)
    assert report["message"] is None
    assert [column["part"] for column in report["confusions"]["columns"]] == ["declarative", "interrogative", "exclamatory", "imperative"]
    # An imperative sentence chosen as exclamatory counts in the Imperative row's Exclamatory column.
    assert _grid(report) == {
        "declarative": ([0, 1, 0, 0], 0),
        "interrogative": ([0, 1, 0, 0], 100),
        "exclamatory": ([1, 0, 0, 0], 0),
        "imperative": ([0, 0, 1, 1], 50),
    }
    assert {row["part"]: row["placements"] for row in report["confusions"]["rows"]} == {"declarative": 1, "interrogative": 1, "exclamatory": 1, "imperative": 2}


def test_the_try_filter_and_the_outcome_filter_limit_the_choices(tmp_path):
    store = _store(
        tmp_path,
        [
            ("types", "abandoned", [_question(1, BOOTS, "imperative", ["exclamatory", "imperative"], "correct", 0.5)]),
            ("types", "pass", [_question(1, BUS, "declarative", ["declarative"], "correct", 1)]),
        ],
    )
    second = _report(store, pairs=[("try", "2")])
    assert {row["part"]: row["placements"] for row in second["confusions"]["rows"]} == {"imperative": 1}
    none = _report(store, pairs=[("try", "none")])
    assert none["confusions"] is None and none["message"] == "No sentence types choices for younger in this period."
    passed = _report(store, pairs=[("outcome", "pass")])
    assert {row["part"] for row in passed["confusions"]["rows"]} == {"declarative"}
    unknown = _report(store, pairs=[("task", "elsewhere")])
    assert unknown["confusions"] is None and "elsewhere is not a sentence types task here" in unknown["notes"][0]


def test_a_task_with_no_attempts_in_the_period_has_nothing_to_show(tmp_path):
    report = _report(_store(tmp_path, []))
    assert report["confusions"] is None and report["message"] == "No sentence types choices for younger in this period."


def test_the_attempt_page_has_each_sentence_with_its_type_and_each_tries_chosen_type_points_and_time(tmp_path):
    store = _store(
        tmp_path,
        [
            (
                "types",
                "pass",
                [
                    _question(1, BOOTS, "imperative", ["exclamatory", "imperative"], "correct", 0.5),
                    _question(1, BUS, "declarative", [], "timeout"),
                    _question(2, HAT, "interrogative", ["interrogative"], "correct", 1),
                ],
            )
        ],
    )
    report = attempt_report(store, str(store.attempts("younger")[0].id), now=NOW)
    runs = report["sentence_types"]
    assert [sentence["text"] for sentence in runs["expired"][0]["sentences"]] == [BOOTS, BUS]
    assert runs["last"]["figures"]["points"] == 1 and runs["last"]["figures"]["maximum"] == 8
    first, timed_out = runs["expired"][0]["sentences"]
    assert (first["type"], first["type_label"], first["outcome_label"]) == ("imperative", "Imperative", "Correct")
    assert [(each["label"], each["right"], each["points"], each["taken_ms"]) for each in first["tries"]] == [
        ("Exclamatory", False, 0, 3000),
        ("Imperative", True, 0.5, 6000),
    ]
    assert timed_out["tries"] == [{"choice": None, "label": None, "right": None, "points": 0, "timeout": True, "taken_ms": 30_000}]
