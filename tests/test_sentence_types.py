"""S051.1: sentence type pools, the task body, the quiz the server judges and times, and its page and help."""

import html
import json
import random
import re
import shutil
import subprocess
import sys
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from conftest import merge_task_types  # noqa: E402
from policy import sentence_pools, sentence_types, sentence_types_page  # noqa: E402
from policy.hierarchy import ConfigError, load  # noqa: E402
from policy.sounds import load_sounds  # noqa: E402
from policy.store import PolicyStore  # noqa: E402
from policy.task_page import respond_task  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

ZONE = ZoneInfo("America/Toronto")
YOUNGER = "192.0.2.40"
START = datetime(2026, 11, 2, 16, 0, tzinfo=ZONE)
KEY = TaskKey("sentence_types", "types")
BUS = "The bus is late today."
MITTEN = "Where did you put my mitten?"
SNOWMAN = "What a huge snowman that is!"
DOOR = "Please close the door."
PUCK = "Look out for the icy step!"
KINDS = {BUS: "declarative", MITTEN: "interrogative", SNOWMAN: "exclamatory", DOOR: "imperative", PUCK: "imperative"}
POOL = "Grade 3 mix"
EXAMPLE_POOL = {
    "name": POOL,
    "level_of_difficulty": 1,
    "sentences": {
        "declarative": [BUS],
        "interrogative": [MITTEN],
        "exclamatory": [SNOWMAN],
        "imperative": [DOOR, {"sentence": PUCK, "level_of_difficulty": 1.5}],
    },
}


def _write_pool(directory: Path, pool: dict, file: str = "mix.yaml") -> Path:
    folder = sentence_pools.pools_directory(directory, sentence_pools.SENTENCE_TYPES_DIR)
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / file
    path.write_text(yaml.safe_dump(pool, sort_keys=False), encoding="utf-8")
    return path


def _with(sentences: dict, **more) -> dict:
    return {"name": POOL, "sentences": sentences, **more}


def _house(body: dict) -> str:
    tasks = f"  sentence_types:\n    types:\n      group: younger\n      body: {json.dumps(body)}\n"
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


def _load(directory: Path, body: dict | None = None):
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "policy.yaml"
    path.write_text(_house(body or {"pools": [POOL]}), encoding="utf-8")
    return load(path)


def _problems(directory: Path, body: dict | None = None) -> str:
    with pytest.raises(ConfigError) as raised:
        _load(directory, body)
    return "\n".join(raised.value.problems)


def _settings(directory: Path, body: dict | None = None):
    token = sentence_pools.use_config_root(directory)
    try:
        return sentence_types.check_body(body or {"pools": [POOL]})
    finally:
        sentence_pools.reset_config_root(token)


# Pools and the task body


def test_the_example_pool_loads_with_each_sentence_its_type_and_difficulty(tmp_path):
    _write_pool(tmp_path, EXAMPLE_POOL)
    assert [task.key for task in _load(tmp_path).tasks] == [KEY]
    settings = _settings(tmp_path)
    found = {sentence.text: (sentence.kind, sentence.difficulty) for sentence in settings.sentences}
    assert found == {BUS: ("declarative", 1.0), MITTEN: ("interrogative", 1.0), SNOWMAN: ("exclamatory", 1.0), DOOR: ("imperative", 1.0), PUCK: ("imperative", 1.5)}
    assert settings.timeout == 30_000
    assert sentence_pools.allowed_ms(1.5, settings.timeout) == 45_000


def test_a_pool_need_not_have_every_type(tmp_path):
    _write_pool(tmp_path, _with({"interrogative": [MITTEN]}))
    assert [sentence.kind for sentence in _settings(tmp_path).sentences] == ["interrogative"]


