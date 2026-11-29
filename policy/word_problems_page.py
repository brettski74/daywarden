"""The child's page for a ``word_problems`` task: the question screen of a word problem or a formula problem.

The start screen, the timer, the requests, and the ending are the maths quiz page's
(``policy.maths_quiz_page``). This module only says what the question screen holds. A word problem has
three areas that are submitted together as one try: Variables (a letter and the quantity it stands for),
Equations, and Answer (one field for each asked quantity). A formula problem has the isolated expression
(``h =``) and the answer. The page sends ``{variables, equations, answers}`` or ``{isolated, answer}`` as
the try, which ``policy.word_problems.WordSession`` marks.
"""

from __future__ import annotations

from collections.abc import Mapping

from policy import maths_page
from policy.maths_quiz_page import _MODEL, _STYLE
from policy.parts_of_speech import format_points
from policy.parts_of_speech_page import progress, questions_label
from policy.quiz_page import document as quiz_document
from policy.quiz_page import end_links, note_html
from policy.report import _e

PAPER = "Work it out on paper, then enter your variables, equations, and answer."


def document(label: str, session, config: Mapping, note: str, line: str) -> str:
    now = progress(session)
    points = f"{format_points(now['points'])} / {now['required']} points"
    upcoming = questions_label(now["number"], now["minimum"], now["maximum"])
    return quiz_document(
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
            '<p id="problem" class="problem"></p>\n'
            '<div id="formulas" class="question"></div>\n'
            f'<p class="paper">{_e(PAPER)}</p>\n'
            f'<div id="toolbar" role="toolbar" aria-label="Maths templates">{maths_page.toolbar_buttons()}</div>\n'
            '<div id="model">\n'
            '<section id="variables-area" class="area"><h2>Variables</h2>\n<div id="variables"></div>\n'
            '<button type="button" id="add-variable" class="small">Add variable</button></section>\n'
            '<section id="equations-area" class="area"><h2>Equations</h2>\n<div id="equations"></div>\n'
            '<button type="button" id="add-equation" class="small">Add equation</button></section>\n'
            '<section id="isolate-area" class="area" hidden><h2>Isolate</h2>\n<div id="isolated"></div></section>\n'
            '<section class="area"><h2>Answer</h2>\n<div id="answers"></div></section>\n'
            "</div>\n"
            '<div id="feedback" aria-live="polite"></div>\n'
            '<button type="button" id="submit" class="big">Submit</button>\n'
            '<button type="button" id="next" class="big" disabled hidden>Next Question</button>\n'
            '<button type="button" id="show-solution" class="small" hidden>Show solution</button>\n'
            '<div id="solution" hidden></div>'
        ),
        ends=(
            '<section id="failed" class="screen end" hidden>\n'
            "<h1>The questions are finished</h1>\n"
            '<p id="failed-points"></p>\n'
            f"{end_links()}\n"
            "</section>\n"
        ),
        style=_STYLE + _STYLE_MORE,
        script=_MODEL + _SCRIPT,
        line=line,
        head_extra=maths_page.ASSET_TAGS,
    )


