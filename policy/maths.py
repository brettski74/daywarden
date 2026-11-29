"""Read and mark a maths answer typed in a MathLive field.

The field gives LaTeX. ``parse`` reads the shapes grade 9 answers take into a small tree:
numbers, decimals, letters with subscripts, ``+ - \\cdot \\times``, ``\\frac``, ``\\sqrt``
and ``\\sqrt[3]``, powers, brackets, ``\\pi``, ``\\pm``, ``=`` and the four relations,
comma-separated sets, and intervals with ``\\infty``. Nothing is evaluated with ``eval``
or ``sympify`` on the text. SymPy sees only numbers and symbols built from the tree.

Two questions are asked of an answer, and they are kept apart. *Value* is judged with exact
SymPy arithmetic on the whole answer. *Form* is judged on the unevaluated tree, so
``\\frac{2}{4}`` stays distinct from ``\\frac{1}{2}``. The forms are ``exact``, ``fraction``,
``decimal:<places>`` and ``exponent``. ``GLOSSARY.md`` defines them under Answer form and
Simplest form.

``python -m policy.maths mark --form exact --expected '\\frac{1}{2}' '0.5'`` prints a verdict.
"""

from __future__ import annotations

import argparse
import re
import sys
from dataclasses import dataclass

import sympy

MAX_LENGTH = 300
MAX_DEPTH = 40
MAX_POWER = 1000
VERDICT_RIGHT = "right"
VERDICT_WRONG = "wrong"


class MathError(ValueError):
    """The text is not an answer this module can read."""


@dataclass(frozen=True)
class Verdict:
    kind: str  # "right", "form" or "wrong"
    hint: str = ""

    def __str__(self) -> str:
        if self.kind == "form":
            return f"right value, wrong form: {self.hint}"
        return self.kind


RIGHT = Verdict("right")
WRONG = Verdict("wrong")


def form_verdict(hint: str) -> Verdict:
    return Verdict("form", hint)


# ---------------------------------------------------------------------------------------------
# Tokens

_COMMANDS = {
    "frac": "frac", "dfrac": "frac", "tfrac": "frac",
    "sqrt": "sqrt", "pi": "pi", "infty": "inf",
    "cdot": "*", "times": "*", "div": "div", "pm": "pm",
    "le": "<=", "leq": "<=", "leqslant": "<=", "ge": ">=", "geq": ">=", "geqslant": ">=",
    "lt": "<", "gt": ">",
    "left": "", "right": "", "mleft": "", "mright": "", "bigl": "", "bigr": "",
    "lparen": "(", "rparen": ")", "lbrack": "[", "rbrack": "]",
    "lbrace": "{", "rbrace": "}",
}
_SPACES = {",": None, ";": None, "!": None, " ": None, ":": None}
_UNICODE = {
    "−": "-", "·": "*", "×": "*", "±": "pm", "∞": "inf", "π": "pi",
    "≤": "<=", "≥": ">=", "÷": "div",
}


def tokenise(text: str) -> list[tuple[str, str]]:
    """(kind, value) pairs. Kinds: num, sym, op, open, close, comma, cmd, lbrace, rbrace, sub, sup."""
    if len(text) > MAX_LENGTH:
        raise MathError("the answer is too long")
    tokens: list[tuple[str, str]] = []
    i = 0
    n = len(text)
    while i < n:
        c = text[i]
        if c.isspace() or c == "~":
            i += 1
        elif c == "\\":
            m = re.match(r"\\([A-Za-z]+)", text[i:])
            if m:
                name = m.group(1)
                i += len(m.group(0))
                if name == "text" or name == "mathrm" or name == "operatorname":
                    raise MathError(f"\\{name} is not an answer shape")
                if name not in _COMMANDS:
                    raise MathError(f"cannot read \\{name}")
                value = _COMMANDS[name]
                if value == "":
                    continue
                tokens.append(_command_token(value))
            else:
                nxt = text[i + 1 : i + 2]
                if nxt in _SPACES:
                    i += 2
                elif nxt in "{}":
                    raise MathError("braces are not an answer shape")
                elif nxt == "%":
                    raise MathError("percent signs are not an answer shape")
                else:
                    raise MathError(f"cannot read \\{nxt}")
        elif c.isdigit() or (c == "." and text[i + 1 : i + 2].isdigit()):
            m = re.match(r"\d*\.?\d*", text[i:])
            literal = m.group(0)
            if literal.endswith("."):
                literal = literal[:-1]
            i += len(literal)
            if text[i : i + 1] == "." and not text[i + 1 : i + 2].isdigit():
                i += 1
            tokens.append(("num", literal))
        elif c.isalpha() and c.isascii():
            tokens.append(("sym", c))
            i += 1
        elif c in _UNICODE:
            tokens.append(_command_token(_UNICODE[c]))
            i += 1
        elif c in "+-":
            tokens.append(("op", c))
            i += 1
        elif c == "=":
            tokens.append(("rel", "="))
            i += 1
        elif c in "<>":
            if text[i + 1 : i + 2] == "=":
                tokens.append(("rel", c + "="))
                i += 2
            else:
                tokens.append(("rel", c))
                i += 1
        elif c in "([":
            tokens.append(("open", c))
            i += 1
        elif c in ")]":
            tokens.append(("close", c))
            i += 1
        elif c == "{":
            tokens.append(("lbrace", c))
            i += 1
        elif c == "}":
            tokens.append(("rbrace", c))
            i += 1
        elif c == ",":
            tokens.append(("comma", c))
            i += 1
        elif c == "^":
            tokens.append(("sup", c))
            i += 1
        elif c == "_":
            tokens.append(("sub", c))
            i += 1
        elif c in "*/":
            tokens.append(("op", c))
            i += 1
        else:
            raise MathError(f"cannot read {c!r}")
    return tokens