@pytest.mark.parametrize(
    ("pool", "says"),
    [
        (_with({}), "must map one or more of declarative"),
        (_with({"declarative": []}), "declarative: must be a list of one or more sentences"),
        (_with({"question": [MITTEN]}), "'question' is not a sentence type"),
        (_with({"declarative": [""]}), "must not be empty"),
        (_with({"declarative": ["   "]}), "must not be empty"),
        (_with({"declarative": [BUS, BUS]}), "is the same as entry 1"),
        (_with({"declarative": [BUS], "imperative": [BUS]}), "is the same as entry 1"),
        (_with({"declarative": [BUS, BUS.upper()]}), "is the same as entry 1"),
        (_with({"declarative": [BUS]}, level_of_difficulty=11), "level_of_difficulty"),
        (_with({"declarative": [BUS]}, level_of_difficulty=0.4), "level_of_difficulty"),
        (_with({"declarative": [{"sentence": BUS, "level_of_difficulty": 10.5}]}), "level_of_difficulty"),
        (_with({"interrogative": ["Where is my hat."]}), "'Where is my hat.' ends in '.', but a interrogative sentence ends in '?'"),
        (_with({"declarative": ["The bus is late today?"]}), "ends in '?', but a declarative sentence ends in '.'"),
        (_with({"declarative": ["The bus is late today!"]}), "ends in '!', but a declarative sentence ends in '.'"),
        (_with({"exclamatory": ["What a huge snowman that is."]}), "a exclamatory sentence ends in '!'"),
        (_with({"imperative": ["Close the door?"]}), "a imperative sentence ends in '.' or '!'"),
        (_with({"declarative": ["The bus is late today"]}), "has no end mark"),
        (_with({"declarative": ["."]}), "is only an end mark"),
        (_with({"declarative": [{"sentence": BUS, "timeout": "5s"}]}), "timeout: unknown setting"),
        ({"name": POOL}, "sentences: required"),
        ({"name": POOL, "sentences": [BUS]}, "must map one or more of"),
    ],
)
def test_a_bad_pool_or_sentence_fails_the_load_naming_the_pool_and_where_it_is(tmp_path, pool, says):
    _write_pool(tmp_path, pool)
    problems = _problems(tmp_path)
    assert says in problems
    assert "mix.yaml" in problems or POOL in problems


def test_a_bad_sentence_is_named_with_its_type_and_the_pool(tmp_path):
    _write_pool(tmp_path, _with({"declarative": [BUS], "interrogative": ["Where is my hat."]}))
    problems = _problems(tmp_path)
    assert f"pool {POOL!r} sentences entry 2: interrogative: sentence:" in problems


@pytest.mark.parametrize(
    ("kind", "sentence"),
    [("declarative", BUS), ("interrogative", MITTEN), ("exclamatory", SNOWMAN), ("imperative", DOOR), ("imperative", PUCK)],
)
def test_every_type_takes_its_own_end_mark(kind, sentence):
    assert sentence_types.check_sentence(sentence, kind) == sentence


def test_two_pools_with_the_same_name_fail_the_load_naming_both_files(tmp_path):
    _write_pool(tmp_path, EXAMPLE_POOL, "one.yaml")
    _write_pool(tmp_path, EXAMPLE_POOL, "two.yaml")
    problems = _problems(tmp_path)
    assert "one.yaml" in problems and "two.yaml" in problems and "sentence type pool" in problems


def test_only_the_pools_a_sentence_types_task_names_are_read(tmp_path):
    _write_pool(tmp_path, EXAMPLE_POOL)
    _write_pool(tmp_path, _with({"declarative": ["Not a question?"]}) | {"name": "Broken"}, "broken.yaml")
    assert [task.key for task in _load(tmp_path).tasks] == [KEY]


def test_a_task_that_names_a_pool_which_is_not_there_is_refused(tmp_path):
    assert "unknown pool 'Nowhere'" in _problems(tmp_path, {"pools": ["Nowhere"]})


def test_a_capitalisation_or_parts_of_speech_pool_is_not_a_sentence_type_pool(tmp_path):
    for folder in (sentence_pools.CAPITALISATION_DIR, sentence_pools.POOLS_DIR):
        directory = sentence_pools.pools_directory(tmp_path, folder)
        directory.mkdir(parents=True)
        (directory / "x.yaml").write_text(f"name: {POOL}\nsentences: [{BUS!r}]\n", encoding="utf-8")
    assert "unknown pool" in _problems(tmp_path)


