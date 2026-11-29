"""The ``word_problems`` task: pools of word problems and formula problems, and the quiz that marks his model.

A task names one or more pools, each a YAML file under ``word_problem_pools/`` beside the policy,
stored, named, loaded, and identified as a parts of speech pool is. A pool has a ``name``, an
optional ``level_of_difficulty``, and ``problems``. All maths is LaTeX, read by ``policy.maths``.
The pools and each problem are checked when the policy is loaded, algebraically (the check cannot
judge whether a quantity or a step matches the problem's words).

A **word problem** has ``text``, ``variables`` (the reference solution), ``equations``,
``quantities`` (name, value, unit, ``asked``, ``places``), and ``steps``. He defines variables by
choosing the quantity each letter stands for, writes equations, and answers each asked quantity.
His equations are right when they use only his variables, have exactly one solution, and that
solution gives each variable the value of the quantity it stands for.

A **formula problem** has ``text``, ``formulas``, ``equation``, ``known``, ``isolate``, ``isolated``,
``answer`` (``value``, ``places``, ``unit``), and ``steps``. He isolates one letter and gives its
value. The isolated expression is right when it equals the reference for every value of the other
letters.

A run keeps the problems it was started with, as a capitalisation run keeps its sentences, so a
pool edited mid-attempt changes nothing. A question is stored whole on the attempt (see
``build_question``), so the attempt page needs nothing else.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal

import sympy

from policy import maths, maths_marking, parts_of_speech, sentence_pools
from policy.maths import MathError
from policy.maths_marking import FORM, RIGHT, WRONG, Marked
from policy.maths_quiz import Kind, Session, Settings
from policy.quiz import duration, is_whole, stamp

WORD_PROBLEMS = "word_problems"
LABEL = "Word problems"
DEFAULT_TIMEOUT = "3m"
WORD = "word"
FORMULA = "formula"
MAX_PLACES = 8
MAX_ROWS = 12

_BODY_KEYS = frozenset(
    {"pools", "timeout", "correct_answers_required", "minimum_questions", "maximum_questions"}
)
_WORD_KEYS = frozenset({"text", "level_of_difficulty", "variables", "equations", "quantities", "steps"})
_FORMULA_KEYS = frozenset(
    {"text", "level_of_difficulty", "formulas", "equation", "known", "isolate", "isolated", "answer", "steps"}
)
_QUANTITY_KEYS = frozenset({"name", "value", "unit", "asked", "places"})
_ANSWER_KEYS = frozenset({"value", "places", "unit"})
_STEP_KEYS = frozenset({"note", "maths"})

NO_SOLUTION = "Your equations don't have exactly one solution."
ENTER_SOMETHING = "enter an answer before submitting"


@dataclass(frozen=True)
class Problem:
    """A problem as a run stores it, and its difficulty. ``stored`` is plain data that survives JSON."""

    text: str
    difficulty: float
    stored: Mapping


# ---------------------------------------------------------------------------------------------
# Reading maths from a pool


def _nodes(text: object, where: str) -> list:
    if not isinstance(text, str) or not text.strip():
        raise ValueError(f"{where}: must be maths written in LaTeX")
    try:
        return maths.parse(text)
    except MathError as problem:
        raise ValueError(f"{where}: {text.strip()!r} cannot be read: {problem}") from None


def _symbols(node) -> set[str]:
    return {symbol.name for symbol in maths.to_sympy(node).free_symbols}


def _expression(text: object, where: str):
    """Return the SymPy expression of one expression written in LaTeX."""
    nodes = _nodes(text, where)
    if len(nodes) != 1 or nodes[0][0] in ("rel", "interval"):
        raise ValueError(f"{where}: {str(text).strip()!r} must be one expression")
    return _to_sympy(nodes[0], where)


def _to_sympy(node, where: str):
    try:
        return maths.to_sympy(node)
    except MathError as problem:
        raise ValueError(f"{where}: {problem}") from None


def _equation(text: object, where: str) -> tuple:
    """Return the two sides of an equation written in LaTeX as SymPy expressions."""
    nodes = _nodes(text, where)
    if len(nodes) != 1 or nodes[0][0] != "rel" or nodes[0][1] != "=":
        raise ValueError(f"{where}: {str(text).strip()!r} must be an equation with one =")
    return _to_sympy(nodes[0][2], where), _to_sympy(nodes[0][3], where)


def chain(text: str) -> list:
    """Return the SymPy expressions of a chain of equal expressions, ``a = b = c``. Raises ``MathError``."""
    tokens = maths.tokenise(text)
    if not tokens:
        raise MathError("the maths is empty")
    for token in tokens:
        if token[0] == "rel" and token[1] != "=":
            raise MathError("a step may only use =")
    parts = maths._split_top(tokens, "rel")
    return [maths.to_sympy(maths._parse_item(part)) for part in parts]


def _letter(value: object, where: str) -> str:
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: must be a letter")
    try:
        nodes = maths.parse(value.strip())
    except MathError:
        nodes = []
    if len(nodes) != 1 or nodes[0][0] != "sym":
        raise ValueError(f"{where}: {str(value).strip()!r} must be a letter, such as d or r_s")
    return nodes[0][1]


def _number_text(value: object, where: str) -> str:
    """Return a number a pool wrote, as LaTeX text, and check it is a real number."""
    if isinstance(value, bool) or value is None:
        raise ValueError(f"{where}: must be a number")
    if isinstance(value, int):
        text = str(value)
    elif isinstance(value, float):
        text = repr(value)
    elif isinstance(value, str) and value.strip():
        text = value.strip()
    else:
        raise ValueError(f"{where}: must be a number")
    number = _expression(text, where)
    if not _is_real_number(number):
        raise ValueError(f"{where}: {text!r} must be a single number")
    return text


def _is_real_number(value) -> bool:
    return bool(value.is_number and value.is_real is not False and not value.has(sympy.zoo, sympy.nan, sympy.I, sympy.oo))


def _check_keys(item: Mapping, allowed: frozenset, where: str) -> None:
    unknown = sorted(str(key) for key in set(item) - allowed)
    if unknown:
        raise ValueError(f"{where}: {unknown[0]}: unknown setting")


def _text(item: Mapping, key: str, where: str) -> str:
    value = item.get(key)
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"{where}: {key}: required; text")
    return value.strip()


def _list(item: Mapping, key: str, where: str) -> list:
    value = item.get(key)
    if not isinstance(value, list) or not value:
        raise ValueError(f"{where}: {key}: required; a list of one or more")
    return value


def _values(item: Mapping, key: str, where: str, *, empty: bool = False) -> dict[str, str]:
    value = item.get(key)
    if not isinstance(value, Mapping) or (not value and not empty):
        raise ValueError(f"{where}: {key}: required; a mapping of letters to numbers")
    found: dict[str, str] = {}
    for letter, number in value.items():
        name = _letter(str(letter), f"{where}: {key}")
        if name in found:
            raise ValueError(f"{where}: {key}: {name} is listed twice")
        found[name] = _number_text(number, f"{where}: {key}: {name}")
    return found


# ---------------------------------------------------------------------------------------------
# Solving


def solve_system(equations: list, letters: list[str]) -> tuple[str, dict]:
    """Solve ``equations`` (pairs of sides) for ``letters``.

    Returns ``("one", {letter: value})`` when there is exactly one real solution that gives every
    letter a number, and ``("none", {})`` or ``("many", {})`` or ``("open", {})`` otherwise, for no
    solution, more than one, and a solution that leaves a letter free.
    """
    symbols = [sympy.Symbol(name) for name in letters]
    expressions = [left - right for left, right in equations]
    try:
        found = sympy.solve(expressions, symbols, dict=True)
    except (NotImplementedError, ValueError, TypeError, ZeroDivisionError):
        return "none", {}
    real = [one for one in found if not any(value.has(sympy.I) or value.is_real is False for value in one.values())]
    if not real:
        return "none", {}
    if len(real) > 1:
        return "many", {}
    one = real[0]
    if set(one) != set(symbols) or any(value.free_symbols for value in one.values()):
        return "open", {}
    return "one", {symbol.name: value for symbol, value in one.items()}


def _holds(chained: list, values: Mapping, where: str, text: str) -> None:
    """Raise unless every expression of a chain is equal when the letters take ``values``."""
    wanted = {sympy.Symbol(name): value for name, value in values.items()}
    numbers = []
    for expression in chained:
        missing = sorted(symbol.name for symbol in expression.free_symbols if symbol not in wanted)
        if missing:
            raise ValueError(f"{where}: {text!r} uses {missing[0]}, which has no value in this problem")
        numbers.append(expression.subs(wanted))
    for before, after in zip(numbers, numbers[1:]):
        if not maths._equal(before, after):
            raise ValueError(f"{where}: {text!r} does not hold for the solution")


def _steps(item: Mapping, values: Mapping, where: str) -> list[dict]:
    """Check the steps of a problem and return them as stored. Each step's maths must hold for ``values``."""
    steps = []
    for number, raw in enumerate(_list(item, "steps", where), start=1):
        here = f"{where}: steps entry {number}"
        if not isinstance(raw, Mapping):
            raise ValueError(f"{here}: must be a mapping with note and maths")
        _check_keys(raw, _STEP_KEYS, here)
        note = _text(raw, "note", here)
        step = {"note": note}
        if "maths" in raw:
            text = raw["maths"]
            if not isinstance(text, str) or not text.strip():
                raise ValueError(f"{here}: maths: must be maths written in LaTeX")
            try:
                chained = chain(text)
            except MathError as problem:
                raise ValueError(f"{here}: maths: {text.strip()!r} cannot be read: {problem}") from None
            _holds(chained, values, f"{here}: maths", text.strip())
            step["maths"] = text.strip()
        steps.append(step)
    return steps


