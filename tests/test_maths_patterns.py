"""S050.8: the maths pattern summary, from hand-built attempts and from attempts the real quiz stored."""

import sys
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import test_maths_quiz as equations  # noqa: E402

from policy.review import maths_patterns_report  # noqa: E402
from policy.tasks import AttemptStore, TaskKey  # noqa: E402

NOW = datetime(2026, 11, 17, 18, 0)
CLIENTS = ("younger", "older")
EQUATIONS = TaskKey("equations", "linear")
EXPONENTS = TaskKey("exponents", "powers")
WORDS = TaskKey("word_problems", "coins")


def _try(verdict, ms=5000):
    return {"answers": ["1"], "verdict": verdict, "hint": "", "expired": False, "received_ms": ms}


def _ask(pattern, outcome, *verdicts, ms=5000, run=1, text=None):
    tries = [_try(each, ms * (index + 1)) for index, each in enumerate(verdicts)]
    question = {
        "run": run,
        "pattern": pattern,
        "latex": f"x + 1 = {pattern}",
        "outcome": outcome,
        "tries": tries,
        "points": 1 if outcome == "correct" else 0,
        "correct_try": len(tries) if outcome == "correct" else None,
    }
    if text is not None:
        question.update(kind="word", text=text, latex=text)
    return question


def _plant(store, key, days_ago, *questions, outcome="pass", client="younger", **extra):
    started = NOW - timedelta(days=days_ago)
    detail = {"settings": {}, "runs": [{"run": 1}], "questions": list(questions)}
    return store.record(client, key, outcome, started + timedelta(minutes=5), started_at=started, detail=detail, **extra)


def _report(store, kind="equations", query=""):
    pairs = [("client", "younger")] + [tuple(pair.split("=", 1)) for pair in query.split("&") if pair]
    return maths_patterns_report(store, CLIENTS, kind, now=NOW, pairs=pairs)


def _rows(report):
    return {row["key"]: row for row in report["patterns"]["rows"]}


def test_each_pattern_counts_first_try_later_form_tries_misses_and_the_median_of_right_answers():
    with AttemptStore(":memory:") as store:
        _plant(
            store,
            EQUATIONS,
            2,
            _ask("brackets", "correct", "right", ms=2000),
            _ask("brackets", "correct", "wrong", "right", ms=4000),
            _ask("brackets", "correct", "form", "form", "right", ms=6000),
            _ask("brackets", "incorrect", "wrong", "wrong", "wrong"),
            _ask("brackets", "timeout", "form"),
            _ask("one_step_add", "correct", "right"),
        )
        rows = _rows(_report(store))
    brackets = rows["brackets"]
    assert brackets["label"] == "Brackets"
    assert (brackets["asked"], brackets["first"], brackets["later"], brackets["form"], brackets["missed"]) == (5, 1, 2, 3, 2)
    assert brackets["missed_percent"] == 40
    # The time of a right answer is the time of the try that was right: 2000, 8000, and 18000.
    assert brackets["median_ms"] == 8000
    assert rows["one_step_add"]["label"] == "One step add" and rows["one_step_add"]["asked"] == 1


def test_a_row_with_no_right_answer_has_no_median_and_lists_its_questions_newest_first_with_their_attempts():
    with AttemptStore(":memory:") as store:
        older = _plant(store, EQUATIONS, 5, _ask("brackets", "incorrect", "wrong", "wrong", "wrong"))
        newer = _plant(store, EQUATIONS, 1, _ask("brackets", "timeout"), _ask("brackets", "incorrect", "wrong"))
        report = _report(store)
    row = _rows(report)["brackets"]
    assert row["median_ms"] is None
    assert [each["attempt"] for each in row["questions"]] == [newer.id, newer.id, older.id]
    assert [each["number"] for each in row["questions"]] == [2, 1, 1]
    assert [each["outcome_label"] for each in row["questions"]] == ["Wrong", "Timeout", "Wrong"]
    assert report["patterns"]["attempts"][str(older.id)] == {"started": "Thursday 12 November 2026, 18:00", "task": "linear"}


def test_an_exponent_question_counts_once_for_each_rule_it_used():
    with AttemptStore(":memory:") as store:
        _plant(store, EXPONENTS, 1, _ask("product+quotient", "correct", "right"), _ask("product", "incorrect", "wrong", "wrong", "wrong"))
        rows = _rows(_report(store, "exponents"))
    assert set(rows) == {"product", "quotient"}
    assert (rows["product"]["asked"], rows["product"]["first"], rows["product"]["missed"]) == (2, 1, 1)
    assert (rows["quotient"]["asked"], rows["quotient"]["first"]) == (1, 1)