@pytest.mark.parametrize(
    ("extra", "says"),
    [
        ({"parts_of_speech": ["noun"]}, "parts_of_speech: unknown setting"),
        ({"filter": ["declarative"]}, "filter: unknown setting"),
        ({"sentences": [BUS]}, "sentences: unknown setting"),
        ({"timeout": "soon"}, "timeout"),
        ({"correct_answers_required": 6}, "correct_answers_required: must be a whole number from 1 to 5"),
        ({"minimum_questions": 0}, "minimum_questions"),
        ({"maximum_questions": 6}, "maximum_questions"),
    ],
)
def test_the_task_body_checks_its_fields(tmp_path, extra, says):
    _write_pool(tmp_path, EXAMPLE_POOL)
    assert says in _problems(tmp_path, {"pools": [POOL], **extra})


def test_the_defaults_follow_the_runnable_size(tmp_path):
    _write_pool(tmp_path, EXAMPLE_POOL)
    settings = _settings(tmp_path)
    assert (settings.required, settings.minimum_questions, settings.maximum_questions) == (4, 4, 5)


# The quiz


class Quiz:
    """One child working through the sentence types task, on a clock the test sets."""

    def __init__(self, directory: Path, body: dict | None = None, pool: dict = EXAMPLE_POOL, seed: int = 1):
        self.directory = directory
        _write_pool(directory, pool)
        self.path = directory / "policy.yaml"
        self.path.write_text(_house(body or {"pools": [POOL]}), encoding="utf-8")
        self.policy = load(self.path)
        saved = PolicyStore(":memory:")
        self.store = AttemptStore(connection=saved.connection)
        sounds = directory / "sounds"
        for outcome in ("correct", "incorrect", "timeout"):
            (sounds / outcome).mkdir(parents=True, exist_ok=True)
            (sounds / outcome / f"{outcome}.mp3").write_bytes(b"sound")
        self.sounds = load_sounds(sounds, warn=lambda message: None)
        self.rng = random.Random(seed)

    def _respond(self, now, method, query=None, body=b""):
        saved = sentence_types_page._RNG
        sentence_types_page._RNG = self.rng
        token = sentence_pools.use_config_root(self.directory)
        try:
            return respond_task(
                self.policy,
                self.store,
                method=method,
                path="/tasks/sentence_types/types",
                client_ip=YOUNGER,
                now=now,
                query=query,
                body=body,
                sounds=self.sounds,
            )
        finally:
            sentence_pools.reset_config_root(token)
            sentence_types_page._RNG = saved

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

    def send(self, now, question, choice, *, expired=False) -> tuple[int, dict]:
        return self.post(now, "answer", {"id": question["id"], "choice": choice, "expired": expired})

    def answer(self, now, question, choice, *, expired=False) -> dict:
        status, payload = self.send(now, question, choice, expired=expired)
        assert status == 200, payload
        return payload

    def detail(self):
        return self.store.attempts("younger", KEY)[-1].detail

    def kind(self, question: dict) -> str:
        """Return the right type for a question, from the pool, which the page never holds."""
        return next(KINDS[text] for text in KINDS if text[:-1] == question["text"])

    def wrong(self, question: dict, nth: int = 0) -> str:
        return [kind for kind in sentence_pools.SENTENCE_KINDS if kind != self.kind(question)][nth]


def _first(directory: Path, wanted: str = MITTEN, **options) -> tuple[Quiz, dict]:
    """Return a quiz and its first sentence, choosing a seed that asks ``wanted`` first."""
    for seed in range(50):
        quiz = Quiz(directory, seed=seed, **options)
        quiz.open(START)
        question = quiz.ask(START)
        if question["text"] == wanted[:-1]:
            return quiz, question
        shutil.rmtree(directory)
    raise AssertionError("no seed asks that sentence first")


def test_the_page_sends_the_sentence_without_its_end_mark_and_never_its_type(tmp_path):
    quiz, question = _first(tmp_path, PUCK)
    assert question["text"] == "Look out for the icy step"
    assert question["allowed_ms"] == 45_000 and question["try"] == 1 and question["chosen"] == []
    sent = json.dumps(question)
    for secret in ("imperative", "exclamatory", "declarative", "interrogative", "answer", "type", PUCK):
        assert secret not in sent
    # The start page holds no sentence or type either, only the four buttons.
    page = quiz.open(START).body
    assert PUCK not in page and "icy step" not in page


def test_inner_punctuation_and_capitals_stay_in_the_sentence_shown(tmp_path):
    pool = _with({"exclamatory": ["Wow, Mia, we won the game!"]})
    quiz, question = _first(tmp_path, "Wow, Mia, we won the game!", pool=pool, body={"pools": [POOL], "correct_answers_required": 1})
    assert question["text"] == "Wow, Mia, we won the game"