def _difficulty(item: Mapping, pool_difficulty: float, where: str) -> float:
    if "level_of_difficulty" not in item:
        return pool_difficulty
    return sentence_pools.parse_difficulty(item["level_of_difficulty"], f"{where}: level_of_difficulty")


# ---------------------------------------------------------------------------------------------
# Checking a problem


def _pool_problem(item: object, pool_difficulty: float, _filter: object, where: str) -> Problem:
    if not isinstance(item, Mapping):
        raise ValueError(f"{where}: must be a mapping: a word problem or a formula problem")
    word = bool({"variables", "equations", "quantities"} & set(item))
    formula = bool({"formulas", "equation", "known", "isolate", "isolated", "answer"} & set(item))
    if word == formula:
        raise ValueError(
            f"{where}: must be a word problem (variables, equations, quantities) "
            "or a formula problem (formulas, equation, known, isolate, isolated, answer)"
        )
    if word:
        stored = _word_problem(item, pool_difficulty, where)
    else:
        stored = _formula_problem(item, pool_difficulty, where)
    return Problem(stored["text"], stored["level"], stored)


def _quantity_value(text: str, solution: Mapping, where: str):
    expression = _expression(text, where)
    wanted = {sympy.Symbol(name): value for name, value in solution.items()}
    missing = sorted(symbol.name for symbol in expression.free_symbols if symbol not in wanted)
    if missing:
        raise ValueError(f"{where}: uses {missing[0]}, which is not one of the problem's variables")
    value = expression.subs(wanted)
    if not _is_real_number(value):
        raise ValueError(f"{where}: does not work out to a single number")
    return value


