"""The maths answer field and its sandbox page.

``/maths/sandbox`` is a page for acceptance and for later stories' tests. It is never linked from
a task. It shows a question drawn as maths, a MathLive answer field with a toolbar, and what the
server made of the answer: how it read it, and the verdict for the expected answer and answer
form chosen on the page. The marking is ``policy.maths``.

MathLive is bundled in ``policy/static/maths/``, pinned, with its fonts, and served from
``/maths/assets/``. MathLive's own static rendering draws the questions, so one library does both
jobs. The page loads nothing from outside the policy service, so it works on a child computer
whose network is blocked except for that service. Like ``/quiz``, the page and its marking
need no sign-in: the marking is a pure function of what it is sent.
"""

from __future__ import annotations

import html
import json
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, Response

from policy import maths
from policy.child_page import head

ASSET_DIR = Path(__file__).resolve().parent / "static" / "maths"
ASSET_PREFIX = "/maths/assets/"
SANDBOX_PATH = "/maths/sandbox"
MARK_PATH = "/maths/sandbox/mark"
MAX_BODY = 2000

# The assets the page needs. A later maths page loads these three and nothing else.
ASSET_TAGS = (
    f'<link rel="stylesheet" href="{ASSET_PREFIX}mathlive-static.css">\n'
    f'<script src="{ASSET_PREFIX}mathlive.min.js"></script>\n'
    f'<script src="{ASSET_PREFIX}maths_field.js"></script>\n'
)

_TYPES = {".css": "text/css", ".js": "text/javascript", ".woff2": "font/woff2", ".txt": "text/plain"}
# What the parent portal may fetch of them (S050.6): the library, its styles, and its fonts.
PUBLIC_TYPES = _TYPES

_STYLE = """\
body { font-family: system-ui, sans-serif; background: var(--page-bg); color: var(--text); margin: 0; padding: 1.5rem; }
main { max-width: 56rem; margin: 0 auto; }
h1 { font-size: 1.6rem; margin: 0 0 1rem; }
label { display: block; font-size: 1rem; color: var(--soft-text); margin-top: 0.8rem; }
input[type=text], select { font-size: 1.1rem; padding: 0.3rem 0.5rem; width: 100%; box-sizing: border-box; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); }
#question { font-size: 2.2rem; margin: 1rem 0; }
#toolbar { display: flex; gap: 0.5rem; margin: 0.8rem 0 0.4rem; }
#toolbar button { font-size: 1.5rem; min-width: 3.2rem; padding: 0.3rem 0.6rem; border: 2px solid var(--accent); border-radius: 6px; background: var(--surface); color: var(--accent-strong); cursor: pointer; }
#toolbar button:hover { background: var(--accent-soft); }
math-field { font-size: 2.2rem; width: 100%; box-sizing: border-box; padding: 0.3rem 0.6rem; border: 2px solid var(--field-border); border-radius: 6px; background: var(--surface); }
math-field:focus-within { border-color: var(--accent); }
math-field::part(virtual-keyboard-toggle), math-field::part(menu-toggle) { display: none; }
pre { background: var(--given-bg); border: 1px solid var(--given-border); border-radius: 6px; padding: 0.5rem 0.8rem; margin: 0.3rem 0; min-height: 1.4em; white-space: pre-wrap; }
#verdict { font-size: 1.4rem; font-weight: bold; }
#verdict[data-kind=right] { color: var(--right); }
#verdict[data-kind=wrong] { color: var(--wrong); }
#verdict[data-kind=form] { color: var(--accent-strong); }
#verdict[data-kind=error] { color: var(--wrong); }
"""

# Each button's template, picture, name, and the keys that type the same template in the field.
_BUTTONS = (
    ("fraction", "\\frac{a}{b}", "Fraction", "/"),
    ("sqrt", "√", "Square root", "sqrt"),
    ("cbrt", "∛", "Cube root", "cbrt"),
    ("power", "xⁿ", "Power", "^"),
    ("pm", "±", "Plus or minus", "+-"),
)


def tooltip(title: str, keys: str) -> str:
    """Return a button's tooltip: its name and the keys that do the same, as in "Power (type ^)"."""
    return f"{title} (type {keys})" if keys else title

_SCRIPT = """\
(function () {
  const field = document.getElementById("answer");
  const toolbar = document.getElementById("toolbar");
  const question = document.getElementById("question");
  const inputs = { question: document.getElementById("question-latex"), expected: document.getElementById("expected"), form: document.getElementById("form") };
  mathsField.attach(field, toolbar);
  for (const button of toolbar.querySelectorAll("button")) {
    const art = button.querySelector("span");
    if (art && button.dataset.insert === "fraction") mathsField.render(art, "\\\\frac{a}{b}");
  }
  let timer = 0;
  let latest = 0;
  async function check() {
    const mine = ++latest;
    const answer = field.value;
    let reply;
    try {
      const response = await fetch("%(mark)s", { method: "POST", headers: { "content-type": "application/json" }, body: JSON.stringify({ expected: inputs.expected.value, form: inputs.form.value, answer }) });
      reply = await response.json();
    } catch (problem) {
      reply = { error: "the page could not reach the server" };
    }
    if (mine !== latest) return;
    document.getElementById("latex").textContent = answer;
    document.getElementById("read").textContent = reply.read || "";
    const verdict = document.getElementById("verdict");
    verdict.dataset.kind = reply.error ? "error" : reply.kind;
    verdict.textContent = reply.error ? "cannot read: " + reply.error : reply.verdict;
  }
  function later() { clearTimeout(timer); timer = setTimeout(check, 100); }
  function drawQuestion() { mathsField.render(question, inputs.question.value); }
  field.addEventListener("input", later);
  for (const input of Object.values(inputs)) input.addEventListener("input", later);
  inputs.question.addEventListener("input", drawQuestion);
  drawQuestion();
  later();
  field.focus();
  document.documentElement.dataset.ready = "yes";
})();
"""