_STYLE_MORE = r"""
.problem { font-size: 1.7rem; line-height: 1.4; text-align: left; margin: 0.2rem 0 0.6rem; max-width: 100%; color: var(--strong-text); }
#formulas { font-size: 2rem; margin: 0 0 0.4rem; }
#formulas div { margin: 0.2rem 0; }
#model { width: min(100%, 44rem); text-align: left; }
.area h2 { font-size: 1.3rem; margin: 0.8rem 0 0.3rem; color: var(--muted); }
.area[hidden] { display: none; }
#variables, #equations, #isolated, #answers { display: flex; flex-direction: column; gap: 0.5rem; width: 100%; }
.variable-row, .equation-row, .answer-row { display: flex; align-items: center; gap: 0.6rem; }
.variable-row input { font-size: 1.6rem; width: 4.5rem; padding: 0.25rem 0.5rem; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); color: var(--strong-text); }
.variable-row select { font-size: 1.3rem; flex: 1; min-width: 0; padding: 0.3rem 0.4rem; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); color: var(--strong-text); }
.variable-row .equals { font-size: 1.6rem; color: var(--strong-text); }
.equation-row math-field, .answer-row math-field { flex: 1; font-size: 1.8rem; padding: 0.2rem 0.6rem; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); min-width: 0; }
.equation-row math-field:focus-within, .answer-row math-field:focus-within { border-color: var(--accent); }
.equation-row math-field::part(virtual-keyboard-toggle), .answer-row math-field::part(virtual-keyboard-toggle),
.equation-row math-field::part(menu-toggle), .answer-row math-field::part(menu-toggle) { display: none; }
.answer-row .label { font-size: 1.4rem; color: var(--strong-text); min-width: 8rem; text-align: right; }
.answer-row .label .places { display: block; font-size: 1rem; color: var(--muted); }
.variable-row .remove, .equation-row .remove { font-size: 1rem; padding: 0.3rem 0.6rem; background: none; border: 1px solid var(--control-border); border-radius: 4px; color: var(--muted); cursor: pointer; }
#solution { text-align: left; width: min(100%, 44rem); margin-top: 1rem; }
#solution h2 { font-size: 1.3rem; margin: 0.8rem 0 0.3rem; color: var(--muted); }
#solution .answer-line { font-size: 1.6rem; color: var(--right); display: flex; gap: 0.6rem; align-items: baseline; }
#solution .equation-line { font-size: 1.6rem; color: var(--strong-text); overflow-x: auto; }
#solution ol { margin: 0; padding-left: 1.6rem; }
#solution li { margin-bottom: 0.5rem; }
#solution .note { font-size: 1.1rem; color: var(--muted); }
#solution .line { font-size: 1.6rem; color: var(--strong-text); overflow-x: auto; }
"""

