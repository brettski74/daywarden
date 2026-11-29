"""The word problem pool editor's data (S050.7), and the checks the editor and the MCP tools share.

A pool is a file in ``word_problem_pools/`` (S050.5), edited on a pool page under Asset Administration as a
capitalisation pool is (S040.2). The pool lists ``problems``, each a mapping in the pool file's form: a word
problem (``text``, ``variables``, ``equations``, ``quantities``, ``steps``) or a formula problem (``text``,
``formulas``, ``equation``, ``known``, ``isolate``, ``isolated``, ``answer``, ``steps``). The page is told
every problem as the file holds it. A save sends the problems back in order, each as ``{origin, problem}``, with
``origin`` the place the problem had in the file, or none for a new one. A problem sent back as it was
loaded keeps its text in the file exactly. Any other is written again as block YAML. Problems may be put in
a new order. The list is then written again whole.

Every check is S050.5's own, ``word_problems._pool_problem``, so the page, ``bin/daywarden check``, and the
MCP tools never disagree. It is algebraic. It cannot check a problem's wording.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence

import yaml

from policy import word_problems
from policy.parts_of_speech_admin import LEVEL, level
from policy.problems import problems_of
from policy.sentence_pools import DEFAULT_DIFFICULTY
from policy.task_edit import ListEdit, ListItem, Rendered

NO_PROBLEMS = "There are no word problems. Add at least one."
LONGEST_POOL = 500
_ERROR = re.compile(r"(?P<field>[a-z_]+)(?: entry (?P<row>[0-9]+))?(?:: (?P<rest>.*))?", re.DOTALL)
_MARK = "problem"


class _Indented(yaml.SafeDumper):
    """Lists are indented under their key, as the policy files write them."""

    def increase_indent(self, flow: bool = False, indentless: bool = False):  # noqa: FBT001, FBT002
        return super().increase_indent(flow, False)


def shown_problems(listed: object) -> tuple[list[dict], list[str]]:
    """Return each problem as the page shows it, in the pool file's form, and why any entry could not be shown."""
    if listed is None:
        return [], []
    if not isinstance(listed, list):
        return [], ["problems: must be a list of word problems and formula problems"]
    shown: list[dict] = []
    problems: list[str] = []
    for number, item in enumerate(listed, 1):
        if isinstance(item, Mapping):
            shown.append(_plain(item))
        else:
            problems.append(f"problems entry {number}: must be a mapping: a word problem or a formula problem")
            shown.append({})
    return shown, problems


def _plain(value: object) -> object:
    """Return ``value`` as JSON can hold it, with a date or anything else the file may hold as text."""
    if isinstance(value, Mapping):
        return {str(key): _plain(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(item) for item in value]
    if value is None or isinstance(value, (bool, int, float, str)):
        return value
    return str(value)


def render(problem: Mapping) -> Rendered:
    """Return a problem as block YAML, in the order it is given, that reads back as the same problem."""
    text = yaml.dump(dict(problem), Dumper=_Indented, sort_keys=False, allow_unicode=True, default_flow_style=False, width=10**6)
    return Rendered(text.rstrip("\n"))


def problems_edit(listed: object, asked: object, _pool_level: float) -> ListEdit | None:
    """Return the new ``problems`` list a save asks for, or None when it is the list as written.

    ``asked`` is a list of ``{origin, problem}``. Raises ``ValueError`` for a request the page would never send.
    The problems themselves are checked as the pool file is, after the text is made.
    """
    if asked is None:
        return None
    if not isinstance(asked, list):
        raise ValueError("problems must be a list of problems")
    originals = listed if isinstance(listed, list) else []
    if len(asked) > LONGEST_POOL:
        raise ValueError(f"a pool holds at most {LONGEST_POOL} problems")
    items: list[ListItem] = []
    last = -1
    reordered = False
    for number, sent in enumerate(asked, 1):
        where = f"problem {number}"
        if not isinstance(sent, Mapping) or not isinstance(sent.get("problem"), Mapping):
            raise ValueError(f"{where} must be a mapping with its problem")
        origin, problem = sent.get("origin"), sent["problem"]
        if origin is not None and (isinstance(origin, bool) or not isinstance(origin, int) or not 0 <= origin < len(originals)):
            raise ValueError(f"{where} names no problem in the file. Reload the page and make the change again.")
        if origin is not None:
            reordered = reordered or origin <= last
            last = max(last, origin)
            if _plain(originals[origin]) == _plain(problem):
                items.append(ListItem(origin, originals[origin], False))
                continue
        items.append(ListItem(origin, render(problem), True))
    if reordered:
        # The list is written again whole, in the new order, so a comment inside a problem is not kept.
        items = [ListItem(None, render(sent["problem"]), True) for sent in asked]
    unchanged = all(not item.changed for item in items) and [item.origin for item in items] == list(range(len(originals)))
    return None if unchanged else ListEdit(tuple(items))


def error_parts(text: str) -> dict:
    """Split a problem's load error into the section it belongs to, the row in that section, and what to tell the parent."""
    message = text[len(_MARK) + 2 :] if text.startswith(f"{_MARK}: ") else text
    found = _ERROR.fullmatch(message)
    if found is None or found.group("rest") is None and found.group("row") is None:
        return {"field": "", "row": None, "message": message}
    row = found.group("row")
    return {
        "field": found.group("field"),
        "row": None if row is None else int(row) - 1,
        "message": found.group("rest") or message,
    }


def check_problem(item: object, pool_level: float = DEFAULT_DIFFICULTY) -> list[dict]:
    """Return why a problem would not load, as ``error_parts``, or nothing when it passes."""
    try:
        word_problems._pool_problem(item, pool_level, None, _MARK)
    except ValueError as error:
        return [error_parts(text) for text in problems_of(error)]
    return []


def check_texts(item: object, pool_level: float = DEFAULT_DIFFICULTY) -> list[str]:
    """Return why a problem would not load, as sentences, or nothing when it passes."""
    return [part["message"] if not part["field"] else _joined(part) for part in check_problem(item, pool_level)]


def _joined(part: Mapping) -> str:
    row = "" if part["row"] is None else f" entry {part['row'] + 1}"
    return f"{part['field']}{row}: {part['message']}"


def check_pool_problems(problems: object, pool_level: object) -> dict:
    """Return what the pool page's live check says about a list of problems and the pool's level of difficulty.

    ``{"pool": [...], "problems": [[...], ...]}``: why the level is wrong, and each problem's errors.
    Raises ``ValueError`` for a request the page would never send.
    """
    if not isinstance(problems, Sequence) or isinstance(problems, (str, bytes)):
        raise ValueError("problems must be a list of problems")
    if len(problems) > LONGEST_POOL:
        raise ValueError(f"a pool holds at most {LONGEST_POOL} problems")
    pool: list[str] = []
    difficulty = DEFAULT_DIFFICULTY
    if pool_level is not None and not isinstance(pool_level, str):
        raise ValueError(f"{LEVEL} must be sent as text")
    try:
        typed = level(pool_level or "", LEVEL)
        difficulty = DEFAULT_DIFFICULTY if typed is None else float(typed)
    except ValueError as error:
        pool.append(str(error))
    return {"pool": pool, "problems": [check_problem(item, difficulty) for item in problems]}