def _command_token(value: str) -> tuple[str, str]:
    if value in ("<=", ">=", "<", ">"):
        return ("rel", value)
    if value in ("(", "["):
        return ("open", value)
    if value in (")", "]"):
        return ("close", value)
    if value in ("{", "}"):
        raise MathError("braces are not an answer shape")
    if value in ("*", "-", "+"):
        return ("op", value)
    return ("cmd", value)


# ---------------------------------------------------------------------------------------------
# Tree. Tuples, first item the kind:
#   ("num", text) ("sym", name) ("pi",) ("inf",) ("neg", a) ("add", a, b) ("sub", a, b)
#   ("mul", a, b) ("div", a, b) ("frac", n, d) ("root", radicand, index) ("pow", base, exp)
#   ("group", a) ("pm", a) ("pmb", a, b)
# A relation is ("rel", op, left, right). An interval is ("interval", open, lo, hi, close).

Node = tuple


class _Parser:
    def __init__(self, tokens: list[tuple[str, str]]):
        self.tokens = tokens
        self.pos = 0
        self.depth = 0

    def peek(self, offset: int = 0) -> tuple[str, str] | None:
        index = self.pos + offset
        return self.tokens[index] if index < len(self.tokens) else None

    def take(self) -> tuple[str, str]:
        token = self.peek()
        if token is None:
            raise MathError("the answer stops before it is finished")
        self.pos += 1
        return token

    def at(self, kind: str, value: str | None = None) -> bool:
        token = self.peek()
        return token is not None and token[0] == kind and (value is None or token[1] == value)

    def expect(self, kind: str, what: str) -> tuple[str, str]:
        token = self.peek()
        if token is None or token[0] != kind:
            raise MathError(f"expected {what}")
        self.pos += 1
        return token

    def done(self) -> bool:
        return self.pos >= len(self.tokens)

    def enter(self) -> None:
        self.depth += 1
        if self.depth > MAX_DEPTH:
            raise MathError("the answer is nested too deeply")

    def leave(self) -> None:
        self.depth -= 1

    # expr := ['+'|'-'] term {('+'|'-'|pm) term}
    def expr(self) -> Node:
        self.enter()
        node = self.term()
        while True:
            token = self.peek()
            if token == ("op", "+"):
                self.pos += 1
                node = ("add", node, self.term())
            elif token == ("op", "-"):
                self.pos += 1
                node = ("sub", node, self.term())
            elif token == ("cmd", "pm"):
                self.pos += 1
                node = ("pmb", node, self.term())
            else:
                break
        self.leave()
        return node

    def term(self) -> Node:
        token = self.peek()
        if token == ("op", "-"):
            self.pos += 1
            return ("neg", self.term_body())
        if token == ("op", "+"):
            self.pos += 1
            return self.term_body()
        if token == ("cmd", "pm"):
            self.pos += 1
            return ("pm", self.term_body())
        return self.term_body()

    def term_body(self) -> Node:
        node = self.factor()
        while True:
            token = self.peek()
            if token == ("op", "*"):
                self.pos += 1
                node = ("mul", node, self.signed_factor())
            elif token == ("cmd", "div") or token == ("op", "/"):
                self.pos += 1
                node = ("div", node, self.signed_factor())
            elif token is not None and self.starts_factor(token):
                node = ("mul", node, self.factor())
            else:
                break
        return node

    def signed_factor(self) -> Node:
        if self.at("op", "-"):
            self.pos += 1
            return ("neg", self.factor())
        return self.factor()

    @staticmethod
    def starts_factor(token: tuple[str, str]) -> bool:
        kind, value = token
        if kind in ("num", "sym", "open"):
            return True
        return kind == "cmd" and value in ("frac", "sqrt", "pi", "inf")

    def factor(self) -> Node:
        base = self.atom()
        if self.at("sup"):
            self.pos += 1
            base = ("pow", base, self.script())
            if self.at("sup"):
                raise MathError("a power of a power needs brackets")
        return base

    def script(self) -> Node:
        if self.at("lbrace"):
            return self.braced()
        token = self.take()
        kind, value = token
        if kind == "num":
            # An unbraced script is one digit. MathLive always braces more.
            if len(value) > 1:
                self.pos -= 1
                self.tokens[self.pos] = ("num", value[1:])
                return ("num", value[0])
            return ("num", value)
        if kind == "sym":
            return ("sym", value)
        if token == ("cmd", "pi"):
            return ("pi",)
        raise MathError("cannot read the power")

    def braced(self) -> Node:
        self.expect("lbrace", "{")
        node = self.expr()
        self.expect("rbrace", "}")
        return node

    def atom(self) -> Node:
        self.enter()
        try:
            token = self.take()
            kind, value = token
            if kind == "num":
                if value.count(".") > 1 or value == ".":
                    raise MathError(f"cannot read the number {value}")
                return ("num", value)
            if kind == "sym":
                if self.at("sub"):
                    self.pos += 1
                    return ("sym", value + "_" + self.subscript())
                return ("sym", value)
            if kind == "open":
                inner = self.expr()
                close = self.expect("close", "a closing bracket")
                if {"(": ")", "[": "]"}[value] != close[1]:
                    raise MathError("the brackets do not match")
                return ("group", inner)
            if kind == "lbrace":
                self.pos -= 1
                return self.braced()
            if kind == "cmd":
                if value == "pi":
                    return ("pi",)
                if value == "inf":
                    return ("inf",)
                if value == "frac":
                    return ("frac", self.argument(), self.argument())
                if value == "sqrt":
                    index = 2
                    if self.at("open", "["):
                        self.pos += 1
                        number = self.expect("num", "the root's index")
                        self.expect("close", "]")
                        if not number[1].isdigit() or int(number[1]) not in (2, 3):
                            raise MathError("only square and cube roots are an answer shape")
                        index = int(number[1])
                    return ("root", self.argument(), index)
            raise MathError(f"cannot read {value}")
        finally:
            self.leave()

    def subscript(self) -> str:
        if self.at("lbrace"):
            self.pos += 1
            parts: list[str] = []
            while not self.at("rbrace"):
                kind, value = self.take()
                if kind not in ("num", "sym"):
                    raise MathError("cannot read the subscript")
                parts.append(value)
            self.pos += 1
            return "".join(parts)
        kind, value = self.take()
        if kind == "sym":
            return value
        if kind == "num":
            if len(value) > 1:
                self.pos -= 1
                self.tokens[self.pos] = ("num", value[1:])
            return value[0]
        raise MathError("cannot read the subscript")

    def argument(self) -> Node:
        """A braced argument, or one digit or letter as in \\frac12."""
        if self.at("lbrace"):
            return self.braced()
        return self.script()


