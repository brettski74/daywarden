"""The child-facing page of every maths task type, and the requests it makes.

The page is the quiz shell from ``policy.quiz_page`` with a question drawn as maths, one answer field
to start with and an Add solution button, and the toolbar from the maths sandbox. A task type
changes only the question and how its answer is read, which is ``policy.maths_quiz.Kind``. The
requests, the open question, the resume, and the ending are the parts of speech page's, in
``policy.parts_of_speech_page``. This module says what a question, a try, and an answer look like
for maths. ``policy.task_page`` hands every maths task type to it.

The page reports a page load with ``POST ?do=visit``, asks for each question with ``POST ?do=question``,
and sends each try with ``POST ?do=answer``. A try with nothing in it, or an answer that cannot be
read, is answered ``{"refused": text}`` and uses no try. The server never sends a question's answers
or steps until the question has ended. Then it sends them with the ``solution`` of the reply.
"""

from __future__ import annotations

import json
import random
from collections.abc import Mapping
from datetime import datetime

from policy import maths_kinds, maths_page
from policy.hierarchy import Policy
from policy.maths_quiz import Session, solution
from policy.parts_of_speech import WRONG, format_points
from policy.parts_of_speech_page import (
    NEXT_GUARD_MS,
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
from policy.sounds import SoundSets
from policy.tasks import ABANDONED, Attempt, AttemptStore, Task

__all__ = ["reload", "respond_api", "settle", "show"]

_RNG = random.Random()
_NO_SOUNDS = SoundSets()
REMINDER = "Work it out on paper, then enter only your answer."


def _session(task: Task, detail: Mapping, rng: random.Random | None = None) -> Session:
    return Session(maths_kinds.KINDS[task.type], detail, task.document(), rng or _RNG)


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
    session = _session(task, attempt.detail)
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
        "nextGuardMs": NEXT_GUARD_MS,
        "ended": ended,
    }
    return _response(200, _document(maths_kinds.KINDS[task.type].label, session, config, note, line))


