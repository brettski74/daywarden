"""The ``exponents`` task: generated expressions to simplify with the exponent laws, each with a worked solution.

A task's body lists ``rules``, each an exponent law with a ``weight``, the ``bases`` the questions
may use (``numbers`` or ``letters``), and ``max_rules``, the most laws one question may combine.
Each question draws between 1 and ``max_rules`` laws, the first by weight, builds an expression that
needs exactly those laws, and works out the answer and the steps together.

A question is a small expression tree: a ``leaf`` (a coefficient times powers of bases), a product, a
quotient, or a power of another expression. Building a question adds one operation per chosen law to
a leaf. The tree is then simplified from the inside out, and the law each step uses is read off the
shape of what is being simplified, so the worked solution names the law that is really applied. A
draw is kept only when the laws it used are the chosen ones, plus the power of a power that every
power of a product or quotient needs inside it. Anything else is thrown away and drawn again.

Whole-number coefficients are multiplied out (``(2a^3)^2 = 4a^6``). Powers of number bases stay as
powers (``2^7``), and a negative number base is written in brackets (``(-2)^7``).
"""

from __future__ import annotations

import math
import random
from collections.abc import Mapping
from dataclasses import dataclass

from policy.maths_quiz import Kind
from policy.quiz import is_whole

EXPONENTS = "exponents"
LABEL = "Exponents"
DEFAULT_TIMEOUT = "3m"
PROMPT = "Simplify. Write your answer in exponent form."
RULES = (
    "product",
    "quotient",
    "power_of_power",
    "power_of_product",
    "power_of_quotient",
    "zero",
)
BASES = ("numbers", "letters")
LETTERS = ("a", "b", "x", "y")
NUMBERS = (2, 3, 5, 10, -2)
DEFAULT_MAX_RULES = 2
LEAST_MAX_RULES = 1
MOST_MAX_RULES = 3
LEVELS = {1: 0.5, 2: 1.0, 3: 1.5}
LARGEST_EXPONENT = 20
LARGEST_COEFFICIENT = 500
DRAWS = 4000

_BODY_KEYS = frozenset({"rules", "bases", "max_rules"})
_RULE_KEYS = frozenset({"rule", "weight"})

Step = dict


class Reject(Exception):
    """A draw that does not make a good question, so it is thrown away."""


# ---------------------------------------------------------------------------------------------
# A coefficient times powers of bases


@dataclass(frozen=True)
class Mono:
    """A whole-number coefficient times powers of bases, a base being a letter or a whole number."""

    coef: int
    factors: tuple  # ((base, exponent), ...) in order

    @property
    def bases(self) -> dict:
        return dict(self.factors)

    @property
    def trivial(self) -> bool:
        return self.coef == 1 and not self.factors


def order(base) -> tuple:
    return (isinstance(base, int), base)


def mono(coef: int, exponents: Mapping, *, keep_zero: bool = False) -> Mono:
    """Return a ``Mono``, in the standard order, leaving out bases with exponent 0 unless ``keep_zero``."""
    if coef > LARGEST_COEFFICIENT:
        raise Reject("coefficient too large")
    if any(power > LARGEST_EXPONENT for power in exponents.values()):
        raise Reject("exponent too large")
    kept = [(base, power) for base, power in exponents.items() if power != 0 or keep_zero]
    return Mono(coef, tuple(sorted(kept, key=lambda item: order(item[0]))))


def base_tex(base) -> str:
    if isinstance(base, int) and base < 0:
        return f"\\left({base}\\right)"
    return str(base)


def factor_tex(base, power: int, *, alone: bool = False) -> str:
    """Return one base to a power: ``x^{3}``, ``(-2)^{4}``, and the bare base when the power is 1."""
    if power == 1:
        return str(base) if alone or not (isinstance(base, int) and base < 0) else base_tex(base)
    return f"{base_tex(base)}^{{{power}}}"


def separator(factors) -> str:
    return "\\cdot " if factors and isinstance(factors[0][0], int) else ""


