"""The child-facing sentence types page and the requests it makes (S051.1).

The page is the quiz shell from ``policy.quiz_page`` with a sentence shown
without its end mark and four buttons, one for each type. Choosing a button is
a try, sent at once. Its script reports a page load with ``POST ?do=visit``,
asks for each sentence with ``POST ?do=question``, and sends each try with
``POST ?do=answer``. A plain form post to the same URL is "Try a different
task", which ``policy.task_page`` handles.

The requests, the open sentence, the resume, and the ending are the parts of
speech page's, in ``policy.parts_of_speech_page``; this module says what a
question, a try, and an answer look like for sentence types.

The page is never sent the end mark or the type of a sentence before it ends.
The answer carries the full sentence and the type, and comes only with the
reply that ends the sentence.

Help is a page of its own over the quiz, written here. Opening it costs nothing
and the timer keeps running, so it is in the browser only: nothing about it
reaches the server.
"""

from __future__ import annotations

import json
import random
from collections.abc import Mapping
from datetime import datetime

from policy.hierarchy import Policy
from policy.parts_of_speech import WRONG, format_points
from policy.parts_of_speech_page import (
    CORRECT_PAUSE_MS,
    NEXT_GUARD_MS,
    NEXT_WAIT_MS,
    conclude,
    progress,
    questions_label,
)
from policy.quiz import CORRECT, INCORRECT, TIMEOUT, StaleQuestion
from policy.quiz_page import (
    ANSWER,
    QUESTION,
    VISIT,
    Back,
    document,
    end_links,
    json_response,
    note_html,
    reload,
)
from policy.report import PageResponse, _e, _response
from policy.sentence_types import LABEL, NAMES, Session, answer, chosen, shown_text
from policy.sentence_pools import SENTENCE_KINDS
from policy.sounds import SoundSets
from policy.tasks import ABANDONED, Attempt, AttemptStore, Task

__all__ = ["reload", "respond_api", "settle", "show"]

_RNG = random.Random()
_NO_SOUNDS = SoundSets()


def show(
    store: AttemptStore,
    task: Task,
    attempt: Attempt,
    *,
    path: str,
    now: datetime,
    policy: Policy | None = None,
    note: str = "",
    record: bool = False,
    back: Back | None = None,
    line: str = "",
) -> PageResponse:
    """Return the start screen with the progress a visit now would show, as the parts of speech page does."""
    session = Session(attempt.detail, task.document(), _RNG)
    session.visit(now)
    ended = None
    if record:
        verdict = session.verdict()
        if verdict is None:
            store.save(attempt.id, session.detail)
        else:
            ended = conclude(policy, store, attempt, session, verdict, now, back)
    config = {
        "action": path,
        **progress(session),
        "correctPause": CORRECT_PAUSE_MS,
        "nextGuardMs": NEXT_GUARD_MS,
        "nextWaitMs": NEXT_WAIT_MS,
        "ended": ended,
    }
    return _response(200, _document(session, config, note, line))


def settle(task: Task, detail: Mapping, now: datetime) -> tuple[dict, str]:
    """Return the detail with the open sentence closed as a timeout. Giving up is always an abandonment."""
    session = Session(detail, task.document(), _RNG)
    session.settle(now)
    return session.detail, ABANDONED


