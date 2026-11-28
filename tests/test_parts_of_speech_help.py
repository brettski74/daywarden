"""S049.1: parts of speech help, which ends the open sentence, and its four lessons with Try it."""

import html
import json
import re
import subprocess
import sys
from datetime import timedelta
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests"))

from test_parts_of_speech_quiz import (  # noqa: E402
    CHROMIUM,
    FOX_RIGHT,
    START,
    Quiz,
    _fox_first,
    _harness,
    _posts,
    _snaps,
    _ten,
    needs_node,
)

from policy.attempt_figures import figures  # noqa: E402
from policy.parts_of_speech_help import lesson_part, task_lessons  # noqa: E402
from policy.review import attempt_report  # noqa: E402
from policy.tasks import ABANDONED  # noqa: E402

HELP_IDS = ["help-button", "help-confirm", "help-confirm-text", "help", "help-back", "submit", "timer", "progress"]


def _config(page: str) -> dict:
    return json.loads(re.search(r'<script type="application/json" id="quiz-config">(.*?)</script>', page, re.S).group(1))


# Which tasks have help, and its lessons


@pytest.mark.parametrize(
    ("name", "part"),
    [("noun", "noun"), ("Nouns", "noun"), ("ADVERB", "adverb"), ("verbs ", "verb"), ("naming word", None), ("pronoun", None)],
)
def test_a_lesson_part_ignores_case_and_a_trailing_s(name, part):
    assert lesson_part(name) == part


def test_the_lessons_are_in_the_fixed_order_whatever_the_rows_order():
    assert task_lessons(["Adverbs", "naming word", "noun", "NOUNS"]) == ("noun", "adverb")


def test_a_task_shows_the_lessons_of_the_rows_its_pools_sentences_have(tmp_path):
    page = Quiz(tmp_path).open(START).body
    assert [item["part"] for item in _config(page)["lessons"]] == ["noun", "verb", "adjective"]
    assert 'id="help-button"' in page
    assert re.findall(r'class="lesson-button big"[^>]*>([^<]+)<', page) == ["Nouns", "Verbs", "Adjectives"]


def test_a_task_whose_rows_hold_no_lesson_part_has_no_help(tmp_path):
    body = {"sentences": [{"sentence": "The cat sat.", "parts": {"naming word": ["cat"], "doing word": ["sat"]}}]}
    page = Quiz(tmp_path, body).open(START).body
    assert _config(page)["lessons"] == []
    assert 'id="help-button"' not in page and 'id="help"' not in page


def test_a_parts_of_speech_filter_decides_the_lessons(tmp_path):
    body = {**_ten(), "parts_of_speech": ["Adverbs", "naming word"]}
    page = Quiz(tmp_path, body).open(START).body
    assert [item["part"] for item in _config(page)["lessons"]] == ["adverb"]


def test_try_it_marks_each_word_as_a_target_a_trap_or_neither(tmp_path):
    lessons = {item["part"]: item for item in _config(Quiz(tmp_path).open(START).body)["lessons"]}
    first = lessons["noun"]["sentences"][0]
    words = [piece["text"] for piece in first["pieces"] if "word" in piece]
    kinds = {words[number]: None if marked is None else marked["kind"] for number, marked in enumerate(first["words"])}
    assert kinds == {
        "Grandma": "target", "knitted": "trap", "a": None, "red": "trap", "scarf": "target", "for": None, "Leo": "target",
    }
    assert [len(sentence["words"]) for sentence in lessons["noun"]["sentences"]] == [7, 9, 8, 8, 9]
    assert "<em>the</em>" in lessons["noun"]["general"]


# Ending the sentence for help


def test_help_ends_the_sentence_with_no_points_and_keeps_the_tries_already_sent(tmp_path):
    quiz, question = _fox_first(tmp_path)
    assert question["help_ends"] is False
    quiz.answer(START + timedelta(seconds=5), question["id"], {"noun": [3], "verb": [4, 8]})
    status, closed = quiz.post(START + timedelta(seconds=9), "help", {"id": question["id"]})
    assert status == 200
    assert (closed["outcome"], closed["finished"], closed["points"], closed["number"]) == ("help", False, 0, 1)
    assert "sound" not in closed
    stored = quiz.detail()["questions"][0]
    assert (stored["outcome"], stored["points"], stored["correct_try"], stored["closed_ms"]) == ("help", 0, None, 9_000)
    assert [each["placements"] for each in stored["tries"]] == [{"noun": [3], "verb": [4, 8]}]