def mono_tex(item: Mono, *, zero_as_one: bool = False) -> str:
    """Return a ``Mono`` as LaTeX: ``6a^{5}b^{2}``, ``2^{6}\\cdot 5^{2}``, or the coefficient alone. With ``zero_as_one`` a power with exponent 0 shows as 1."""
    if not item.factors:
        return str(item.coef)
    alone = len(item.factors) == 1 and item.coef == 1
    parts = [
        "1" if zero_as_one and power == 0 else factor_tex(base, power, alone=alone) for base, power in item.factors
    ]
    sep = separator(item.factors)
    if zero_as_one and "1" in parts:
        sep = "\\cdot "
    body = sep.join(parts)
    if item.coef == 1:
        return body
    return f"{item.coef}{'\\cdot ' if zero_as_one and '1' in parts else ''}{body}"


@dataclass(frozen=True)
class Val:
    """A simplified value: a ``Mono``, or a fraction of two of them when ``den`` is set."""

    num: Mono
    den: Mono | None = None


def val_tex(value: Val) -> str:
    if value.den is None:
        return mono_tex(value.num)
    return f"\\frac{{{mono_tex(value.num)}}}{{{mono_tex(value.den)}}}"


def step(note: str, latex: str) -> Step:
    return {"note": note, "latex": latex}


# ---------------------------------------------------------------------------------------------
# The expression tree: ("leaf", Mono), ("prod", a, b), ("quot", a, b), ("pow", a, n)


def tree_tex(node) -> str:
    kind = node[0]
    if kind == "leaf":
        return mono_tex(node[1])
    if kind == "prod":
        return f"{tree_tex(node[1])}\\cdot {tree_tex(node[2])}"
    if kind == "quot":
        return f"\\frac{{{tree_tex(node[1])}}}{{{tree_tex(node[2])}}}"
    return f"\\left({tree_tex(node[1])}\\right)^{{{node[2]}}}"


def power_tex(item: Mono, n: int) -> str:
    """Return a ``Mono`` to the power ``n``, with brackets unless it is a lone base or number."""
    if not item.factors:
        return f"{item.coef}^{{{n}}}"
    if item.coef == 1 and len(item.factors) == 1 and item.factors[0][1] == 1:
        base = item.factors[0][0]
        return f"{base_tex(base)}^{{{n}}}"
    return f"\\left({mono_tex(item)}\\right)^{{{n}}}"


def join_parts(parts: list[str], like: Mono | None) -> str:
    sep = separator(like.factors) if like else ""
    return sep.join(part for part in parts if part)


def eval_product(a: Mono, b: Mono, steps: list, laws: set) -> Val:
    ea, eb = a.bases, b.bases
    shared = [base for base in ea if base in eb]
    if not shared:
        raise Reject("a product with nothing to combine")
    result = mono(a.coef * b.coef, {base: ea.get(base, 0) + eb.get(base, 0) for base in {*ea, *eb}})
    laws.add("product")
    coefficient = ""
    if a.coef != 1 and b.coef != 1:
        coefficient = f"\\left({a.coef}\\cdot {b.coef}\\right)"
    elif a.coef * b.coef != 1:
        coefficient = str(a.coef * b.coef)
    parts = []
    for base in sorted({*ea, *eb}, key=order):
        if base in shared:
            parts.append(f"{base_tex(base)}^{{{ea[base]}+{eb[base]}}}")
        else:
            parts.append(factor_tex(base, ea.get(base) or eb[base]))
    middle = coefficient + join_parts(parts, result if result.factors else a)
    chain = f"{mono_tex(a)}\\cdot {mono_tex(b)}={middle}"
    if middle != mono_tex(result):
        chain += f"={mono_tex(result)}"
    steps.append(step("Product of powers", chain))
    return Val(result)