def _word_problem(item: Mapping, pool_difficulty: float, where: str) -> dict:
    _check_keys(item, _WORD_KEYS, where)
    text = _text(item, "text", where)
    level = _difficulty(item, pool_difficulty, where)
    variables = _values(item, "variables", where)
    reference = {name: _expression(number, f"{where}: variables: {name}") for name, number in variables.items()}
    equations = []
    sides = []
    for number, raw in enumerate(_list(item, "equations", where), start=1):
        here = f"{where}: equations entry {number}"
        sides.append(_equation(raw, here))
        equations.append(raw.strip())
        used = {symbol.name for side in sides[-1] for symbol in side.free_symbols}
        stray = sorted(used - set(variables))
        if stray:
            raise ValueError(f"{here}: uses {stray[0]}, which is not one of the problem's variables")
    state, solved = solve_system(sides, sorted(variables))
    if state == "many":
        raise ValueError(f"{where}: equations: the equations have more than one solution")
    if state != "one":
        raise ValueError(f"{where}: equations: the equations do not have exactly one solution")
    for name in sorted(variables):
        if not maths._equal(solved[name], reference[name]):
            shown = ", ".join(f"{letter} = {solved[letter]}" for letter in sorted(variables))
            raise ValueError(f"{where}: variables: The equations' solution is {shown}.")
    quantities = []
    names: dict[str, int] = {}
    for number, raw in enumerate(_list(item, "quantities", where), start=1):
        here = f"{where}: quantities entry {number}"
        if not isinstance(raw, Mapping):
            raise ValueError(f"{here}: must be a mapping with name and value")
        _check_keys(raw, _QUANTITY_KEYS, here)
        name = _text(raw, "name", here)
        if name.casefold() in names:
            raise ValueError(f"{here}: name: {name!r} is the same as entry {names[name.casefold()]}")
        names[name.casefold()] = number
        value_text = raw.get("value")
        if isinstance(value_text, bool) or value_text is None:
            raise ValueError(f"{here}: value: required; maths written in LaTeX")
        value_text = str(value_text).strip() if not isinstance(value_text, float) else repr(value_text)
        _quantity_value(value_text, reference, f"{here}: value")
        quantity: dict = {"name": name, "value": value_text, "unit": "", "asked": False, "places": None}
        if "unit" in raw:
            if not isinstance(raw["unit"], str):
                raise ValueError(f"{here}: unit: must be text")
            quantity["unit"] = raw["unit"].strip()
        if "asked" in raw:
            if not isinstance(raw["asked"], bool):
                raise ValueError(f"{here}: asked: must be true or false")
            quantity["asked"] = raw["asked"]
        if "places" in raw:
            places = raw["places"]
            if not is_whole(places) or not 0 <= places <= MAX_PLACES:
                raise ValueError(f"{here}: places: must be a whole number from 0 to {MAX_PLACES}")
            quantity["places"] = int(places)
        quantities.append(quantity)
    if not any(quantity["asked"] for quantity in quantities):
        raise ValueError(f"{where}: quantities: no quantity is asked: set asked: true on at least one")
    stored = {
        "kind": WORD,
        "text": text,
        "level": level,
        "variables": variables,
        "equations": equations,
        "quantities": quantities,
    }
    for number, quantity in enumerate(quantities, start=1):
        if quantity["asked"]:
            _expected(stored, quantity, f"{where}: quantities entry {number}")
    stored["steps"] = _steps(item, reference, where)
    return stored