def _split_top(tokens: list[tuple[str, str]], kind: str) -> list[list[tuple[str, str]]]:
    parts: list[list[tuple[str, str]]] = [[]]
    depth = 0
    for token in tokens:
        if token[0] in ("open", "lbrace"):
            depth += 1
        elif token[0] in ("close", "rbrace"):
            depth -= 1
        if depth == 0 and token[0] == kind:
            parts.append([])
        else:
            parts[-1].append(token)
    return parts


def _parse_item(tokens: list[tuple[str, str]]) -> Node:
    if not tokens:
        raise MathError("there is nothing to read before or after a comma")
    parser = _Parser(tokens)
    relations: list[str] = []
    sides: list[Node] = [parser.expr()]
    while parser.at("rel"):
        relations.append(parser.take()[1])
        sides.append(parser.expr())
    if not parser.done():
        token = parser.peek()
        raise MathError(f"cannot read the answer at {token[1]!r}")
    if len(relations) > 1:
        raise MathError("a chain of relations is not an answer shape")
    if relations:
        return ("rel", relations[0], sides[0], sides[1])
    return sides[0]


def parse(text: str) -> list[Node]:
    """The items of an answer: one expression, relation, or interval, or the members of a set.

    A ``\\pm`` splits an item into its two readings, so ``x=\\pm 4`` is the set ``x=4, x=-4``.
    """
    tokens = tokenise(text)
    if not tokens:
        raise MathError("the answer is empty")
    interval = _interval(tokens)
    if interval is not None:
        return [interval]
    items: list[Node] = []
    for part in _split_top(tokens, "comma"):
        items.extend(_expand_pm(_parse_item(part)))
    return items