def settle(task: Task, detail: Mapping, now: datetime) -> tuple[dict, str]:
    """Return the detail with the open question closed as a timeout. Giving up is always an abandonment."""
    session = _session(task, detail)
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
    """Record a page load, issue or bring back a question, or judge a try, and answer with JSON."""
    attempt = store.in_progress(client_group, task.key)
    if attempt is None:
        return reload()
    session = _session(task, attempt.detail, rng)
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
        tries = question["tries"]
        last = tries[-1] if tries else None
        return json_response(
            200,
            {
                "id": len(session.questions) - 1,
                "latex": question["latex"],
                "prompt": question["prompt"],
                "letter": question["letter"],
                "single": bool(question.get("single")),
                "fields": question.get("fields"),
                "tools": question.get("tools"),
                "try": len(tries) + 1,
                "allowed_ms": question["allowed_ms"],
                "left_ms": session.left_ms(question, now),
                "answers": None if last is None else last["answers"],
                "hint": "" if last is None else last["hint"],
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
        return json_response(400, {"error": "the answer names no question"})
    try:
        judged = session.answer(now, number, sent.get("answers"), expired=sent.get("expired") is True)
    except StaleQuestion:
        store.save(attempt.id, session.detail)
        return reload()
    except ValueError as exc:
        return json_response(200, {"refused": _refusal(str(exc))})
    ended = {"result": None, "next": None, "practice": None, "back": None}
    if judged.verdict is None:
        store.save(attempt.id, session.detail)
    else:
        ended = conclude(policy, store, attempt, session, judged.verdict, now, back)
    over = judged.outcome in (CORRECT, INCORRECT, TIMEOUT)
    sound = CORRECT if judged.outcome == CORRECT else "timeout" if judged.outcome == "timeout" else "incorrect"
    return json_response(
        200,
        {
            "outcome": judged.outcome,
            "try": judged.attempt,
            "hint": judged.hint if judged.outcome == WRONG else "",
            "form": judged.form if judged.outcome == WRONG else False,
            "solution": solution(judged.question) if over else None,
            "scored": judged.question["points"],
            **progress(session),
            "finished": judged.verdict is not None,
            **ended,
            "sound": (sounds or _NO_SOUNDS).choose(sound),
        },
    )


def _refusal(problem: str) -> str:
    """Return what the page says when a try is refused: the problem, in a sentence."""
    return problem[:1].upper() + problem[1:] + ("" if problem.endswith(".") else ".")


def _document(label: str, session: Session, config: Mapping, note: str, line: str) -> str:
    now = progress(session)
    points = f"{format_points(now['points'])} / {now['required']} points"
    upcoming = questions_label(now["number"], now["minimum"], now["maximum"])
    return document(
        title=label,
        config=config,
        header='<span id="progress" hidden></span>\n<span></span>',
        start=(
            f"<h1>{_e(label)}</h1>\n"
            f'{note_html(note)}<p id="start-points">{_e(points)}</p>\n'
            f'<p id="start-required" class="minor">{_e(str(now["required"]))} points to pass</p>\n'
            f'<p id="start-number" class="minor">{_e(upcoming)}</p>\n'
            '<button type="button" id="start-button" class="big" autofocus>Start</button>'
        ),
        ask=(
            '<h1 class="title" id="prompt"></h1>\n'
            '<div id="question" class="question" aria-live="polite"></div>\n'
            f'<p class="paper">{_e(REMINDER)}</p>\n'
            f'<div id="toolbar" role="toolbar" aria-label="Maths templates">{maths_page.toolbar_buttons()}</div>\n'
            '<div id="answers"></div>\n'
            '<button type="button" id="add-solution" class="small">Add solution</button>\n'
            '<div id="feedback" aria-live="polite"></div>\n'
            '<button type="button" id="submit" class="big">Submit</button>\n'
            '<button type="button" id="next" class="big" disabled hidden>Next Question</button>\n'
            '<button type="button" id="show-solution" class="small" hidden>Show solution</button>\n'
            '<div id="solution" hidden>\n<h2>Answer</h2>\n<div id="solution-answers"></div>\n'
            '<h2>Worked solution</h2>\n<ol id="solution-steps"></ol>\n</div>'
        ),
        ends=(
            '<section id="failed" class="screen end" hidden>\n'
            "<h1>The questions are finished</h1>\n"
            '<p id="failed-points"></p>\n'
            f"{end_links()}\n"
            "</section>\n"
        ),
        style=_STYLE,
        script=_MODEL + _SCRIPT,
        line=line,
        head_extra=maths_page.ASSET_TAGS,
    )


_STYLE = r"""
.minor { font-size: 1.4rem !important; color: var(--muted); }
main { justify-content: flex-start; min-height: 0; overflow-y: auto; }
main > section { margin-block: auto; }
#ask { width: min(100%, 64rem); display: flex; flex-direction: column; align-items: center; }
#ask .title { font-size: 2rem; margin: 0 0 0.6rem; }
.question { font-size: 2.6rem; margin: 0.4rem 0; color: var(--strong-text); max-width: 100%; overflow-x: auto; }
.paper { font-size: 1.2rem !important; color: var(--muted); margin: 0 0 0.8rem !important; }
#toolbar { display: flex; gap: 0.5rem; margin: 0 0 0.6rem; }
#toolbar button { font-size: 1.4rem; min-width: 3rem; padding: 0.25rem 0.6rem; border: 2px solid var(--accent); border-radius: 6px; background: var(--surface); color: var(--accent-strong); cursor: pointer; }
#toolbar button:hover { background: var(--accent-soft); }
#toolbar button:disabled { border-color: var(--disabled-edge); color: var(--disabled-text); background: var(--disabled-bg); cursor: default; }
#answers { display: flex; flex-direction: column; gap: 0.5rem; align-items: stretch; width: min(100%, 36rem); }
.answer-row { display: flex; align-items: center; gap: 0.6rem; }
.answer-row .label { font-size: 2rem; color: var(--strong-text); min-width: 3.5rem; text-align: right; }
.answer-row .label:empty { display: none; }
.answer-row math-field { flex: 1; font-size: 2rem; padding: 0.2rem 0.6rem; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); min-width: 0; }
.answer-row math-field:focus-within { border-color: var(--accent); }
.answer-row math-field::part(virtual-keyboard-toggle), .answer-row math-field::part(menu-toggle) { display: none; }
.answer-row .remove { font-size: 1rem; padding: 0.3rem 0.6rem; background: none; border: 1px solid var(--control-border); border-radius: 4px; color: var(--muted); cursor: pointer; }
.small { font-size: 1.1rem; padding: 0.35rem 1rem; margin-top: 0.6rem; background: var(--surface); border: 1px solid var(--control-border); border-radius: 6px; color: var(--soft-text); cursor: pointer; }
.small:disabled { color: var(--control-border); cursor: default; }
#feedback { font-size: 1.6rem; min-height: 2.2rem; margin-top: 0.8rem; }
#submit, #next { margin-top: 0.8rem; }
#submit:disabled, #next:disabled { background: var(--accent-disabled); cursor: default; }
#solution { text-align: left; width: min(100%, 44rem); margin-top: 1rem; }
#solution h2 { font-size: 1.3rem; margin: 0.8rem 0 0.3rem; color: var(--muted); }
#solution-answers { font-size: 1.8rem; color: var(--right); }
#solution-steps { margin: 0; padding-left: 1.6rem; }
#solution-steps li { margin-bottom: 0.5rem; }
#solution-steps .note { font-size: 1.1rem; color: var(--muted); }
#solution-steps .line { font-size: 1.6rem; color: var(--strong-text); overflow-x: auto; }
"""

_MODEL = r"""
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
      return model.pointsText(now.points, now.required) + " · " + now.required + " to pass · "
        + model.questionsText(now.number, now.minimum, now.maximum);
    },
  };
"""

_SCRIPT = r"""
  const MAX_FIELDS = 12;
  const submitButton = $("submit"), nextButton = $("next"), addButton = $("add-solution"), showButton = $("show-solution");
  const answersBox = $("answers"), toolbar = $("toolbar"), solutionBox = $("solution");
  let current = null;
  let phase = "start";
  let fields = [];
  let active = null;
  let deadline = 0;
  let expiry = null;
  let timing = false;
  let lateExpiry = false;
  let ending = null;
  let guardTimer = null;

  function counts(now) {
    progress.textContent = model.progressText(now);
  }

  function end(result) {
    phase = "done";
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

  function addField(value, name) {
    const row = document.createElement("div");
    row.className = "answer-row";
    const label = document.createElement("span");
    label.className = "label";
    // A question with its own fields names each one in words. Otherwise the field is "x =", unless it has no letter.
    if (name !== undefined) label.textContent = name;
    else if (current.letter) mathsField.render(label, current.letter + "=");
    const field = document.createElement("math-field");
    field.addEventListener("focusin", () => { active = field; });
    field.addEventListener("keydown", (event) => {
      // Tab inside a template moves between its boxes, and the field has already taken it. Anywhere
      // else it leaves the field, and the page's own Tab handling moves on to the next control.
      if (event.key === "Tab" && event.defaultPrevented) event.stopPropagation();
    });
    row.append(label, field);
    if (fields.length > 0 && name === undefined) {
      const remove = document.createElement("button");
      remove.type = "button";
      remove.className = "remove";
      remove.textContent = "Remove";
      remove.setAttribute("aria-label", "Remove solution " + (fields.length + 1));
      remove.addEventListener("click", () => removeField(row, field));
      row.append(remove);
    }
    answersBox.append(row);
    mathsField.attach(field, null);
    field.setAttribute("aria-label", "Answer " + (fields.length + 1));
    fields.push(field);
    if (value) field.value = value;
    addButton.disabled = fields.length >= MAX_FIELDS;
    return field;
  }

  function removeField(row, field) {
    if (phase !== "asking") return;
    fields.splice(fields.indexOf(field), 1);
    row.remove();
    if (active === field) active = null;
    addButton.disabled = fields.length >= MAX_FIELDS;
    // Names follow the order the fields are in now.
    fields.forEach((item, at) => item.setAttribute("aria-label", "Answer " + (at + 1)));
    for (const [at, button] of [...answersBox.querySelectorAll(".remove")].entries()) {
      button.setAttribute("aria-label", "Remove solution " + (at + 2));
    }
    (fields[fields.length - 1] || fields[0]).focus();
  }

  function build(question) {
    $("prompt").textContent = question.prompt;
    mathsField.render($("question"), question.latex);
    answersBox.textContent = "";
    fields = [];
    active = null;
    const given = question.answers && question.answers.length ? question.answers : [""];
    addButton.hidden = Boolean(question.single || question.fields);
    if (question.fields) question.fields.forEach((name, at) => addField(given[at] || "", name));
    else given.forEach((value) => addField(value));
    setTools(question.tools || []);
    solutionBox.hidden = true;
    showButton.hidden = true;
  }

  // A question may bring extra toolbar buttons of its own, such as the inequality signs.
  function setTools(tools) {
    for (const button of toolbar.querySelectorAll(".extra")) button.remove();
    for (const tool of tools) {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "extra";
      button.textContent = tool.label;
      button.title = tool.title;
      button.setAttribute("aria-label", tool.title);
      button.dataset.text = tool.text;
      button.dataset.typed = tool.typed ? "1" : "";
      toolbar.append(button);
    }
  }

  function lock(on) {
    for (const field of fields) field.readOnly = on;
    for (const button of toolbar.querySelectorAll("button")) button.disabled = on;
    for (const button of answersBox.querySelectorAll(".remove")) button.disabled = on;
    addButton.disabled = on || fields.length >= MAX_FIELDS;
  }

  function refresh() {
    submitButton.disabled = phase !== "asking" || !confirmBox.hidden;
  }

  function refocus() {
    refresh();
    if ((phase === "reveal" || phase === "feedback") && !nextButton.disabled) nextButton.focus();
  }

  function insert(button) {
    if (phase !== "asking") return;
    const field = active && fields.includes(active) ? active : fields[fields.length - 1];
    if (!field) return;
    if (button.dataset.text) {
      const text = button.dataset.text;
      field.executeCommand(button.dataset.typed ? ["typedText", text] : ["insert", text, { format: "latex" }]);
    } else {
      field.executeCommand(["insert", mathsField.TEMPLATES[button.dataset.insert], { format: "latex", selectionMode: "placeholder" }]);
    }
    field.focus();
  }

  toolbar.addEventListener("mousedown", (event) => {
    if (event.target.closest("button")) event.preventDefault();
  });
  toolbar.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-insert], button[data-text]");
    if (button) insert(button);
  });
  for (const button of toolbar.querySelectorAll("button")) {
    const art = button.querySelector("span");
    if (art && button.dataset.insert === "fraction") mathsField.render(art, "\\frac{a}{b}");
  }
  addButton.addEventListener("click", () => {
    if (phase !== "asking" || fields.length >= MAX_FIELDS) return;
    addField("").focus();
  });

  function showSolution(solution) {
    const list = $("solution-answers");
    list.textContent = "";
    for (const latex of solution.answers) {
      const line = document.createElement("div");
      mathsField.render(line, latex);
      list.append(line);
    }
    const steps = $("solution-steps");
    steps.textContent = "";
    for (const item of solution.steps) {
      const entry = document.createElement("li");
      const note = document.createElement("div");
      note.className = "note";
      note.textContent = item.note;
      const line = document.createElement("div");
      line.className = "line";
      mathsField.render(line, item.latex);
      entry.append(note, line);
      steps.append(entry);
    }
    solutionBox.hidden = false;
  }

  showButton.addEventListener("click", () => {
    if (!ending || !ending.solution) return;
    if (solutionBox.hidden) {
      showSolution(ending.solution);
      showButton.textContent = "Hide solution";
    } else {
      solutionBox.hidden = true;
      showButton.textContent = "Show solution";
    }
  });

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
    build(next);
    startScreen.hidden = true;
    askScreen.hidden = false;
    progress.hidden = false;
    timer.hidden = false;
    submitButton.hidden = false;
    nextButton.hidden = true;
    nextButton.disabled = true;
    showButton.textContent = "Show solution";
    feedback.className = next.hint ? "incorrect" : "";
    feedback.textContent = next.hint || "";
    deadline = performance.now() + next.left_ms;
    lateExpiry = false;
    timing = true;
    clearTimeout(expiry);
    expiry = setTimeout(expire, next.left_ms);
    phase = "asking";
    lock(false);
    refresh();
    requestAnimationFrame(tick);
    setTimeout(() => {
      if (phase === "asking" && fields[0] && document.activeElement.tagName !== "MATH-FIELD") fields[0].focus();
    }, 50);
  }

  function tick() {
    if (!timing) return;
    const left = Math.max(0, deadline - performance.now());
    bar.style.width = (100 * left / current.allowed_ms) + "%";
    requestAnimationFrame(tick);
  }

  function expire() {
    if (phase === "asking") submit(true);
    else if (phase === "waiting") lateExpiry = true;
  }

  function typed() {
    return fields.map((field) => field.value);
  }

  async function submit(expired) {
    if (phase !== "asking") return;
    if (!expired && !confirmBox.hidden) return;
    const sent = typed();
    if (!expired && !sent.some((value) => value.trim() !== "")) {
      feedback.className = "incorrect";
      feedback.textContent = "Enter your answer first.";
      return;
    }
    phase = "waiting";
    refresh();
    if (expired) bar.style.width = "0%";
    const result = await post("answer", { id: current.id, answers: sent, expired: expired });
    if (!result) return;
    play(result.sound);
    if (result.refused) {
      feedback.className = "incorrect";
      feedback.textContent = result.refused;
      phase = "asking";
      refresh();
      if (lateExpiry || performance.now() >= deadline) submit(true);
      return;
    }
    counts(result);
    if (result.outcome === "wrong") {
      feedback.className = "incorrect";
      feedback.textContent = result.hint;
      phase = "asking";
      refresh();
      if (lateExpiry || performance.now() >= deadline) submit(true);
      return;
    }
    timing = false;
    clearTimeout(expiry);
    ending = result;
    lock(true);
    if (result.outcome === "correct") {
      phase = "feedback";
      feedback.className = "correct";
      feedback.textContent = "Correct!";
      submitButton.hidden = true;
      nextButton.hidden = false;
      nextButton.disabled = false;
      showButton.hidden = false;
      timer.hidden = true;
      refocus();
      return;
    }
    reveal(result);
  }

  function reveal(result) {
    phase = "reveal";
    timer.hidden = true;
    feedback.className = result.outcome;
    feedback.textContent = (result.outcome === "timeout" ? "Time ran out." : "Not quite.") + " Here is the answer.";
    submitButton.hidden = true;
    nextButton.hidden = false;
    nextButton.disabled = true;
    showButton.hidden = true;
    showSolution(result.solution);
    if (document.activeElement && document.activeElement.blur) document.activeElement.blur();
    guardTimer = setTimeout(() => {
      if (phase !== "reveal") return;
      nextButton.disabled = false;
      if (confirmBox.hidden) nextButton.focus();
    }, config.nextGuardMs);
  }

  function onward() {
    clearTimeout(guardTimer);
    if (phase !== "feedback" && phase !== "reveal") return;
    const result = ending;
    ending = null;
    nextButton.disabled = true;
    if (result.finished) end(result);
    else ask();
  }

  for (const button of [submitButton, nextButton]) {
    button.addEventListener("keydown", (event) => {
      if (event.key === "Enter") event.preventDefault();
    });
  }
  submitButton.addEventListener("click", () => submit(false));
  nextButton.addEventListener("click", () => {
    if ((phase === "reveal" || phase === "feedback") && !nextButton.disabled) onward();
  });
  giveUp.addEventListener("click", refresh);

  document.addEventListener("keydown", (event) => {
    if (event.key !== "Enter" || phase === "start" || phase === "done") return;
    if (event.target === giveUp || confirmBox.contains(event.target)) return;
    if (event.target === showButton || event.target === addButton) return;
    if (event.target && event.target.classList && event.target.classList.contains("next-task")) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.repeat || !confirmBox.hidden) return;
    if (phase === "asking") {
      const at = fields.indexOf(event.target);
      if (at !== -1 && at < fields.length - 1) fields[at + 1].focus();
      else submit(false);
    } else if ((phase === "reveal" || phase === "feedback") && !nextButton.disabled) onward();
  }, true);
  startButton.addEventListener("click", () => {
    if (phase === "start") ask();
  });
  if (config.ended) end({ ...config.ended, points: config.points, required: config.required, total: config.total });
  else {
    startButton.focus();
    refresh();
  }
"""