def _formula_problem(item: Mapping, pool_difficulty: float, where: str) -> dict:
    _check_keys(item, _FORMULA_KEYS, where)
    text = _text(item, "text", where)
    level = _difficulty(item, pool_difficulty, where)
    formulas = []
    for number, raw in enumerate(_list(item, "formulas", where), start=1):
        _nodes(raw, f"{where}: formulas entry {number}")
        formulas.append(raw.strip())
    known = _values(item, "known", where, empty=True)
    isolate = _letter(item.get("isolate"), f"{where}: isolate")
    if isolate in known:
        raise ValueError(f"{where}: known: {isolate} is the letter to isolate, so it has no known value")
    left, right = _equation(item.get("equation"), f"{where}: equation")
    equation = item["equation"].strip()
    used = {symbol.name for side in (left, right) for symbol in side.free_symbols}
    if isolate not in used:
        raise ValueError(f"{where}: equation: does not use {isolate}")
    unknown = sorted(used - set(known) - {isolate})
    if unknown:
        raise ValueError(f"{where}: equation: {unknown[0]} has no value in known")
    target, isolated = _equation(item.get("isolated"), f"{where}: isolated")
    if target != sympy.Symbol(isolate):
        raise ValueError(f"{where}: isolated: must have {isolate} alone on the left")
    if sympy.Symbol(isolate) in isolated.free_symbols:
        raise ValueError(f"{where}: isolated: {isolate} must not be on the right as well")
    unknown = sorted({symbol.name for symbol in isolated.free_symbols} - set(known))
    if unknown:
        raise ValueError(f"{where}: isolated: {unknown[0]} has no value in known")
    try:
        gives = sympy.solve(left - right, sympy.Symbol(isolate))
    except (NotImplementedError, ValueError, TypeError):
        gives = []
    if not gives:
        raise ValueError(f"{where}: equation: cannot be solved for {isolate}")
    if not any(maths._equal(one, isolated) for one in gives):
        shown = " or ".join(f"{isolate} = {one}" for one in gives)
        raise ValueError(f"{where}: isolated: is not equal to the equation, which gives {shown}")
    answer = item.get("answer")
    if not isinstance(answer, Mapping):
        raise ValueError(f"{where}: answer: required; a mapping with value, places, and unit")
    _check_keys(answer, _ANSWER_KEYS, f"{where}: answer")
    if _letter(answer.get("value"), f"{where}: answer: value") != isolate:
        raise ValueError(f"{where}: answer: value must be {isolate}, the letter to isolate")
    places = answer.get("places")
    if not is_whole(places) or not 0 <= places <= MAX_PLACES:
        raise ValueError(f"{where}: answer: places: required; a whole number from 0 to {MAX_PLACES}")
    unit = answer.get("unit", "")
    if not isinstance(unit, str):
        raise ValueError(f"{where}: answer: unit: must be text")
    wanted = {sympy.Symbol(name): _expression(number, where) for name, number in known.items()}
    value = isolated.subs(wanted)
    if not _is_real_number(value):
        raise ValueError(f"{where}: answer: {isolate} does not work out to a single number")
    stored = {
        "kind": FORMULA,
        "text": text,
        "level": level,
        "formulas": formulas,
        "equation": equation,
        "known": known,
        "isolate": isolate,
        "isolated": item["isolated"].strip(),
        "answer": {"value": isolate, "places": int(places), "unit": unit.strip()},
    }
    _expected(stored, stored["answer"], f"{where}: answer")
    stored["steps"] = _steps(item, {**{name: _expression(number, where) for name, number in known.items()}, isolate: value}, where)
    return stored


