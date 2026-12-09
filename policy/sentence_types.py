"""Sentence types quiz: sentence type pools and the run (S051.1).

A task of type ``sentence_types`` keeps its fields in ``body``. The body names
one or more sentence type pools. Each pool is a YAML file under
``sentence_type_pools/`` beside the policy, stored, named, and loaded as a
parts of speech pool is, with its ``sentences`` mapping each of
``declarative``, ``interrogative``, ``exclamatory``, and ``imperative`` to a
list of sentences. A sentence is written with its end mark, which must fit its
type: a declarative sentence ends in ``.``, an interrogative in ``?``, an
exclamatory in ``!``, and an imperative in ``.`` or ``!``.

The page shows the sentence without its end mark and four buttons, one for each
type. Choosing a button is a try. He has two tries per sentence, worth 1 and
0.5 points. The run, its timer, and its end conditions are the parts of speech
ones, in ``policy.parts_of_speech``.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from policy import parts_of_speech, sentence_pools
from policy.parts_of_speech import Judged, PoolKind, Settings
from policy.quiz import is_whole
from policy.sentence_pools import SENTENCE_KINDS

SENTENCE_TYPES = "sentence_types"
LABEL = "Sentence types"
DEFAULT_TIMEOUT = "30s"
TRIES = 2
POINTS = (1, 0.5)

DECLARATIVE, INTERROGATIVE, EXCLAMATORY, IMPERATIVE = SENTENCE_KINDS
# The end marks each type may take.
END_MARKS = {DECLARATIVE: ".", INTERROGATIVE: "?", EXCLAMATORY: "!", IMPERATIVE: ".!"}
# What a button says, and the order the buttons and the help page show the types in.
NAMES = {kind: kind.capitalize() for kind in SENTENCE_KINDS}

_BODY_KEYS = frozenset(
    {
        "pools",
        "timeout",
        "correct_answers_required",
        "minimum_questions",
        "maximum_questions",
    }
)
_SENTENCE_KEYS = frozenset({"sentence", "level_of_difficulty"})


@dataclass(frozen=True)
class Sentence:
    """A sentence as the pool spells it, with its end mark, its type, and its difficulty."""

    text: str
    difficulty: float
    kind: str

    @property
    def shown(self) -> str:
        """Return the sentence as the page first shows it, without its end mark."""
        return without_end_mark(self.text)


def without_end_mark(text: str) -> str:
    """Return ``text`` with its last character, the end mark, taken off."""
    return text[:-1].rstrip()


def end_mark_problem(text: str, kind: str) -> str | None:
    """Return why ``text`` cannot be a sentence of ``kind``, or None. ``text`` is already tidied and not empty."""
    marks = END_MARKS[kind]
    if text[-1] not in ".?!":
        return f"{text!r} has no end mark. A {kind} sentence ends in {_marks(marks)}"
    if text[-1] not in marks:
        return f"{text!r} ends in {text[-1]!r}, but a {kind} sentence ends in {_marks(marks)}"
    if not without_end_mark(text):
        return f"{text!r} is only an end mark"
    return None


def _marks(marks: str) -> str:
    return " or ".join(repr(mark) for mark in marks)


def check_sentence(text: object, kind: str) -> str:
    """Return a sentence's text with its spaces tidied, or raise ``ValueError`` saying what is wrong with it."""
    if not isinstance(text, str):
        raise ValueError("sentence: must be text")
    tidy = " ".join(text.split())
    if not tidy:
        raise ValueError("sentence: must not be empty")
    problem = end_mark_problem(tidy, kind)
    if problem is not None:
        raise ValueError(f"sentence: {problem}")
    return tidy


def _pool_sentence(item: object, pool_difficulty: float, _filter: object, where: str) -> Sentence:
    """Check one ``(type, sentence)`` pair of a pool. ``sentence`` is a text, or a mapping with a level of difficulty."""
    kind, entry = item  # type: ignore[misc]
    where = f"{where}: {kind}"
    if isinstance(entry, str):
        text, difficulty = entry, pool_difficulty
    elif isinstance(entry, Mapping):
        unknown = sorted(str(key) for key in set(entry) - _SENTENCE_KEYS)
        if unknown:
            raise ValueError(f"{where}: {unknown[0]}: unknown setting")
        if "sentence" not in entry:
            raise ValueError(f"{where}: sentence: required")
        text = entry["sentence"]
        difficulty = pool_difficulty
        if "level_of_difficulty" in entry:
            difficulty = sentence_pools.parse_difficulty(entry["level_of_difficulty"], f"{where}: level_of_difficulty")
    else:
        raise ValueError(f"{where}: must be a sentence, or a mapping with sentence and level_of_difficulty")
    try:
        tidy = check_sentence(text, kind)
    except ValueError as error:
        raise ValueError(f"{where}: {error}") from None
    return Sentence(tidy, difficulty, kind)


KIND = PoolKind(
    _BODY_KEYS,
    DEFAULT_TIMEOUT,
    sentence_pools.SENTENCE_TYPES_DIR,
    _pool_sentence,
    filtered=False,
    inline=False,
    unique=True,
)