def _interval(tokens: list[tuple[str, str]]) -> Node | None:
    if not (tokens[0][0] == "open" and tokens[-1][0] == "close"):
        return None
    inner = tokens[1:-1]
    # The opening bracket must close at the end, not earlier.
    depth = 0
    for index, token in enumerate(tokens):
        if token[0] in ("open", "lbrace"):
            depth += 1
        elif token[0] in ("close", "rbrace"):
            depth -= 1
            if depth == 0 and index != len(tokens) - 1:
                return None
    parts = _split_top(inner, "comma")
    if len(parts) != 2:
        return None
    if any(rel[0] == "rel" for part in parts for rel in part):
        return None
    low = _parse_item(parts[0])
    high = _parse_item(parts[1])
    return ("interval", tokens[0][1], low, high, tokens[-1][1])


def _expand_pm(node: Node) -> list[Node]:
    kind = node[0]
    if kind == "pm":
        inner = _expand_pm(node[1])
        return inner + [("neg", i) for i in inner]
    if kind == "pmb":
        results = []
        for left in _expand_pm(node[1]):
            for right in _expand_pm(node[2]):
                results.append(("add", left, right))
                results.append(("sub", left, right))
        return results
    if kind in ("num", "sym", "pi", "inf"):
        return [node]
    if kind == "root":
        return [("root", child, node[2]) for child in _expand_pm(node[1])]
    if kind in ("neg", "group"):
        return [(kind, child) for child in _expand_pm(node[1])]
    if kind == "rel":
        return [
            ("rel", node[1], left, right)
            for left in _expand_pm(node[2])
            for right in _expand_pm(node[3])
        ]
    if kind in ("add", "sub", "mul", "div", "frac", "pow"):
        return [
            (kind, left, right)
            for left in _expand_pm(node[1])
            for right in _expand_pm(node[2])
        ]
    return [node]


# ---------------------------------------------------------------------------------------------
# Value

def _symbol(name: str) -> sympy.Symbol:
    return sympy.Symbol(name)


def to_sympy(node: Node):
    kind = node[0]
    if kind == "num":
        return sympy.Rational(node[1])
    if kind == "sym":
        return _symbol(node[1])
    if kind == "pi":
        return sympy.pi
    if kind == "inf":
        return sympy.oo
    if kind == "neg":
        return -to_sympy(node[1])
    if kind == "group":
        return to_sympy(node[1])
    if kind == "add":
        return to_sympy(node[1]) + to_sympy(node[2])
    if kind == "sub":
        return to_sympy(node[1]) - to_sympy(node[2])
    if kind == "mul":
        return to_sympy(node[1]) * to_sympy(node[2])
    if kind in ("div", "frac"):
        bottom = to_sympy(node[2])
        if bottom == 0:
            raise MathError("the answer divides by zero")
        return to_sympy(node[1]) / bottom
    if kind == "root":
        radicand = to_sympy(node[1])
        if radicand.is_number and radicand.is_real is not True:
            raise MathError("a root of that number is not a real number")
        if radicand.is_negative and node[2] == 2:
            raise MathError("a square root of a negative number is not a real number")
        return sympy.real_root(radicand, node[2]) if radicand.is_number else sympy.root(radicand, node[2])
    if kind == "pow":
        base = to_sympy(node[1])
        exponent = to_sympy(node[2])
        if exponent.is_number and abs(exponent) > MAX_POWER:
            raise MathError("the power is too large to read")
        if base == 0 and exponent.is_number and exponent <= 0:
            raise MathError("the answer divides by zero")
        return base**exponent
    raise MathError("cannot read the answer")


def value_of(node: Node):
    result = to_sympy(node)
    if result.has(sympy.zoo, sympy.nan, sympy.I):
        raise MathError("the answer is not a real number")
    return result