def _round(value, places: int) -> str:
    """Return ``value`` to ``places`` decimal places, rounding half up."""
    return str(Decimal(str(sympy.N(value, 40))).quantize(Decimal(1).scaleb(-places), rounding=ROUND_HALF_UP))


def _expected(problem: Mapping, quantity: Mapping, where: str) -> dict:
    """Return the form, expected LaTeX, and shown text of an answer. Raises unless it can be given right."""
    places = quantity.get("places")
    if problem["kind"] == WORD:
        value = _quantity_value(quantity["value"], _reference(problem), where)
    else:
        value = _formula_value(problem)
    form = "exact" if places is None else f"decimal:{places}"
    latex = sympy.latex(value)
    shown = latex
    if places is not None:
        shown = _round(value, places)
    try:
        verdict = maths_marking.mark_answers(form, [latex], [shown if places is not None else latex], None)
    except MathError as problem:
        raise ValueError(f"{where}: its answer {latex} cannot be marked: {problem}") from None
    if verdict.kind != RIGHT:
        raise ValueError(f"{where}: its answer {latex} cannot be written in simplest form for the answer form")
    return {"form": form, "latex": latex, "shown": shown}


def _reference(problem: Mapping) -> dict:
    """Return the reference solution of a word problem as SymPy numbers."""
    return {name: _expression(number, "variables") for name, number in problem["variables"].items()}


def _formula_value(problem: Mapping):
    wanted = {sympy.Symbol(name): _expression(number, "known") for name, number in problem["known"].items()}
    _, isolated = _equation(problem["isolated"], "isolated")
    return isolated.subs(wanted)


# ---------------------------------------------------------------------------------------------
# The body and its settings


POOLS = parts_of_speech.PoolKind(
    _BODY_KEYS,
    DEFAULT_TIMEOUT,
    sentence_pools.WORD_PROBLEMS_DIR,
    _pool_problem,
    filtered=False,
    inline=False,
)


def check_fields(body: Mapping) -> object:
    """Check a word problems task body without reading pool files."""
    if not isinstance(body, Mapping):
        raise ValueError("body must be a mapping")
    return parts_of_speech.parse_pooled_fields(body, None, None, POOLS)


def _is_snapshot(body: Mapping) -> bool:
    listed = body.get("problems")
    return (
        isinstance(listed, list)
        and bool(listed)
        and all(isinstance(item, Mapping) and item.get("kind") in (WORD, FORMULA) for item in listed)
    )


def parse_settings(body: Mapping) -> Settings:
    """Check a word problems task body and its pools as the policy load does, or read a run's stored settings."""
    if not isinstance(body, Mapping):
        raise ValueError("body must be a mapping")
    if _is_snapshot(body):
        return _parse_snapshot(body)
    found = parts_of_speech.parse_pooled_fields(body, parts_of_speech.resolve_pools(body, None, POOLS), None, POOLS)
    fields = {"pools": list(found.pool_names), "problems": [dict(problem.stored) for problem in found.sentences]}
    return Settings(fields, found.timeout, found.required, found.minimum_questions, found.maximum_questions)


def _parse_snapshot(body: Mapping) -> Settings:
    listed = body["problems"]
    for number, item in enumerate(listed, start=1):
        if not isinstance(item.get("text"), str) or not isinstance(item.get("level"), (int, float)):
            raise ValueError(f"problems entry {number}: text and level are required")
        if not isinstance(item.get("steps"), list):
            raise ValueError(f"problems entry {number}: steps are required")
    size = len(listed)
    timeout = duration(body.get("timeout", DEFAULT_TIMEOUT), "timeout")
    required = body.get("correct_answers_required", parts_of_speech.default_required(size))
    least = body.get("minimum_questions", required)
    most = body.get("maximum_questions", size)
    for field, value in (("correct_answers_required", required), ("minimum_questions", least), ("maximum_questions", most)):
        if not is_whole(value) or not 1 <= value <= size:
            raise ValueError(f"{field}: must be a whole number from 1 to {size}")
    pools = body.get("pools")
    names = [str(item) for item in pools] if isinstance(pools, list) else []
    return Settings({"pools": names, "problems": [dict(item) for item in listed]}, timeout, int(required), int(least), int(most))