def test_the_page_has_the_question_and_four_buttons_in_order(tmp_path):
    page = Quiz(tmp_path).open(START).body
    assert "What type of sentence is this?" in page
    assert re.findall(r'data-type="(\w+)"[^>]*>(\w+)<', page) == [
        ("declarative", "Declarative"), ("interrogative", "Interrogative"), ("exclamatory", "Exclamatory"), ("imperative", "Imperative"),
    ]
    assert 'id="submit"' not in page and "Try a different task" in page


def test_every_question_shows_all_four_buttons_even_when_a_pool_holds_one_type(tmp_path):
    quiz = Quiz(tmp_path, pool=_with({"declarative": [BUS]}), body={"pools": [POOL], "correct_answers_required": 1})
    assert len(re.findall(r'class="type-button"', quiz.open(START).body)) == 4


def test_a_harder_sentence_gets_the_task_timeout_times_its_difficulty(tmp_path):
    quiz = Quiz(tmp_path, body={"pools": [POOL], "maximum_questions": 5, "correct_answers_required": 5})
    quiz.open(START)
    seen = {}
    for step in range(5):
        question = quiz.ask(START + timedelta(seconds=step))
        seen[question["text"]] = question["allowed_ms"]
        quiz.answer(START + timedelta(seconds=step), question, quiz.kind(question))
    assert seen[PUCK[:-1]] == 45_000 and seen[BUS[:-1]] == 30_000


def test_a_right_first_try_scores_one_point_and_shows_the_end_mark_and_the_type(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START, question, "interrogative")
    assert result["outcome"] == "correct" and result["scored"] == 1 and result["sound"]
    assert result["answer"] == {"text": MITTEN, "type": "interrogative", "chosen": ["interrogative"]}


def test_a_wrong_first_try_is_not_told_the_type_and_a_right_second_try_scores_half(tmp_path):
    quiz, question = _first(tmp_path)
    wrong = quiz.answer(START, question, "declarative")
    assert wrong["outcome"] == "wrong" and wrong["try"] == 1 and wrong["answer"] is None and wrong["scored"] is None
    assert "interrogative" not in json.dumps(wrong) and MITTEN not in json.dumps(wrong)
    result = quiz.answer(START, question, "interrogative")
    assert result["outcome"] == "correct" and result["scored"] == 0.5 and result["try"] == 2
    assert result["answer"]["chosen"] == ["declarative", "interrogative"]


def test_two_wrong_tries_score_nothing_and_show_the_answer_with_each_type_he_chose(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "imperative")
    result = quiz.answer(START, question, "declarative")
    assert result["outcome"] == "incorrect" and result["scored"] == 0 and result["try"] == 2
    assert result["answer"] == {"text": MITTEN, "type": "interrogative", "chosen": ["imperative", "declarative"]}
    detail = quiz.detail()["questions"][0]
    assert [each["choice"] for each in detail["tries"]] == ["imperative", "declarative"] and len(detail["tries"]) == 2


def test_the_timer_running_out_with_nothing_chosen_scores_nothing_and_shows_the_answer(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START + timedelta(seconds=29), question, None, expired=True)
    assert result["outcome"] == "timeout" and result["scored"] == 0 and result["sound"]
    assert result["answer"] == {"text": MITTEN, "type": "interrogative", "chosen": []}


def test_the_timer_running_out_after_a_wrong_try_marks_that_type_and_scores_nothing(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "declarative")
    result = quiz.answer(START + timedelta(seconds=29), question, None, expired=True)
    assert result["outcome"] == "timeout" and result["scored"] == 0
    assert result["answer"]["chosen"] == ["declarative"]


def test_a_try_after_the_deadline_is_a_timeout_even_when_right(tmp_path):
    quiz, question = _first(tmp_path)
    result = quiz.answer(START + timedelta(seconds=31), question, "interrogative")
    assert result["outcome"] == "timeout" and result["scored"] == 0


@pytest.mark.parametrize("choice", [None, "", "Declarative", "question", 3, ["declarative"], True])
def test_a_try_with_no_type_or_nonsense_is_refused_without_using_a_try(tmp_path, choice):
    quiz, question = _first(tmp_path)
    status, payload = quiz.send(START, question, choice)
    assert status == 400 and "error" in payload
    assert quiz.detail()["questions"][0]["tries"] == []


