"""The maths task pages' data (S050.6): what a task page shows of an equations, exponents, inequalities, or word problems task.

A task page lists the patterns (or rules) the type has, each with an example question the server draws, so the page never
holds its own copy of them. The list saved is ``patterns`` or ``rules`` as the policy file writes it: a flow mapping per
entry with ``weight``. The page's checkboxes (``solutions``, ``bases``) are written as a name list. Everything the page
sends is checked by the type's own ``parse_fields`` when the policy is checked, as for every task, so the one set of load
errors applies. A list or choice that is the same as the file's, or the default when the file leaves it out, leaves the
file as it was.

A word problems task has the settings and the pools it names, as a capitalisation task does. Its sentences are problems,
in ``word_problem_pools/``.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Mapping
from dataclasses import dataclass
from functools import cache
from pathlib import Path

import yaml

from policy import maths_equations, maths_exponents, maths_inequalities, sentence_pools, word_problems
from policy.task_edit import ListEdit, ListItem, WrittenTask, name_list

SETTINGS = ("timeout", "correct_answers_required", "minimum_questions", "maximum_questions")

SOLUTION_LABELS = {"integer": "Integer", "fraction": "Fraction", "root": "Root", "decimal": "Decimal (2 places)"}
BASE_LABELS = {"numbers": "Numbers", "letters": "Letters"}
ANSWER_FORM_LABELS = {
    "inequality": "Inequality",
    "interval": "Interval",
    "both": "Both, in two fields",
    "mixed": "Mixed, one or the other",
}
SOLUTIONS = "solutions"
BASES = "bases"


@dataclass(frozen=True)
class Shape:
    """What one type's page lists: its list of patterns or rules, its checkbox choices, and its text settings."""

    type: str
    list_field: str
    key: str
    noun: str
    names: tuple[str, ...]
    parse: Callable[[Mapping], dict]
    example: Callable[[str], str]
    kinds: Callable[[str], tuple[str, ...]] | None = None
    choices: tuple[tuple[str, Mapping[str, str]], ...] = ()
    scalars: tuple[str, ...] = ()
    default_timeout: str = "3m"


def _example_with(build: Callable[[random.Random], dict]) -> str:
    for seed in range(40):
        try:
            return build(random.Random(seed))["latex"]
        except Exception:  # noqa: BLE001 - a draw that finds no tidy numbers tries the next seed
            continue
    return ""


@cache
def _pattern_example(module_name: str, name: str) -> str:
    module = {"equations": maths_equations, "inequalities": maths_inequalities}[module_name]
    pattern = module.PATTERNS[name]
    return _example_with(lambda rng: pattern.build(rng, pattern.kinds[0], "x"))


@cache
def _rule_example(name: str) -> str:
    return _example_with(lambda rng: maths_exponents.draw_question(rng, False, [name]))


SHAPES: dict[str, Shape] = {
    maths_equations.EQUATIONS: Shape(
        maths_equations.EQUATIONS, "patterns", "pattern", "pattern", tuple(maths_equations.PATTERNS),
        maths_equations.parse_fields, lambda name: _pattern_example("equations", name),
        kinds=lambda name: maths_equations.PATTERNS[name].kinds,
        choices=((SOLUTIONS, SOLUTION_LABELS),),
    ),
    maths_exponents.EXPONENTS: Shape(
        maths_exponents.EXPONENTS, "rules", "rule", "rule", tuple(maths_exponents.RULES),
        maths_exponents.parse_fields, _rule_example,
        choices=((BASES, BASE_LABELS),),
        scalars=("max_rules",),
    ),
    maths_inequalities.INEQUALITIES: Shape(
        maths_inequalities.INEQUALITIES, "patterns", "pattern", "pattern", tuple(maths_inequalities.PATTERNS),
        maths_inequalities.parse_fields, lambda name: _pattern_example("inequalities", name),
        kinds=lambda name: maths_inequalities.PATTERNS[name].kinds,
        choices=((SOLUTIONS, SOLUTION_LABELS),),
        scalars=("answer_form",),
    ),
}
WORD_PROBLEMS = word_problems.WORD_PROBLEMS
TYPES = (*SHAPES, WORD_PROBLEMS)


def label(name: str) -> str:
    """Return what a page calls a pattern or rule: its name in words."""
    return name.replace("_", " ").capitalize()


def _fields(shape: Shape, body: Mapping) -> dict | None:
    """Return the fields the body gives, defaults included, or None when the body does not load."""
    try:
        return shape.parse(body)
    except ValueError:
        return None


def _defaults(shape: Shape) -> dict:
    return shape.parse({})


def page(type_: str, written: WrittenTask) -> dict:
    """Return the maths area of a task page for an equations, exponents, or inequalities task."""
    shape = SHAPES[type_]
    fields = _fields(shape, written.body_data) or _defaults(shape)
    options = dict(shape.choices)
    shown = {
        "settings": {key: written.body.get(key, "") for key in (*SETTINGS, *shape.scalars)},
        "default_timeout": shape.default_timeout,
        "list": {
            "field": shape.list_field,
            "noun": shape.noun,
            "written": shape.list_field in written.body_data,
            "items": [
                {
                    "id": name,
                    "label": label(name),
                    "example": shape.example(name),
                    **({"kinds": list(shape.kinds(name))} if shape.kinds else {}),
                }
                for name in shape.names
            ],
            "chosen": [{"id": item[shape.key], "weight": item["weight"]} for item in fields[shape.list_field]],
        },
        "choices": [
            {
                "field": field,
                "options": [{"id": name, "label": text} for name, text in options[field].items()],
                "chosen": list(fields[field]),
            }
            for field, _ in shape.choices
        ],
    }
    if "answer_form" in shape.scalars:
        shown["answer_forms"] = [{"id": name, "label": text} for name, text in ANSWER_FORM_LABELS.items()]
        shown["answer_form"] = fields["answer_form"]
    if "max_rules" in shape.scalars:
        shown["max_rules"] = {"default": maths_exponents.DEFAULT_MAX_RULES, "least": 1, "most": maths_exponents.MOST_MAX_RULES}
    return shown