def eval_quotient(a: Mono, b: Mono, steps: list, laws: set) -> Val:
    ea, eb = a.bases, b.bases
    shared = [base for base in eb if base in ea]
    if any(ea[base] <= eb[base] for base in shared):
        raise Reject("a quotient that would leave no power or a negative one")
    divides = b.coef == 1 or a.coef % b.coef == 0
    if not divides and math.gcd(a.coef, b.coef) != 1:
        raise Reject("a coefficient that half cancels")
    top_coef = a.coef // b.coef if divides else a.coef
    bottom_coef = 1 if divides else b.coef
    top = {base: power - eb.get(base, 0) for base, power in ea.items()}
    bottom = {base: power for base, power in eb.items() if base not in ea}
    num = mono(top_coef, top)
    den = mono(bottom_coef, bottom)
    result = Val(num, None if den.trivial else den)
    if not shared:
        return result
    laws.add("quotient")
    top_parts = [
        f"{base_tex(base)}^{{{power}-{eb[base]}}}" if base in eb else factor_tex(base, power)
        for base, power in sorted(ea.items(), key=lambda item: order(item[0]))
    ]
    bottom_parts = [factor_tex(base, power) for base, power in sorted(bottom.items(), key=lambda item: order(item[0]))]
    sep_like = a if a.factors else b
    if divides and b.coef > 1:
        front = f"\\frac{{{a.coef}}}{{{b.coef}}}"
        middle = front + join_parts(top_parts, sep_like)
    else:
        middle = (str(a.coef) if a.coef != 1 else "") + join_parts(top_parts, sep_like)
    if bottom_parts or bottom_coef != 1:
        low = (str(bottom_coef) if bottom_coef != 1 else "") + join_parts(bottom_parts, sep_like)
        middle = f"\\frac{{{(str(top_coef) if top_coef != 1 else '') + join_parts(top_parts, sep_like)}}}{{{low}}}"
    chain = f"\\frac{{{mono_tex(a)}}}{{{mono_tex(b)}}}={middle}"
    if middle != val_tex(result):
        chain += f"={val_tex(result)}"
    steps.append(step("Quotient of powers", chain))
    return result


def raised(item: Mono, n: int) -> Mono:
    return mono(item.coef**n, {base: power * n for base, power in item.factors})


def distributed_tex(item: Mono, n: int) -> str:
    """Return ``item`` to the power ``n`` with ``n`` handed to each part: ``2^{2}\\left(a^{3}\\right)^{2}b^{2}``."""
    parts = [
        f"\\left({factor_tex(base, power)}\\right)^{{{n}}}" if power > 1 else f"{base_tex(base)}^{{{n}}}"
        for base, power in item.factors
    ]
    front = f"{item.coef}^{{{n}}}" if item.coef != 1 else ""
    return front + join_parts(parts, item)


def power_of_powers(item: Mono, n: int) -> list[str]:
    """Return the ``(a^{m})^{n}=a^{mn}`` lines for every part of ``item`` with exponent above 1."""
    return [
        f"\\left({factor_tex(base, power)}\\right)^{{{n}}}={base_tex(base)}^{{{power * n}}}"
        for base, power in item.factors
        if power > 1
    ]


def eval_power(value: Val, n: int, steps: list, laws: set) -> Val:
    if value.num.trivial and value.den is None:
        raise Reject("a power of 1")
    if n == 0:
        laws.add("zero")
        steps.append(step("Zero exponent", f"{power_tex_val(value, 0)}=1"))
        return Val(mono(1, {}))
    if value.den is not None:
        return eval_power_of_quotient(value, n, steps, laws)
    item = value.num
    if not item.factors:
        raise Reject("a power of a number")
    if item.coef == 1 and len(item.factors) == 1:
        base, power = item.factors[0]
        if power == 1:
            raise Reject("a power with no law in it")
        laws.add("power_of_power")
        result = raised(item, n)
        steps.append(
            step(
                "Power of a power",
                f"\\left({factor_tex(base, power)}\\right)^{{{n}}}={base_tex(base)}^{{{power}\\cdot {n}}}={mono_tex(result)}",
            )
        )
        return Val(result)
    laws.add("power_of_product")
    result = raised(item, n)
    inner = power_of_powers(item, n)
    if inner:
        laws.add("power_of_power")
    steps.append(step("Power of a product", f"{power_tex(item, n)}={distributed_tex(item, n)}"))
    add_power_steps(item, n, result, inner, steps)
    return Val(result)


def add_power_steps(item: Mono, n: int, result: Mono, inner: list[str], steps: list) -> None:
    """Add the steps that finish a power once ``n`` has been handed to every part."""
    for line in inner:
        steps.append(step("Power of a power", line))
    if item.coef != 1:
        steps.append(step("Work out the number", f"{item.coef}^{{{n}}}={item.coef**n}"))
    if inner or item.coef != 1:
        steps.append(step("Put the parts together", f"{distributed_tex(item, n)}={mono_tex(result)}"))