def parse_settings(body: Mapping, root: Path | None = None) -> Settings:
    """Check a sentence types task body without reading pool files."""
    if not isinstance(body, Mapping):
        raise ValueError("body must be a mapping")
    return parts_of_speech.parse_pooled_fields(body, None, root, KIND)


def check_body(body: Mapping, root: Path | None = None) -> Settings:
    """Check a sentence types task body and its named pools, as the policy load does."""
    if not isinstance(body, Mapping):
        raise ValueError("body must be a mapping")
    return parts_of_speech.parse_pooled_fields(body, parts_of_speech.resolve_pools(body, root, KIND), root, KIND)


def _parse_snapshot(body: Mapping) -> Settings:
    """Parse the settings a run stored: the task's fields with the resolved sentences."""
    listed = body["sentences"]
    sentences = tuple(
        Sentence(
            str(item["sentence"]),
            float(item.get("level_of_difficulty", sentence_pools.DEFAULT_DIFFICULTY)),
            str(item["type"]),
        )
        for item in listed
        if isinstance(item, Mapping) and isinstance(item.get("sentence"), str) and item.get("type") in SENTENCE_KINDS
    )
    if not sentences or len(sentences) != len(listed):
        raise ValueError("sentences: a run needs its sentences")
    size = len(sentences)
    timeout = parts_of_speech.duration(body.get("timeout", DEFAULT_TIMEOUT), "timeout")
    required = body.get("correct_answers_required", parts_of_speech.default_required(size))
    least = body.get("minimum_questions", required)
    most = body.get("maximum_questions", size)
    for field, value in (("correct_answers_required", required), ("minimum_questions", least), ("maximum_questions", most)):
        if not is_whole(value) or not 1 <= value <= size:
            raise ValueError(f"{field}: must be a whole number from 1 to {size}")
    pools = body.get("pools")
    names = tuple(str(item) for item in pools) if isinstance(pools, list) else ()
    return Settings(sentences, timeout, int(required), int(least), int(most), None, names)


class Session(parts_of_speech.Session):
    """The sentence types record on one attempt."""

    TRIES = TRIES
    POINTS = POINTS
    NOTHING_TO_SUBMIT = "choose a sentence type"
    SAME_AS_LAST = "that type was already tried"

    def parse(self, body: object) -> Settings:
        if not isinstance(body, Mapping):
            raise ValueError("body must be a mapping")
        if "sentences" in body:
            return _parse_snapshot(body)
        return check_body(body, self.root)

    def snapshot(self, settings: Settings) -> dict:
        timeout = self.body.get("timeout", DEFAULT_TIMEOUT)
        return {
            "timeout": timeout if isinstance(timeout, str) else DEFAULT_TIMEOUT,
            "pools": list(settings.pool_names),
            "correct_answers_required": settings.required,
            "minimum_questions": settings.minimum_questions,
            "maximum_questions": settings.maximum_questions,
            "sentences": [
                {"sentence": sentence.text, "level_of_difficulty": sentence.difficulty, "type": sentence.kind}
                for sentence in settings.sentences
            ],
        }

    def question_fields(self, sentence) -> dict:
        return {"type": sentence.kind}

    def read_try(self, sent: object, question: Mapping):
        """Check the type he chose. No choice at all is only for a try the timer sent, which the caller allows."""
        if sent is None:
            return None, None
        if sent not in SENTENCE_KINDS:
            raise ValueError(f"a try names one of {', '.join(SENTENCE_KINDS)}")
        return sent, sent

    def stored_try(self, table) -> dict:
        return {"choice": table}

    def placed_in(self, recorded: Mapping):
        return recorded["choice"]

    def score(self, question: Mapping, placed) -> tuple[list[int], list[int]]:
        """Return a try's wrong and missed counts as lists: a wrong type is one wrong, and no choice is one missed."""
        if placed == question["type"]:
            return [], []
        return ([], [0]) if placed is None else ([0], [])


def shown_text(question: Mapping) -> str:
    """Return the sentence of an open question as the page shows it, without its end mark."""
    return without_end_mark(question["sentence"])


def chosen(question: Mapping) -> list[str]:
    """Return the types he has chosen so far for a question, in order. A try that sent no choice is left out."""
    tries = question.get("tries")
    found = [each.get("choice") for each in tries if isinstance(each, Mapping)] if isinstance(tries, list) else []
    return [choice for choice in found if choice in SENTENCE_KINDS]


def answer(question: Mapping) -> dict:
    """Return a finished sentence for the page: its full text with the end mark, its type, and each type he chose."""
    return {"text": question["sentence"], "type": question["type"], "chosen": chosen(question)}


__all__ = [
    "SENTENCE_TYPES",
    "LABEL",
    "Judged",
    "Session",
    "Sentence",
    "answer",
    "chosen",
    "check_body",
    "check_sentence",
    "parse_settings",
    "shown_text",
]
