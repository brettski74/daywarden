"""The MCP tools for word problem pools and for maths tasks (S050.7).

The pool tools are the capitalisation pool tools of S040.2 with problems in place of sentences: list, read, create,
update, rename, and delete, each through the code the Word Problem Pools pages use. A problem is written as the pool
file writes it, so an agent can draft a whole pool. A save with a problem that fails the load checks of S050.5 is
refused with every problem's errors. The checks are algebraic. They cannot check a problem's wording.

``check_word_problem`` runs one problem through those checks without saving, and ``preview_maths_task`` draws sample
questions for a maths task body, with their answers and worked solutions, without saving.
"""

from __future__ import annotations

import random
from collections.abc import Mapping

from policy import maths_kinds, sentence_pools, word_problems
from policy.maths_quiz import parse_settings, solution
from policy.mcp_tools import (
    Sources,
    Tool,
    ToolProblem,
    WriteRefused,
    Writer,
    _get_pool,
    _list_pools,
    _tasks,
    _text,
)
from policy.mcp_writes import _answer, _level, _made, _with
from policy.parts_of_speech_admin import LEVEL, pool_list
from policy.pool_admin import PoolAdmin
from policy.problems import problems_of
from policy.sentence_pools import DEFAULT_DIFFICULTY, WORD_PROBLEMS_DIR
from policy.word_problem_admin import check_texts

MOST_SAMPLES = 20
DEFAULT_SAMPLES = 5
_DRY_RUN = {
    "dry_run": {
        "type": "boolean",
        "description": "true to check the change and see what it would change, without writing anything.",
    }
}
_ID = {"id": {"type": "string", "description": "The pool's id, from list_word_problem_pools."}}
_LEVEL = {LEVEL: {"type": ["number", "string"], "description": "The pool's level of difficulty, 0.5 through 10."}}
_PROBLEM = {
    "type": "object",
    "description": (
        "A problem as the pool file writes it. A word problem has text, variables (a letter and its number), equations "
        "(LaTeX, each with one equals sign), quantities (name, value in LaTeX, and optionally unit, places, and asked: true), "
        "and steps (note and maths). The equations must have exactly one solution, and it must be the variables. "
        "A formula problem has text, formulas, equation, known (a letter and its number), isolate, isolated, "
        "answer (value, and optionally places and unit), and steps. Both may have level_of_difficulty."
    ),
}
_PROBLEMS = {"type": "array", "items": _PROBLEM, "description": "Problems as the pool file writes them. Every one is checked, and all their errors come back together."}


def _word_pools(sources: Sources) -> PoolAdmin:
    if sources.word_problem_pools is None:
        raise ToolProblem("Word problem pools cannot be read here.")
    return sources.word_problem_pools


def _pool_target(arguments: Mapping) -> str:
    return str(arguments.get("id") or arguments.get("name") or "")


# Reading


def list_word_problem_pools(sources: Sources, _arguments: Mapping) -> dict:
    found = _list_pools(_word_pools(sources))
    return {"pools": [{"id": pool["id"], "name": pool["name"], "problems": pool["sentences"], "tasks": pool["tasks"]} for pool in found["pools"]]}


def get_word_problem_pool(sources: Sources, arguments: Mapping) -> dict:
    return _get_pool(_word_pools(sources), arguments)


def _level_of(arguments: Mapping) -> float:
    value = arguments.get(LEVEL)
    if value is None or value == "":
        return DEFAULT_DIFFICULTY
    try:
        return sentence_pools.parse_difficulty(float(value), LEVEL)
    except (TypeError, ValueError):
        raise ToolProblem(f"{LEVEL} must be a number from 0.5 through 10.") from None


def check_word_problem(_sources: Sources, arguments: Mapping) -> dict:
    """Return whether one problem passes the load checks, and the errors when it does not."""
    problem = arguments.get("problem")
    if not isinstance(problem, Mapping):
        raise ToolProblem("Give problem, a word problem or a formula problem as the pool file writes it.")
    errors = check_texts(problem, _level_of(arguments))
    return {"passes": not errors, "errors": errors}


def _maths_body(sources: Sources, body: Mapping, kind: str) -> dict:
    """Return a task body with a word problems task's pools by id changed to their names, as the file writes it."""
    found = dict(body)
    pools = found.get("pools")
    if kind == word_problems.WORD_PROBLEMS and isinstance(pools, list):
        by_id = {entry["id"]: entry["name"] for entry in pool_list(_tasks(sources).policy_file.parent, WORD_PROBLEMS_DIR) if "problem" not in entry}
        found["pools"] = [by_id.get(item, item) if isinstance(item, str) else item for item in pools]
    return found