def power_tex_val(value: Val, n: int) -> str:
    if value.den is None:
        return power_tex(value.num, n)
    return f"\\left({val_tex(value)}\\right)^{{{n}}}"


def eval_power_of_quotient(value: Val, n: int, steps: list, laws: set) -> Val:
    laws.add("power_of_quotient")
    num, den = value.num, value.den
    top, bottom = raised(num, n), raised(den, n)
    steps.append(
        step(
            "Power of a quotient",
            f"\\left({val_tex(value)}\\right)^{{{n}}}=\\frac{{{power_tex(num, n)}}}{{{power_tex(den, n)}}}",
        )
    )
    for part in (num, den):
        inner = power_of_powers(part, n)
        if inner:
            laws.add("power_of_power")
        for line in inner:
            steps.append(step("Power of a power", line))
        if part.coef != 1:
            steps.append(step("Work out the number", f"{part.coef}^{{{n}}}={part.coef**n}"))
    return Val(top, bottom)


def evaluate(node, steps: list, laws: set) -> Val:
    """Simplify ``node`` from the inside out, adding the steps and the laws used."""
    kind = node[0]
    if kind == "leaf":
        item = node[1]
        if any(power == 0 for _, power in item.factors):
            laws.add("zero")
            simplified = mono(item.coef, item.bases)
            chain = f"{mono_tex(item)}={mono_tex(item, zero_as_one=True)}"
            if mono_tex(item, zero_as_one=True) != mono_tex(simplified):
                chain += f"={mono_tex(simplified)}"
            steps.append(step("Zero exponent", chain))
            return Val(simplified)
        return Val(item)
    if kind == "pow":
        return eval_power(evaluate(node[1], steps, laws), node[2], steps, laws)
    left = evaluate(node[1], steps, laws)
    right = evaluate(node[2], steps, laws)
    if left.den is not None or right.den is not None:
        raise Reject("a product or quotient of fractions")
    if kind == "prod":
        return eval_product(left.num, right.num, steps, laws)
    return eval_quotient(left.num, right.num, steps, laws)


def exponents_of(node) -> list[int]:
    if node[0] == "leaf":
        return [power for _, power in node[1].factors]
    if node[0] == "pow":
        return [node[2], *exponents_of(node[1])]
    return exponents_of(node[1]) + exponents_of(node[2])


# ---------------------------------------------------------------------------------------------
# Building a question that needs the chosen laws


def new_leaf(rng: random.Random, letters: bool, pool: list, count: int, low: int, high: int, *, zero: bool = False, avoid=()) -> tuple:
    free = [base for base in pool if base not in avoid]
    chosen = rng.sample(free, count)
    exps = {base: rng.randint(low, high) for base in chosen}
    coef = rng.randint(2, 6) if letters and rng.random() < 0.45 else 1
    if zero:
        exps[rng.choice([base for base in pool if base not in exps])] = 0
    return ("leaf", mono(coef, exps, keep_zero=True))


def pick_pool(rng: random.Random, letters: bool) -> list:
    if letters:
        return list(LETTERS)
    chosen = rng.sample(NUMBERS, 4)
    if 2 in chosen and -2 in chosen:
        chosen.remove(rng.choice((2, -2)))
    return chosen


def operations(rules: list[str]) -> list[str]:
    """Return the operations that bring in ``rules``, one wrapper for the power rules that can share one."""
    ops = [rule for rule in rules if rule in ("product", "quotient", "power_of_quotient", "power_of_product")]
    if "power_of_power" in rules and not {"power_of_product", "power_of_quotient"} & set(rules):
        ops.append("power_of_power")
    return ops