def test_a_word_problem_is_one_row_named_by_its_text():
    with AttemptStore(":memory:") as store:
        _plant(
            store,
            WORDS,
            1,
            _ask("word_problem", "correct", "right", text="Eason has  16 coins."),
            _ask("word_problem", "incorrect", "wrong", "wrong", "wrong", text="Eason has 16 coins."),
            _ask("formula_problem", "correct", "right", text="A sphere."),
        )
        rows = _rows(_report(store, "word_problems"))
    assert set(rows) == {"Eason has 16 coins.", "A sphere."}
    assert rows["Eason has 16 coins."]["asked"] == 2 and rows["A sphere."]["label"] == "A sphere."


def test_every_question_counts_in_expired_runs_and_unfinished_attempts_but_not_one_still_showing():
    with AttemptStore(":memory:") as store:
        detail = {
            "settings": {},
            "runs": [{"run": 1, "expired": "2026-11-16T17:00:00.000"}, {"run": 2}],
            "questions": [_ask("brackets", "incorrect", "wrong", run=1), _ask("brackets", "correct", "right", run=2)],
        }
        store.record("younger", EQUATIONS, "pass", NOW, started_at=NOW - timedelta(days=1), detail=detail)
        open_one = {"run": 1, "pattern": "brackets", "latex": "x", "outcome": None, "tries": []}
        store.begin("younger", EQUATIONS, NOW - timedelta(hours=2), detail={"settings": {}, "runs": [{"run": 1}], "questions": [_ask("brackets", "timeout"), open_one]})
        _plant(store, EQUATIONS, 2, _ask("brackets", "timeout"), outcome="abandoned")
        row = _rows(_report(store))["brackets"]
    assert (row["asked"], row["first"], row["missed"]) == (4, 1, 3)


def test_the_period_filters_type_and_client_choose_the_questions():
    with AttemptStore(":memory:") as store:
        _plant(store, EQUATIONS, 40, _ask("old", "correct", "right"))
        _plant(store, EQUATIONS, 10, _ask("mid", "correct", "right"))
        _plant(store, EQUATIONS, 1, _ask("practice", "correct", "right"), task_set="practice")
        _plant(store, EXPONENTS, 1, _ask("product", "correct", "right"))
        _plant(store, EQUATIONS, 1, _ask("other_child", "correct", "right"), client="older")
        assert set(_rows(_report(store))) == {"mid", "practice"}
        assert set(_rows(_report(store, query="range=past-week"))) == {"practice"}
        assert set(_rows(_report(store, query="set=required&set=potential"))) == {"mid"}
        assert _report(store, query="outcome=failure")["patterns"] is None


def test_the_page_says_why_it_has_nothing_to_show():
    with AttemptStore(":memory:") as store:
        assert _report(store, "powers")["message"] == "powers is not a maths task type."
        assert maths_patterns_report(store, CLIENTS, "equations", now=NOW, pairs=[])["message"] == "Choose a client group."
        assert maths_patterns_report(store, CLIENTS, "equations", now=NOW, pairs=[("client", "cousin")])["patterns"] is None
        assert _report(store)["message"] == "No equations questions for younger in this period."
        assert _report(store, "word_problems")["message"] == "No word problems questions for younger in this period."
        assert _report(store, query="range=custom&from=2026-13-01&to=x")["patterns"] is None


def test_the_summary_reads_what_the_real_equations_quiz_stored(tmp_path):
    quiz, question = equations._first(tmp_path)
    quiz.answer(equations.START, question, quiz.wrong())
    quiz.answer(equations.START + timedelta(seconds=20), question, quiz.not_simplified())
    quiz.answer(equations.START + timedelta(seconds=45), question, quiz.right())
    report = maths_patterns_report(
        quiz.store, CLIENTS, "equations", now=equations.START + timedelta(hours=1), pairs=[("client", "younger")]
    )
    row = _rows(report)["one_step_add"]
    assert (row["asked"], row["first"], row["later"], row["form"], row["missed"]) == (1, 0, 1, 1, 0)
    assert row["median_ms"] == 45000
    assert row["questions"][0]["latex"] and row["questions"][0]["tries"] == 3