def preview_maths_task(sources: Sources, arguments: Mapping) -> dict:
    """Return sample questions for a maths task body, each with its answers, answer form, and worked solution as LaTeX."""
    kind_name = _text(arguments, "type")
    kind = maths_kinds.KINDS.get(kind_name)
    if kind is None:
        raise ToolProblem(f"{kind_name} is not a maths task type. The types are {', '.join(maths_kinds.KINDS)}.")
    body = arguments.get("body", {})
    if not isinstance(body, Mapping):
        raise ToolProblem("body must map each task field to its value, as the task file writes it.")
    count = arguments.get("count", DEFAULT_SAMPLES)
    if isinstance(count, bool) or not isinstance(count, int) or not 1 <= count <= MOST_SAMPLES:
        raise ToolProblem(f"count must be a whole number from 1 to {MOST_SAMPLES}.")
    seed = arguments.get("seed")
    if seed is not None and (isinstance(seed, bool) or not isinstance(seed, int)):
        raise ToolProblem("seed must be a whole number.")
    token = sentence_pools.use_config_root(_tasks(sources).policy_file.parent)
    try:
        settings = parse_settings(kind, _maths_body(sources, body, kind_name))
    except ValueError as error:
        raise ToolProblem("\n".join(f"- {text}" for text in problems_of(error))) from None
    finally:
        sentence_pools.reset_config_root(token)
    rng = random.Random(seed)
    return {"type": kind_name, "samples": _samples(kind, settings, rng, count)}


def _samples(kind, settings, rng: random.Random, count: int) -> list[dict]:
    if kind.type == word_problems.WORD_PROBLEMS:
        pool = list(settings.fields["problems"])
        rng.shuffle(pool)
        return [_word_sample(problem) for problem in pool[:count]]
    found: list[dict] = []
    seen: set[str] = set()
    for _ in range(count * 20):
        if len(found) == count:
            break
        made = kind.generate(settings.fields, rng)
        if made["latex"] in seen:
            continue
        seen.add(made["latex"])
        worked = solution(made)
        found.append(
            {
                "question": made["latex"],
                "prompt": made.get("prompt", ""),
                "pattern": made.get("pattern", ""),
                "level": made["level"],
                "answers": worked["answers"],
                "answer_form": made["form"],
                **({"answer_fields": made["fields"]} if made.get("fields") else {}),
                "worked_solution": worked["steps"],
            }
        )
    return found


def _word_sample(problem: Mapping) -> dict:
    question = word_problems.build_question(problem)
    worked = word_problems.WordSession.solution(None, question)  # type: ignore[arg-type]
    return {
        "question": question["text"],
        "prompt": "",
        "pattern": question["pattern"],
        "level": question["level"],
        "answers": worked["answers"],
        "answer_form": ", ".join(dict.fromkeys(question["forms"])),
        "worked_solution": worked["steps"],
        "variables": worked["variables"] if worked["kind"] == word_problems.WORD else [],
        "equations": worked["equations"],
    }


# Writing


def _problem_list(value: object, name: str) -> list[dict]:
    if not isinstance(value, list) or not all(isinstance(item, Mapping) for item in value):
        raise WriteRefused([f"{name} must be a list of problems, each a mapping as the pool file writes it."])
    return [dict(item) for item in value]


def _shown_pool(sources: Sources, pool_id: str):
    return lambda: {"pool": get_word_problem_pool(sources, {"id": pool_id})}


def create_word_problem_pool(sources: Sources, arguments: Mapping, writer: Writer) -> dict:
    request = {
        "name": _text(arguments, "name"),
        "problems": [{"origin": None, "problem": item} for item in _problem_list(arguments.get("problems"), "problems")],
        **_level(arguments),
    }
    with _with(writer):
        body = _made(_word_pools(sources).create(request, writer.parent))
    return _answer(body, writer, _shown_pool(sources, body.get("pool", {}).get("id", "")))


def update_word_problem_pool(sources: Sources, arguments: Mapping, writer: Writer) -> dict:
    pool_id = _text(arguments, "id")
    pools = _word_pools(sources)
    page = _made(pools.page(pool_id))
    added = _problem_list(arguments.get("add") or [], "add")
    removing = arguments.get("remove") or []
    if not isinstance(removing, list) or not all(isinstance(text, str) for text in removing):
        raise WriteRefused(["remove must be a list of problems, each its exact text."])
    texts = [problem.get("text") for problem in page["problems"]]
    missing = [text for text in removing if text not in texts]
    if missing:
        raise WriteRefused([f"No problem in {page['name']} has exactly this text: {text}" for text in missing])
    kept = [{"origin": origin, "problem": problem} for origin, problem in enumerate(page["problems"]) if problem.get("text") not in removing]
    request = {"version": page["version"], "problems": kept + [{"origin": None, "problem": item} for item in added], **_level(arguments)}
    with _with(writer):
        body = _made(pools.save(pool_id, request, writer.parent))
    return _answer(body, writer, _shown_pool(sources, pool_id))