def build(rng: random.Random, letters: bool, rules: list[str], inner_powers: bool = True) -> dict:
    """Return one question that uses exactly ``rules`` (and the power of a power inside a power of a product or quotient).

    Without ``inner_powers`` a power of a product or quotient raises bases that have no exponent yet, as in (x/3)^3,
    so it needs no power of a power.
    """
    pool = pick_pool(rng, letters)
    ops = operations(rules)
    rng.shuffle(ops)
    zero = "zero" in rules
    wraps = [op for op in ops if op.startswith("power_of")]
    if "power_of_product" in rules:
        count = rng.choice((2, 2, 3)) if letters else 2
    else:
        count = rng.choice((1, 1, 1, 2))
    nested = len(wraps) > 1  # more than one power leaves little room under the largest exponent
    if wraps:
        low, high = (1, 2) if nested else (1, 4) if count > 1 else (2, 5)
    else:
        low, high = (1, 6) if count > 1 else (2, 9)
    if "power_of_power" in rules and "power_of_product" not in rules:
        count, low, high = 1, 2, 3 if nested else 5
    if wraps and not inner_powers and "power_of_power" not in rules:
        low = high = 1
    largest_power = 3 if nested else 4
    if rules == ["zero"] and rng.random() < 0.4:
        leaf = new_leaf(rng, letters, pool, rng.choice((1, 2)), 1, 5)
        tree = ("pow", leaf, 0)
    else:
        tree = new_leaf(rng, letters, pool, count, low, high, zero=zero)
    for op in ops:
        current = evaluate(tree, [], set())
        if current.den is not None:
            raise Reject("an operation after a fraction")
        have = current.num
        bases = have.bases
        if op in ("power_of_power", "power_of_product"):
            tree = ("pow", tree, rng.randint(2, largest_power))
        elif op == "power_of_quotient":
            tree = ("pow", ("quot", tree, denominator(rng, letters, pool, have)), rng.randint(2, min(largest_power, 4)))
        elif op == "product":
            if not bases:
                raise Reject("nothing to multiply")
            shared = rng.sample(list(bases), rng.randint(1, min(2, len(bases))))
            exps = {base: rng.randint(1, 3 if wraps else 6) for base in shared}
            extra = [base for base in pool if base not in bases]
            if extra and rng.random() < 0.3:
                exps[rng.choice(extra)] = rng.randint(1, 5)
            coef = rng.randint(2, 6) if letters and rng.random() < 0.4 else 1
            other = ("leaf", mono(coef, exps))
            tree = ("prod", tree, other) if rng.random() < 0.5 else ("prod", other, tree)
        else:  # quotient
            big = [base for base, power in bases.items() if power >= 2]
            if not big:
                raise Reject("nothing to divide by")
            chosen = rng.sample(big, rng.randint(1, min(2, len(big))))
            exps = {base: rng.randint(1, bases[base] - 1) for base in chosen}
            coef = 1
            if have.coef > 1 and rng.random() < 0.6:
                coef = rng.choice([d for d in range(2, have.coef + 1) if have.coef % d == 0])
            tree = ("quot", tree, ("leaf", mono(coef, exps)))
    return tree


def denominator(rng: random.Random, letters: bool, pool: list, have: Mono) -> tuple:
    """Return a denominator that shares nothing with ``have``, so the quotient stays a fraction."""
    free = [base for base in pool if base not in have.bases]
    if not free and not letters:
        raise Reject("no base left for the denominator")
    exps = {}
    coef = 1
    if free and (not letters or rng.random() < 0.55):
        exps[rng.choice(free)] = rng.randint(1, 4) if rng.random() < 0.7 else 1
    if letters and (not exps or rng.random() < 0.35):
        coef = rng.randint(2, 5)
    return ("leaf", mono(coef, exps))


def draw_question(rng: random.Random, letters: bool, rules: list[str], most: int = MOST_MAX_RULES) -> dict:
    """Return a question that uses the laws in ``rules`` and no more than ``most`` laws in all, or raise ``Reject``.

    The power of a power that a power of a product or quotient brings in counts toward ``most``, so a learner is never
    asked to combine more laws than the task allows.
    """
    tree = build(rng, letters, rules, inner_powers=len(rules) < most)
    if any(power > LARGEST_EXPONENT for power in exponents_of(tree)):
        raise Reject("exponent too large")
    steps: list = []
    laws: set = set()
    result = evaluate(tree, steps, laws)
    if not set(rules) <= laws or not laws <= {*rules, "power_of_power"}:
        raise Reject("not the laws asked for")
    if len(laws) > most:
        raise Reject("more laws than max_rules")
    if (result.den is not None) != ("power_of_quotient" in laws):
        raise Reject("a fraction without the law for it")
    for part in (result.num, result.den):
        # Bare numbers in an answer are read as coefficients, and a coefficient is one number, so 3\\cdot 5 would be 15.
        if part is not None and len([base for base, power in part.factors if power == 1 and isinstance(base, int)]) > 1:
            raise Reject("two bare numbers in an answer")
    if result.num.trivial and result.den is None and "zero" not in rules:
        raise Reject("an answer of 1")
    if not result.num.factors and result.den is None and "zero" not in laws:
        raise Reject("an answer with no power in it")
    return {
        "latex": tree_tex(tree),
        "prompt": PROMPT,
        "letter": None,
        "single": True,
        "form": "exponent",
        "answers": [val_tex(result)],
        "steps": steps,
        "level": LEVELS[len(laws)],
        "pattern": "+".join(rules),
    }