def respond_api(
    policy: Policy,
    store: AttemptStore,
    task: Task,
    client_group: str,
    *,
    action: str,
    body: bytes,
    now: datetime,
    sounds: SoundSets | None = None,
    rng: random.Random | None = None,
    back: Back | None = None,
) -> PageResponse:
    """Record a page load, issue or bring back a sentence, or judge a try, and answer with JSON."""
    attempt = store.in_progress(client_group, task.key)
    if attempt is None:
        return reload()
    session = Session(attempt.detail, task.document(), rng or _RNG)
    if action in (VISIT, QUESTION):
        session.visit(now)
        verdict = session.verdict()
        if verdict is not None:
            ended = conclude(policy, store, attempt, session, verdict, now, back)
            return json_response(200, {**progress(session), "finished": True, **ended})
        if action == VISIT:
            store.save(attempt.id, session.detail)
            return json_response(200, {**progress(session), "finished": False})
        question = session.issue(now)
        store.save(attempt.id, session.detail)
        return json_response(
            200,
            {
                "id": len(session.questions) - 1,
                "text": shown_text(question),
                "try": len(question["tries"]) + 1,
                "allowed_ms": question["allowed_ms"],
                "left_ms": session.left_ms(question, now),
                "chosen": chosen(question),
                **progress(session),
                "finished": False,
            },
        )
    if action != ANSWER:
        return json_response(404, {"error": "unknown request"})
    try:
        sent = json.loads(body.decode("utf-8") or "{}")
    except (UnicodeDecodeError, json.JSONDecodeError):
        return json_response(400, {"error": "the answer is not JSON"})
    if not isinstance(sent, dict):
        return json_response(400, {"error": "the answer is not a JSON object"})
    number = sent.get("id")
    if isinstance(number, bool) or not isinstance(number, int):
        return json_response(400, {"error": "the answer names no sentence"})
    try:
        judged = session.answer(now, number, sent.get("choice"), expired=sent.get("expired") is True)
    except StaleQuestion:
        store.save(attempt.id, session.detail)
        return reload()
    except ValueError as exc:
        return json_response(400, {"error": str(exc)})
    ended = {"result": None, "next": None, "practice": None, "back": None}
    if judged.verdict is None:
        store.save(attempt.id, session.detail)
    else:
        ended = conclude(policy, store, attempt, session, judged.verdict, now, back)
    sound = CORRECT if judged.outcome == CORRECT else "timeout" if judged.outcome == "timeout" else "incorrect"
    return json_response(
        200,
        {
            "outcome": judged.outcome,
            "try": judged.attempt,
            "answer": answer(judged.question) if judged.outcome in (CORRECT, INCORRECT, TIMEOUT) else None,
            "scored": judged.question["points"],
            **progress(session),
            "finished": judged.verdict is not None,
            **ended,
            "sound": (sounds or _NO_SOUNDS).choose(sound),
        },
    )


def _document(session: Session, config: Mapping, note: str, line: str) -> str:
    now = progress(session)
    points = f"{format_points(now['points'])} / {now['required']} points"
    upcoming = questions_label(now["number"], now["minimum"], now["maximum"])
    buttons = "\n".join(
        f'<button type="button" class="type-button" data-type="{kind}" tabindex="-1">{_e(NAMES[kind])}</button>'
        for kind in SENTENCE_KINDS
    )
    return document(
        title=LABEL,
        config={**config, "types": list(SENTENCE_KINDS)},
        header='<span id="progress" hidden></span>\n<span></span>',
        start=(
            f"<h1>{_e(LABEL)}</h1>\n"
            f'{note_html(note)}<p id="start-points">{_e(points)}</p>\n'
            f'<p id="start-required" class="minor">{_e(str(now["required"]))} points to pass</p>\n'
            f'<p id="start-number" class="minor">{_e(upcoming)}</p>\n'
            '<button type="button" id="start-button" class="big" autofocus>Start</button>'
        ),
        ask=(
            '<h1 class="title">What type of sentence is this?</h1>\n'
            '<p id="sentence" class="sentence"></p>\n'
            f'<div id="types" class="types">\n{buttons}\n</div>\n'
            '<div id="feedback" aria-live="polite"></div>\n'
            '<button type="button" id="next" class="big" disabled hidden>Next Question</button>'
        ),
        ends=_help_html()
        + (
            '<section id="failed" class="screen end" hidden>\n'
            "<h1>The sentences are finished</h1>\n"
            '<p id="failed-points"></p>\n'
            f"{end_links()}\n"
            "</section>\n"
        ),
        style=_STYLE,
        script=_MODEL + _SCRIPT,
        line=line,
    )


# What the help page says about each type: its meaning, its examples, and its end mark rule. ``*word*`` is shown in italics.
_HELP = {
    "declarative": (
        "A declarative sentence tells something. It shares a fact or an idea.",
        ("The bus is late today.", "My cat sleeps in the sun.", "We went skating on Saturday."),
        "It ends with a period (.)",
    ),
    "interrogative": (
        "An interrogative sentence asks a question. It often starts with who, what, where, when, why, or how, "
        "or with a word like is, can, or do.",
        ("Where is my mitten?", "Can you help me?", "Do you like pancakes?"),
        "It ends with a question mark (?)",
    ),
    "exclamatory": (
        "An exclamatory sentence shows a strong feeling, like surprise, joy, or fear. It often starts with What or How, "
        "or a word like Wow or Oh no.",
        ("What a huge snowman that is!", "How fast you skated!", "Wow, we won the game!"),
        "It ends with an exclamation mark (!)",
    ),
    "imperative": (
        "An imperative sentence tells someone to do something. It gives a command or asks for something. "
        "It talks to *you* without saying ‘you’.",
        ("Please close the door.", "Put on your boots.", "Watch out for the puck!"),
        "It ends with a period (.), or with an exclamation mark (!) when it is said strongly.",
    ),
}
_TIPS = (
    "A strong command like ‘Stop that!’ is still imperative, because it tells someone to do something.",
    "In this quiz the end mark is hidden, so look at what the words do.",
)


