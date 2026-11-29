"""The ``equations`` task: generated equations to solve, each with a worked solution.

A task's body lists ``patterns``, each a question shape with a fixed method of solution and a
``weight``, and the ``solutions`` kinds the answers may have: ``integer``, ``fraction``, ``root``
(exact, with a square or cube root) and ``decimal`` (to 2 places). Each question draws a pattern by
weight, then a solution kind that the pattern can give, then fills the pattern with random numbers
so that the answer has that kind and the numbers stay small enough to work by hand.

Every pattern is one function that builds a question backwards from its answer, or draws numbers
and keeps the draw only when the answer is tidy. No general solver is needed. It returns the
question, the answers and the worked solution together, so the steps are true for the numbers in
the question. A pattern that cannot find tidy numbers in a few thousand draws is a bug.

To add a pattern, write a builder ``build(rng, kind, letter) -> Draft`` and give it a line in
``PATTERNS``. See ``Pattern``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

from policy.maths_quiz import Kind
from policy.quiz import is_whole

EQUATIONS = "equations"
LABEL = "Equations"
DEFAULT_TIMEOUT = "3m"
DEFAULT_SOLUTIONS = ("integer", "fraction")
SOLUTION_KINDS = ("integer", "fraction", "root", "decimal")
LETTERS = ("x", "y", "t", "h", "p", "q", "n", "m")
PARAMETERS = ("a", "b", "c", "d", "k", "r", "s")
PLACES = 2
DRAWS = 5000

_BODY_KEYS = frozenset({"patterns", "solutions"})
_PATTERN_KEYS = frozenset({"pattern", "weight"})

Step = dict  # {"note": text, "latex": maths}


@dataclass(frozen=True)
class Pattern:
    """A question shape: its time multiplier, the solution kinds it can give, and its builder."""

    name: str
    level: float
    kinds: tuple[str, ...]
    build: Callable[[random.Random, str, str], dict]


# ---------------------------------------------------------------------------------------------
# LaTeX


def number(value: Fraction | int) -> str:
    """Return a number as LaTeX: a whole number, or a fraction with the sign in front."""
    value = Fraction(value)
    if value.denominator == 1:
        return str(value.numerator)
    sign = "-" if value < 0 else ""
    return f"{sign}\\frac{{{abs(value.numerator)}}}{{{value.denominator}}}"


def coefficient(value: Fraction | int, symbol: str) -> str:
    """Return ``value`` times ``symbol`` as a first term: ``x``, ``-x``, ``3x``, ``-\\frac{3}{2}x``. A constant has no symbol."""
    value = Fraction(value)
    if not symbol:
        return number(value)
    if value == 1:
        return symbol
    if value == -1:
        return "-" + symbol
    return number(value) + symbol


def expression(terms: list[tuple[Fraction | int, str]]) -> str:
    """Return the sum of ``(value, symbol)`` terms, leaving out zeros: ``3x-4+\\frac{1}{2}``."""
    text = ""
    for value, symbol in terms:
        value = Fraction(value)
        if value == 0:
            continue
        if not text:
            text = coefficient(value, symbol)
        else:
            text += ("+" if value > 0 else "-") + coefficient(abs(value), symbol)
    return text or "0"


def bracketed(value: Fraction | int) -> str:
    """Return a number to multiply by, in brackets when it is negative or a fraction."""
    value = Fraction(value)
    text = number(value)
    return f"\\left({text}\\right)" if value < 0 or value.denominator != 1 else text


def rounded(value: Fraction) -> str:
    """Return ``value`` to two decimal places, rounding half up."""
    exact = Decimal(value.numerator) / Decimal(value.denominator)
    return str(exact.quantize(Decimal(1).scaleb(-PLACES), rounding=ROUND_HALF_UP))


def step(note: str, latex: str) -> Step:
    return {"note": note, "latex": latex}


# ---------------------------------------------------------------------------------------------
# Draws


class NoTidyNumbers(RuntimeError):
    """A pattern did not find tidy numbers. This is a bug in the pattern, not a reason to skip it."""


def signed(rng: random.Random, low: int, high: int) -> int:
    return rng.choice((-1, 1)) * rng.randint(low, high)


def search(build: Callable[[], dict | None], name: str) -> dict:
    """Return the first draw ``build`` keeps. ``build`` returns None to throw a draw away."""
    for _ in range(DRAWS):
        found = build()
        if found is not None:
            return found
    raise NoTidyNumbers(f"the {name} pattern found no tidy numbers in {DRAWS} draws")


def non_terminating(value: Fraction) -> bool:
    """Return whether a fraction is a decimal that never ends (so it needs rounding)."""
    rest = value.denominator
    for prime in (2, 5):
        while rest % prime == 0:
            rest //= prime
    return rest != 1


def fits(value: Fraction, kind: str) -> bool:
    """Return whether a solution is a tidy ``kind``: never 0, 1 or -1, never a whole number for a fraction."""
    if value == 0 or abs(value) == 1:
        return False
    if kind == "integer":
        return value.denominator == 1 and abs(value) <= 20
    if kind == "fraction":
        return 2 <= value.denominator <= 12 and abs(value) <= 20 and abs(value.numerator) <= 60
    if kind == "decimal":
        return non_terminating(value) and value.denominator <= 60 and abs(value) <= 40 and rounded(value) not in ("0.00", "1.00", "-1.00")
    return False


def squarefree_numbers(limit: int) -> list[int]:
    found = []
    for n in range(2, limit + 1):
        if all(n % (p * p) for p in range(2, int(math.isqrt(n)) + 1)):
            found.append(n)
    return found


SQUAREFREE = squarefree_numbers(15)
NOT_SQUARES = [n for n in range(2, 61) if math.isqrt(n) ** 2 != n]
CUBEFREE = [n for n in range(2, 13) if all(n % (p**3) for p in range(2, 3))]
NOT_CUBES = [n for n in range(2, 101) if round(n ** (1 / 3)) ** 3 != n]


def simplified_root(value: int, index: int) -> tuple[int, int]:
    """Return ``(outside, inside)`` so that the ``index``-th root of ``value`` is ``outside`` times the root of ``inside``."""
    outside = 1
    inside = value
    factor = 2
    while factor ** index <= inside:
        while inside % (factor ** index) == 0:
            inside //= factor ** index
            outside *= factor
        factor += 1
    return outside, inside


def root_tex(outside: int, inside: int, index: int = 2) -> str:
    """Return ``outside`` times the root of ``inside`` as LaTeX, with the sign in front: ``2\\sqrt{3}``, ``\\sqrt[3]{5}``, ``6``."""
    sign = "-" if outside < 0 else ""
    outside = abs(outside)
    if inside == 1:
        return f"{sign}{outside}"
    sign_sqrt = f"\\sqrt{{{inside}}}" if index == 2 else f"\\sqrt[{index}]{{{inside}}}"
    return f"{sign}{outside if outside != 1 else ''}{sign_sqrt}"


# ---------------------------------------------------------------------------------------------
# Shared pieces of a worked solution


def prompt_for(kind: str, letter: str) -> tuple[str, str]:
    """Return the prompt line and the answer form for a solution kind."""
    if kind == "fraction":
        return f"Solve for {letter}. Give your answer as a fraction in simplest form.", "fraction"
    if kind == "decimal":
        return f"Solve for {letter}. Give your answer to {PLACES} decimal places.", f"decimal:{PLACES}"
    if kind == "root":
        return f"Solve for {letter}. Give exact answers, with roots in simplest form.", "exact"
    return f"Solve for {letter}. Give exact answers.", "exact"


def single(latex: str, steps: list[Step], solutions: list[Fraction], kind: str, letter: str) -> dict:
    """Return the draft of a question with one solution, ``solutions[0]``, a rational."""
    value = solutions[0]
    prompt, form = prompt_for(kind, letter)
    shown = [rounded(value)] if kind == "decimal" else [number(value)]
    return {
        "latex": latex,
        "prompt": prompt,
        "letter": letter,
        "form": form,
        "answers": [number(value)],
        "shown": shown,
        "steps": steps,
    }


def finish(letter: str, value: Fraction, kind: str) -> list[Step]:
    """Return the last steps of a linear solution: the answer in simplest form, then rounded for a decimal."""
    steps = [step("Simplify", f"{letter}={number(value)}")]
    if kind == "decimal":
        steps.append(step(f"Round to {PLACES} decimal places", f"{letter}\\approx {rounded(value)}"))
    return steps


def divide(letter: str, d: int, t: Fraction | int, kind: str, symbol: str | None = None) -> list[Step]:
    """Return the steps from ``d x = t`` to the answer."""
    symbol = letter if symbol is None else symbol
    value = Fraction(t) / d
    steps = [
        step(
            f"Divide both sides by {d}",
            f"\\frac{{{coefficient(d, symbol)}}}{{{d}}}=\\frac{{{number(t)}}}{{{d}}}",
        )
    ]
    return steps + finish(letter, value, kind)


def shift(letter: str, d: int, constant: int, right: int, symbol: str | None = None) -> list[Step]:
    """Return the two steps that take ``d x + constant = right`` to ``d x = right - constant``."""
    symbol = letter if symbol is None else symbol
    word = f"Subtract {constant} from" if constant > 0 else f"Add {-constant} to"
    return [
        step(
            f"{word} both sides",
            f"{expression([(d, symbol), (constant, ''), (-constant, '')])}={expression([(right, ''), (-constant, '')])}",
        ),
        step("Simplify", f"{coefficient(d, symbol)}={right - constant}"),
    ]


# ---------------------------------------------------------------------------------------------
# The patterns


def one_step_add(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        if kind == "integer":
            b, c = Fraction(signed(rng, 1, 12)), Fraction(signed(rng, 1, 12))
        else:
            b = Fraction(signed(rng, 1, 12), rng.randint(2, 9))
            c = Fraction(signed(rng, 1, 12), rng.randint(1, 9))
        value = c - b
        if c == 0 or not fits(value, kind) or c.denominator > 12 or b.denominator > 12:
            return None
        word, preposition = ("Subtract", "from") if b > 0 else ("Add", "to")
        steps = [
            step(
                f"{word} {number(abs(b))} {preposition} both sides",
                f"{expression([(1, letter), (b, ''), (-b, '')])}={expression([(c, ''), (-b, '')])}",
            ),
            *finish(letter, value, kind),
        ]
        return single(f"{expression([(1, letter), (b, '')])}={number(c)}", steps, [value], kind, letter)

    return search(draw, "one_step_add")


def one_step_multiply(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        if kind == "integer" and rng.random() < 0.3:
            d = rng.randint(2, 6)
            c = signed(rng, 2, 3)
            value = Fraction(d * c)
            if not fits(value, kind):
                return None
            steps = [
                step(f"Multiply both sides by {d}", f"{d}\\cdot\\frac{{{letter}}}{{{d}}}={d}\\cdot{bracketed(c)}"),
                *finish(letter, value, kind),
            ]
            return single(f"\\frac{{{letter}}}{{{d}}}={c}", steps, [value], kind, letter)
        a = signed(rng, 2, 12)
        if kind == "integer":
            value = Fraction(signed(rng, 2, 20))
            c = a * value
        else:
            c = Fraction(signed(rng, 1, 12))
            value = c / a
        if not fits(value, kind):
            return None
        steps = divide(letter, a, c, kind)
        return single(f"{coefficient(a, letter)}={number(c)}", steps, [value], kind, letter)

    return search(draw, "one_step_multiply")


def fraction_coefficient(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        p = signed(rng, 1, 9)
        r = rng.randint(2, 9)
        if math.gcd(p, r) != 1:
            return None
        c = signed(rng, 1, 30)
        value = Fraction(c * r, p)
        if not fits(value, kind):
            return None
        coeff = Fraction(p, r)
        reciprocal = Fraction(r, p)
        steps = [
            step(
                "Multiply both sides by the reciprocal of the coefficient",
                f"{bracketed(reciprocal)}\\cdot\\left({coefficient(coeff, letter)}\\right)={bracketed(reciprocal)}\\cdot{bracketed(c)}",
            ),
            *finish(letter, value, kind),
        ]
        return single(f"{coefficient(coeff, letter)}={c}", steps, [value], kind, letter)

    return search(draw, "fraction_coefficient")


def two_step(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        a = signed(rng, 2, 12)
        b = signed(rng, 1, 12)
        if kind == "integer":
            value = Fraction(signed(rng, 2, 12))
            c = int(a * value + b)
        else:
            c = signed(rng, 1, 12)
            value = Fraction(c - b, a)
        if not fits(value, kind) or c == 0:
            return None
        steps = [*shift(letter, a, b, c), *divide(letter, a, c - b, kind)]
        return single(f"{expression([(a, letter), (b, '')])}={c}", steps, [value], kind, letter)

    return search(draw, "two_step")


def brackets(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        k = rng.choice((-1, 1)) * rng.randint(2, 5)
        m = signed(rng, 1, 4)
        n = signed(rng, 1, 9)
        a = signed(rng, 1, 12)
        d = a + k * m
        if abs(d) < 2:
            return None
        if kind == "integer":
            value = Fraction(signed(rng, 2, 12))
            c = int(d * value + k * n)
        else:
            c = signed(rng, 1, 40)
            value = Fraction(c - k * n, d)
        if not fits(value, kind):
            return None
        second = signed(rng, 2, 30)
        first = c + second
        left = f"{coefficient(a, letter)}{'+' if k > 0 else '-'}{abs(k)}\\left({expression([(m, letter), (n, '')])}\\right)"
        right_side = expression([(first, ""), (-second, "")])
        steps = [
            step("Work out the right side", f"{left}={c}"),
            step(
                "Expand the brackets",
                f"{expression([(a, letter), (k * m, letter), (k * n, '')])}={c}",
            ),
            step("Collect like terms", f"{expression([(d, letter), (k * n, '')])}={c}"),
            *shift(letter, d, k * n, c),
            *divide(letter, d, c - k * n, kind),
        ]
        return single(f"{left}={right_side}", steps, [value], kind, letter)

    return search(draw, "brackets")


def both_sides(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        k1, k2 = signed(rng, 2, 9), signed(rng, 2, 9)
        m1, m2 = signed(rng, 1, 6), signed(rng, 1, 6)
        n1, n2 = signed(rng, 1, 9), signed(rng, 1, 9)
        d = k1 * m1 - k2 * m2
        t = k2 * n2 - k1 * n1
        if abs(d) < 2:
            return None
        value = Fraction(t, d)
        if not fits(value, kind):
            return None
        left = f"{k1}\\left({expression([(m1, letter), (n1, '')])}\\right)"
        right_side = f"{k2}\\left({expression([(m2, letter), (n2, '')])}\\right)"
        steps = [
            step(
                "Expand the brackets",
                f"{expression([(k1 * m1, letter), (k1 * n1, '')])}={expression([(k2 * m2, letter), (k2 * n2, '')])}",
            ),
            step(f"Collect {letter} terms on the left", f"{expression([(d, letter), (k1 * n1, '')])}={k2 * n2}"),
            *shift(letter, d, k1 * n1, k2 * n2),
            *divide(letter, d, t, kind),
        ]
        return single(f"{left}={right_side}", steps, [value], kind, letter)

    return search(draw, "both_sides")


def _fraction_term(numerator: int, denominator: int, letter: str, first: bool) -> str:
    sign = "-" if numerator < 0 else ("" if first else "+")
    return f"{sign}\\frac{{{coefficient(abs(numerator), letter)}}}{{{denominator}}}"


def fractions(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        b, d = rng.randint(2, 8), rng.randint(2, 8)
        a1, a2 = signed(rng, 1, 9), signed(rng, 1, 9)
        if b == d or math.gcd(a1, b) != 1 or math.gcd(a2, d) != 1:
            return None
        coeff = Fraction(a1, b) + Fraction(a2, d)
        if coeff == 0:
            return None
        if kind == "integer":
            value = Fraction(signed(rng, 2, 12))
            rhs = value * coeff
        else:
            rhs = Fraction(signed(rng, 1, 12), rng.randint(1, 6))
            value = rhs / coeff
        if not fits(value, kind) or rhs == 0 or rhs.denominator > 12 or abs(rhs.numerator) > 80:
            return None
        lcd = math.lcm(b, d, rhs.denominator)
        question = f"{_fraction_term(a1, b, letter, True)}{_fraction_term(a2, d, letter, False)}={number(rhs)}"
        scaled = (
            f"{'-' if a1 < 0 else ''}{lcd}\\cdot\\frac{{{coefficient(abs(a1), letter)}}}{{{b}}}"
            f"{'-' if a2 < 0 else '+'}{lcd}\\cdot\\frac{{{coefficient(abs(a2), letter)}}}{{{d}}}"
            f"={lcd}\\cdot{bracketed(rhs)}"
        )
        first, second = a1 * lcd // b, a2 * lcd // d
        total, rhs_scaled = first + second, rhs * lcd
        steps = [
            step(f"Multiply every term by the common denominator, {lcd}", scaled),
            step("Cancel the denominators", f"{expression([(first, letter), (second, letter)])}={number(rhs_scaled)}"),
            step("Collect like terms", f"{coefficient(total, letter)}={number(rhs_scaled)}"),
            *divide(letter, total, rhs_scaled, kind),
        ]
        return single(question, steps, [value], kind, letter)

    return search(draw, "fractions")


def squares_cancel(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        a = signed(rng, 2, 5)
        b, e = signed(rng, 1, 9), signed(rng, 1, 9)
        c0, g = signed(rng, 1, 20), signed(rng, 1, 30)
        d = b + e
        if abs(d) < 2:
            return None
        value = Fraction(g - c0, d)
        if not fits(value, kind):
            return None
        square = f"{letter}^2"
        left = f"{letter}\\left({expression([(a, letter), (b, '')])}\\right){'+' if c0 > 0 else '-'}{abs(c0)}"
        right_side = f"-\\left({expression([(-a, square), (e, letter)])}\\right){'+' if g > 0 else '-'}{abs(g)}"
        steps = [
            step(
                "Expand the brackets",
                f"{expression([(a, square), (b, letter), (c0, '')])}={expression([(a, square), (-e, letter), (g, '')])}",
            ),
            step(
                f"{'Subtract' if a > 0 else 'Add'} {coefficient(abs(a), square)} {'from' if a > 0 else 'to'} both sides. The {letter}\u00b2 terms cancel",
                f"{expression([(b, letter), (c0, '')])}={expression([(-e, letter), (g, '')])}",
            ),
            step(f"Collect {letter} terms on the left", f"{expression([(d, letter), (c0, '')])}={g}"),
            *shift(letter, d, c0, g),
            *divide(letter, d, g - c0, kind),
        ]
        return single(f"{left}={right_side}", steps, [value], kind, letter)

    return search(draw, "squares_cancel")


def _coefficient_steps(symbol: str, coeff: Fraction, rhs: int, isolated: Fraction) -> tuple[list[Step], str]:
    """Return the steps from ``coeff * symbol = rhs`` to ``symbol = isolated``, and the left side as written."""
    left = coefficient(coeff, symbol)
    if coeff.denominator == 1:
        divisor = coeff.numerator
        steps = [step(f"Divide both sides by {divisor}", f"\\frac{{{left}}}{{{divisor}}}=\\frac{{{rhs}}}{{{divisor}}}")]
    else:
        reciprocal = 1 / coeff
        steps = [
            step(
                "Multiply both sides by the reciprocal of the coefficient",
                f"{bracketed(reciprocal)}\\cdot\\left({left}\\right)={bracketed(reciprocal)}\\cdot{bracketed(rhs)}",
            )
        ]
    steps.append(step("Simplify", f"{symbol}={number(isolated)}"))
    return steps, left


def square(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        # The value the square takes, and the positive root as written.
        if kind == "integer":
            root = rng.randint(2, 12)
            s, exact = Fraction(root * root), str(root)
        elif kind == "fraction":
            v, u = rng.randint(2, 6), rng.randint(1, 11)
            if math.gcd(u, v) != 1 or u == v:
                return None
            s, exact = Fraction(u * u, v * v), number(Fraction(u, v))
        elif kind == "root":
            n, m = rng.choice(SQUAREFREE), rng.randint(1, 3)
            s, exact = Fraction(m * m * n), root_tex(m, n)
        else:
            n = rng.choice(NOT_SQUARES)
            s, exact = Fraction(n), f"\\sqrt{{{n}}}"
        # The coefficient is a fraction or a whole number that makes the right side a whole number.
        p, r = signed(rng, 1, 9), rng.randint(1, 6)
        coeff = Fraction(p, r)
        rhs = coeff * s
        if math.gcd(p, r) != 1 or coeff == 1 or rhs.denominator != 1 or abs(rhs) > 200:
            return None
        steps, left = _coefficient_steps(f"{letter}^2", coeff, int(rhs), s)
        steps.append(
            step("Take the square root of both sides: \u00b1", f"{letter}=\\pm\\sqrt{{{number(s)}}}")
        )
        answers = [exact, "-" + exact]
        if kind == "decimal":
            value = f"{math.sqrt(float(s)):.{PLACES}f}"
            steps.append(step(f"Round to {PLACES} decimal places", f"{letter}\\approx\\pm {value}"))
            shown = [value, "-" + value]
        else:
            if exact != f"\\sqrt{{{number(s)}}}":
                steps.append(step("Simplify the root", f"{letter}=\\pm{exact}"))
            shown = answers
        prompt, form = prompt_for(kind, letter)
        return {
            "latex": f"{left}={int(rhs)}",
            "prompt": prompt,
            "letter": letter,
            "form": form,
            "answers": answers,
            "shown": shown,
            "steps": steps,
        }

    return search(draw, "square")


def _with_root(n: int, m: int, S: int, sign: int) -> str:
    """Return ``(n + sign * sqrt(S)) / m`` as LaTeX."""
    top = f"{n}{'+' if sign > 0 else '-'}\\sqrt{{{S}}}"
    return top if m == 1 else f"\\frac{{{top}}}{{{m}}}"


def square_of_binomial(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        m = 1 if kind == "root" else rng.choice((1, 1, 1, 2, 3))
        n, b = signed(rng, 1, 12), signed(rng, 1, 20)
        if kind in ("integer", "fraction"):
            s = rng.randint(2, 15)
            S, plain = s * s, str(s)
            roots = [Fraction(-n + s, m), Fraction(-n - s, m)]
            if not all(fits(value, kind) for value in roots):
                return None
            answers = shown = [number(value) for value in roots]
        elif kind == "root":
            w, u = rng.choice(SQUAREFREE), rng.randint(1, 3)
            S, plain = u * u * w, root_tex(u, w)
            answers = shown = [expression([(-n, ""), (1, plain)]), expression([(-n, ""), (-1, plain)])]
        else:
            S = rng.choice(NOT_SQUARES)
            plain = f"\\sqrt{{{S}}}"
            values = [(-n + math.sqrt(S)) / m, (-n - math.sqrt(S)) / m]
            if any(abs(value) > 40 or abs(value) < 1.5 for value in values):
                return None
            answers = [_with_root(-n, m, S, 1), _with_root(-n, m, S, -1)]
            shown = [f"{value:.{PLACES}f}" for value in values]
        c = S + b
        if c == 0:
            return None
        inside = expression([(m, letter), (n, "")])
        square_text = f"\\left({inside}\\right)^2"
        left = f"{square_text}{'+' if b > 0 else '-'}{abs(b)}"
        undo = f"{'-' if b > 0 else '+'}{abs(b)}"
        word, preposition = ("Subtract", "from") if b > 0 else ("Add", "to")
        rooted = f"\\sqrt{{{S}}}"
        steps = [
            step(f"{word} {abs(b)} {preposition} both sides", f"{left}{undo}={c}{undo}"),
            step("Simplify", f"{square_text}={S}"),
            step("Take the square root of both sides: \u00b1", f"{inside}=\\pm{rooted}"),
        ]
        if plain != rooted and kind != "decimal":
            steps.append(step("Simplify the root", f"{inside}=\\pm{plain}"))
        word, preposition = ("Subtract", "from") if n > 0 else ("Add", "to")
        spelled = plain if kind != "decimal" else rooted
        steps.append(
            step(f"{word} {abs(n)} {preposition} both sides", f"{coefficient(m, letter)}={-n}\\pm{spelled}")
        )
        if m != 1:
            steps.append(step(f"Divide both sides by {m}", f"{letter}=\\frac{{{-n}\\pm{spelled}}}{{{m}}}"))
        if kind == "decimal":
            steps.append(
                step(
                    f"Work out both answers to {PLACES} decimal places",
                    f"{letter}\\approx {shown[0]},\\;{letter}\\approx {shown[1]}",
                )
            )
        else:
            steps.append(step("Work out both answers", f"{letter}={answers[0]},\\;{letter}={answers[1]}"))
        prompt, form = prompt_for(kind, letter)
        return {
            "latex": f"{left}={c}",
            "prompt": prompt,
            "letter": letter,
            "form": form,
            "answers": answers,
            "shown": shown,
            "steps": steps,
        }

    return search(draw, "square_of_binomial")


def cube(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        a, b = signed(rng, 2, 6), signed(rng, 1, 20)
        symbol = f"{letter}^3"
        if kind == "integer":
            root = signed(rng, 2, 5)
            S, plain = root**3, number(root)
            shown = [plain]
        elif kind == "root":
            w = rng.choice([n for n in range(2, 13) if simplified_root(n, 3)[1] == n])
            u, sign = rng.randint(1, 3), rng.choice((-1, 1))
            S, plain = sign * u**3 * w, root_tex(sign * u, w, 3)
            shown = [plain]
        else:
            n, sign = rng.choice(NOT_CUBES), rng.choice((-1, 1))
            S = sign * n
            plain = f"{'-' if sign < 0 else ''}\\sqrt[3]{{{n}}}"
            value = sign * n ** (1 / 3)
            if abs(value) < 1.5:
                return None
            shown = [f"{value:.{PLACES}f}"]
        c = a * S + b
        if c == 0:
            return None
        steps = [
            *shift(letter, a, b, c, symbol),
            step(f"Divide both sides by {a}", f"\\frac{{{coefficient(a, symbol)}}}{{{a}}}=\\frac{{{c - b}}}{{{a}}}"),
            step("Simplify", f"{symbol}={S}"),
            step("Take the cube root of both sides", f"{letter}=\\sqrt[3]{{{S}}}"),
        ]
        if kind == "decimal":
            steps.append(step(f"Round to {PLACES} decimal places", f"{letter}\\approx {shown[0]}"))
        elif plain != f"\\sqrt[3]{{{S}}}":
            steps.append(step("Simplify the root", f"{letter}={plain}"))
        prompt, form = prompt_for(kind, letter)
        return {
            "latex": f"{expression([(a, symbol), (b, '')])}={c}",
            "prompt": prompt,
            "letter": letter,
            "form": form,
            "answers": [plain],
            "shown": shown,
            "steps": steps,
        }

    return search(draw, "cube")


def isolate(rng: random.Random, kind: str, letter: str) -> dict:
    def draw():
        a, b, c = rng.sample(PARAMETERS, 3)
        if rng.random() < 0.35:
            return _isolate_linear(rng, letter, a, b, c)
        u = signed(rng, 1, 3)
        v = signed(rng, 1, 3)
        w = signed(rng, 1, 4)
        z = signed(rng, 1, 3)
        if v == z:
            return None
        ratio = Fraction(w - u, v - z)
        if ratio == 0 or ratio.denominator > 4 or abs(ratio.numerator) > 6:
            return None
        factor = b  # the letter that divides out
        ab = "".join(sorted((a, factor)))
        fx = "".join(sorted((factor, letter)))
        question = f"{factor}\\left({expression([(u, a), (v, letter)])}\\right)={expression([(w, ab), (z, fx)])}"
        denominator = (v - z)
        steps = [
            step("Expand the brackets", f"{expression([(u, ab), (v, fx)])}={expression([(w, ab), (z, fx)])}"),
            step(
                f"Collect {letter} terms on the left and the others on the right",
                f"{expression([(v - z, fx)])}={expression([(w - u, ab)])}",
            ),
            step(
                f"Divide both sides by {coefficient(denominator, factor)}",
                f"{letter}=\\frac{{{expression([(w - u, ab)])}}}{{{coefficient(denominator, factor)}}}",
            ),
        ]
        answer = ratio_times(ratio, a)
        steps.append(step(f"Cancel {factor} and simplify", f"{letter}={answer}"))
        return {
            "latex": question,
            "prompt": f"Isolate {letter}.",
            "letter": letter,
            "form": "exact",
            "answers": [answer],
            "shown": [answer],
            "steps": steps,
        }

    return search(draw, "isolate")


def _isolate_linear(rng: random.Random, letter: str, a: str, b: str, c: str) -> dict:
    question = f"{a}{letter}+{b}={c}"
    answer = f"\\frac{{{c}-{b}}}{{{a}}}"
    steps = [
        step(f"Subtract {b} from both sides", f"{a}{letter}+{b}-{b}={c}-{b}"),
        step("Simplify", f"{a}{letter}={c}-{b}"),
        step(f"Divide both sides by {a}", f"{letter}={answer}"),
    ]
    return {
        "latex": question,
        "prompt": f"Isolate {letter}.",
        "letter": letter,
        "form": "exact",
        "answers": [answer],
        "shown": [answer],
        "steps": steps,
    }


def ratio_times(ratio: Fraction, symbol: str) -> str:
    """Return ``ratio`` times ``symbol`` as LaTeX: ``3a``, ``-a``, ``\\frac{3a}{2}``, ``-\\frac{a}{2}``."""
    sign = "-" if ratio < 0 else ""
    top, bottom = abs(ratio.numerator), ratio.denominator
    if bottom == 1:
        return f"{sign}{top if top != 1 else ''}{symbol}"
    return f"{sign}\\frac{{{top if top != 1 else ''}{symbol}}}{{{bottom}}}"


ALL = ("integer", "fraction", "root", "decimal")
LINEAR = ("integer", "fraction", "decimal")

PATTERNS: dict[str, Pattern] = {
    item.name: item
    for item in (
        Pattern("one_step_add", 0.5, LINEAR, one_step_add),
        Pattern("one_step_multiply", 0.5, LINEAR, one_step_multiply),
        Pattern("fraction_coefficient", 0.75, LINEAR, fraction_coefficient),
        Pattern("two_step", 0.75, LINEAR, two_step),
        Pattern("brackets", 1.0, LINEAR, brackets),
        Pattern("both_sides", 1.0, LINEAR, both_sides),
        Pattern("fractions", 1.5, LINEAR, fractions),
        Pattern("squares_cancel", 1.5, LINEAR, squares_cancel),
        Pattern("square", 1.0, ALL, square),
        Pattern("square_of_binomial", 1.5, ALL, square_of_binomial),
        Pattern("cube", 1.0, ("integer", "root", "decimal"), cube),
        Pattern("isolate", 2.0, ALL, isolate),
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
    """Check the ``patterns`` and ``solutions`` of an equations body and return them with their defaults filled in."""
    solutions = _solutions(body)
    if "patterns" not in body:
        usable = [item.name for item in PATTERNS.values() if set(item.kinds) & set(solutions)]
        if not usable:
            raise ValueError(f"patterns: no pattern can give {', '.join(solutions)} solutions")
        return {"patterns": [{"pattern": name, "weight": 1} for name in usable], "solutions": list(solutions)}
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
    return {"patterns": patterns, "solutions": list(solutions)}


def generate(fields: Mapping, rng: random.Random) -> dict:
    """Return one question: a pattern drawn by weight, a solution kind it can give, then the numbers."""
    patterns = fields["patterns"]
    chosen = rng.choices([item["pattern"] for item in patterns], [item["weight"] for item in patterns])[0]
    pattern = PATTERNS[chosen]
    kinds = [kind for kind in fields["solutions"] if kind in pattern.kinds]
    kind = rng.choice(kinds)
    letter = rng.choice(LETTERS)
    made = pattern.build(rng, kind, letter)
    return {**made, "pattern": pattern.name, "level": pattern.level, "kind": kind}


KIND = Kind(EQUATIONS, LABEL, _BODY_KEYS, DEFAULT_TIMEOUT, parse_fields, generate)