# ---------------------------------------------------------------------------------------------
# A question


def build_question(problem: Mapping) -> dict:
    """Return what a question records of its problem: what the page shows, and what marks it.

    ``kind`` is ``word`` or ``formula``. The reference (``variables``, ``equations``, ``isolated``,
    ``answers``, ``steps``) is never sent to the page until the question has ended. ``answers`` holds the
    expected LaTeX of each asked quantity (a formula problem's one answer), ``forms`` their answer forms,
    and ``shown`` the answers as the child sees them.
    """
    made = {
        "kind": problem["kind"],
        "text": problem["text"],
        "latex": problem["text"],
        "prompt": "",
        "letter": None,
        "pattern": "word_problem" if problem["kind"] == WORD else "formula_problem",
        "level": problem["level"],
        "steps": [{"note": step["note"], "latex": step.get("maths", "")} for step in problem["steps"]],
    }
    if problem["kind"] == WORD:
        quantities = problem["quantities"]
        asked = [quantity for quantity in quantities if quantity["asked"]]
        expected = [_expected(problem, quantity, "question") for quantity in asked]
        made.update(
            quantities=[
                {"name": q["name"], "value": q["value"], "unit": q["unit"], "asked": q["asked"], "places": q["places"]}
                for q in quantities
            ],
            variables=dict(problem["variables"]),
            equations=list(problem["equations"]),
        )
    else:
        expected = [_expected(problem, problem["answer"], "question")]
        made.update(
            formulas=list(problem["formulas"]),
            equation=problem["equation"],
            known=dict(problem["known"]),
            isolate=problem["isolate"],
            isolated=problem["isolated"],
            answer=dict(problem["answer"]),
        )
    made.update(
        answers=[one["latex"] for one in expected],
        forms=[one["form"] for one in expected],
        shown=[one["shown"] for one in expected],
        form=expected[0]["form"],
    )
    return made


def _stands_for(question: Mapping) -> list[dict]:
    """Return the quantity each reference variable stands for, where a quantity is just that letter."""
    found = []
    for letter in question["variables"]:
        for quantity in question["quantities"]:
            try:
                nodes = maths.parse(quantity["value"])
            except MathError:
                continue
            if nodes == [("sym", letter)]:
                found.append({"letter": letter, "name": quantity["name"]})
                break
    return found


def _asked(question: Mapping) -> list[dict]:
    return [quantity for quantity in question["quantities"] if quantity["asked"]]


# ---------------------------------------------------------------------------------------------
# Marking


def _read_given(text: str, name: str):
    """Return the nodes of one answer, or raise ``ValueError`` saying which cannot be read."""
    try:
        return maths_marking.read_answers([text])
    except MathError as problem:
        raise ValueError(f"your answer for {name} cannot be read: {problem}") from None


def _mark_answer(form: str, expected: str, given: str, name: str) -> Marked:
    if not given.strip():
        return Marked(WRONG)
    try:
        return maths_marking.mark_answers(form, [expected], [given], None)
    except MathError as problem:
        raise ValueError(f"your answer for {name} cannot be read: {problem}") from None