def _text(text: str) -> str:
    """Escape ``text``, showing each ``*word*`` in italics."""
    parts = _e(text).split("*")
    return "".join(f"<em>{piece}</em>" if number % 2 else piece for number, piece in enumerate(parts))


def _help_html() -> str:
    """Return the Help button and the help page."""
    kinds = []
    for kind in SENTENCE_KINDS:
        meaning, examples, mark = _HELP[kind]
        lines = "\n".join(f'<li class="example">{_e(example)}</li>' for example in examples)
        kinds.append(
            f'<section class="kind" id="help-{kind}">\n<h2>{_e(NAMES[kind])}</h2>\n<p class="meaning">{_text(meaning)}</p>\n'
            f'<ul class="examples">\n{lines}\n</ul>\n<p class="mark">{_e(mark)}</p>\n</section>'
        )
    tips = "\n".join(f"<li>{_text(tip)}</li>" for tip in _TIPS)
    return (
        '<button type="button" id="help-button" class="practice" hidden>Help</button>\n'
        '<div id="help" role="dialog" aria-label="Sentence types help" hidden>\n'
        '<div id="help-body">\n<h1>Sentence types help</h1>\n'
        + "\n".join(kinds)
        + f'\n<section id="help-tips">\n<h2>Tips</h2>\n<ul class="tips">\n{tips}\n</ul>\n</section>\n</div>\n'
        '<div id="help-footer"><button type="button" id="help-back" class="big">Back to the quiz</button></div>\n'
        "</div>\n"
    )


_STYLE = """\
header { position: relative; z-index: 7; }
#confirm { z-index: 8; }
#help { position: fixed; top: 3.2rem; left: 0; right: 0; bottom: 2rem; z-index: 5; background: var(--page-bg); display: flex;
  flex-direction: column; text-align: left; }
#help-body { flex: 1; overflow-y: auto; padding: 1rem 1.5rem 2rem; }
#help-body > * { max-width: 60rem; margin-left: auto; margin-right: auto; }
#help-body h1 { font-size: 2.4rem; margin: 0 auto 1.2rem; }
#help-body h2 { font-size: 2rem; margin: 1.6rem 0 0.4rem; }
#help .meaning { font-size: 1.7rem; margin: 0.4rem 0; line-height: 1.4; }
#help .examples, #help .tips { margin: 0.4rem 0; padding-left: 1.6rem; font-size: 1.7rem; line-height: 1.5; }
#help .example { color: var(--entry); }
#help .mark { font-size: 1.7rem; margin: 0.4rem 0 0; font-weight: bold; }
#help-footer { padding: 0.6rem; text-align: center; border-top: 1px solid var(--control-border); }
#help-button { z-index: 6; }
.minor { font-size: 1.4rem !important; color: var(--muted); }
#ask { width: min(100%, 72rem); display: flex; flex-direction: column; align-items: center; }
#ask .title { font-size: 2.2rem; margin: 0 0 1.2rem; }
.sentence { font-size: 3rem; line-height: 1.5; margin: 0 0 1.5rem; overflow-wrap: anywhere; max-width: 100%; color: var(--strong-text); }
.types { display: flex; flex-wrap: wrap; justify-content: center; gap: 1rem; }
.type-button { font-size: 2.2rem; padding: 0.5em 1em; min-width: 12rem; border: 3px solid var(--accent); border-radius: 10px;
  background: var(--surface); color: var(--accent-strong); cursor: pointer; }
.type-button:not(:disabled):hover { background: var(--highlight); }
.type-button:disabled { cursor: default; }
.type-button.blue { background: var(--accent); border-color: var(--accent); color: var(--on-accent); }
.type-button.red { background: var(--mark); border-color: var(--mark); color: var(--on-accent); }
.type-button.dim { opacity: 0.55; }
#next { margin-top: 1rem; }
#next:disabled { background: var(--accent-disabled); cursor: default; }
"""

_MODEL = """\
  const model = {
    pointsText(points, required) {
      return points + " / " + required + " points";
    },
    questionsText(number, minimum, maximum) {
      const next = Math.min(number + 1, maximum);
      if (minimum === maximum) return "Question " + next + " of " + maximum;
      return "Question " + next + " · " + minimum + " minimum · " + maximum + " maximum";
    },
    progressText(now) {
      return model.pointsText(now.points, now.required) + " \\u00b7 " + now.required + " to pass \\u00b7 "
        + model.questionsText(now.number, now.minimum, now.maximum);
    },
  };
  if (typeof window !== "undefined") window.sentenceTypes = model;
"""