def test_the_type_of_the_last_wrong_try_is_refused_without_using_a_try(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "declarative")
    status, payload = quiz.send(START, question, "declarative")
    assert status == 400 and "already" in payload["error"]
    assert len(quiz.detail()["questions"][0]["tries"]) == 1
    assert quiz.answer(START, question, "interrogative")["try"] == 2


def test_a_try_for_a_sentence_that_is_not_open_reloads_the_page(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "interrogative")
    status, payload = quiz.send(START, {"id": question["id"]}, "declarative")
    assert status == 409 and payload == {"reload": True}


def test_a_reload_brings_back_the_same_sentence_with_the_tries_used_and_the_types_chosen(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "exclamatory")
    again = quiz.ask(START + timedelta(seconds=10))
    assert again["id"] == question["id"] and again["text"] == question["text"]
    assert again["try"] == 2 and again["chosen"] == ["exclamatory"]
    assert again["left_ms"] == 20_000
    assert "interrogative" not in json.dumps(again)


def test_a_run_asks_every_sentence_once_and_passes_on_enough_points(tmp_path):
    quiz = Quiz(tmp_path, body={"pools": [POOL], "correct_answers_required": 3, "maximum_questions": 4})
    quiz.open(START)
    asked, result = [], {}
    for step in range(3):
        question = quiz.ask(START + timedelta(seconds=step))
        asked.append(question["text"])
        result = quiz.answer(START + timedelta(seconds=step), question, quiz.kind(question))
    assert len(set(asked)) == 3
    assert result["finished"] and result["result"] == "pass"


def test_a_run_fails_when_the_pass_mark_is_out_of_reach(tmp_path):
    quiz = Quiz(tmp_path, body={"pools": [POOL], "correct_answers_required": 5})
    quiz.open(START)
    result = {}
    for step in range(5):
        question = quiz.ask(START + timedelta(seconds=step))
        for number in range(2):
            result = quiz.answer(START + timedelta(seconds=step), question, quiz.wrong(question, number))
        if result["finished"]:
            break
    assert result["finished"] and result["result"] == "failure"


