"""The ``inequalities`` task: generated inequalities to solve, each with a worked solution.

A task's body lists ``patterns``, each a question shape with a fixed method of solution and a
``weight``, the ``solutions`` kinds the end points may have (``integer``, ``fraction`` and ``root``),
and the ``answer_form``: ``inequality``, ``interval``, ``both`` (the default), or ``mixed``, which
asks one of the first two at random for each question.

Like the equations, every pattern builds its question from its answer, or draws numbers and keeps
the draw when the end points are tidy, and returns the question and its worked solution together.
``generate`` then adds what is asked, the answers in both forms, and the answer fields.

Marking is here too (``mark``): the child's inequality or interval is read as bounds on the letter, so
``-1 <= x`` and ``x >= -1`` are the same answer and ``26/5 < x <= 18`` is two bounds. Each bound is
judged for its end point, its direction, and whether the end point is included, and the first
of those that is wrong gives the one hint of a wrong try.

To add a pattern, write a builder ``build(rng, kind, letter) -> dict`` and give it a line in
``PATTERNS``. See ``Pattern``.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from fractions import Fraction

import sympy

from policy import maths
from policy.maths import MathError
from policy.maths_equations import (
    LETTERS,
    NOT_CUBES,
    NOT_SQUARES,
    coefficient,
    expression,
    fits,
    number,
    search,
    signed,
    simplified_root,
    step,
)
from policy.maths_marking import FORM, RIGHT, WRONG, Marked, _form_hint, hint_letter
from policy.maths_quiz import Kind, Session
from policy.quiz import is_whole

INEQUALITIES = "inequalities"
LABEL = "Inequalities"
DEFAULT_TIMEOUT = "3m"
DEFAULT_SOLUTIONS = ("integer", "fraction")
SOLUTION_KINDS = ("integer", "fraction", "root")
ANSWER_FORMS = ("inequality", "interval", "both", "mixed")
DEFAULT_FORM = "both"

# Added to the prompt when an end point may be a fraction or a root, which must then be in simplest form.
SIMPLEST = " Give the end points in simplest form."
PROMPTS = {
    "inequality": "Solve. Write your answer as an inequality.",
    "interval": "Solve. Write your answer in interval notation.",
    "both": "Solve. Write your answer as an inequality and in interval notation.",
}
FIELD_LABELS = {"both": ["Inequality", "Interval"]}

NEED_BRACKETS = "write the interval with a bracket at each end, such as [-1, ∞)"
NEED_INEQUALITY = "write the answer as an inequality, such as x ≥ -1"
INFINITY_HINT = "∞ always takes a round bracket."
HINT_END_POINT = "Check the end point."
HINT_DIRECTION = "Check which way the inequality points."
HINT_INCLUDED = "Check whether the end point is included."

# Extra toolbar buttons for the question screen. ``typed`` buttons are pressed like keys, so a
# bracket pairs up with the one before it the way typing does.
TOOLS = (
    {"label": "≤", "text": "\\le", "typed": False, "title": "less than or equal to", "keys": "<="},
    {"label": "≥", "text": "\\ge", "typed": False, "title": "greater than or equal to", "keys": ">="},
    {"label": "∞", "text": "\\infty", "typed": False, "title": "infinity", "keys": "infty"},
    {"label": "(", "text": "(", "typed": True, "title": "round bracket, open", "keys": "("},
    {"label": ")", "text": ")", "typed": True, "title": "round bracket, close", "keys": ")"},
    {"label": "[", "text": "[", "typed": True, "title": "square bracket, open", "keys": "["},
    {"label": "]", "text": "]", "typed": True, "title": "square bracket, close", "keys": "]"},
)

OPS = {"<": "<", "<=": "\\le ", ">": ">", ">=": "\\ge "}
FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
REVERSES = "Dividing by a negative reverses the inequality."
_BODY_KEYS = frozenset({"patterns", "solutions", "answer_form"})
_PATTERN_KEYS = frozenset({"pattern", "weight"})

End = tuple[str, bool]  # an end point as LaTeX, and whether it is included


@dataclass(frozen=True)
class Pattern:
    """A question shape: its time multiplier, the solution kinds it can give, and its builder."""

    name: str
    level: float
    kinds: tuple[str, ...]
    build: Callable[[random.Random, str, str], dict]


# ---------------------------------------------------------------------------------------------
# LaTeX


def rel(left: str, op: str, right: str) -> str:
    return f"{left}{OPS[op]}{right}"


def frac(top: str, bottom: str) -> str:
    return f"\\frac{{{top}}}{{{bottom}}}"


def writer(x_left: bool) -> Callable[[str, str, str], str]:
    """Return ``w(x_side, op, other)``, writing the relation with the letter's side first or last."""

    def write(x_side: str, op: str, other: str) -> str:
        return rel(x_side, op, other) if x_left else rel(other, FLIP[op], x_side)

    return write


