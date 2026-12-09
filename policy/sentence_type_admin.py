"""The sentence type pool editor's data, and the sentence types task page's (S051.1).

A pool is a file in ``sentence_type_pools/``. Its ``sentences`` map each sentence
type to a list, so the editor works on a mapping from each type to its list of
sentences. The data is told each sentence's text, with its end mark, and its own
level of difficulty. A save sends back, for each type it changes, the sentences
of that type in order, each with the place it had in that type's list in the
file, or none for a new one. A sentence sent back as it was loaded keeps its
text in the file exactly. Any other is written again as plain text, or as a
mapping with ``level_of_difficulty`` when its own level differs from the
pool's. A type that is not sent is left as it is, and a type sent with no
sentences is taken out of the file.

The task page has the five settings and the pools it names, as a capitalisation
task page has, with no help to choose.
"""

from __future__ import annotations

from collections.abc import Mapping
from pathlib import Path

from policy.parts_of_speech_admin import LEVEL, SETTINGS, level, pool_list, shown_level
from policy.sentence_pools import SENTENCE_KINDS, SENTENCE_TYPES_DIR
from policy.sentence_types import check_sentence
from policy.task_edit import ListEdit, ListItem, WrittenTask

NO_SENTENCES = "There are no sentences. Add at least one."


def shown_sentences(listed: object) -> tuple[dict[str, list[dict]], list[str]]:
    """Return each type's sentences as the page shows them, and why anything could not be shown."""
    shown: dict[str, list[dict]] = {kind: [] for kind in SENTENCE_KINDS}
    if listed is None:
        return shown, []
    if not isinstance(listed, Mapping):
        return shown, ["sentences: must map each sentence type to a list of sentences"]
    problems: list[str] = []
    for kind, items in listed.items():
        if kind not in shown:
            problems.append(f"sentences: {kind}: is not a sentence type")
            continue
        if not isinstance(items, list):
            problems.append(f"sentences: {kind}: must be a list of sentences")
            continue
        for number, item in enumerate(items, 1):
            text, own = _read(item)
            if text is None:
                problems.append(f"sentences: {kind} entry {number}: must be a sentence, or a mapping with sentence and level_of_difficulty")
                text = ""
            shown[kind].append({"text": text, LEVEL: own})
    return shown, problems


def _read(item: object) -> tuple[str | None, str]:
    if isinstance(item, str):
        return item, ""
    if isinstance(item, Mapping) and isinstance(item.get("sentence"), str):
        return item["sentence"], shown_level(item.get(LEVEL))
    return None, ""


def _kind_edit(kind: str, written: object, asked: object, pool_level: float) -> ListEdit | None:
    """Return the new list of one type, or None when it is the list as written. An empty list is an empty ListEdit."""
    if not isinstance(asked, list):
        raise ValueError(f"{kind} must be a list of sentences")
    originals = written if isinstance(written, list) else []
    items: list[ListItem] = []
    last = -1
    for number, sent in enumerate(asked, 1):
        where = f"{kind} sentence {number}"
        if not isinstance(sent, Mapping):
            raise ValueError(f"{where} must be a mapping")
        origin, text, typed = sent.get("origin"), sent.get("text"), sent.get(LEVEL) or ""
        if origin is not None and (isinstance(origin, bool) or not isinstance(origin, int) or not 0 <= origin < len(originals)):
            raise ValueError(f"{where} names no sentence in the file. Reload the page and make the change again.")
        if not isinstance(text, str) or not isinstance(typed, str):
            raise ValueError(f"{where} must have its text and its level of difficulty")
        if origin is not None:
            if origin <= last:
                raise ValueError("the sentences must keep their order")
            last = origin
            before_text, before_level = _read(originals[origin])
            if (text, typed.strip()) == (before_text, before_level.strip()):
                items.append(ListItem(origin, originals[origin], False))
                continue
        try:
            written_text = check_sentence(text, kind)
        except ValueError as error:
            raise ValueError(f"{where}: {str(error).removeprefix('sentence: ')}") from None
        own = level(typed, f"{where}: {LEVEL}")
        data: object = written_text
        if own is not None and float(own) != float(pool_level):
            data = {"sentence": written_text, LEVEL: own}
        items.append(ListItem(origin, data, True))
    unchanged = all(not item.changed for item in items) and [item.origin for item in items] == list(range(len(originals)))
    return None if unchanged else ListEdit(tuple(items))


def sentences_edit(listed: object, asked: object, pool_level: float) -> dict[str, object] | None:
    """Return the changes to the pool's ``sentences`` mapping a save asks for, or None when nothing changes.

    ``pool_level`` is the pool's level of difficulty after the save, so a
    sentence at that level is written without its own. Raises ``ValueError``
    for a request the page would never send, a sentence that does not fit its
    type, a level of difficulty out of range, or a pool left with no sentences.
    """
    if asked is None:
        return None
    if not isinstance(asked, Mapping):
        raise ValueError("sentences must map each sentence type to its list of sentences")
    unknown = sorted(str(kind) for kind in asked if kind not in SENTENCE_KINDS)
    if unknown:
        raise ValueError(f"{unknown[0]} is not a sentence type. Use {', '.join(SENTENCE_KINDS)}")
    originals = listed if isinstance(listed, Mapping) else {}
    changes: dict[str, object] = {}
    remaining = 0
    for kind in SENTENCE_KINDS:
        written = originals.get(kind)
        count = len(written) if isinstance(written, list) else 0
        if kind in asked:
            edit = _kind_edit(kind, written, asked[kind], pool_level)
            if edit is not None:
                count = len(edit.items)
                # A type with no sentences left is taken out of the file.
                changes[kind] = edit if edit.items else None
                if not edit.items and kind not in originals:
                    del changes[kind]
        remaining += count
    if remaining == 0:
        raise ValueError(NO_SENTENCES)
    return changes or None


def _listed(written: WrittenTask) -> list[str]:
    found = written.body_data.get("pools")
    return [str(item).strip() for item in found] if isinstance(found, list) else []


def page(written: WrittenTask, root: Path) -> dict:
    """Return the sentence types area of a task page: its settings, its pools, and the pools it could name."""
    return {
        "settings": {key: written.body.get(key, "") for key in SETTINGS},
        "pools": _listed(written),
        "available": [
            {"id": entry["id"], "name": entry["name"], "sentences": entry["sentences"]}
            for entry in pool_list(root, SENTENCE_TYPES_DIR)
            if "problem" not in entry
        ],
    }