def test_giving_up_abandons_the_attempt_and_times_out_the_open_sentence(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.give_up(START + timedelta(seconds=5))
    attempt = quiz.store.attempts("younger", KEY)[-1]
    assert attempt.outcome == "abandoned"
    assert attempt.detail["questions"][0]["outcome"] == "timeout"


def test_a_run_keeps_the_sentences_it_started_with_when_the_pool_is_edited(tmp_path):
    quiz, question = _first(tmp_path)
    _write_pool(tmp_path, _with({"declarative": ["Only one left."]}))
    again = quiz.ask(START + timedelta(seconds=1))
    assert again["text"] == question["text"]
    assert quiz.answer(START, again, "interrogative")["answer"]["text"] == MITTEN


# The attempt record the attempt tools read


def _report(quiz):
    from policy.review import attempt_report

    attempt = quiz.store.attempts("younger", KEY)[-1]
    return attempt_report(quiz.store, str(attempt.id), now=START + timedelta(minutes=10), timezone="America/Toronto")


def test_the_attempt_report_has_each_tries_chosen_type_and_the_sentence_with_its_end_mark(tmp_path):
    quiz, question = _first(tmp_path)
    quiz.answer(START, question, "declarative")
    quiz.answer(START + timedelta(seconds=2), question, "interrogative")
    report = _report(quiz)
    assert report["type"] == "sentence_types" and report["task"] == "types"
    first = report["record"]["questions"][0]
    assert first["sentence"] == MITTEN and first["type"] == "interrogative"
    assert [each["choice"] for each in first["tries"]] == ["declarative", "interrogative"]
    assert first["points"] == 0.5 and first["outcome"] == "correct"


# The page in a real browser

CHROMIUM = shutil.which("chromium") or shutil.which("chromium-browser") or shutil.which("google-chrome")

_FAKE = """\
<script>
const replies = REPLIES;
const log = [];
window.fetch = async (url, options) => {
  const what = new URL(url, location.href).searchParams.get("do");
  log.push(what + (options && options.body ? ":" + options.body : ""));
  const reply = replies[what].shift();
  return { redirected: false, status: 200, ok: true, headers: { get: () => "application/json" }, json: async () => reply };
};
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const $ = (id) => document.getElementById(id);
const pointer = (element) => element.dispatchEvent(new MouseEvent("click", { bubbles: true, detail: 1 }));
const key = (name, target) => (target || document).dispatchEvent(new KeyboardEvent("keydown", { key: name, bubbles: true, cancelable: true }));
const state = () => [...document.querySelectorAll(".type-button")].map((b) => b.dataset.type.slice(0, 3) + ":" + b.className.replace("type-button", "").trim() + (b.disabled ? ":off" : ""));
SCRIPT
</script>
"""


def _browse(tmp_path, quiz, replies: dict, script: str, *, height=700, budget=9000) -> dict:
    page = tmp_path / "page.html"
    fake = _FAKE.replace("REPLIES", json.dumps(replies)).replace("SCRIPT", script)
    page.write_text(
        quiz.open(START).body.replace("<head>", "<head>" + fake).replace("</body>", '<pre id="out"></pre></body>'),
        encoding="utf-8",
    )
    run = subprocess.run(
        [CHROMIUM, "--headless", "--disable-gpu", f"--user-data-dir={tmp_path / 'chromium'}", f"--window-size=1280,{height}", f"--virtual-time-budget={budget}", "--dump-dom", page.as_uri()],
        capture_output=True,
        text=True,
        check=True,
        timeout=90,
    )
    return json.loads(html.unescape(re.search(r'<pre id="out">(.*?)</pre>', run.stdout, re.S).group(1)))


def _progress(**more):
    return {"points": 0, "required": 2, "number": 0, "minimum": 2, "maximum": 2, "total": 2, **more}


def _ended(outcome, scored, answer, **more):
    return {
        "outcome": outcome, "try": 1, "answer": answer, "scored": scored, **_progress(), "finished": False,
        "result": None, "next": None, "practice": None, "back": None, "sound": None, **more,
    }


@pytest.mark.skipif(CHROMIUM is None, reason="needs Chromium to lay out the page")
def test_a_click_is_a_try_at_once_wrong_types_turn_red_and_the_answer_shows_blue_and_red(tmp_path):
    quiz, question = _first(tmp_path)
    visit = {**_progress(), "finished": False}
    answer = {"text": MITTEN, "type": "interrogative", "chosen": ["declarative", "interrogative"]}
    replies = {
        "visit": [visit],
        "question": [{**question, "left_ms": 20_000}],
        "answer": [
            _ended("wrong", None, None),
            _ended("correct", 0.5, answer, finished=True, result="pass", points=2),
        ],
    }
    script = """
addEventListener("load", async () => {
  await wait(50);
  $("start-button").click();
  await wait(50);
  const seen = { text: $("sentence").textContent, noSubmit: !$("submit"), first: state() };
  $("types").querySelector('[data-type="declarative"]').click();
  await wait(50);
  seen.keyboardClick = log.filter((entry) => entry.startsWith("answer")).length;
  key("Enter");
  seen.enter = log.filter((entry) => entry.startsWith("answer")).length;
  pointer($("types").querySelector('[data-type="declarative"]'));
  await wait(50);
  seen.sentOnce = log.filter((entry) => entry.startsWith("answer")).length;
  seen.afterWrong = state();
  seen.feedback = $("feedback").textContent;
  seen.shownStill = $("sentence").textContent;
  pointer($("types").querySelector('[data-type="interrogative"]'));
  await wait(50);
  seen.answered = { sentence: $("sentence").textContent, buttons: state(), feedback: $("feedback").textContent, body: JSON.stringify(log.filter((e) => e.startsWith("answer"))) };
  await wait(1500);
  seen.helpAfterEnd = $("help-button").hidden;
  seen.done = !$("done").hidden;
  $("out").textContent = JSON.stringify(seen);
});
"""
    seen = _browse(tmp_path, quiz, replies, script)
    assert seen["text"] == "Where did you put my mitten" and seen["noSubmit"]
    assert seen["first"] == ["dec:", "int:", "exc:", "imp:"]
    # A key-made click on a type button chooses nothing, and neither does Enter.
    assert seen["keyboardClick"] == 0 and seen["enter"] == 0
    assert seen["sentOnce"] == 1
    assert seen["afterWrong"] == ["dec:red:off", "int:", "exc:", "imp:"]
    assert seen["feedback"] == "Not quite. Try again." and seen["shownStill"] == "Where did you put my mitten"
    assert seen["answered"]["sentence"] == MITTEN
    assert seen["answered"]["buttons"] == ["dec:red:off", "int:blue:off", "exc:dim:off", "imp:dim:off"]
    assert "interrogative" in seen["answered"]["body"] and seen["answered"]["feedback"] == "Correct!"
    assert seen["helpAfterEnd"] and seen["done"]


@pytest.mark.skipif(CHROMIUM is None, reason="needs Chromium to lay out the page")
def test_help_covers_the_quiz_keeps_the_timer_running_and_stays_open_through_a_timeout(tmp_path):
    quiz, question = _first(tmp_path)
    answer = {"text": MITTEN, "type": "interrogative", "chosen": []}
    replies = {
        "visit": [{**_progress(), "finished": False}],
        "question": [{**question, "left_ms": 2500}],
        "answer": [_ended("timeout", 0, answer)],
    }
    script = """
addEventListener("load", async () => {
  await wait(50);
  const seen = { startHelp: !$("help-button").hidden };
  $("help-button").click();
  seen.startOpen = !$("help").hidden;
  seen.startCovered = $("help").contains(document.elementFromPoint($("start-button").getBoundingClientRect().x + 2, $("start-button").getBoundingClientRect().y + 2));
  key("Escape");
  seen.escape = $("help").hidden;
  $("start-button").click();
  await wait(50);
  seen.askHelp = !$("help-button").hidden;
  $("help-button").click();
  seen.open = !$("help").hidden;
  seen.buttonGone = $("help-button").hidden;
  const spot = $("sentence").getBoundingClientRect();
  seen.covered = $("help").contains(document.elementFromPoint(spot.x + 2, spot.y + 2));
  seen.inert = $("ask").inert;
  seen.back = $("help-back").getBoundingClientRect().bottom <= innerHeight && $("help-back").textContent;
  seen.headings = [...document.querySelectorAll("#help h1, #help h2")].map((e) => e.textContent);
  seen.giveUpAbove = document.elementFromPoint($("give-up").getBoundingClientRect().x + 2, $("give-up").getBoundingClientRect().y + 2) === $("give-up");
  key("Enter");
  key("Enter", $("help-back"));
  seen.enterKept = !$("help").hidden && !log.some((entry) => entry.startsWith("answer"));
  await wait(3500);
  seen.afterTimeout = { help: !$("help").hidden, answers: log.filter((e) => e.startsWith("answer")).length, bar: $("bar").style.width };
  seen.waitingNext = $("next").disabled;
  $("help-back").click();
  seen.closed = $("help").hidden;
  seen.answer = { sentence: $("sentence").textContent, buttons: state(), feedback: $("feedback").textContent };
  seen.nextHeld = $("next").disabled;
  await wait(3500);
  seen.nextReady = !$("next").disabled;
  $("out").textContent = JSON.stringify(seen);
});
"""
    seen = _browse(tmp_path, quiz, replies, script, budget=15000)
    assert seen["startHelp"] and seen["startOpen"] and seen["startCovered"] and seen["escape"]
    assert seen["askHelp"] and seen["open"] and seen["buttonGone"] and seen["covered"] and seen["inert"]
    assert seen["back"] == "Back to the quiz"
    assert seen["headings"] == ["Sentence types help", "Declarative", "Interrogative", "Exclamatory", "Imperative", "Tips"]
    assert seen["giveUpAbove"] and seen["enterKept"]
    # The bar emptied and the timeout was recorded while help stayed open.
    assert seen["afterTimeout"] == {"help": True, "answers": 1, "bar": "0%"}
    assert seen["closed"] and seen["answer"]["sentence"] == MITTEN
    assert seen["answer"]["buttons"][1] == "int:blue:off" and seen["answer"]["feedback"] == "Time ran out. Here is the answer."
    # The answer was not seen until help closed, so Next Question waits its 3 seconds from then.
    assert seen["waitingNext"] and seen["nextHeld"] and seen["nextReady"]