def _equal(a, b) -> bool:
    difference = a - b
    if difference == 0:
        return True
    if sympy.expand(difference) == 0:
        return True
    try:
        return sympy.simplify(difference) == 0
    except Exception:  # SymPy can fail on odd input. Unequal is the safe answer.
        return False


# ---------------------------------------------------------------------------------------------
# Form: judged on the unevaluated tree

def _has_symbols(node: Node) -> bool:
    kind = node[0]
    if kind in ("sym", "pi"):
        return True
    if kind in ("num", "inf"):
        return False
    return any(_has_symbols(child) for child in node[1:] if isinstance(child, tuple))


def _contains(node: Node, kinds: tuple[str, ...]) -> bool:
    if node[0] in kinds:
        return True
    return any(_contains(child, kinds) for child in node[1:] if isinstance(child, tuple))


def _is_rational(node: Node) -> bool:
    """A number built from digits alone: no letters, no roots, no pi."""
    return not _has_symbols(node) and not _contains(node, ("root", "inf"))


def _strip(node: Node) -> Node:
    while node[0] in ("group", "neg"):
        node = node[1]
    return node


def _terms(node: Node) -> list[Node]:
    if node[0] in ("add", "sub"):
        return _terms(node[1]) + _terms(node[2])
    if node[0] == "group" and node[1][0] in ("add", "sub"):
        return _terms(node[1])
    return [node]


def _factors(node: Node) -> list[Node]:
    if node[0] == "mul":
        return _factors(node[1]) + _factors(node[2])
    return [node]


def _is_int_literal(node: Node) -> bool:
    return node[0] == "num" and "." not in node[1]


def _squarefree_hint(radicand: int, index: int) -> str | None:
    if radicand <= 1 or radicand > 10**12:
        return None
    for prime, power in sympy.factorint(radicand).items():
        if power >= index:
            return f"simplify the root, as in {_simplified_root(radicand, index)}"
    return None