def rename_word_problem_pool(sources: Sources, arguments: Mapping, writer: Writer) -> dict:
    pool_id = _text(arguments, "id")
    pools = _word_pools(sources)
    page = _made(pools.page(pool_id))
    with _with(writer):
        body = _made(pools.rename(pool_id, {"version": page["version"], "name": arguments.get("name")}, writer.parent))
    return _answer(body, writer, _shown_pool(sources, pool_id))


def delete_word_problem_pool(sources: Sources, arguments: Mapping, writer: Writer) -> dict:
    pool_id = _text(arguments, "id")
    pools = _word_pools(sources)
    page = _made(pools.page(pool_id))
    with _with(writer):
        body = _made(pools.delete(pool_id, {"version": page["version"]}, writer.parent))
    return _answer(body, writer, lambda: {"deleted": {"id": pool_id, "name": page["name"]}})


READ_TOOLS: tuple[Tool, ...] = (
    Tool("list_word_problem_pools", "word_problem_pools", "read", "Each word problem pool's id, name, problem count, and the tasks using it.", list_word_problem_pools),
    Tool(
        "get_word_problem_pool", "word_problem_pools", "read",
        "A word problem pool's problems as the pool file writes them, each a word problem or a formula problem.",
        get_word_problem_pool, _ID, ("id",), lambda arguments: str(arguments.get("id", "")),
    ),
    Tool(
        "check_word_problem", "word_problem_pools", "read",
        "Check one problem as saving a pool would, without saving: whether it passes, and why not. The checks are algebraic. "
        "They cannot check the problem's wording, so read it too.",
        check_word_problem,
        {"problem": _PROBLEM, LEVEL: {"type": ["number", "string"], "description": "The level of difficulty of the pool it would go in, 1 when left out."}},
        ("problem",),
    ),
    Tool(
        "preview_maths_task", "tasks", "read",
        "Sample questions for an equations, exponents, inequalities, or word problems task body, without saving anything. Each has its "
        "question, answers, answer form, and worked solution as LaTeX. A body that does not load is refused with its errors.",
        preview_maths_task,
        {
            "type": {"type": "string", "description": "equations, exponents, inequalities, or word_problems."},
            "body": {"type": "object", "description": "The task body as the task file writes it. A word problems task's pools are pool ids."},
            "count": {"type": "integer", "description": f"How many questions, 1 through {MOST_SAMPLES}. {DEFAULT_SAMPLES} when left out."},
            "seed": {"type": "integer", "description": "A number that makes the same draw again."},
        },
        ("type",),
        lambda arguments: str(arguments.get("type", "")),
    ),
)

WRITE_TOOLS: tuple[Tool, ...] = (
    Tool(
        "create_word_problem_pool", "word_problem_pools", "create",
        "Make a word problem pool, listed under Word Problem Pools. Every problem is checked as a save is, and all errors come back together.",
        create_word_problem_pool, {"name": {"type": "string"}, "problems": _PROBLEMS, **_LEVEL, **_DRY_RUN},
        ("name", "problems"), _pool_target, write=True,
    ),
    Tool(
        "update_word_problem_pool", "word_problem_pools", "update",
        "Add and remove a pool's problems together. A problem is removed by its exact text, and changed by removing it and adding the new one.",
        update_word_problem_pool,
        {**_ID, "add": _PROBLEMS, "remove": {"type": "array", "items": {"type": "string"}}, **_LEVEL, **_DRY_RUN},
        ("id",), _pool_target, write=True,
    ),
    Tool(
        "rename_word_problem_pool", "word_problem_pools", "update", "Rename a pool, and the name in each task that uses it, as its page does.",
        rename_word_problem_pool, {**_ID, "name": {"type": "string"}, **_DRY_RUN}, ("id", "name"), _pool_target, write=True,
    ),
    Tool(
        "delete_word_problem_pool", "word_problem_pools", "delete", "Delete a pool, as its page does. Refused while a task uses it.",
        delete_word_problem_pool, {**_ID, **_DRY_RUN}, ("id",), _pool_target, write=True,
    ),
)

WORD_PROBLEM_TOOLS: tuple[Tool, ...] = READ_TOOLS + WRITE_TOOLS