def mark_word(question: Mapping, tried: Mapping) -> Marked:
    """Mark a try at a word problem: his variables, his equations, and his answers.

    Raises ``ValueError`` for a try that is refused and uses no try: an equation or answer that cannot
    be read, a letter used but not defined, or a variable row left unfinished.
    """
    rows = tried["variables"]
    letters: list[str] = []
    for row in rows:
        name = row["letter"]
        if name == "":
            raise ValueError("type a letter for each variable")
        if row["quantity"] is None:
            raise ValueError(f"choose what {name} stands for")
        try:
            letter = _letter(name, "variable")
        except ValueError:
            raise ValueError(f"{name!r} cannot be a variable: use a letter such as d") from None
        if letter in letters:
            raise ValueError(f"{letter} is defined more than once")
        letters.append(letter)
    if not letters:
        raise ValueError("define at least one variable")
    if not tried["equations"]:
        raise ValueError("write at least one equation")
    sides = []
    for number, text in enumerate(tried["equations"], start=1):
        try:
            nodes = maths.parse(text)
            for node in nodes:
                if node[0] != "rel" or node[1] != "=":
                    raise ValueError(f"equation {number} needs an = sign")
                sides.append((maths.to_sympy(node[2]), maths.to_sympy(node[3])))
        except MathError as problem:
            raise ValueError(f"equation {number} cannot be read: {problem}") from None
    used = sorted({symbol.name for left, right in sides for symbol in (left - right).free_symbols} - set(letters))
    if used:
        raise ValueError(f"the letter {used[0]} is in your equations but is not one of your variables")
    asked = _asked(question)
    for text, quantity in zip(tried["answers"], asked):
        _read_given(text, quantity["name"])
    state, solved = solve_system(sides, letters)
    if state != "one":
        return Marked(WRONG, NO_SOLUTION)
    reference = _reference(question)
    for letter, row in zip(letters, rows):
        quantity = question["quantities"][row["quantity"]]
        value = _quantity_value(quantity["value"], reference, quantity["name"])
        if not maths._equal(solved[letter], value):
            return Marked(WRONG, f"Your equations give the wrong value for {quantity['name']}.")
    verdicts = [
        _mark_answer(form, expected, given, quantity["name"])
        for form, expected, given, quantity in zip(question["forms"], question["answers"], tried["answers"], asked)
    ]
    plural = "answers" if len(verdicts) > 1 else "answer"
    if any(verdict.kind == WRONG for verdict in verdicts):
        return Marked(WRONG, f"Your equations are right. Check your {plural}.")
    for verdict in verdicts:
        if verdict.kind == FORM:
            return verdict
    return Marked(RIGHT)


def mark_formula(question: Mapping, tried: Mapping) -> Marked:
    """Mark a try at a formula problem: the isolated expression, and the answer."""
    isolate = question["isolate"]
    given = tried["isolated"].strip()
    answer = tried["answer"].strip()
    if not given and not answer:
        raise ValueError(ENTER_SOMETHING)
    if answer:
        _read_given(answer, isolate)
    isolated_ok = False
    if given:
        try:
            nodes = maths.parse(given)
        except MathError as problem:
            raise ValueError(f"your expression for {isolate} cannot be read: {problem}") from None
        if len(nodes) != 1 or nodes[0][0] == "interval":
            raise ValueError(f"write one expression for {isolate}")
        node = nodes[0]
        if node[0] == "rel":
            node = node[3] if node[1] == "=" and node[2] == ("sym", isolate) else None
        if node is not None:
            try:
                his = maths.to_sympy(node)
            except MathError as problem:
                raise ValueError(f"your expression for {isolate} cannot be read: {problem}") from None
            _, reference = _equation(question["isolated"], "isolated")
            isolated_ok = maths._equal(his, reference)
    marked = _mark_answer(question["form"], question["answers"][0], answer, isolate)
    if not isolated_ok:
        if marked.kind == RIGHT or marked.kind == FORM:
            return Marked(WRONG, f"Your expression for {isolate} is not right yet.")
        return Marked(WRONG, f"Neither your expression for {isolate} nor your answer is right yet.")
    if marked.kind == WRONG:
        return Marked(WRONG, "Your expression is right. Check your answer.")
    return marked


# ---------------------------------------------------------------------------------------------
# The session