def _simplified_root(radicand: int, index: int) -> str:
    outside = 1
    inside = 1
    for prime, power in sympy.factorint(radicand).items():
        outside *= prime ** (power // index)
        inside *= prime ** (power % index)
    root = "\\sqrt" if index == 2 else "\\sqrt[3]"
    if inside == 1:
        return str(outside)
    return (str(outside) if outside != 1 else "") + f"{root}{{{inside}}}"


def _bare_decimal(node: Node) -> bool:
    return _strip(node)[0] == "num" and "." in _strip(node)[1]


def _decimal_hint(text: str) -> str | None:
    if text.endswith("0") or text.endswith("."):
        return "write the decimal without trailing zeros"
    return None


def _collapsible(node: Node) -> str | None:
    """A hint when pure numbers are left for the child to work out, or like terms uncombined."""
    kind = node[0]
    if kind in ("add", "sub"):
        first, second = _strip(node[1]), _strip(node[2])
        if _is_rational(first) and _is_rational(second):
            return "work out the sum of the numbers"
    if kind == "mul":
        numbers = [f for f in _factors(node) if _is_rational(_strip(f)) and _strip(f)[0] != "pow"]
        if len(numbers) > 1:
            return "multiply the numbers together"
        roots = [f for f in _factors(node) if _strip(f)[0] == "root"]
        if len(roots) > 1:
            return "combine the roots into one"
        seen: set[Node] = set()
        for factor in _factors(node):
            base = _strip(factor)
            if base[0] == "pow":
                base = base[1]
            if base[0] == "sym":
                if base in seen:
                    return "combine the repeated letters"
                seen.add(base)
    if kind == "pow" and _is_rational(node) and not _has_symbols(node):
        try:
            if value_of(node).is_Rational:
                return "work the power out as a number"
        except MathError:
            pass
    return None


def _walk(node: Node):
    yield node
    for child in node[1:]:
        if isinstance(child, tuple):
            yield from _walk(child)


def _form_problem(node: Node, *, whole: bool, allow_decimal: bool) -> str | None:
    """The first reason an answer is not in simplest form, or None."""
    top = _strip(node)
    for part in _walk(node):
        kind = part[0]
        if kind == "div":
            return "write the division as a fraction"
        if kind == "num" and "." in part[1]:
            if not allow_decimal:
                return "give the answer as a fraction"
            if not (whole and part is top):
                return "use fractions, not decimals, when roots or letters are involved"
            hint = _decimal_hint(part[1])
            if hint:
                return hint
            if sympy.Rational(part[1]).is_integer:
                return "write whole numbers as whole numbers"
        if kind == "frac":
            problem = _fraction_problem(part)
            if problem:
                return problem
        if kind == "root":
            problem = _root_problem(part)
            if problem:
                return problem
        problem = _collapsible(part)
        if problem:
            return problem
    # Terms: more written terms than the value has means like terms are left apart.
    try:
        value = sympy.expand(value_of(node))
    except MathError:
        return None
    if len(_terms(node)) > len(sympy.Add.make_args(value)):
        return "collect the like terms"
    return None


def _fraction_problem(node: Node) -> str | None:
    top, bottom = node[1], node[2]
    if _contains(top, ("frac", "div")) or _contains(bottom, ("frac", "div")):
        return "write one fraction, not a fraction inside a fraction"
    if any(part[0] == "num" and "." in part[1] for part in _walk(node)):
        return "use whole numbers in a fraction"
    if _contains(bottom, ("root",)):
        return "do not leave a root in the denominator"
    try:
        n, d = value_of(top), value_of(bottom)
    except MathError:
        return None
    if d.is_negative or bottom[0] == "neg":
        return "put the minus sign in front of the fraction or on the top"
    if _is_rational(top) and _is_rational(bottom) and n.is_Rational and d.is_Rational:
        if (n / d).is_integer:
            return "write whole numbers as whole numbers"
        if sympy.gcd(int(n), int(d)) != 1:
            return "write the fraction in lowest terms"
        return None
    try:
        divisor = sympy.gcd(sympy.expand(n), sympy.expand(d))
    except Exception:
        return None
    if divisor not in (1, -1) and divisor != 0:
        return "write the fraction in lowest terms"
    return None


def _root_problem(node: Node) -> str | None:
    radicand, index = node[1], node[2]
    if _contains(radicand, ("frac", "div")):
        return "do not leave a fraction under the root"
    if any(part[0] == "num" and "." in part[1] for part in _walk(radicand)):
        return "use a whole number under the root"
    if _is_int_literal(_strip(radicand)) and _strip(radicand) is radicand:
        return _squarefree_hint(int(radicand[1]), index)
    if _is_rational(radicand):
        return "work out the number under the root"
    return None


# --- the four answer forms ---------------------------------------------------------------------

def _places(text: str) -> int:
    return len(text.split(".")[1]) if "." in text else 0


def _as_decimal(node: Node) -> tuple[str, bool] | None:
    """The literal and sign of a lone decimal or whole number, or None."""
    negative = False
    while node[0] in ("neg", "group"):
        if node[0] == "neg":
            negative = not negative
        node = node[1]
    if node[0] != "num":
        return None
    return node[1], negative


def _judge_decimal(expected: Node, given: Node, places: int) -> Verdict:
    true_value = value_of(expected)
    decimal = _as_decimal(given)
    if decimal is None:
        value = value_of(given)
        return form_verdict(f"give the answer as a decimal to {places} places") if _equal(value, true_value) else WRONG
    literal, negative = decimal
    number = sympy.Rational(literal) * (-1 if negative else 1)
    given_places = _places(literal)
    tolerance = sympy.Rational(1, 2) / sympy.Integer(10) ** given_places
    difference = abs(number - true_value) - tolerance
    close = difference <= 0 if difference.is_Rational else sympy.N(difference, 40) <= sympy.Float("1e-30")
    if not close:
        return WRONG
    if given_places != places:
        return form_verdict(f"give the answer to {places} decimal places")
    return RIGHT


def _power_atoms(node: Node, bases: list[Node], coefficients: list[Node], allow_frac: bool) -> str | None:
    node = _strip_neg(node)
    if node[0] == "frac" and allow_frac:
        top_bases: list[Node] = []
        bottom_bases: list[Node] = []
        top_coefficients: list[Node] = []
        bottom_coefficients: list[Node] = []
        problem = _power_atoms(node[1], top_bases, top_coefficients, False) or _power_atoms(
            node[2], bottom_bases, bottom_coefficients, False
        )
        if problem:
            return problem
        for side_coefficients, side_bases in ((top_coefficients, top_bases), (bottom_coefficients, bottom_bases)):
            # Each side of a fraction has its own coefficient.
            if len(side_coefficients) > 1:
                return "multiply the numbers into one coefficient"
            if side_coefficients and side_coefficients[0] in side_bases:
                return "combine the number with the power of the same number"
        if any(b in bottom_bases for b in top_bases):
            return "cancel the letters the top and bottom share"
        bases.extend(top_bases + bottom_bases)
        return None
    for factor in _factors(node):
        factor = _strip_neg(factor)
        if factor[0] == "group" and len(_factors(factor[1])) > 1 and factor[1][0] == "mul":
            return "multiply out the brackets"
        if factor[0] == "num":
            if "." in factor[1]:
                return "use whole numbers"
            coefficients.append(factor)
        elif factor[0] == "sym":
            if factor in bases:
                return "combine the repeated letters into one power"
            bases.append(factor)
        elif factor[0] == "pow":
            base = factor[1]
            if base[0] == "group" and base[1][0] == "neg" and base[1][1][0] == "num":
                base = base[1]  # a negative number as the base, such as (-2)^7
            if base[0] not in ("sym", "num", "neg"):
                return "write each letter or number as one power"
            if base in bases:
                return "combine the repeated bases into one power"
            bases.append(base)
            problem = _collapsible(factor[2])
            if problem:
                return problem
            if any(part[0] in ("frac", "div") for part in _walk(factor[2])):
                return "write the power without a fraction"
        else:
            return "write the answer as a product of powers"
    return None


def _strip_neg(node: Node) -> Node:
    while node[0] == "neg" or (node[0] == "group" and node[1][0] == "neg"):
        node = node[1]
    return node


def _exponent_problem(node: Node, expected: Node) -> str | None:
    if _contains(expected, ("pow",)) and not _contains(node, ("pow",)):
        return "write it as a power"
    bases: list[Node] = []
    coefficients: list[Node] = []
    problem = _power_atoms(node, bases, coefficients, allow_frac=_contains(expected, ("frac",)))
    if problem:
        return problem
    if len(coefficients) > 1:
        return "multiply the numbers into one coefficient"
    if coefficients and coefficients[0] in bases:
        return "combine the number with the power of the same number"
    return None


# ---------------------------------------------------------------------------------------------
# Judging

def _expression_verdict(expected: Node, given: Node, form: str) -> Verdict:
    given_value = value_of(given)
    expected_value = value_of(expected)
    if form.startswith("decimal:"):
        return _judge_decimal(expected, given, int(form.split(":", 1)[1]))
    if not _equal(given_value, expected_value):
        return WRONG
    if form == "exponent":
        problem = _exponent_problem(given, expected)
    else:
        problem = _form_problem(given, whole=True, allow_decimal=form != "fraction")
    return form_verdict(problem) if problem else RIGHT


_FLIP = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}