# ---------------------------------------------------------------------------------------------
# The task body


def _rules(body: Mapping) -> list[dict]:
    if "rules" not in body:
        return [{"rule": rule, "weight": 1} for rule in RULES]
    listed = body["rules"]
    names = ", ".join(RULES)
    if not isinstance(listed, list) or not listed:
        raise ValueError(f"rules: must be a list of one or more rules. Use {names}")
    rules: list[dict] = []
    for position, item in enumerate(listed, start=1):
        where = f"rules entry {position}"
        if isinstance(item, str):
            item = {"rule": item}
        if not isinstance(item, Mapping):
            raise ValueError(f"{where}: must be a rule name, or a mapping with rule and weight")
        unknown = sorted(set(item) - _RULE_KEYS)
        if unknown:
            raise ValueError(f"{where}: {unknown[0]}: unknown setting")
        name = item.get("rule")
        if name not in RULES:
            raise ValueError(f"{where}: {name!r} is not a rule. Use {names}")
        weight = item.get("weight", 1)
        if not is_whole(weight) or weight < 1:
            raise ValueError(f"{where}: weight must be a whole number, 1 or more")
        if any(entry["rule"] == name for entry in rules):
            raise ValueError(f"{where}: {name} is listed more than once")
        rules.append({"rule": name, "weight": weight})
    return rules


def _bases(body: Mapping) -> list[str]:
    if "bases" not in body:
        return list(BASES)
    listed = body["bases"]
    allowed = ", ".join(BASES)
    if not isinstance(listed, list) or not listed:
        raise ValueError(f"bases: must be a list of one or more of {allowed}")
    for item in listed:
        if item not in BASES:
            raise ValueError(f"bases: {item!r} is not a kind of base. Use {allowed}")
    if len(set(listed)) != len(listed):
        raise ValueError("bases: a kind is listed more than once")
    return [kind for kind in BASES if kind in listed]


def parse_fields(body: Mapping) -> dict:
    """Check the ``rules``, ``bases`` and ``max_rules`` of an exponents body and return them with their defaults filled in."""
    most = body.get("max_rules", DEFAULT_MAX_RULES)
    if not is_whole(most) or not LEAST_MAX_RULES <= most <= MOST_MAX_RULES:
        raise ValueError(f"max_rules: must be a whole number from {LEAST_MAX_RULES} to {MOST_MAX_RULES}")
    return {"rules": _rules(body), "bases": _bases(body), "max_rules": int(most)}


def choose_rules(fields: Mapping, rng: random.Random) -> list[str]:
    """Return the laws one question uses: between 1 and ``max_rules`` of them, the first drawn by weight."""
    pending = [(item["rule"], item["weight"]) for item in fields["rules"]]
    count = rng.randint(1, min(fields["max_rules"], len(pending)))
    chosen: list[str] = []
    while len(chosen) < count:
        name = rng.choices([rule for rule, _ in pending], [weight for _, weight in pending])[0]
        chosen.append(name)
        pending = [(rule, weight) for rule, weight in pending if rule != name]
    return [rule for rule in RULES if rule in chosen]


def generate(fields: Mapping, rng: random.Random) -> dict:
    """Return one question, drawing laws and numbers again until the draw makes a tidy question."""
    kinds = fields["bases"]
    for _ in range(DRAWS):
        rules = choose_rules(fields, rng)
        try:
            return draw_question(rng, rng.choice(kinds) == "letters", rules, fields["max_rules"])
        except Reject:
            continue
    raise RuntimeError(f"the exponents task found no tidy question in {DRAWS} draws")


KIND = Kind(EXPONENTS, LABEL, _BODY_KEYS, DEFAULT_TIMEOUT, parse_fields, generate)