def chain(parts: list[str], ops: list[str]) -> str:
    return f"{parts[0]}{OPS[ops[0]]}{parts[1]}{OPS[ops[1]]}{parts[2]}"


def move(value: int, symbol: str = "") -> str:
    """Return how to take the term ``value`` times ``symbol`` away from both sides ("Subtract 8", "Add 3x")."""
    shown = coefficient(abs(value), symbol)
    return f"Subtract {shown} from both sides" if value > 0 else f"Add {shown} to both sides"


def single(op: str, end: str) -> tuple[End | None, End | None]:
    """Return ``(lower, upper)`` for the answer ``letter op end``."""
    closed = op in ("<=", ">=")
    return ((end, closed), None) if op in (">", ">=") else (None, (end, closed))


def inequality_text(letter: str, lower: End | None, upper: End | None) -> str:
    def less(end: End) -> str:
        return "\\le " if end[1] else "<"

    if lower and upper:
        return f"{lower[0]}{less(lower)}{letter}{less(upper)}{upper[0]}"
    if lower:
        return f"{letter}{'\\ge ' if lower[1] else '>'}{lower[0]}"
    return f"{letter}{less(upper)}{upper[0]}"


def interval_text(lower: End | None, upper: End | None) -> str:
    start = f"{'[' if lower[1] else '('}{lower[0]}" if lower else "(-\\infty"
    stop = f"{upper[0]}{']' if upper[1] else ')'}" if upper else "\\infty)"
    return f"{start}, {stop}"


def picked_op(rng: random.Random) -> str:
    return rng.choice(("<", "<=", ">", ">="))


# ---------------------------------------------------------------------------------------------
# The patterns. Each returns ``latex``, ``steps``, ``lower`` and ``upper``.