def test_a_reload_after_help_reopens_it_and_the_next_sentence_waits_for_back_to_the_quiz(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.post(START + timedelta(seconds=3), "help", {"id": question["id"]})
    later = START + timedelta(minutes=10)
    quiz._respond(later, "GET")
    status, visit = quiz.post(later, "visit", {})
    assert (status, visit["help"], visit["number"]) == (200, ["noun", "verb", "adjective"], 1)
    assert len(quiz.detail()["questions"]) == 1
    following = quiz.ask(later)
    assert quiz.text(following) != quiz.text(question)
    assert following["left_ms"] == following["allowed_ms"]
    _status, again = quiz.post(later, "visit", {})
    assert again["help"] is None


def test_a_sentence_closed_for_help_is_not_asked_again_and_counts_toward_the_maximum(tmp_path):
    quiz = Quiz(tmp_path, _ten(1, maximum=3))
    quiz.open(START)
    seen = []
    for number in range(2):
        question = quiz.ask(START)
        seen.append(quiz.text(question))
        assert question["help_ends"] is False
        _status, closed = quiz.post(START, "help", {"id": question["id"]})
        assert closed["number"] == number + 1
    last = quiz.ask(START)
    assert quiz.text(last) not in seen
    assert last["help_ends"] is True
    _status, closed = quiz.post(START, "help", {"id": last["id"]})
    assert (closed["finished"], closed["result"]) == (True, "failure")
    assert quiz.attempt().outcome == "failure"


def test_help_on_the_last_sentence_after_a_pass_mark_is_reached_passes(tmp_path):
    quiz = Quiz(tmp_path, _ten(1, minimum=2, maximum=3))
    quiz.open(START)
    first = quiz.ask(START)
    quiz.answer(START, first["id"], {"noun": [1]})
    second = quiz.ask(START)
    assert second["help_ends"] is True
    _status, closed = quiz.post(START, "help", {"id": second["id"]})
    assert (closed["finished"], closed["result"]) == (True, "pass")


def test_help_after_the_deadline_is_a_timeout_but_help_still_opens(tmp_path):
    quiz, question = _fox_first(tmp_path)
    late = START + timedelta(seconds=46)
    _status, closed = quiz.post(late, "help", {"id": question["id"]})
    assert closed["outcome"] == "timeout"
    _status, visit = quiz.post(late, "visit", {})
    assert visit["help"] == ["noun", "verb", "adjective"]


def test_help_for_a_sentence_that_is_not_open_reloads_the_page(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.answer(START, question["id"], FOX_RIGHT)
    status, reply = quiz.post(START, "help", {"id": question["id"]})
    assert (status, reply) == (409, {"reload": True})


def test_an_hour_on_the_help_page_starts_a_new_run_at_no_points(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.answer(START + timedelta(seconds=2), question["id"], {"noun": [3]})
    quiz.post(START + timedelta(seconds=3), "help", {"id": question["id"]})
    back = START + timedelta(hours=1, seconds=4)
    following = quiz.ask(back)
    assert (following["points"], following["number"]) == (0, 0)
    assert len(quiz.detail()["runs"]) == 2


def test_giving_up_on_the_help_page_is_an_abandonment_and_leaves_help(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.post(START + timedelta(seconds=3), "help", {"id": question["id"]})
    quiz.give_up(START + timedelta(seconds=10))
    assert quiz.attempt().outcome == ABANDONED
    assert "help" not in quiz.attempt().detail["runs"][-1]


# What the parent sees


def test_the_attempt_page_shows_a_sentence_closed_for_help_with_its_tries(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.answer(START + timedelta(seconds=5), question["id"], {"noun": [3], "verb": [4, 8]})
    quiz.post(START + timedelta(seconds=9), "help", {"id": question["id"]})
    second = quiz.ask(START + timedelta(seconds=20))
    quiz.post(START + timedelta(seconds=26), "help", {"id": second["id"]})
    report = attempt_report(quiz.store, str(quiz.attempt().id), now=START + timedelta(seconds=30))
    sentences = report["parts_of_speech"]["last"]["sentences"]
    assert [(each["outcome"], each["outcome_label"], each["points"], each["no_try"]) for each in sentences] == [
        ("help", "Closed for help", 0, False),
        ("help", "Closed for help", 0, True),
    ]
    assert [each["taken_ms"] for each in sentences] == [9_000, 6_000]
    assert len(sentences[0]["tries"]) == 1


def test_a_sentence_closed_for_help_counts_as_a_question_scored_nothing_in_the_figures(tmp_path):
    quiz, question = _fox_first(tmp_path)
    quiz.post(START + timedelta(seconds=4), "help", {"id": question["id"]})
    found = figures("parts_of_speech", quiz.detail())
    assert (found.questions, found.points, found.wrong, found.timeouts, found.time_ms) == (1, 0, 1, 0, 4_000)


# The page script, on a fake clock


def _page(tmp_path, body=None):
    quiz, question = _fox_first(tmp_path) if body is None else (Quiz(tmp_path, body), None)
    page = quiz.open(START).body
    _status, visit = quiz.post(START, "visit", {})
    return quiz, question, page, visit


def _closed(*, finished=False, result=None) -> dict:
    return {
        "outcome": "help", "points": 0, "required": 2, "number": 1, "minimum": 2, "maximum": 2, "total": 2,
        "finished": finished, "result": result, "next": None, "practice": None, "back": None,
    }


@needs_node
def test_help_on_the_start_screen_opens_at_once_and_back_returns_to_it(tmp_path):
    _quiz, _question, page, visit = _page(tmp_path)
    steps = [
        {"snap": HELP_IDS, "label": "start"},
        {"click": "help-button"},
        {"snap": HELP_IDS, "label": "open"},
        {"click": "help-back"},
        {"snap": HELP_IDS + ["start-button"], "label": "back"},
    ]
    events = _harness(page, {"visit": [visit]}, steps=steps)
    snaps = _snaps(events)
    assert snaps["start"]["help-button"]["hidden"] is False
    assert (snaps["open"]["help"]["hidden"], snaps["open"]["help-back"]["focused"], snaps["open"]["help-button"]["hidden"]) == (False, True, True)
    assert (snaps["back"]["help"]["hidden"], snaps["back"]["start-button"]["focused"]) == (True, True)
    assert [post["what"] for post in _posts(events)] == ["visit"]


@needs_node
def test_help_on_the_question_screen_asks_first_and_keep_going_leaves_the_sentence(tmp_path):
    _quiz, question, page, visit = _page(tmp_path)
    steps = [
        {"click": "start-button"},
        {"click": "help-button"},
        {"snap": HELP_IDS, "label": "asked"},
        {"key": ["help-stay", "Enter"]},
        {"click": "help-stay"},
        {"snap": HELP_IDS, "label": "kept"},
        {"click": "help-button"},
        {"key": ["help-stay", "Escape"]},
        {"snap": HELP_IDS, "label": "escaped"},
        {"click": "help-button"},
        {"wait": 45_000},
        {"snap": HELP_IDS, "label": "timed out"},
    ]
    events = _harness(page, {"visit": [visit], "question": [question], "answer": []}, steps=steps)
    snaps = _snaps(events)
    asked = snaps["asked"]
    assert (asked["help-confirm"]["hidden"], asked["help"]["hidden"], asked["timer"]["hidden"]) == (False, True, False)
    assert asked["help-confirm-text"]["text"] == "Opening help ends this sentence with 0 points. Your sorted words won't be checked."
    assert asked["submit"]["disabled"] is True
    assert snaps["kept"]["help-confirm"]["hidden"] is True and snaps["kept"]["help"]["hidden"] is True
    assert snaps["escaped"]["help-confirm"]["hidden"] is True
    assert snaps["timed out"]["help-confirm"]["hidden"] is True
    assert [(post["at"], post["what"]) for post in _posts(events)] == [(0, "visit"), (0, "question"), (45_000, "answer")]


@needs_node
def test_open_help_ends_the_sentence_and_back_to_the_quiz_asks_the_next(tmp_path):
    _quiz, question, page, visit = _page(tmp_path)
    steps = [
        {"click": "start-button"},
        {"wait": 5_000},
        {"click": "help-button"},
        {"click": "help-open"},
        {"snap": HELP_IDS, "label": "help"},
        {"wait": 60_000},
        {"key": ["help-back", "Enter"]},
        {"snap": HELP_IDS, "label": "still"},
        {"key": ["help-back", "Escape"]},
    ]
    events = _harness(page, {"visit": [visit], "question": [question, question], "help": [_closed()]}, steps=steps, bodies=True)
    snaps = _snaps(events)
    assert (snaps["help"]["help"]["hidden"], snaps["help"]["timer"]["hidden"], snaps["help"]["help-back"]["focused"]) == (False, True, True)
    assert snaps["help"]["progress"]["text"] == "0 / 2 points · 2 to pass · Question 2 of 2"
    assert snaps["still"]["help"]["hidden"] is False
    posts = [(post["at"], post["what"], post.get("body")) for post in _posts(events)]
    assert posts[2] == (5_000, "help", {"id": question["id"]})
    assert posts[3][:2] == (65_000, "question")
    assert [event for event in events if event["kind"] == "play"] == []


@needs_node
def test_when_help_ends_the_quiz_it_says_so_and_back_shows_the_end_screen(tmp_path):
    _quiz, question, page, visit = _page(tmp_path)
    question = {**question, "help_ends": True}
    steps = [
        {"click": "start-button"},
        {"click": "help-button"},
        {"snap": HELP_IDS, "label": "asked"},
        {"click": "help-open"},
        {"click": "help-back"},
        {"snap": HELP_IDS + ["failed", "failed-points"], "label": "end"},
    ]
    replies = {"visit": [visit], "question": [question], "help": [_closed(finished=True, result="failure")]}
    events = _harness(page, replies, steps=steps)
    snaps = _snaps(events)
    assert snaps["asked"]["help-confirm-text"]["text"] == "Opening help ends this quiz. Your sorted words won't be checked."
    assert (snaps["end"]["help"]["hidden"], snaps["end"]["help-button"]["hidden"]) == (True, True)
    assert snaps["end"]["failed-points"]["text"] == "0 / 2 points. You needed 2 to pass."
    assert [post["what"] for post in _posts(events)] == ["visit", "question", "help"]


@needs_node
def test_a_page_loaded_after_help_opens_help_and_back_asks_the_next_sentence(tmp_path):
    quiz, question, _page_body, _visit = _page(tmp_path)
    quiz.post(START, "help", {"id": question["id"]})
    page = quiz.open(START).body
    _status, visit = quiz.post(START, "visit", {})
    steps = [{"snap": HELP_IDS, "label": "loaded"}, {"click": "help-back"}]
    events = _harness(page, {"visit": [visit], "question": []}, steps=steps)
    assert _snaps(events)["loaded"]["help"]["hidden"] is False
    assert [post["what"] for post in _posts(events)] == ["visit", "question"]


@needs_node
def test_help_on_the_answer_screen_holds_next_question_until_back(tmp_path):
    _quiz, question, page, visit = _page(tmp_path)
    timeout = {
        "outcome": "timeout", "try": 1, "wrong": None, "missed": None, "wrong_words": None, "missed_words": None,
        "answer": [{"part": None, "placed": None, "had": None}] * 9, "scored": 0, "points": 0, "required": 2, "number": 1,
        "minimum": 2, "maximum": 2, "total": 2, "finished": False, "result": None, "next": None, "sound": None,
    }
    steps = [
        {"click": "start-button"},
        {"wait": 45_100},
        {"click": "help-button"},
        {"snap": HELP_IDS, "label": "open"},
        {"wait": 30_000},
        {"click": "help-back"},
        {"wait": 14_000},
        {"snap": ["next"], "label": "back"},
        {"wait": 2_000},
    ]
    events = _harness(page, {"visit": [visit], "question": [question], "answer": [timeout]}, steps=steps)
    assert _snaps(events)["open"]["help"]["hidden"] is False
    assert _snaps(events)["back"]["next"]["hidden"] is False
    questions = [post["at"] for post in _posts(events) if post["what"] == "question"]
    assert questions == [0, 75_100 + 15_000]


# In a real browser


_BROWSER = """\
<script>
const replies = REPLIES;
const log = [];
window.fetch = async (url) => {
  const what = new URL(url, location.href).searchParams.get("do");
  log.push(what);
  const reply = replies[what].shift();
  return { redirected: false, status: 200, ok: true, headers: { get: () => "application/json" }, json: async () => reply };
};
const wait = (ms) => new Promise((done) => setTimeout(done, ms));
const $ = (id) => document.getElementById(id);
const order = () => [...document.querySelectorAll("#lessons .lesson-button")].map((b) => b.textContent);
const open = () => [...document.querySelectorAll("#lessons .lesson-button")].filter((b) => b.getAttribute("aria-expanded") === "true").map((b) => b.textContent);
const settled = (element) => new Promise((done) => {
  const ended = (event) => {
    if (event.target !== element) return;
    element.removeEventListener("transitionend", ended);
    done("ended");
  };
  element.addEventListener("transitionend", ended);
  setTimeout(() => done("late"), 3000);
});
const word = (box, text) => [...box.querySelectorAll(".try-word")].find((w) => w.textContent === text);
addEventListener("load", async () => {
  await wait(50);
  const seen = { log };
  const box = $("help").getBoundingClientRect();
  $("help-button").click();
  seen.startOrder = order();
  seen.noneOpen = open().length === 0;
  const panel = $("lesson-noun");
  const shut = panel.getBoundingClientRect().height;
  const grown = settled(panel);
  $("lesson-button-noun").click();
  await grown;
  seen.grows = shut < 2 && panel.getBoundingClientRect().height > 100;
  seen.easing = getComputedStyle(panel).transitionTimingFunction;
  seen.open = open();
  seen.scrolls = $("help-body").scrollHeight > $("help-body").clientHeight;
  seen.backVisible = $("help-back").getBoundingClientRect().bottom <= innerHeight;
  seen.duration = getComputedStyle(panel).transitionDuration;
  seen.kinds = [...panel.querySelectorAll(".kinds li")].length;
  seen.blueKinds = [...panel.querySelectorAll(".kinds .blue")].slice(0, 3).map((e) => e.textContent);
  seen.pair = panel.querySelector(".pairs li").textContent;
  const tryIt = panel.querySelector(".try-it");
  seen.ask = tryIt.querySelector(".try-ask").textContent + " / " + tryIt.querySelector(".try-count").textContent;
  word(tryIt, "Grandma").click();
  word(tryIt, "red").click();
  word(tryIt, "for").click();
  word(tryIt, "for").click();
  seen.marks = ["Grandma", "red", "for"].map((t) => word(tryIt, t).className);
  seen.reasons = [...tryIt.querySelectorAll(".try-reasons li")].map((e) => e.textContent);
  word(tryIt, "scarf").click();
  word(tryIt, "Leo").click();
  seen.found = tryIt.querySelector(".try-done").textContent;
  seen.nextShown = !tryIt.querySelector(".try-next").hidden && tryIt.querySelector(".try-show").hidden;
  tryIt.querySelector(".try-next").click();
  word(tryIt, "team").click();
  tryIt.querySelector(".try-show").click();
  seen.missed = [...tryIt.querySelectorAll(".try-word.missed")].map((e) => e.textContent);
  word(tryIt, "game").click();
  seen.afterShow = word(tryIt, "game").classList.contains("green");
  for (let n = 0; n < 3; n++) {
    tryIt.querySelector(".try-next").click();
    tryIt.querySelector(".try-show").click();
  }
  seen.total = tryIt.querySelector(".try-done").textContent;
  seen.again = !tryIt.querySelector(".try-again").hidden;
  tryIt.querySelector(".try-again").click();
  seen.restart = tryIt.querySelector(".try-count").textContent + " / " + tryIt.querySelectorAll(".marked").length;
  // Headless Chromium on virtual time never collapses a 1fr to 0fr transition, so the closed size is measured without one.
  document.documentElement.style.setProperty("--expand-duration", "0ms");
  $("lesson-button-verb").click();
  await wait(50);
  seen.switched = open();
  seen.nounShut = panel.getBoundingClientRect().height < 2;
  seen.inert = panel.inert;
  $("lesson-button-verb").click();
  await wait(50);
  seen.allShut = open().length === 0;
  seen.giveUpVisible = document.elementFromPoint($("give-up").getBoundingClientRect().x + 3, $("give-up").getBoundingClientRect().y + 3) === $("give-up");
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Escape" }));
  seen.escaped = $("help").hidden;
  $("start-button").click();
  await wait(50);
  const first = document.querySelector("#sentence .word");
  $("help-button").click();
  $("help-open").click();
  await wait(50);
  seen.questionOrder = order();
  const at = first.getBoundingClientRect();
  seen.covered = $("help").contains(document.elementFromPoint(at.x + 2, at.y + 2));
  seen.tabs = [];
  for (let n = 0; n < 6; n++) {
    document.activeElement.dispatchEvent(new KeyboardEvent("keydown", { key: "Tab", bubbles: true }));
    seen.tabs.push(document.activeElement.id || document.activeElement.className);
  }
  document.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter" }));
  seen.noAnswer = !log.includes("answer");
  $("out").textContent = JSON.stringify(seen);
});
</script>
"""


@pytest.mark.skipif(CHROMIUM is None, reason="needs Chromium to lay out the page")
def test_the_help_page_lessons_animate_and_try_it_marks_clicks_in_a_real_browser(tmp_path):
    body = {
        "timeout": "45s",
        "sentences": [{"sentence": "Dry the dishes with a dry towel.", "parts": {"verb": ["dry[1]"], "Adverbs": [], "noun": ["dishes", "towel"]}}],
    }
    quiz = Quiz(tmp_path, body)
    page_body = quiz.open(START).body
    _status, visit = quiz.post(START, "visit", {})
    question = quiz.ask(START)
    closed = {**_closed(), "required": 1, "minimum": 1, "maximum": 1, "total": 1}
    script = _BROWSER.replace("REPLIES", json.dumps({"visit": [visit], "question": [question], "help": [closed]}))
    page = tmp_path / "help.html"
    page.write_text(page_body.replace("<head>", "<head>" + script).replace("</body>", '<pre id="out"></pre></body>'), encoding="utf-8")
    run = subprocess.run(
        [CHROMIUM, "--headless", "--disable-gpu", f"--user-data-dir={tmp_path / 'chromium'}", "--window-size=1280,800",
         "--virtual-time-budget=10000", "--dump-dom", page.as_uri()],
        capture_output=True,
        text=True,
        check=True,
        timeout=60,
    )
    seen = json.loads(html.unescape(re.search(r'<pre id="out">(.*?)</pre>', run.stdout, re.S).group(1)))
    assert seen["startOrder"] == ["Nouns", "Verbs", "Adverbs"] and seen["noneOpen"]
    assert seen["grows"] and seen["open"] == ["Nouns"] and seen["duration"] == "0.5s"
    assert seen["easing"] == "cubic-bezier(0.37, 0, 0.63, 1)"
    assert seen["kinds"] == 8 and seen["blueKinds"] == ["girl", "teacher", "grandma"]
    assert seen["pair"] == "We play hockey. (verb)We watched a play. (noun)"
    assert seen["ask"] == "Click all the nouns / Sentence 1 of 5"
    assert ["green" in seen["marks"][0], "red" in seen["marks"][1], "red" in seen["marks"][2]] == [True, True, True]
    assert seen["reasons"] == [
        "✓ Grandma: The name of a person.",
        "✗ red: It describes the scarf, so it is an adjective.",
        "✗ for: Not a noun here. Try a test: can you put the or a in front of it?",
    ]
    assert seen["found"] == "You found all 3 nouns!" and seen["nextShown"]
    assert seen["missed"] == ["game", "Toronto", "Saturday"] and not seen["afterShow"]
    assert seen["total"] == "You found 4 of 16 nouns." and seen["again"]
    assert seen["restart"] == "Sentence 1 of 5 / 0"
    assert seen["switched"] == ["Verbs"] and seen["nounShut"] and seen["inert"]
    assert seen["allShut"] and seen["scrolls"] and seen["backVisible"] and seen["giveUpVisible"]
    assert seen["escaped"]
    assert seen["questionOrder"] == ["Verbs", "Adverbs", "Nouns"]
    assert seen["covered"] and seen["noAnswer"]
    assert "start-button" not in seen["tabs"] and "submit" not in seen["tabs"]
    assert set(seen["tabs"]) <= {"give-up", "help-back", "lesson-button-verb", "lesson-button-adverb", "lesson-button-noun"}
    assert seen["log"] == ["visit", "question", "help"]