def _weight(value: object, where: str) -> int:
    if isinstance(value, bool):
        raise ValueError(f"{where}: weight must be a whole number, 1 or more")
    if isinstance(value, int):
        number = value
    elif isinstance(value, str):
        text = value.strip()
        if text == "":
            return 1
        if not text.isascii() or not text.isdigit():
            raise ValueError(f"{where}: weight must be a whole number, 1 or more")
        number = int(text)
    else:
        raise ValueError(f"{where}: weight must be a whole number, 1 or more")
    if number < 1:
        raise ValueError(f"{where}: weight must be a whole number, 1 or more")
    return number


def _names(asked: object, field: str, allowed: tuple[str, ...]) -> list[str]:
    if not isinstance(asked, list) or not all(isinstance(item, str) for item in asked):
        raise ValueError(f"{field} must be a list of names")
    unknown = [item for item in asked if item not in allowed]
    if unknown:
        raise ValueError(f"{field}: {unknown[0]!r} is not one of {', '.join(allowed)}")
    if len(set(asked)) != len(asked):
        raise ValueError(f"{field}: a name is listed more than once")
    if not asked:
        raise ValueError(f"{field}: must be a list of one or more of {', '.join(allowed)}")
    return [name for name in allowed if name in asked]


def _rows(shape: Shape, asked: object) -> list[tuple[str, int]]:
    field = shape.list_field
    if not isinstance(asked, list) or not asked:
        raise ValueError(f"{field}: must be a list of one or more {field}. Use {', '.join(shape.names)}")
    rows: list[tuple[str, int]] = []
    for position, item in enumerate(asked, start=1):
        where = f"{field} entry {position}"
        if not isinstance(item, Mapping):
            raise ValueError(f"{where}: must have an id and a weight")
        name = item.get("id")
        if name not in shape.names:
            raise ValueError(f"{where}: {name!r} is not a {shape.noun}. Use {', '.join(shape.names)}")
        if any(name == other for other, _ in rows):
            raise ValueError(f"{where}: {name} is listed more than once")
        rows.append((name, _weight(item.get("weight"), where)))
    return rows


def _current_choice(shape: Shape, written: WrittenTask, field: str) -> list[str]:
    fields = _fields(shape, written.body_data) or _defaults(shape)
    return list(fields[field])


def list_changes(type_: str, written: WrittenTask, request: Mapping) -> dict[str, object]:
    """Return the body changes the page's list and choices ask for, as ``rewrite_task`` changes.

    A list or choice that is as the file has it, or as the type defaults it when the file leaves it out, is left as
    written. A choice that is the default removes its field. Raises ``ValueError`` for a request the page would never
    send, or one with a weight or name the load would refuse.
    """
    shape = SHAPES[type_]
    changes: dict[str, object] = {}
    body = written.body_data
    chosen: dict[str, list[str]] = {}
    for field, options in shape.choices:
        asked = request.get(field)
        current = _current_choice(shape, written, field)
        chosen[field] = current
        if asked is None:
            continue
        names = _names(asked, field, tuple(options))
        chosen[field] = names
        if names != current:
            default = list(_defaults(shape)[field])
            changes[field] = None if names == default else name_list(names)
    rows = request.get(shape.list_field)
    if rows is None:
        return changes
    parsed = _rows(shape, rows)
    # What the type uses when the file leaves the list out depends on the solution kinds the task will have.
    after = {**body, **{field: names for field, names in chosen.items() if field in request}}
    if shape.list_field not in body:
        defaults = _fields(shape, {key: value for key, value in after.items() if key != shape.list_field})
        usual = None if defaults is None else [(item[shape.key], item["weight"]) for item in defaults[shape.list_field]]
        if parsed == usual:
            return changes
    else:
        now = _fields(shape, body)
        if now is not None and parsed == [(item[shape.key], item["weight"]) for item in now[shape.list_field]]:
            return changes
    changes[shape.list_field] = ListEdit(
        tuple(ListItem(None, {shape.key: name, "weight": weight}, True) for name, weight in parsed), flow=True
    )
    return changes


# Word problems


def problem_pools(root: Path) -> list[dict]:
    """Return every word problem pool file, by name ignoring case: its id, name, and how many problems."""
    pools = []
    for path in sentence_pools.list_pool_files(root, sentence_pools.WORD_PROBLEMS_DIR):
        entry: dict[str, object] = {"id": path.stem, "name": path.stem, "sentences": 0}
        try:
            data = yaml.safe_load(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeDecodeError, yaml.YAMLError):
            continue
        if not isinstance(data, Mapping):
            continue
        name = data.get("name")
        if isinstance(name, str) and name.strip():
            entry["name"] = name.strip()
        listed = data.get("problems")
        entry["sentences"] = len(listed) if isinstance(listed, list) else 0
        pools.append(entry)
    pools.sort(key=lambda entry: (str(entry["name"]).casefold(), str(entry["name"]), str(entry["id"])))
    return pools


def word_problems_page(written: WrittenTask, root: Path) -> dict:
    """Return the word problems area of a task page: its settings, the pools it names, and the pools it could name."""
    named = written.body_data.get("pools")
    return {
        "settings": {key: written.body.get(key, "") for key in SETTINGS},
        "pools": [str(item).strip() for item in named] if isinstance(named, list) else [],
        "available": problem_pools(root),
    }