def _relation_normal(node: Node):
    """(difference, kind): kind is '=' or a non-strict/strict '<' form, flipped so it points less-than."""
    _, op, left, right = node
    difference = value_of(left) - value_of(right)
    if op in (">", ">="):
        return -difference, _FLIP[op]
    return difference, op


def _ratio(expected_diff, given_diff):
    """The constant by which one side's difference is a multiple of the other's, or None."""
    if given_diff == 0 or expected_diff == 0:
        return None
    ratio = sympy.simplify(given_diff / expected_diff)
    return ratio if ratio.is_number and ratio.is_finite else None


def _relation_verdict(expected: Node, given: Node, form: str) -> Verdict:
    expected_diff, expected_op = _relation_normal(expected)
    given_diff, given_op = _relation_normal(given)
    if expected_op != given_op:
        return WRONG
    ratio = _ratio(expected_diff, given_diff)
    if ratio is None:
        return WRONG
    if expected_op == "=":
        if ratio not in (1, -1):
            return form_verdict("solve it so the letter stands alone")
    elif ratio.is_negative:
        return WRONG
    elif ratio != 1:
        return form_verdict("solve it so the letter stands alone")
    # A letter on its own on one side, when the right answer has one.
    if any(side[0] == "sym" for side in expected[2:]):
        if not any(side[0] == "sym" for side in given[2:]):
            return form_verdict("write the letter on its own on one side")
    for side in given[2:]:
        if side[0] == "sym":
            continue
        problem = _form_problem(side, whole=True, allow_decimal=form != "fraction")
        if problem:
            return form_verdict(problem)
    return RIGHT


def _interval_verdict(expected: Node, given: Node, form: str) -> Verdict:
    if expected[1] != given[1] or expected[4] != given[4]:
        return WRONG
    verdicts = []
    for want, got in ((expected[2], given[2]), (expected[3], given[3])):
        verdicts.append(_endpoint_verdict(want, got, form))
    if WRONG in verdicts:
        return WRONG
    for verdict in verdicts:
        if verdict.kind == "form":
            return verdict
    return RIGHT


def _endpoint_verdict(expected: Node, given: Node, form: str) -> Verdict:
    if _strip(expected)[0] == "inf" or _strip(given)[0] == "inf":
        want = to_sympy(expected)
        got = to_sympy(given)
        return RIGHT if want == got else WRONG
    return _expression_verdict(expected, given, form)