_SCRIPT = r"""
  const MAX_ROWS = 12;
  const submitButton = $("submit"), nextButton = $("next"), showButton = $("show-solution");
  const toolbar = $("toolbar"), solutionBox = $("solution");
  const variablesBox = $("variables"), equationsBox = $("equations"), isolatedBox = $("isolated"), answersBox = $("answers");
  const addVariableButton = $("add-variable"), addEquationButton = $("add-equation");
  let current = null;
  let phase = "start";
  let variableRows = [];
  let equationFields = [];
  let answerFields = [];
  let isolatedField = null;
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

  function mathField(row, value) {
    const field = document.createElement("math-field");
    field.addEventListener("focusin", () => { active = field; });
    field.addEventListener("keydown", (event) => {
      if (event.key === "Tab" && event.defaultPrevented) event.stopPropagation();
    });
    row.append(field);
    mathsField.attach(field, null);
    if (value) field.value = value;
    return field;
  }

  function removeButton(label, handler) {
    const remove = document.createElement("button");
    remove.type = "button";
    remove.className = "remove";
    remove.textContent = "Remove";
    remove.setAttribute("aria-label", label);
    remove.addEventListener("click", handler);
    return remove;
  }

  function addVariable(letter, quantity) {
    const row = document.createElement("div");
    row.className = "variable-row";
    const input = document.createElement("input");
    input.type = "text";
    input.maxLength = 8;
    input.autocomplete = "off";
    input.spellcheck = false;
    input.value = letter || "";
    input.setAttribute("aria-label", "Variable " + (variableRows.length + 1) + " letter");
    const equals = document.createElement("span");
    equals.className = "equals";
    equals.textContent = "is";
    const select = document.createElement("select");
    select.setAttribute("aria-label", "Variable " + (variableRows.length + 1) + " stands for");
    const none = document.createElement("option");
    none.value = "";
    none.textContent = "Choose what it stands for";
    select.append(none);
    current.quantities.forEach((item, at) => {
      const option = document.createElement("option");
      option.value = String(at);
      option.textContent = item.name;
      select.append(option);
    });
    if (quantity !== null && quantity !== undefined) select.value = String(quantity);
    const entry = { row, input, select };
    row.append(input, equals, select);
    if (variableRows.length > 0) {
      row.append(removeButton("Remove variable " + (variableRows.length + 1), () => {
        if (phase !== "asking") return;
        variableRows.splice(variableRows.indexOf(entry), 1);
        row.remove();
        refreshRows();
      }));
    }
    variablesBox.append(row);
    variableRows.push(entry);
    refreshRows();
    return entry;
  }

  function addEquation(value) {
    const row = document.createElement("div");
    row.className = "equation-row";
    equationsBox.append(row);
    const field = mathField(row, value);
    field.setAttribute("aria-label", "Equation " + (equationFields.length + 1));
    if (equationFields.length > 0) {
      row.append(removeButton("Remove equation " + (equationFields.length + 1), () => {
        if (phase !== "asking") return;
        equationFields.splice(equationFields.indexOf(field), 1);
        row.remove();
        if (active === field) active = null;
        refreshRows();
        (equationFields[equationFields.length - 1] || equationFields[0]).focus();
      }));
    }
    equationFields.push(field);
    refreshRows();
    return field;
  }

  function refreshRows() {
    addVariableButton.disabled = phase !== "asking" || variableRows.length >= MAX_ROWS;
    addEquationButton.disabled = phase !== "asking" || equationFields.length >= MAX_ROWS;
    variableRows.forEach((entry, at) => {
      entry.input.setAttribute("aria-label", "Variable " + (at + 1) + " letter");
      entry.select.setAttribute("aria-label", "Variable " + (at + 1) + " stands for");
    });
    equationFields.forEach((field, at) => field.setAttribute("aria-label", "Equation " + (at + 1)));
  }

  function answerRow(box, labelText, unit, places, letter, value) {
    const row = document.createElement("div");
    row.className = "answer-row";
    box.append(row);
    const label = document.createElement("span");
    label.className = "label";
    if (letter) mathsField.render(label, letter + "=");
    else label.textContent = labelText;
    const detail = [];
    if (unit) detail.push("in " + unit);
    if (places !== null && places !== undefined) detail.push("to " + places + (places === 1 ? " decimal place" : " decimal places"));
    if (detail.length) {
      const small = document.createElement("span");
      small.className = "places";
      small.textContent = detail.join(", ");
      label.append(small);
    }
    row.append(label);
    const field = mathField(row, value);
    field.setAttribute("aria-label", letter ? "Answer for " + letter : "Answer for " + labelText);
    return { row, field };
  }

  function build(question) {
    current = question;
    $("problem").textContent = question.text;
    const shown = $("formulas");
    shown.textContent = "";
    variablesBox.textContent = "";
    equationsBox.textContent = "";
    isolatedBox.textContent = "";
    answersBox.textContent = "";
    variableRows = [];
    equationFields = [];
    answerFields = [];
    isolatedField = null;
    active = null;
    const last = question.answers;
    const word = question.kind === "word";
    $("variables-area").hidden = !word;
    $("equations-area").hidden = !word;
    $("isolate-area").hidden = word;
    shown.hidden = word;
    if (word) {
      const rows = last && last.variables && last.variables.length ? last.variables : [{ letter: "", quantity: null }];
      rows.forEach((item) => addVariable(item.letter, item.quantity));
      const given = last && last.equations && last.equations.length ? last.equations : [""];
      given.forEach((value) => addEquation(value));
      let position = 0;
      question.quantities.forEach((item) => {
        if (!item.asked) return;
        const made = answerRow(answersBox, item.name, item.unit, item.places, null, last && last.answers ? last.answers[position] : "");
        answerFields.push(made.field);
        position += 1;
      });
    } else {
      for (const latex of question.formulas) {
        const line = document.createElement("div");
        mathsField.render(line, latex);
        shown.append(line);
      }
      const row = document.createElement("div");
      row.className = "answer-row";
      isolatedBox.append(row);
      const label = document.createElement("span");
      label.className = "label";
      mathsField.render(label, question.isolate + "=");
      row.append(label);
      isolatedField = mathField(row, last ? last.isolated : "");
      isolatedField.setAttribute("aria-label", "Expression for " + question.isolate);
      const made = answerRow(answersBox, question.isolate, question.unit, question.places, null, last ? last.answer : "");
      made.row.querySelector(".label").prepend(document.createTextNode("Answer"));
      answerFields.push(made.field);
    }
    solutionBox.hidden = true;
    showButton.hidden = true;
  }

  function mathFields() {
    return [...equationFields, ...(isolatedField ? [isolatedField] : []), ...answerFields];
  }

  function controls() {
    return [
      ...variableRows.flatMap((entry) => [entry.input, entry.select]),
      ...mathFields(),
    ];
  }

  function lock(on) {
    for (const field of mathFields()) field.readOnly = on;
    for (const entry of variableRows) { entry.input.disabled = on; entry.select.disabled = on; }
    for (const button of toolbar.querySelectorAll("button")) button.disabled = on;
    for (const button of document.querySelectorAll("#model .remove")) button.disabled = on;
    refreshRows();
  }

  function refresh() {
    submitButton.disabled = phase !== "asking" || !confirmBox.hidden;
    refreshRows();
  }

  function refocus() {
    refresh();
    if ((phase === "reveal" || phase === "feedback") && !nextButton.disabled) nextButton.focus();
  }

  function insert(name) {
    if (phase !== "asking") return;
    const all = mathFields();
    const field = active && all.includes(active) ? active : all[0];
    if (!field) return;
    field.executeCommand(["insert", mathsField.TEMPLATES[name], { format: "latex", selectionMode: "placeholder" }]);
    field.focus();
  }

  toolbar.addEventListener("mousedown", (event) => {
    if (event.target.closest("button")) event.preventDefault();
  });
  toolbar.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-insert]");
    if (button) insert(button.dataset.insert);
  });
  for (const button of toolbar.querySelectorAll("button")) {
    const art = button.querySelector("span");
    if (art && button.dataset.insert === "fraction") mathsField.render(art, "\\frac{a}{b}");
  }
  addVariableButton.addEventListener("click", () => {
    if (phase !== "asking" || variableRows.length >= MAX_ROWS) return;
    addVariable("", null).input.focus();
  });
  addEquationButton.addEventListener("click", () => {
    if (phase !== "asking" || equationFields.length >= MAX_ROWS) return;
    addEquation("").focus();
  });

  function line(className, latex) {
    const item = document.createElement("div");
    item.className = className;
    mathsField.render(item, latex);
    return item;
  }

  function heading(text) {
    const item = document.createElement("h2");
    item.textContent = text;
    return item;
  }

  function showSolution(solution) {
    solutionBox.textContent = "";
    if (solution.variables && solution.variables.length) {
      solutionBox.append(heading("Variables"));
      for (const item of solution.variables) {
        const entry = document.createElement("div");
        entry.textContent = item.letter + " is " + item.name;
        solutionBox.append(entry);
      }
    }
    solutionBox.append(heading(solution.kind === "word" ? "Equations" : "Isolated"));
    for (const latex of solution.equations) solutionBox.append(line("equation-line", latex));
    solutionBox.append(heading("Answer"));
    for (const item of solution.answers) {
      const entry = document.createElement("div");
      entry.className = "answer-line";
      const name = document.createElement("span");
      name.textContent = item.name + " =";
      const value = document.createElement("span");
      mathsField.render(value, item.latex);
      entry.append(name, value);
      if (item.unit) {
        const unit = document.createElement("span");
        unit.textContent = item.unit;
        entry.append(unit);
      }
      solutionBox.append(entry);
    }
    solutionBox.append(heading("Worked solution"));
    const steps = document.createElement("ol");
    for (const item of solution.steps) {
      const entry = document.createElement("li");
      const note = document.createElement("div");
      note.className = "note";
      note.textContent = item.note;
      entry.append(note);
      if (item.latex) entry.append(line("line", item.latex));
      steps.append(entry);
    }
    solutionBox.append(steps);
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
      const first = controls()[0];
      if (phase === "asking" && first && !askScreen.contains(document.activeElement)) first.focus();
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
    if (current.kind === "formula") return { isolated: isolatedField.value, answer: answerFields[0].value };
    return {
      variables: variableRows.map((entry) => ({
        letter: entry.input.value.trim(),
        quantity: entry.select.value === "" ? null : Number(entry.select.value),
      })),
      equations: equationFields.map((field) => field.value),
      answers: answerFields.map((field) => field.value),
    };
  }

  function empty(sent) {
    if (current.kind === "formula") return sent.isolated.trim() === "" && sent.answer.trim() === "";
    return sent.variables.every((item) => item.letter === "" && item.quantity === null)
      && sent.equations.every((value) => value.trim() === "")
      && sent.answers.every((value) => value.trim() === "");
  }

  async function submit(expired) {
    if (phase !== "asking") return;
    if (!expired && !confirmBox.hidden) return;
    const sent = typed();
    if (!expired && empty(sent)) {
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
    if (event.target === showButton || event.target === addVariableButton || event.target === addEquationButton) return;
    if (event.target && event.target.classList && event.target.classList.contains("next-task")) return;
    event.preventDefault();
    event.stopPropagation();
    if (event.repeat || !confirmBox.hidden) return;
    if (phase === "asking") {
      const all = controls();
      const at = all.indexOf(event.target);
      if (at !== -1 && at < all.length - 1) all[at + 1].focus();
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