def one_step(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        op = picked_op(rng)
        x_left = rng.random() < 0.7
        w = writer(x_left)
        variant = "multiply" if kind == "fraction" else rng.choice(("add", "subtract", "multiply", "divide"))
        if variant in ("add", "subtract"):
            a = rng.randint(2, 15)
            b = signed(rng, 2, 20)
            sign = a if variant == "add" else -a
            value = Fraction(b - sign)
            if not fits(value, "integer"):
                return None
            steps = [
                step(
                    f"{'Subtract' if variant == 'add' else 'Add'} {a} {'from' if variant == 'add' else 'to'} both sides",
                    w(expression([(1, letter), (sign, ""), (-sign, "")]), op, expression([(b, ""), (-sign, "")])),
                ),
                step("Simplify", w(letter, op, number(value))),
            ]
            return {
                "latex": w(expression([(1, letter), (sign, "")]), op, number(b)),
                "steps": steps,
                "bound": (op, number(value)),
            }
        if variant == "multiply":
            k = rng.randint(2, 12)
            b = signed(rng, 1, 40)
            value = Fraction(b, k)
            if not fits(value, kind):
                return None
            steps = [
                step(f"Divide both sides by {k}", w(frac(coefficient(k, letter), str(k)), op, frac(number(b), str(k)))),
                step("Simplify", w(letter, op, number(value))),
            ]
            return {"latex": w(coefficient(k, letter), op, number(b)), "steps": steps, "bound": (op, number(value))}
        k = rng.randint(2, 9)
        b = signed(rng, 1, 9)
        value = Fraction(b * k)
        if not fits(value, "integer"):
            return None
        steps = [
            step(f"Multiply both sides by {k}", w(f"{frac(letter, str(k))}\\cdot {k}", op, f"{number(b)}\\cdot {k}")),
            step("Simplify", w(letter, op, number(value))),
        ]
        return {"latex": w(frac(letter, str(k)), op, number(b)), "steps": steps, "bound": (op, number(value))}

    made = search(draw, "one_step")
    lower, upper = single(*made.pop("bound"))
    return {**made, "lower": lower, "upper": upper}


def negative_coefficient(rng: random.Random, kind: str, letter: str) -> dict:
    flip = rng.random() < 0.5

    def draw_flip():
        op = picked_op(rng)
        w = writer(rng.random() < 0.5)
        k = rng.randint(2, 9)
        b = signed(rng, 1, 15)
        c = signed(rng, 1, 40)
        value = Fraction(c - b, -k)
        if not fits(value, kind):
            return None
        flipped = FLIP[op]
        steps = [
            step(move(b), w(expression([(-k, letter), (b, ""), (-b, "")]), op, expression([(c, ""), (-b, "")]))),
            step("Simplify", w(coefficient(-k, letter), op, number(c - b))),
            step(
                f"Divide both sides by {-k}. {REVERSES}",
                w(frac(coefficient(-k, letter), str(-k)), flipped, frac(number(c - b), str(-k))),
            ),
            step("Simplify", w(letter, flipped, number(value))),
        ]
        return {"latex": w(expression([(-k, letter), (b, "")]), op, number(c)), "steps": steps, "bound": (flipped, number(value))}

    def draw_keep():
        # The letter is collected where its coefficient is positive, so nothing is divided by a negative.
        op = picked_op(rng)
        a = rng.randint(2, 7)
        c = rng.randint(2, 7)
        b = signed(rng, 1, 12)
        d = signed(rng, 1, 12)
        value = Fraction(b - d, a + c)
        if not fits(value, kind):
            return None
        steps = [
            step(
                f"Add {a}{letter} to both sides, so the {letter} term stays positive",
                rel(expression([(-a, letter), (b, ""), (a, letter)]), op, expression([(c, letter), (d, ""), (a, letter)])),
            ),
            step("Simplify", rel(number(b), op, expression([(a + c, letter), (d, "")]))),
            step(move(d), rel(expression([(b, ""), (-d, "")]), op, expression([(a + c, letter), (d, ""), (-d, "")]))),
            step("Simplify", rel(number(b - d), op, coefficient(a + c, letter))),
            step(f"Divide both sides by {a + c}", rel(frac(number(b - d), str(a + c)), op, frac(coefficient(a + c, letter), str(a + c)))),
            step("Simplify", rel(number(value), op, letter)),
        ]
        return {
            "latex": rel(expression([(-a, letter), (b, "")]), op, expression([(c, letter), (d, "")])),
            "steps": steps,
            "bound": (FLIP[op], number(value)),
        }

    made = search(draw_flip if flip else draw_keep, "negative_coefficient")
    lower, upper = single(*made.pop("bound"))
    return {**made, "lower": lower, "upper": upper}


def brackets(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        op = picked_op(rng)
        w = writer(rng.random() < 0.7)
        k = rng.randint(2, 9)
        c = signed(rng, 1, 9)
        m = signed(rng, 1, 6)
        d = signed(rng, 1, 20)
        total = k - m
        if total == 0:
            return None
        value = Fraction(d - k * c, total)
        if not fits(value, kind):
            return None
        kc = k * c
        steps = [
            step("Expand the brackets", w(expression([(k, letter), (kc, "")]), op, expression([(m, letter), (d, "")]))),
            step(
                move(m, letter),
                w(expression([(k, letter), (kc, ""), (-m, letter)]), op, expression([(m, letter), (d, ""), (-m, letter)])),
            ),
            step("Simplify", w(expression([(total, letter), (kc, "")]), op, number(d))),
            step(move(kc), w(expression([(total, letter), (kc, ""), (-kc, "")]), op, expression([(d, ""), (-kc, "")]))),
            step("Simplify", w(coefficient(total, letter), op, number(d - kc))),
        ]
        last = op
        if total != 1:
            last = FLIP[op] if total < 0 else op
            note = f"Divide both sides by {total}" + (f". {REVERSES}" if total < 0 else "")
            steps += [
                step(note, w(frac(coefficient(total, letter), str(total)), last, frac(number(d - kc), str(total)))),
                step("Simplify", w(letter, last, number(value))),
            ]
        inside = expression([(1, letter), (c, "")])
        return {
            "latex": w(f"{k}\\left({inside}\\right)", op, expression([(m, letter), (d, "")])),
            "steps": steps,
            "bound": (last, number(value)),
        }

    made = search(draw, "brackets")
    lower, upper = single(*made.pop("bound"))
    return {**made, "lower": lower, "upper": upper}


def scaled_root(ratio: Fraction, inside: int, index: int) -> str:
    """Return ``ratio`` times the root of ``inside`` in simplest form: ``-\\frac{\\sqrt[3]{2}}{2}``."""
    radical = f"\\sqrt{{{inside}}}" if index == 2 else f"\\sqrt[3]{{{inside}}}"
    sign = "-" if ratio < 0 else ""
    top = abs(ratio.numerator)
    shown = radical if top == 1 else f"{top}{radical}"
    if ratio.denominator == 1:
        return f"{sign}{shown}"
    return f"{sign}{frac(shown, str(ratio.denominator))}"


def root(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        index = rng.choice((2, 3))
        op = picked_op(rng)
        w = writer(rng.random() < 0.5)
        c = signed(rng, 2, 9)
        if kind == "root":
            n = rng.choice(NOT_SQUARES if index == 2 else NOT_CUBES)
            outside, inside = simplified_root(n, index)
            end = scaled_root(Fraction(outside, c), inside, index)
            reduced = f"{outside if outside != 1 else ''}{scaled_root(Fraction(1), inside, index)}"
        else:
            t = rng.randint(2, 12 if index == 2 else 5)
            n = t**index
            ratio = Fraction(t, c)
            if not fits(ratio, kind):
                return None
            end = number(ratio)
            reduced = str(t)
        radical = f"\\sqrt{{{n}}}" if index == 2 else f"\\sqrt[3]{{{n}}}"
        after = FLIP[op] if c < 0 else op
        note = f"Divide both sides by {c}" + (f". {REVERSES}" if c < 0 else "")
        # Every step shows the whole inequality as it stands after that step: the root is worked out in place
        # first, as in 4 >= 2t for cbrt(64) >= 2t, and only then are both sides divided.
        steps = []
        if reduced != radical:
            name = f"{'square' if index == 2 else 'cube'} root of {n}"
            work = f"Work out the {name}" if kind != "root" else f"Write the {name} in simplest form"
            steps.append(step(work, w(coefficient(c, letter), op, reduced)))
        steps.append(step(note, w(frac(coefficient(c, letter), str(c)), after, frac(reduced, str(c)))))
        steps.append(step("Simplify", w(letter, after, end)))
        return {"latex": w(coefficient(c, letter), op, radical), "steps": steps, "bound": (after, end)}

    made = search(draw, "root")
    lower, upper = single(*made.pop("bound"))
    return {**made, "lower": lower, "upper": upper}


def _compound_end(rng: random.Random, fractional: bool) -> Fraction | None:
    if fractional:
        value = Fraction(signed(rng, 1, 60), rng.randint(2, 6))
        return value if fits(value, "fraction") else None
    value = Fraction(signed(rng, 1, 20))
    return value


def compound(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        low = _compound_end(rng, kind == "fraction" and rng.random() < 0.7)
        high = _compound_end(rng, kind == "fraction")
        if low is None or high is None or low >= high:
            return None
        if kind == "fraction" and low.denominator == 1 and high.denominator == 1:
            return None
        if kind == "integer" and (low.denominator != 1 or high.denominator != 1):
            return None
        k = rng.choice((-1, 1)) * rng.randint(2, 7)
        brackets_shape = rng.random() < 0.5
        offset = signed(rng, 1, 9) if brackets_shape else signed(rng, 1, 15)
        low_in, high_in = rng.random() < 0.5, rng.random() < 0.5

        def middle(value: Fraction) -> Fraction:
            return k * (value - offset) if brackets_shape else k * value + offset

        a, b = middle(low), middle(high)
        # Written smallest first, the chain holds the middle between its two end values.
        if k > 0:
            bottom, top = (a, "<=" if low_in else "<"), (b, "<=" if high_in else "<")
        else:
            bottom, top = (b, "<=" if high_in else "<"), (a, "<=" if low_in else "<")
        if any(value.denominator > 12 or abs(value) > 50 for value in (a, b)):
            return None
        decreasing = rng.random() < 0.5
        if brackets_shape:
            inside = expression([(1, letter), (-offset, "")])
            text = f"{k}\\left({inside}\\right)"
        else:
            text = expression([(k, letter), (offset, "")])
        if decreasing:
            parts, ops = [number(top[0]), text, number(bottom[0])], [FLIP[top[1]], FLIP[bottom[1]]]
        else:
            parts, ops = [number(bottom[0]), text, number(top[0])], [bottom[1], top[1]]
        numbers = [top[0], bottom[0]] if decreasing else [bottom[0], top[0]]
        latex = chain(parts, ops)
        steps = []
        negative = f". {REVERSES}" if k < 0 else ""
        new_ops = [FLIP[o] for o in ops] if k < 0 else list(ops)
        if brackets_shape:
            numbers = [n / k for n in numbers]
            steps.append(
                step(f"Divide all three parts by {k}{negative}", chain([number(numbers[0]), expression([(1, letter), (-offset, "")]), number(numbers[1])], new_ops))
            )
            numbers = [n + offset for n in numbers]
            word = f"Add {offset} to" if offset > 0 else f"Subtract {-offset} from"
            steps.append(step(f"{word} all three parts", chain([number(numbers[0]), letter, number(numbers[1])], new_ops)))
        else:
            numbers = [n - offset for n in numbers]
            word = f"Subtract {offset} from" if offset > 0 else f"Add {-offset} to"
            steps.append(step(f"{word} all three parts", chain([number(numbers[0]), coefficient(k, letter), number(numbers[1])], ops)))
            numbers = [n / k for n in numbers]
            steps.append(
                step(f"Divide all three parts by {k}{negative}", chain([number(numbers[0]), letter, number(numbers[1])], new_ops))
            )
        if numbers[0] > numbers[1]:
            numbers = numbers[::-1]
            new_ops = [FLIP[new_ops[1]], FLIP[new_ops[0]]]
            steps.append(step("Write it with the smaller number first", chain([number(numbers[0]), letter, number(numbers[1])], new_ops)))
        return {
            "latex": latex,
            "steps": steps,
            "lower": (number(numbers[0]), new_ops[0] == "<="),
            "upper": (number(numbers[1]), new_ops[1] == "<="),
        }

    return search(draw, "compound")


PATTERNS: dict[str, Pattern] = {
    item.name: item
    for item in (
        Pattern("one_step", 0.5, ("integer", "fraction"), one_step),
        Pattern("negative_coefficient", 1.0, ("integer", "fraction"), negative_coefficient),
        Pattern("brackets", 1.0, ("integer", "fraction"), brackets),
        Pattern("root", 1.0, SOLUTION_KINDS, root),
        Pattern("compound", 1.5, ("integer", "fraction"), compound),
    )
}


# ---------------------------------------------------------------------------------------------
# The task body


def _solutions(body: Mapping) -> tuple[str, ...]:
    if "solutions" not in body:
        return DEFAULT_SOLUTIONS
    listed = body["solutions"]
    allowed = ", ".join(SOLUTION_KINDS)
    if not isinstance(listed, list) or not listed:
        raise ValueError(f"solutions: must be a list of one or more of {allowed}")
    for item in listed:
        if item not in SOLUTION_KINDS:
            raise ValueError(f"solutions: {item!r} is not a solution kind. Use {allowed}")
    if len(set(listed)) != len(listed):
        raise ValueError("solutions: a kind is listed more than once")
    return tuple(kind for kind in SOLUTION_KINDS if kind in listed)


def parse_fields(body: Mapping) -> dict:
    """Check the ``patterns``, ``solutions`` and ``answer_form`` of an inequalities body and fill in the defaults."""
    answer_form = body.get("answer_form", DEFAULT_FORM)
    if answer_form not in ANSWER_FORMS:
        raise ValueError(f"answer_form: {answer_form!r} is not an answer form. Use {', '.join(ANSWER_FORMS)}")
    solutions = _solutions(body)
    if "patterns" not in body:
        usable = [item.name for item in PATTERNS.values() if set(item.kinds) & set(solutions)]
        if not usable:
            raise ValueError(f"patterns: no pattern can give {', '.join(solutions)} solutions")
        return {
            "patterns": [{"pattern": name, "weight": 1} for name in usable],
            "solutions": list(solutions),
            "answer_form": answer_form,
        }
    listed = body["patterns"]
    names = ", ".join(PATTERNS)
    if not isinstance(listed, list) or not listed:
        raise ValueError(f"patterns: must be a list of one or more patterns. Use {names}")
    patterns: list[dict] = []
    for position, item in enumerate(listed, start=1):
        where = f"patterns entry {position}"
        if isinstance(item, str):
            item = {"pattern": item}
        if not isinstance(item, Mapping):
            raise ValueError(f"{where}: must be a pattern name, or a mapping with pattern and weight")
        unknown = sorted(set(item) - _PATTERN_KEYS)
        if unknown:
            raise ValueError(f"{where}: {unknown[0]}: unknown setting")
        name = item.get("pattern")
        if name not in PATTERNS:
            raise ValueError(f"{where}: {name!r} is not a pattern. Use {names}")
        weight = item.get("weight", 1)
        if not is_whole(weight) or weight < 1:
            raise ValueError(f"{where}: weight must be a whole number, 1 or more")
        if any(entry["pattern"] == name for entry in patterns):
            raise ValueError(f"{where}: {name} is listed more than once")
        if not set(PATTERNS[name].kinds) & set(solutions):
            raise ValueError(
                f"{where}: {name} cannot give {', '.join(solutions)} solutions. It gives {', '.join(PATTERNS[name].kinds)}"
            )
        patterns.append({"pattern": name, "weight": weight})
    return {"patterns": patterns, "solutions": list(solutions), "answer_form": answer_form}


def generate(fields: Mapping, rng: random.Random) -> dict:
    """Return one question: a pattern drawn by weight, a solution kind it can give, then the numbers."""
    patterns = fields["patterns"]
    chosen = rng.choices([item["pattern"] for item in patterns], [item["weight"] for item in patterns])[0]
    pattern = PATTERNS[chosen]
    kind = rng.choice([kind for kind in fields["solutions"] if kind in pattern.kinds])
    letter = rng.choice(LETTERS)
    made = pattern.build(rng, kind, letter)
    ask = fields["answer_form"]
    if ask == "mixed":
        ask = rng.choice(("inequality", "interval"))
    lower, upper = made["lower"], made["upper"]
    inequality = inequality_text(letter, lower, upper)
    interval = interval_text(lower, upper)
    steps = list(made["steps"])
    if steps[-1]["latex"] != inequality:
        steps.append(step("The answer as an inequality", inequality))
    steps.append(step("The answer in interval notation", interval))
    answers = {"inequality": [inequality], "interval": [interval], "both": [inequality, interval]}[ask]
    return {
        "latex": made["latex"],
        "prompt": PROMPTS[ask] + (SIMPLEST if kind in ("fraction", "root") else ""),
        "letter": None,
        "variable": letter,
        # Exact, never fraction: the prompt does not ask for a fraction, so 1.5 > y is as right as 3/2 > y.
        "form": "exact",
        "ask": ask,
        "answers": answers,
        "shown": [inequality, interval],
        "fields": FIELD_LABELS.get(ask, [""]),
        "tools": [dict(tool) for tool in TOOLS],
        "steps": steps,
        "level": pattern.level,
        "pattern": pattern.name,
        "kind": kind,
    }


# ---------------------------------------------------------------------------------------------
# Marking
#
# An answer is read as bounds on the letter: ("lower" | "upper", value, included).


Bound = tuple[str, object, bool]


def _chain_nodes(text: str) -> list:
    """Return the relations in ``text``. ``a < x <= b`` is the two relations ``a < x`` and ``x <= b``."""
    tokens = maths.tokenise(text)
    if not tokens:
        raise MathError("the answer is empty")
    nodes: list = []
    for part in maths._split_top(tokens, "comma"):
        if not part:
            raise MathError("there is nothing to read before or after a comma")
        parser = maths._Parser(part)
        sides = [parser.expr()]
        ops: list[str] = []
        while parser.at("rel"):
            ops.append(parser.take()[1])
            sides.append(parser.expr())
        if not parser.done():
            raise MathError(f"cannot read the answer at {parser.peek()[1]!r}")
        if not ops:
            raise MathError(NEED_INEQUALITY)
        if len(ops) > 2:
            raise MathError("a chain of more than two relations is not an answer shape")
        nodes.extend(("rel", op, sides[at], sides[at + 1]) for at, op in enumerate(ops))
    return nodes


def _relation_bound(node, letter: str) -> Bound | None:
    """Return the bound a relation puts on ``letter``, or None when it is not a simple one on that letter."""
    _, op, left, right = node
    if op not in OPS:
        raise MathError("an inequality needs <, ≤, > or ≥")
    symbol = maths._symbol(letter)
    difference = maths.value_of(left) - maths.value_of(right)
    if op in (">", ">="):
        difference, op = -difference, FLIP[op]
    if not difference.has(symbol) or difference.free_symbols != {symbol}:
        return None
    poly = sympy.Poly(sympy.expand(difference), symbol)
    if poly.degree() != 1:
        return None
    slope, constant = poly.coeff_monomial(symbol), poly.coeff_monomial(1)
    if slope.is_positive is None:
        return None
    return ("upper" if slope.is_positive else "lower", sympy.simplify(-constant / slope), op == "<=")


def _interval_bounds(node) -> tuple[list[Bound], str | None]:
    """Return the bounds of an interval and the hint for an infinity in a square bracket."""
    _, opening, low, high, closing = node
    low_value, high_value = maths.to_sympy(low), maths.to_sympy(high)
    bounds: list[Bound] = []
    hint = None
    if low_value == sympy.oo or high_value == -sympy.oo:
        return [], None
    if low_value == -sympy.oo:
        if opening == "[":
            hint = INFINITY_HINT
    else:
        bounds.append(("lower", low_value, opening == "["))
    if high_value == sympy.oo:
        if closing == "]":
            hint = INFINITY_HINT
    else:
        bounds.append(("upper", high_value, closing == "]"))
    return bounds, hint


def _same(a: Bound, b: Bound) -> bool:
    return a[0] == b[0] and a[2] == b[2] and sympy.simplify(a[1] - b[1]) == 0


def _bounds_hint(expected: list[Bound], given: list[Bound]) -> str:
    """Return the hint for the first bound of the right answer that the given answer does not have."""
    for want in sorted(expected, key=lambda bound: bound[0] != "lower"):
        if any(_same(want, have) for have in given):
            continue
        for have in given:
            if sympy.simplify(want[1] - have[1]) == 0:
                return HINT_DIRECTION if want[0] != have[0] else HINT_INCLUDED
        return HINT_END_POINT
    return HINT_END_POINT


def _matched(expected: list[Bound], given: list[Bound]) -> bool:
    if len(expected) != len(given):
        return False
    rest = list(given)
    for want in expected:
        at = next((index for index, have in enumerate(rest) if _same(want, have)), None)
        if at is None:
            return False
        del rest[at]
    return True


def mark_inequality(expected: str, text: str, letter: str, form: str) -> Marked:
    """Mark an inequality, such as ``x \\ge -1`` or ``26/5 < x \\le 18``, against the right one."""
    wanted = _chain_nodes(expected)
    if maths._interval(maths.tokenise(text)) is not None:
        raise MathError(NEED_INEQUALITY)
    given = _chain_nodes(text)
    if letter not in {value for kind, value in maths.tokenise(text) if kind == "sym"}:
        # Written with another letter, the end points may all be right, so the hint is about the letter.
        return Marked(WRONG, hint_letter(letter))
    want_bounds = [_relation_bound(node, letter) for node in wanted]
    have_bounds = [_relation_bound(node, letter) for node in given]
    if None in want_bounds:
        raise MathError("the expected answer is not an inequality on the letter")
    if None in have_bounds or not _matched(want_bounds, have_bounds):
        return Marked(WRONG, _bounds_hint(want_bounds, [bound for bound in have_bounds if bound]))
    for want_node, want_bound in zip(wanted, want_bounds):
        index = next(at for at, bound in enumerate(have_bounds) if _same(want_bound, bound))
        verdict = maths._relation_verdict(want_node, given[index], form)
        if verdict.kind == "form":
            return Marked(FORM, _form_hint(verdict.hint))
    return Marked(RIGHT)


def _the_interval(text: str):
    if any(kind == "rel" for kind, _ in maths.tokenise(text)):
        raise MathError(NEED_BRACKETS)
    items = maths.parse(text)
    if len(items) != 1 or items[0][0] != "interval":
        raise MathError(NEED_BRACKETS)
    return items[0]


def mark_interval(expected: str, text: str, form: str) -> Marked:
    """Mark an interval, such as ``[-1, \\infty)``, against the right one."""
    want = _the_interval(expected)
    have = _the_interval(text)
    want_bounds, _ = _interval_bounds(want)
    have_bounds, infinity = _interval_bounds(have)
    if infinity:
        return Marked(WRONG, infinity)
    if not _matched(want_bounds, have_bounds):
        return Marked(WRONG, _bounds_hint(want_bounds, have_bounds))
    for at in (2, 3):
        if maths._strip(want[at])[0] == "inf":
            continue
        verdict = maths._endpoint_verdict(want[at], have[at], form)
        if verdict.kind == "form":
            return Marked(FORM, _form_hint(verdict.hint))
    return Marked(RIGHT)


def mark(question: Mapping, given: list[str]) -> Marked:
    """Mark the answer fields of a question. Raises ``MathError`` for an answer that cannot be read."""
    ask, letter, form = question["ask"], question["variable"], question["form"]
    answers = question["answers"]
    if len(given) != len(answers):
        raise MathError("there is a field for each answer")
    if any(not item.strip() for item in given):
        raise MathError("enter both answers" if ask == "both" else "enter your answer")
    kinds = ("inequality", "interval") if ask == "both" else (ask,)
    verdicts = []
    for name, expected, text in zip(kinds, answers, given):
        try:
            if name == "inequality":
                verdicts.append(mark_inequality(expected, text, letter, form))
            else:
                verdicts.append(mark_interval(expected, text, form))
        except MathError as problem:
            raise MathError(f"the {name} cannot be read: {problem}" if ask == "both" else str(problem)) from None
    for verdict in verdicts:
        if verdict.kind == WRONG:
            return verdict
    for verdict in verdicts:
        if verdict.kind == FORM:
            return verdict
    return Marked(RIGHT)


class InequalitySession(Session):
    """Issues inequality questions. The toolbar buttons are always today's, so a question saved before a change to
    their tooltips still shows the current ones."""

    def question_view(self, question: Mapping) -> dict:
        return {**super().question_view(question), "tools": [dict(tool) for tool in TOOLS]}


KIND = Kind(INEQUALITIES, LABEL, _BODY_KEYS, DEFAULT_TIMEOUT, parse_fields, generate, mark, session=InequalitySession)