_SCRIPT = """\
  const sentence = $("sentence"), nextButton = $("next");
  const buttons = [...document.querySelectorAll(".type-button")];
  let current = null;
  let phase = "start";
  let tried = new Set();
  let shownAnswer = null;
  let deadline = 0;
  let expiry = null;
  let timing = false;
  let lateExpiry = false;
  let ending = null;
  let guardTimer = null;
  let waitTimer = null;
  let revealing = null;

  const helpBox = $("help"), helpButton = $("help-button"), helpBack = $("help-back"), helpBody = $("help-body");

  function helpShown() {
    return !helpBox.hidden;
  }

  function refresh() {
    helpButton.hidden = helpShown() || !(phase === "start" || phase === "waiting" || phase === "asking" || phase === "reveal");
  }

  function openHelp() {
    if (helpShown() || helpButton.hidden) return;
    for (const section of document.querySelectorAll("main > section")) section.inert = true;
    const header = document.querySelector("header");
    if (header && header.getBoundingClientRect) helpBox.style.top = Math.max(0, header.getBoundingClientRect().bottom) + "px";
    helpBox.hidden = false;
    helpBody.scrollTop = 0;
    refresh();
    helpBack.focus();
  }

  function closeHelp() {
    if (!helpShown()) return;
    helpBox.hidden = true;
    for (const section of document.querySelectorAll("main > section")) section.inert = false;
    helpBack.blur();
    refresh();
    // An answer that came while help was open is only seen now, so its waits start now.
    if (phase === "reveal" && revealing) {
      const result = revealing;
      revealing = null;
      startWaits(result);
    } else if (phase === "start") {
      startButton.focus();
    }
  }

  function counts(now) {
    progress.textContent = model.progressText(now);
  }

  function end(result) {
    phase = "done";
    refresh();
    closeHelp();
    timing = false;
    clearTimeout(expiry);
    if (result.result === "pass") {
      finish(result, null);
      return;
    }
    $("failed-points").textContent =
      model.pointsText(result.points, result.required) + ". You needed " + result.required + " to pass.";
    finish(result, $("failed"));
  }

  const visited = config.ended
    ? Promise.resolve(null)
    : post("visit").then((now) => {
        if (!now) return null;
        if (now.finished) {
          end(now);
          return null;
        }
        $("start-points").textContent = model.pointsText(now.points, now.required);
        $("start-required").textContent = now.required + " points to pass";
        $("start-number").textContent = model.questionsText(now.number, now.minimum, now.maximum);
        counts(now);
        return now;
      });

  function render() {
    askScreen.classList.toggle("locked", phase !== "asking");
    for (const button of buttons) {
      const kind = button.dataset.type;
      let mark = "";
      if (shownAnswer) {
        if (kind === shownAnswer.type) mark = " blue";
        else if (shownAnswer.chosen.includes(kind)) mark = " red";
        else mark = " dim";
      } else if (tried.has(kind)) {
        mark = " red";
      }
      button.className = "type-button" + mark;
      button.disabled = phase !== "asking" || tried.has(kind);
    }
    sentence.textContent = shownAnswer ? shownAnswer.text : current ? current.text : "";
    refresh();
  }

  async function ask() {
    phase = "waiting";
    if (!(await visited)) return;
    const next = await post("question");
    if (!next) return;
    if (next.finished) {
      end(next);
      return;
    }
    current = next;
    counts(next);
    tried = new Set(next.chosen);
    shownAnswer = null;
    startScreen.hidden = true;
    askScreen.hidden = false;
    progress.hidden = false;
    timer.hidden = false;
    nextButton.hidden = true;
    nextButton.disabled = true;
    feedback.className = tried.size ? "incorrect" : "";
    feedback.textContent = tried.size ? "Not quite. Try again." : "";
    deadline = performance.now() + next.left_ms;
    lateExpiry = false;
    timing = true;
    clearTimeout(expiry);
    expiry = setTimeout(expire, next.left_ms);
    phase = "asking";
    render();
    if (document.activeElement && document.activeElement.blur && !helpShown()) document.activeElement.blur();
    requestAnimationFrame(tick);
  }

  function tick() {
    if (!timing) return;
    const left = Math.max(0, deadline - performance.now());
    bar.style.width = (100 * left / current.allowed_ms) + "%";
    requestAnimationFrame(tick);
  }

  function expire() {
    if (phase === "asking") submit(null, true);
    else if (phase === "waiting") lateExpiry = true;
  }

  async function submit(kind, expired) {
    if (phase !== "asking") return;
    if (!expired && (helpShown() || tried.has(kind))) return;
    phase = "waiting";
    render();
    if (expired) bar.style.width = "0%";
    const result = await post("answer", { id: current.id, choice: kind, expired: expired });
    if (!result) return;
    play(result.sound);
    counts(result);
    if (result.outcome === "wrong") {
      tried.add(kind);
      feedback.className = "incorrect";
      feedback.textContent = "Not quite. Try again.";
      phase = "asking";
      render();
      if (lateExpiry || performance.now() >= deadline) submit(null, true);
      return;
    }
    timing = false;
    clearTimeout(expiry);
    ending = result;
    shownAnswer = result.answer;
    if (result.outcome === "correct") {
      phase = "feedback";
      render();
      feedback.className = "correct";
      feedback.textContent = "Correct!";
      setTimeout(onward, config.correctPause);
      return;
    }
    reveal(result);
  }

  function reveal(result) {
    phase = "reveal";
    render();
    timer.hidden = true;
    feedback.className = result.outcome;
    feedback.textContent = (result.outcome === "timeout" ? "Time ran out." : "Not quite.") + " Here is the answer.";
    nextButton.hidden = false;
    nextButton.disabled = true;
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    // With help open the answer is hidden, so its waits start when help closes.
    if (helpShown()) revealing = result;
    else startWaits(result);
  }

  function startWaits() {
    clearTimeout(guardTimer);
    clearTimeout(waitTimer);
    guardTimer = setTimeout(() => {
      if (phase !== "reveal" || helpShown()) return;
      nextButton.disabled = false;
      if (confirmBox.hidden) nextButton.focus();
    }, config.nextGuardMs);
    waitTimer = setTimeout(onward, config.nextWaitMs);
  }

  function onward() {
    if (helpShown()) return;
    clearTimeout(guardTimer);
    clearTimeout(waitTimer);
    if (phase !== "feedback" && phase !== "reveal") return;
    const result = ending;
    ending = null;
    nextButton.disabled = true;
    if (result.finished) end(result);
    else ask();
  }

  // A type is chosen with the pointer only. A click a key makes has no detail, and is ignored.
  $("types").addEventListener("click", (event) => {
    const button = event.target.closest(".type-button");
    if (!button || event.detail === 0 || phase !== "asking") return;
    submit(button.dataset.type, false);
  });
  for (const button of buttons) {
    button.addEventListener("keydown", (event) => {
      if (event.key === "Enter" || event.key === " ") event.preventDefault();
    });
    button.addEventListener("mousedown", (event) => event.preventDefault());
  }
  nextButton.addEventListener("keydown", (event) => {
    if (event.key === "Enter") event.preventDefault();
  });
  nextButton.addEventListener("click", () => {
    if (phase === "reveal" && !nextButton.disabled) onward();
  });
  giveUp.addEventListener("click", refresh);

  helpButton.addEventListener("click", openHelp);
  helpBack.addEventListener("click", closeHelp);
  helpButton.addEventListener("mousedown", (event) => event.preventDefault());
  document.addEventListener("keydown", (event) => {
    if (event.key === "Escape" && helpShown() && confirmBox.hidden) closeHelp();
  });
  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter") return;
    if (helpShown()) {
      event.preventDefault();
      return;
    }
    if (phase === "start" || phase === "done") return;
    if (event.target === giveUp || confirmBox.contains(event.target)) return;
    if (event.target && event.target.classList && event.target.classList.contains("next-task")) return;
    event.preventDefault();
    if (event.repeat || !confirmBox.hidden) return;
    if (phase === "reveal" && !nextButton.disabled) onward();
  });
  document.addEventListener("keydown", (event) => {
    if (phase !== "reveal" && phase !== "feedback") return;
    if (helpShown()) return;
    if (event.key === "Tab" || event.target === giveUp || confirmBox.contains(event.target)) return;
    if (event.target === nextButton && event.key === " ") return;
    event.preventDefault();
  });
  startButton.addEventListener("click", () => {
    if (phase === "start") ask();
  });
  if (config.ended) end({ ...config.ended, points: config.points, required: config.required, total: config.total });
  else {
    startButton.focus();
    refresh();
  }
  function refocus() {
    refresh();
    if (phase === "reveal" && !nextButton.disabled && !helpShown()) nextButton.focus();
  }
"""