class WordSession(Session):
    """The word problems record on one attempt: problems drawn from the pools, and tries that hold a whole model."""

    def remaining(self) -> list[int]:
        asked = set(self.detail["runs"][-1].get("asked") or [])
        return [index for index in range(len(self.settings.fields["problems"])) if index not in asked]

    def issue(self, now: datetime) -> dict:
        """Return the open question, or draw the next problem uniformly from those not yet asked."""
        self.visit(now)
        pending = self.pending
        if pending is not None:
            return pending
        remaining = self.remaining()
        if self.verdict() is not None or not remaining:
            raise ValueError("this run is finished")
        index = remaining[self.rng.randrange(len(remaining))]
        self.detail["runs"][-1].setdefault("asked", []).append(index)
        made = build_question(self.settings.fields["problems"][index])
        question = {
            "run": self.run,
            "index": index,
            "type": WORD_PROBLEMS,
            **made,
            "tries": [],
            "outcome": None,
            "correct_try": None,
            "points": None,
            "allowed_ms": sentence_pools.allowed_ms(made["level"], self.settings.timeout),
            "issued": stamp(now),
        }
        self.questions.append(question)
        self.touch(now)
        return question

    def read_fields(self, sent: object):
        """Return the try as sent, checked for shape and cleaned. What he got wrong is for ``mark`` to refuse."""
        pending = self.pending
        if not isinstance(sent, Mapping):
            raise ValueError("a try holds the variables, equations, and answers")
        if pending["kind"] == FORMULA:
            fields = {key: sent.get(key, "") for key in ("isolated", "answer")}
            if not all(isinstance(value, str) for value in fields.values()):
                raise ValueError("a try holds the isolated expression and the answer as text")
            fields = {key: value.strip() for key, value in fields.items()}
            if any(len(value) > maths.MAX_LENGTH for value in fields.values()):
                raise ValueError("an answer is too long")
            return fields
        rows, equations, answers = sent.get("variables"), sent.get("equations"), sent.get("answers")
        if not (isinstance(rows, list) and isinstance(equations, list) and isinstance(answers, list)):
            raise ValueError("a try holds the variables, equations, and answers")
        count = len(pending["quantities"])
        variables = []
        for row in rows:
            letter = row.get("letter") if isinstance(row, Mapping) else None
            at = row.get("quantity") if isinstance(row, Mapping) else None
            if not isinstance(letter, str) or not (at is None or (is_whole(at) and 0 <= at < count)):
                raise ValueError("a variable names a letter and one of the problem's quantities")
            letter = letter.strip()
            if letter or at is not None:
                variables.append({"letter": letter, "quantity": None if at is None else int(at)})
        if not all(isinstance(item, str) for item in equations + answers) or len(answers) != len(_asked(pending)):
            raise ValueError("a try holds each equation and each answer as text")
        equations = [item.strip() for item in equations if item.strip()]
        answers = [item.strip() for item in answers]
        if len(variables) > MAX_ROWS or len(equations) > MAX_ROWS:
            raise ValueError(f"there are more than {MAX_ROWS} variables or equations")
        if any(len(item) > maths.MAX_LENGTH for item in equations + answers):
            raise ValueError("an equation or answer is too long")
        return {"variables": variables, "equations": equations, "answers": answers}

    def typed(self, fields):
        """Return the try when anything is filled in, and nothing when it is empty."""
        if "variables" in fields:
            return fields if fields["variables"] or fields["equations"] or any(fields["answers"]) else None
        return fields if any(fields.values()) else None

    def mark(self, question: Mapping, fields) -> Marked:
        if question["kind"] == FORMULA:
            return mark_formula(question, fields)
        return mark_word(question, fields)

    def question_view(self, question: Mapping) -> dict:
        view = {"kind": question["kind"], "text": question["text"]}
        if question["kind"] == WORD:
            quantities = [
                {"name": q["name"], "unit": q["unit"], "asked": q["asked"], "places": q["places"]}
                for q in question["quantities"]
            ]
            return {**view, "quantities": quantities}
        answer = question["answer"]
        return {
            **view,
            "formulas": question["formulas"],
            "isolate": question["isolate"],
            "unit": answer["unit"],
            "places": answer["places"],
        }

    def solution(self, question: Mapping) -> dict:
        """Return what the page shows once a question has ended: right equations, the answers, and the steps."""
        steps = [dict(step) for step in question["steps"]]
        if question["kind"] == WORD:
            names = [(q["name"], q["unit"]) for q in _asked(question)]
            return {
                "kind": WORD,
                "variables": _stands_for(question),
                "equations": list(question["equations"]),
                "answers": [
                    {"name": name, "latex": shown, "unit": unit}
                    for (name, unit), shown in zip(names, question["shown"])
                ],
                "steps": steps,
            }
        return {
            "kind": FORMULA,
            "equations": [question["isolated"]],
            "answers": [
                {"name": question["isolate"], "latex": question["shown"][0], "unit": question["answer"]["unit"]}
            ],
            "steps": steps,
        }


def _never_generated(fields: Mapping, rng) -> dict:
    raise RuntimeError("word problems are drawn from pools, not generated")


KIND = Kind(
    type=WORD_PROBLEMS,
    label=LABEL,
    keys=_BODY_KEYS | {"problems"},
    default_timeout=DEFAULT_TIMEOUT,
    parse_fields=lambda body: {},
    generate=_never_generated,
    settings=parse_settings,
    fields=check_fields,
    session=WordSession,
    page="policy.word_problems_page",
)