def _item_verdict(expected: Node, given: Node, form: str) -> Verdict:
    def shape(node: Node) -> str:
        return node[0] if node[0] in ("rel", "interval") else "expression"

    if shape(expected) != shape(given):
        return WRONG
    if expected[0] == "rel":
        return _relation_verdict(expected, given, form)
    if expected[0] == "interval":
        return _interval_verdict(expected, given, form)
    return _expression_verdict(expected, given, form)


def _check_form(form: str) -> None:
    if form in ("exact", "fraction", "exponent"):
        return
    if form.startswith("decimal:") and form[len("decimal:") :].isdigit():
        return
    raise MathError(f"unknown answer form {form!r}")


def mark(form: str, expected: str, given: str) -> Verdict:
    """Mark ``given`` against ``expected``. Both are LaTeX. Raises MathError for either one unread."""
    _check_form(form)
    try:
        want = parse(expected)
    except MathError as problem:
        raise MathError(f"the expected answer cannot be read: {problem}") from None
    try:
        got = parse(given)
    except MathError as problem:
        raise MathError(f"the answer cannot be read: {problem}") from None
    if len(want) != len(got):
        return WRONG
    # Each expected member needs its own given member. Prefer an exact match, then a form problem.
    remaining = list(got)
    best_form: Verdict | None = None
    for item in want:
        chosen: Verdict | None = None
        chosen_index = -1
        for index, candidate in enumerate(remaining):
            try:
                verdict = _item_verdict(item, candidate, form)
            except MathError as problem:
                raise MathError(f"the answer cannot be read: {problem}") from None
            if verdict.kind == "right":
                chosen, chosen_index = verdict, index
                break
            if verdict.kind == "form" and chosen is None:
                chosen, chosen_index = verdict, index
        if chosen is None:
            return WRONG
        del remaining[chosen_index]
        if chosen.kind == "form" and best_form is None:
            best_form = chosen
    return best_form or RIGHT


def read_back(text: str) -> str:
    """The answer as the server read it, one member per line, for the sandbox page."""
    return "\n".join(_describe(item) for item in parse(text))


def _describe(node: Node) -> str:
    kind = node[0]
    if kind == "interval":
        return f"interval {node[1]} {_describe(node[2])} , {_describe(node[3])} {node[4]}"
    if kind == "rel":
        return f"{_describe(node[2])} {node[1]} {_describe(node[3])}"
    if kind == "num" or kind == "sym":
        return node[1]
    if kind == "pi":
        return "pi"
    if kind == "inf":
        return "infinity"
    if kind == "neg":
        return f"-{_describe(node[1])}"
    if kind == "group":
        return f"({_describe(node[1])})"
    if kind == "root":
        return f"root{node[2]}({_describe(node[1])})"
    if kind == "frac":
        return f"frac({_describe(node[1])} / {_describe(node[2])})"
    symbols = {"add": "+", "sub": "-", "mul": "*", "div": "/", "pow": "^"}
    return f"{_describe(node[1])} {symbols[kind]} {_describe(node[2])}"


# ---------------------------------------------------------------------------------------------
# Command line

def _take_values(argv: list[str]) -> list[str]:
    """Make a value or answer that starts with ``-`` safe for argparse, which reads it as an option."""
    joined: list[str] = []
    rest: list[str] = []
    index = 0
    while index < len(argv):
        token = argv[index]
        if token in ("--form", "--expected") and index + 1 < len(argv):
            joined.append(f"{token}={argv[index + 1]}")
            index += 2
            continue
        if token in ("mark", "-h", "--help") or token.startswith(("--form=", "--expected=")):
            joined.append(token)
        else:
            rest.append(token)
        index += 1
    return joined + (["--", *rest] if rest else [])


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m policy.maths", description=__doc__.split("\n\n")[0])
    commands = parser.add_subparsers(dest="command", required=True)
    mark_parser = commands.add_parser("mark", help="mark one answer against the expected answer")
    mark_parser.add_argument("--form", required=True, help="exact, fraction, decimal:<places>, or exponent")
    mark_parser.add_argument("--expected", required=True, help="the right answer, as LaTeX")
    mark_parser.add_argument("answer", help="the answer to mark, as LaTeX")
    args = parser.parse_args(_take_values(sys.argv[1:] if argv is None else argv))
    try:
        print(mark(args.form, args.expected, args.answer))
    except MathError as problem:
        print(f"error: {problem}", file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