def toolbar_buttons() -> str:
    """The toolbar's buttons: fraction, square root, cube root, power, and plus or minus.

    Every maths page puts these inside an element with ``role="toolbar"`` and hands it to the
    script. ``mathsField.attach`` wires a toolbar that serves one field. A page with several fields
    wires it itself and inserts ``mathsField.TEMPLATES[button.dataset.insert]`` into the field that
    has the cursor. The fraction button's picture is drawn by the page with ``mathsField.render``.
    """
    return "".join(
        f'<button type="button" data-insert="{name}" title="{html.escape(tooltip(title, keys))}" aria-label="{title}">'
        f"<span>{label}</span></button>"
        for name, label, title, keys in _BUTTONS
    )


def sandbox_page(question: str = "", expected: str = "", form: str = "") -> str:
    """The sandbox, with the question, expected answer, and form it starts on."""
    question = question or "\\sqrt{12}"
    expected = expected or "2\\sqrt{3}"
    form = form or "exact"
    buttons = toolbar_buttons()
    forms = ("exact", "fraction", "decimal:2", "exponent")
    options = "".join(
        f'<option value="{html.escape(value)}"{" selected" if value == form else ""}>{html.escape(value)}</option>'
        for value in dict.fromkeys((*forms, form))
    )
    return (
        "<!doctype html>\n"
        '<html lang="en">\n<head>\n'
        + head("Maths sandbox", _STYLE)
        + "\n"
        + ASSET_TAGS
        + "</head>\n<body>\n<main>\n"
        "<h1>Maths answer sandbox</h1>\n"
        f'<label for="question-latex">Question, as LaTeX</label>\n<input type="text" id="question-latex" value="{html.escape(question)}">\n'
        '<div id="question" aria-live="polite"></div>\n'
        f'<label for="expected">Expected answer, as LaTeX</label>\n<input type="text" id="expected" value="{html.escape(expected)}">\n'
        f'<label for="form">Answer form</label>\n<select id="form">{options}</select>\n'
        f'<div id="toolbar" role="toolbar" aria-label="Maths templates">{buttons}</div>\n'
        "<math-field id=\"answer\"></math-field>\n"
        "<label>The answer as LaTeX</label>\n<pre id=\"latex\"></pre>\n"
        "<label>The answer as the server read it</label>\n<pre id=\"read\"></pre>\n"
        '<p id="verdict" role="status"></p>\n'
        "</main>\n<script>\n" + (_SCRIPT % {"mark": MARK_PATH}) + "</script>\n</body>\n</html>\n"
    )


def register(app: FastAPI) -> None:
    @app.get(SANDBOX_PATH)
    def sandbox(request: Request) -> Response:
        params = request.query_params
        page = sandbox_page(params.get("question", ""), params.get("expected", ""), params.get("form", ""))
        return Response(page, media_type="text/html; charset=utf-8")

    @app.post(MARK_PATH)
    async def mark(request: Request) -> Response:
        raw = await request.body()
        if len(raw) > MAX_BODY:
            return JSONResponse({"error": "too long"}, status_code=413)
        try:
            body = json.loads(raw)
            expected, form, answer = body["expected"], body["form"], body["answer"]
            if not all(isinstance(item, str) for item in (expected, form, answer)):
                raise TypeError
        except (ValueError, KeyError, TypeError):
            return JSONResponse({"error": "send expected, form, and answer as text"}, status_code=400)
        try:
            maths.parse(expected)
        except maths.MathError as problem:
            return JSONResponse({"error": f"the expected answer cannot be read: {problem}"})
        if not answer.strip():
            return JSONResponse({"read": "", "kind": "none", "verdict": ""})
        try:
            verdict = maths.mark(form, expected, answer)
            read = maths.read_back(answer)
        except maths.MathError as problem:
            return JSONResponse({"error": str(problem)})
        return JSONResponse({"read": read, "kind": verdict.kind, "verdict": str(verdict)})

    @app.get(ASSET_PREFIX + "{name:path}")
    def asset(name: str) -> Response:
        found = (ASSET_DIR / name).resolve()
        if ASSET_DIR not in found.parents or not found.is_file():
            return PlainTextResponse("not found", status_code=404)
        return FileResponse(
            found,
            media_type=_TYPES.get(found.suffix, "application/octet-stream"),
            headers={"cache-control": "max-age=3600"},
        )
