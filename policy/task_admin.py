"""The parent portal's task pages: read a task, save changes to it, and move its spelling words.

A task page, named by the task's type and name, shows how the policy file
writes the task, and the spelling words in the data directory. A save rewrites only that task, in whichever
file defines it, with ``policy.task_edit``. Before anything is written, the
whole policy is checked with the changed file and with the words already in
their new pools, exactly as ``dw check`` would load it. A policy that would
not load is refused, and nothing changes.

A save that is checked is then made in this order: hand edits found in the
config directory are committed as their own version, the words move, the
file is written, every service reloads it as ``dw reload`` would, and the
file is committed in the config history as the signed-in parent.

Retire moves a word's recordings into the attic at once. Nothing is ever
deleted, except that a kept recording replaces the word's old clip of that
kind. Moving a word, retiring one, or keeping a recording changes only the
data directory, so none of them reloads the policy or commits anything.

The decisions service runs as root in its container. Every file and
directory it writes keeps the owner of what it replaces, or takes the owner
of the directory it is made in, so the host user can still edit, move, and
commit them without sudo.
"""

from __future__ import annotations

import contextvars
import difflib
import errno
import hashlib
import os
import shutil
import sqlite3
import stat
from collections.abc import Callable, Iterator, Mapping, Sequence
from contextlib import contextmanager
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path

from policy import capitalisation_admin, clips, maths_admin, number_lists_admin, parts_of_speech_admin, sentence_type_admin, spelling, spelling_directories
from policy.arithmetic import ARITHMETIC
from policy.check import load_required
from policy.hierarchy import ConfigError, Policy, task_files
from policy.history import History, HistoryError, stamp
from policy.owned import make_directory, own_like
from policy.capitalisation import CAPITALISATION
from policy.sentence_types import SENTENCE_TYPES
from policy.parts_of_speech import PARTS_OF_SPEECH
from policy.recordings import GONE, Recordings
from policy.skip_counting import SKIP_COUNTING
from policy.task_edit import EditError, WrittenTask, name_list, read_task, rewrite_task, scalar
from policy.tasks import PARENT_CHECK, AttemptStore, TaskKey, stored_passes

COMMON_FIELDS = ("pass_cooldown", "failure_cooldown", "max_skips", "max_passes", "available_from", "due_date")
# A parent check is never required, so these do not apply to it.
NOT_FOR_PARENT_CHECK = frozenset({"available_from", "due_date", "max_skips", "max_passes"})
SPELLING_SETTINGS = (
    "timeout",
    "maximum_replays",
    "maximum_sentence_plays",
    "current_required",
    "revision_required",
    "letter_pause",
    "word_pause",
)
SPELLING_DIRECTORIES = spelling_directories.FIELDS
STALE = (
    "The policy file has changed on the server since this page was opened. "
    "Reload the page and make the change again."
)
BROKEN = "This save would leave the policy unable to load, so nothing was saved."
HAND_EDITS_BROKEN = (
    "The hand edits on the server do not pass dw check, so nothing was saved. "
    "Fix the files on the server, then save again."
)


@dataclass(frozen=True)
class Answer:
    """What the portal sends back: a status and a JSON body."""

    status: int
    body: dict


@dataclass(frozen=True)
class Step:
    """One part of a change, how to take it back, and what a failure says before its reason."""

    make: Callable[[], object]
    undo: Callable[[], object]
    failed: str


@dataclass(frozen=True)
class Agent:
    """An MCP agent making a change for the parent who approved it.

    While ``acting`` holds one, a change's commit names the agent after the
    parent, such as ``ada via Claude Code``, and a ``dry_run`` change is
    checked as usual and then stops before anything is written.
    """

    name: str
    dry_run: bool = False


_AGENT: contextvars.ContextVar[Agent | None] = contextvars.ContextVar("task_admin_agent", default=None)


@contextmanager
def acting(agent: Agent) -> Iterator[None]:
    """Make every change in the block for ``agent``."""
    token = _AGENT.set(agent)
    try:
        yield
    finally:
        _AGENT.reset(token)


def file_changes(overrides: Mapping[Path, str], removed: Sequence[Path] = ()) -> str:
    """Return a unified diff of each file from its text on disk to its text in ``overrides``, and of each removed file."""
    parts = []
    for path, after in [*overrides.items(), *((path, "") for path in removed)]:
        try:
            before = path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError):
            before = ""
        if before == after:
            continue
        gone = path in removed
        parts.extend(
            difflib.unified_diff(
                before.splitlines(keepends=True),
                after.splitlines(keepends=True),
                fromfile=str(path) if before else "/dev/null",
                tofile="/dev/null" if gone else str(path),
            )
        )
    return "".join(line if line.endswith("\n") else line + "\n" for line in parts)


@dataclass
class Reloads:
    """How a save applies the policy: the decisions service in this process, then the others by socket."""

    decisions: Callable[[], dict]
    others: Mapping[str, Callable[[], dict]] = field(default_factory=dict)


class TaskAdmin:
    def __init__(
        self,
        policy_file: Path,
        *,
        policy: Callable[[], Policy | None],
        now: Callable[[], datetime],
        today: Callable[[], date],
        attempts: AttemptStore,
        reloads: Reloads,
        clients: Callable[[], Sequence[str]],
        data_root: Callable[[], Path] = spelling.data_root,
        recordings: Recordings | None = None,
    ) -> None:
        self.policy_file = policy_file
        self.policy = policy
        self.now = now
        self.today = today
        self.attempts = attempts
        self.reloads = reloads
        self.clients = clients
        self.data_root = data_root
        self.recordings = recordings if recordings is not None else Recordings(data_root)

    @property
    def history(self) -> History:
        return History(self.policy_file.parent)

    def catalogue(self) -> list[dict[str, str]]:
        """Return the type and name of every task the policy files define, in order of name, ignoring case, then type."""
        ordered = sorted(self._files(), key=lambda key: (key.name.casefold(), key.name, key.type))
        return [{"type": key.type, "name": key.name} for key in ordered]

    def keys(self) -> set[TaskKey]:
        return set(self._files())

    def page(self, key: TaskKey) -> Answer:
        found = self._read(key)
        if isinstance(found, Answer):
            return found
        path, text, written = found
        return Answer(200, self.page_body(key, path, _version(text), written))

    def page_body(self, key: TaskKey, path: Path, version: str, written: WrittenTask) -> dict:
        """Return a task page's data. A new task's page is built from an empty ``written`` and no version."""
        kind = key.type
        fields = {key: written.fields.get(key, "") for key in COMMON_FIELDS}
        if kind == PARENT_CHECK:
            fields = {key: value for key, value in fields.items() if key not in NOT_FOR_PARENT_CHECK}
        clients = list(self.clients())
        clients += [group for group in written.groups if group not in clients]
        body = {
            "name": key.name,
            "type": kind,
            "file": str(path),
            "version": version,
            "groups": list(written.groups),
            "clients": clients,
            "fields": fields,
            "today": self.today().isoformat(),
        }
        if kind == spelling.SPELLING:
            body["spelling"] = self._spelling_page(written)
        elif kind == PARTS_OF_SPEECH:
            body["parts_of_speech"] = parts_of_speech_admin.page(written, self.policy_file.parent)
        elif kind == CAPITALISATION:
            body["capitalisation"] = capitalisation_admin.page(written, self.policy_file.parent)
        elif kind == SENTENCE_TYPES:
            body["sentence_types"] = sentence_type_admin.page(written, self.policy_file.parent)
        elif kind in maths_admin.SHAPES:
            body["maths"] = maths_admin.page(kind, written)
        elif kind == maths_admin.WORD_PROBLEMS:
            body["word_problems"] = maths_admin.word_problems_page(written, self.policy_file.parent)
        elif kind == SKIP_COUNTING:
            body["skip_counting"] = number_lists_admin.skip_counting_page(written)
        elif kind == ARITHMETIC:
            body["arithmetic"] = number_lists_admin.arithmetic_page(written)
        return body

    def save(self, key: TaskKey, request: Mapping, username: str) -> Answer:
        found = self._read(key)
        if isinstance(found, Answer):
            return found
        path, text, written = found
        if request.get("version") != _version(text):
            return Answer(409, {"error": STALE, "stale": True})
        listed = None
        try:
            changes = _changes(key.type, written, request)
            settings, listed = self.chosen_settings(key.type, written, request.get("directories"))
            moves, moved = self._moves(settings, request.get("moves") or {})
            new_text = rewrite_task(text, path, key, changes) if changes else text
        except _Clash:
            return self.with_words(self._clash(), listed)
        except (EditError, ValueError) as error:
            return Answer(400, {"error": str(error)})
        if new_text == text and not moves:
            return Answer(200, {"message": "Nothing has changed, so nothing was saved.", "warnings": []})
        answer = self.write(
            key, path, text, new_text, moves, username,
            confirmed=bool(request.get("confirmed")), moved=_moved_words(moved) if moved else None,
        )
        return self.with_words(answer, listed)

    def chosen_settings(self, kind: str, written: WrittenTask, asked: object) -> tuple[spelling.Settings, spelling.Settings | None]:
        """Return a task's spelling settings with any directories the page chose in place of the file's.

        The second is the same settings when the page chose other directories, and None when it did not.
        """
        if kind != spelling.SPELLING or asked is None:
            return _settings(written), None
        directories = spelling_directories.chosen(written.body, asked)
        settings = _settings(written, directories)
        return settings, (settings if directories != spelling_directories.saved(written.body) else None)

    def with_words(self, answer: Answer, settings: spelling.Settings | None) -> Answer:
        """Add the words in the directories the page chose to a refused save, so the page can list them."""
        if answer.status != 400 or settings is None:
            return answer
        try:
            entries, problems = spelling.pool_entries(settings, self.data_root())
        except OSError as error:
            entries, problems = [], [str(error)]
        answer.body["spelling"] = {"words": entries, "problems": problems}
        return answer

    def make_folder(self, key: TaskKey | None, request: Mapping) -> Answer:
        """Make a directory under the spelling directory at once, for a spelling task's page, or a new task's when ``key`` is None."""
        if key is not None:
            found = self._read(key)
            if isinstance(found, Answer):
                return found
            if key.type != spelling.SPELLING:
                return Answer(400, {"error": f"{key.name} is not a spelling task, so it has no directories."})
        root = self.data_root()
        try:
            made = spelling_directories.make(root, request.get("name"))
        except spelling_directories.NameRefused as error:
            return Answer(400, {"error": str(error)})
        except OSError as error:
            return Answer(500, {"error": f"The directory could not be made: {error}"})
        return Answer(
            200,
            {
                "message": f"Made {spelling_directories.SPELLING_DIR}/{made}. It is empty until words are added.",
                "directory": made,
                "folders": spelling_directories.folders(root),
            },
        )

    def write(
        self,
        key: TaskKey,
        path: Path,
        text: str,
        new_text: str,
        moves: list[tuple[Path, Path]],
        username: str,
        *,
        confirmed: bool,
        moved: str | None,
        failed: str = "The words could not be moved, so nothing was saved",
        moved_all: Callable[[], None] | None = None,
    ) -> Answer:
        """Check and make a save: the task's new text and the planned file moves, as one change."""
        steps = []
        if new_text != text:
            steps.append(
                Step(
                    lambda: replace_text(path, new_text),
                    lambda: replace_text(path, text),
                    f"{path} could not be written, so nothing was saved",
                )
            )
        return self.change(
            key, {path: new_text}, moves, steps, username,
            confirmed=confirmed, moved=moved, failed=failed, moved_all=moved_all,
            done=f"Saved {key.name}.", commit=f"saved task {key}", paths=[path],
        )

    def change(
        self,
        key: TaskKey | None,
        overrides: Mapping[Path, str],
        moves: list[tuple[Path, Path]],
        steps: Sequence[Step],
        username: str,
        *,
        confirmed: bool,
        moved: str | None,
        failed: str,
        done: str,
        commit: str,
        paths: Sequence[Path],
        moved_all: Callable[[], None] | None = None,
        removed: Sequence[Path] = (),
        after_reload: Callable[[], object] | None = None,
        check: Callable[[], Answer | None] | None = None,
    ) -> Answer:
        """Check and make one change to the policy files and the data directory.

        Hand edits in the config directory are checked and committed first.
        The whole policy is loaded with ``overrides`` in place of the files
        they name and the planned moves already made, and refused when it
        would not load. Then the files move and each step is made in order.
        When a move or a step fails, everything already done is taken back.
        ``moved_all`` runs once every step is made. ``after_reload`` runs
        once the services have reloaded, and a failure there takes every
        step back and reloads again. With any steps, every
        service reloads, and ``paths`` are committed with ``commit``, after
        the time and the parent, such as ``saved task spelling/spelling``.
        ``done`` begins the message, such as ``Saved spelling.``. ``key`` is
        the task changed, or None for a change to the rest of the policy, such
        as a time window, which asks nothing about due dates. ``check``, when
        given, checks the change in place of loading the policy with
        ``overrides``, as a revert checks a staging copy of the whole config
        directory, and returns the refusal or None.

        For an agent's dry run (``acting``), the change is checked and the
        answer describes it, with a diff of ``overrides`` and the ``removed``
        files, and nothing is written, moved, reloaded, or committed.
        """
        agent = _AGENT.get()
        history = self.history
        try:
            hand = history.changed() if history.kept else []
        except HistoryError as error:
            print(f"task {key}: the config history could not be read: {error}", flush=True)
            hand = []
        if hand:
            problems = self._problems()
            if problems:
                return Answer(400, {"error": HAND_EDITS_BROKEN, "errors": problems})
        refused = self._check(moves, overrides) if check is None else check()
        if refused is not None:
            return refused
        checked = self._checked if check is None else None
        task = None if checked is None or key is None else checked.task(key)
        if task is not None and task.due_date is not None and not confirmed:
            passed = [group for group in task.groups if stored_passes(key, group, self.attempts.history(group))]
            if passed:
                return Answer(409, {"confirm": _due_warning(key.name, passed), "groups": passed})
        if agent is not None and agent.dry_run:
            return Answer(
                200,
                {
                    "message": f"The change passes every check, and nothing was written. It would be: {commit}.",
                    "dry_run": True,
                    "changes": file_changes(overrides, removed),
                    "moves": [f"{source} -> {target}" for source, target in moves],
                    "warnings": [],
                },
            )
        warnings: list[str] = []
        when = self.now()
        signature = username if agent is None else f"{username} via {agent.name}"
        if hand:
            self._commit(f"{stamp(when)} hand edits found before a portal save", username, when, None, warnings)
        try:
            moved_files = move_files(moves)
        except OSError as error:
            return Answer(500, {"error": f"{failed}: {error}"})
        made: list[Step] = []
        for step in steps:
            try:
                step.make()
            except (OSError, sqlite3.Error) as error:
                for earlier in reversed(made):
                    try:
                        earlier.undo()
                    except (OSError, sqlite3.Error) as problem:
                        print(f"task {key}: could not take back a step of a failed change: {problem}", flush=True)
                undo_moves(moved_files)
                return Answer(500, {"error": f"{step.failed}: {error}"})
            made.append(step)
        if moved_all is not None:
            moved_all()
        parts = []
        if steps or hand:
            applied = self._reload(warnings)
            if applied is not None:
                return applied
            parts.append(f"{done} The decisions, observations, and autoconfig services are using it.")
            if after_reload is not None:
                try:
                    after_reload()
                except (OSError, sqlite3.Error) as error:
                    for earlier in reversed(made):
                        try:
                            earlier.undo()
                        except (OSError, sqlite3.Error) as problem:
                            print(f"task {key}: could not take back a step of a failed change: {problem}", flush=True)
                    undo_moves(moved_files)
                    self._reload([])
                    return Answer(500, {"error": f"The change could not be finished after the services reloaded, so nothing was saved: {error}"})
        if moved:
            parts.append(moved)
        if steps:
            relative = [found for found in (_within(path, self.policy_file.parent) for path in paths) if found is not None]
            if relative and history.kept:
                self._commit(f"{stamp(when)} {signature}: {commit}", username, when, relative, warnings)
        return Answer(200, {"message": " ".join(parts), "warnings": warnings})

    def retire(self, task: TaskKey, key: object) -> Answer:
        found = self._read(task)
        if isinstance(found, Answer):
            return found
        _path, _text, written = found
        if not isinstance(key, str) or not key:
            return Answer(400, {"error": "Name the word to retire."})
        try:
            settings = _settings(written)
            moves, moved = self._moves(settings, {key: spelling.ATTIC}, retiring=True)
        except _Clash:
            return self._clash()
        except ValueError as error:
            return Answer(400, {"error": str(error)})
        if not moves:
            return Answer(400, {"error": f"{key} is already in the attic."})
        refused = self._check(moves, {})
        if refused is not None:
            return refused
        try:
            move_files(moves)
        except OSError as error:
            return Answer(500, {"error": f"{key} could not be retired: {error}"})
        return Answer(200, {"message": f"Retired {moved[0][0]}. Its recordings are in the attic.", "warnings": []})

    def keep(self, task: TaskKey, request: Mapping) -> Answer:
        """Write the kept clips of a take as a word's new recordings, in the word's own pool directory.

        ``request`` names the take, the word's entry key, and the clip kept for
        each kind, ``word`` and ``sentence``. Each replaces the word's old clip
        of that kind, whatever its format. The take is thrown away afterwards.
        """
        found = self._read(task)
        if isinstance(found, Answer):
            return found
        written = found[2]
        if task.type != spelling.SPELLING:
            return Answer(400, {"error": f"{task.name} is not a spelling task, so it has no recordings."})
        take, key, kept = request.get("take"), request.get("word"), request.get("clips")
        if not isinstance(take, str) or not isinstance(key, str) or not isinstance(kept, Mapping):
            return Answer(400, {"error": "Name the take, the word, and the clip kept for each kind."})
        unknown = set(kept) - {spelling.WORD_CLIP, spelling.SENTENCE_CLIP}
        if unknown or not kept or len(set(map(str, kept.values()))) != len(kept):
            return Answer(400, {"error": "Keep a word clip, a sentence clip, or both, each a different clip."})
        sources = {kind: self.recordings.clip(take, clip) if isinstance(clip, str) else None for kind, clip in kept.items()}
        if any(source is None for source in sources.values()):
            return Answer(404, {"error": GONE})
        try:
            settings = _settings(written)
            entries, _problems = spelling.pool_entries(settings, self.data_root())
        except (ValueError, OSError) as error:
            return Answer(400, {"error": str(error)})
        pools = [entry["pool"] for entry in entries if entry["key"].lower() == key.lower()]
        if len(pools) > 1:
            return self._clash()
        if not pools:
            return Answer(400, {"error": f"There is no word {key} in this task's pools. Reload the page to see them again."})
        entry = next(entry for entry in entries if entry["key"].lower() == key.lower())
        directory = self.data_root() / settings.directory(pools[0])
        try:
            for kind in (spelling.WORD_CLIP, spelling.SENTENCE_CLIP):
                if kind in sources:
                    place_clip(sources[kind], directory, entry["key"] + ("" if kind == spelling.WORD_CLIP else ".sentence"))
        except OSError as error:
            return Answer(500, {"error": f"The recording of {entry['key']} could not be written: {error}"})
        self.recordings.discard(take)
        what = " and ".join(kind for kind in (spelling.WORD_CLIP, spelling.SENTENCE_CLIP) if kind in sources)
        return Answer(200, {"message": f"Saved the new {what} recording{'s' if len(sources) > 1 else ''} of {entry['key']}.", "warnings": []})

    def audio(self, task: TaskKey | None, pool: str, file_name: str, directories: Mapping[str, str]) -> Path | None:
        """Return a recording in one of a spelling task's pools, or None.

        A new task, when ``task`` is None, or a spelling task not written yet
        plays from the default pools. ``directories`` puts paths from the data
        directory in place of the task's own, as a page with unsaved
        directories lists them.
        """
        found = None if task is None else self._read(task)
        if task is not None and task.type != spelling.SPELLING:
            return None
        if isinstance(found, Answer) and found.status != 404:
            return None
        written = found[2] if isinstance(found, tuple) else WrittenTask({}, (), {})
        try:
            settings = _settings(written, {field: spelling._directory(value, field) for field, value in directories.items()})
        except ValueError:
            return None
        return self.pool_file(settings, pool, file_name)

    def pool_file(self, settings: spelling.Settings, pool: str, file_name: str) -> Path | None:
        """Return a recording in one of the pools ``settings`` names, or None."""
        if pool not in spelling.ALL_POOLS or "/" in file_name or file_name.startswith("."):
            return None
        candidate = self.data_root() / settings.directory(pool) / file_name
        return candidate if candidate.is_file() else None

    # Reading

    def _files(self) -> dict[TaskKey, Path]:
        try:
            return task_files(self.policy_file)
        except ConfigError:
            return {}

    def _read(self, key: TaskKey) -> tuple[Path, str, WrittenTask] | Answer:
        path = self._files().get(key)
        if path is None:
            return Answer(404, {"error": missing(key)})
        try:
            text = path.read_bytes().decode("utf-8")
            return path, text, read_task(text, path, key)
        except (OSError, UnicodeDecodeError, EditError) as error:
            return Answer(400, {"error": str(error)})

    def _spelling_page(self, written: WrittenTask) -> dict:
        page = {
            "settings": {key: written.body.get(key, "") for key in SPELLING_SETTINGS},
            "directories": spelling_directories.saved(written.body),
            "folders": spelling_directories.folders(self.data_root()),
            "words": [],
            "problems": [],
        }
        try:
            entries, problems = spelling.pool_entries(_settings(written), self.data_root())
        except (ValueError, OSError) as error:
            page["problems"] = [str(error)]
            return page
        page["words"] = entries
        page["problems"] = problems
        return page

    # Checking

    def _problems(self, overrides: Mapping[Path, str] | None = None) -> list[str]:
        """Return why the policy on disk, with any overrides and the planned moves, would not load."""
        self._checked = None
        try:
            self._checked = load_required(
                self.policy_file, self.policy(), warn=lambda _message: None, overrides=overrides or {}
            )
        except ConfigError as error:
            return list(error.problems)
        return []

    def _check(self, moves: list[tuple[Path, Path]], overrides: Mapping[Path, str]) -> Answer | None:
        """Refuse a save or a retire that would leave the policy unable to load.

        A target is free when it is missing, or when an earlier move in the
        same plan takes the file there away.
        """
        cleared: set[Path] = set()
        taken = None
        for source, target in moves:
            if taken is None and target.exists() and target not in cleared:
                taken = target
            cleared.add(source)
        if taken is not None:
            problems = self._problems()
            problems = problems or [f"{taken} is already there, and a recording is never replaced."]
            return Answer(400, {"error": BROKEN, "errors": problems})
        with spelling.planned_moves(moves):
            problems = self._problems(overrides)
        if problems:
            return Answer(400, {"error": BROKEN, "errors": problems})
        return None

    _checked: Policy | None = None

    def _clash(self) -> Answer:
        problems = self._problems() or ["A word is in more than one pool. A word belongs to one pool."]
        return Answer(400, {"error": BROKEN, "errors": problems})

    def _moves(
        self, settings: spelling.Settings, wanted: object, *, retiring: bool = False
    ) -> tuple[list[tuple[Path, Path]], list[tuple[str, str]]]:
        """Return the files to move for each word whose pool changes, and each word's key and new pool.

        Only Retire moves a word into the attic, so that it always asks first.
        """
        if not isinstance(wanted, Mapping):
            raise ValueError("moves must map each word to its new pool")
        root = self.data_root()
        entries, _problems = spelling.pool_entries(settings, root)
        pools: dict[str, str] = {}
        for entry in entries:
            if entry["key"] in pools:
                raise _Clash()
            pools[entry["key"]] = entry["pool"]
        moves: list[tuple[Path, Path]] = []
        moved: list[tuple[str, str]] = []
        for key, pool in wanted.items():
            if pool not in spelling.ALL_POOLS:
                raise ValueError(f"{pool!r} is not a pool. The pools are current, revision, and attic.")
            if key not in pools:
                raise ValueError(f"There is no word {key} in this task's pools. Reload the page to see them again.")
            if pools[key] == pool:
                continue
            if pool == spelling.ATTIC and not retiring:
                raise ValueError(f"{key} can only go to the attic with Retire, which asks first. Nothing was saved.")
            target = root / settings.directory(pool)
            for source in spelling.entry_files(settings, pools[key], key, root):
                moves.append((source, target / source.name))
            moved.append((key, pool))
        return moves, moved

    # Applying

    def _reload(self, warnings: list[str]) -> Answer | None:
        answer = self.reloads.decisions()
        if not answer.get("reloaded"):
            return Answer(
                500,
                {
                    "error": "The file was saved, but the decisions service did not reload it, and keeps the policy it had.",
                    "errors": list(answer.get("errors", [])),
                },
            )
        warnings += answer.get("warnings", [])
        for service, ask in self.reloads.others.items():
            try:
                other = ask()
            except (OSError, ValueError) as error:
                other = {"reloaded": False, "errors": [str(error)]}
            if not other.get("reloaded"):
                reason = "; ".join(other.get("errors", [])) or "no reason given"
                warnings.append(f"The {service} service did not reload and keeps the policy it had: {reason}")
                print(f"{service} did not reload after a portal save: {reason}", flush=True)
        return None

    def _commit(self, message: str, username: str, when: datetime, paths: list[str] | None, warnings: list[str]) -> None:
        try:
            self.history.commit(message, username, when, paths)
        except HistoryError as error:
            print(f"the portal save is not in the config history: {error}", flush=True)
            warnings.append(f"This change is not in the config history, because git could not commit it: {error}")


class _Clash(Exception):
    """A word is in more than one of the task's pools on disk."""


def _version(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def missing(key: TaskKey) -> str:
    """Return what a task page says when the policy files define no such task."""
    return f"There is no {key.type} task named {key.name}."


def _changes(kind: str, written: WrittenTask, request: Mapping) -> dict[str, object]:
    """Return the fields whose text differs from the file, as ``rewrite_task`` changes."""
    changes: dict[str, object] = {}
    allowed = COMMON_FIELDS
    if kind == PARENT_CHECK:
        allowed = tuple(key for key in COMMON_FIELDS if key not in NOT_FOR_PARENT_CHECK)
    _diff(changes, written.fields, request.get("fields"), allowed)
    groups = request.get("groups")
    if groups is not None:
        if not isinstance(groups, list) or not all(isinstance(group, str) and group.strip() for group in groups):
            raise ValueError("groups must be a list of client group names")
        groups = [group.strip() for group in groups]
        if tuple(groups) != written.groups:
            if written.group_key == "group" and len(groups) == 1:
                changes["group"] = scalar(groups[0], name=True)
            else:
                changes["group"] = None
                changes["groups"] = name_list(groups)
    body: dict[str, object] = {}
    if kind == spelling.SPELLING:
        _diff(body, written.body, request.get("settings"), SPELLING_SETTINGS)
        body.update(directory_changes(written, request.get("directories")))
    elif kind == PARTS_OF_SPEECH:
        _diff(body, written.body, request.get("settings"), parts_of_speech_admin.SETTINGS)
        body.update(parts_of_speech_admin.list_changes(written, request))
        if request.get("sentences") is not None:
            raise ValueError("Sentences are edited on a parts of speech pool's page under Asset Administration.")
    elif kind == CAPITALISATION:
        _diff(body, written.body, request.get("settings"), parts_of_speech_admin.SETTINGS)
        body.update(capitalisation_admin.list_changes(written, request))
        body.update(capitalisation_admin.help_changes(written, request))
        if request.get("sentences") is not None:
            raise ValueError("Sentences are edited on a capitalisation pool's page under Asset Administration.")
    elif kind == SENTENCE_TYPES:
        _diff(body, written.body, request.get("settings"), parts_of_speech_admin.SETTINGS)
        body.update(capitalisation_admin.list_changes(written, request))
        if request.get("sentences") is not None:
            raise ValueError("Sentences are edited on a sentence type pool's page under Asset Administration.")
    elif kind in maths_admin.SHAPES:
        _diff(body, written.body, request.get("settings"), (*maths_admin.SETTINGS, *maths_admin.SHAPES[kind].scalars))
        body.update(maths_admin.list_changes(kind, written, request))
    elif kind == maths_admin.WORD_PROBLEMS:
        _diff(body, written.body, request.get("settings"), maths_admin.SETTINGS)
        body.update(capitalisation_admin.list_changes(written, request))
    elif kind == SKIP_COUNTING:
        _diff(body, written.body, request.get("settings"), number_lists_admin.SKIP_COUNTING_SETTINGS)
        body.update(number_lists_admin.list_changes(written, number_lists_admin.SKIP_COUNTING_TABLES, request.get("lists")))
    elif kind == ARITHMETIC:
        _diff(body, written.body, request.get("settings"), number_lists_admin.ARITHMETIC_SETTINGS)
        body.update(number_lists_admin.list_changes(written, number_lists_admin.ARITHMETIC_TABLES, request.get("lists")))
    if body:
        changes["body"] = body
    return changes


def _diff(changes: dict[str, object], written: Mapping[str, str], asked: object, allowed: Sequence[str]) -> None:
    if asked is None:
        return
    if not isinstance(asked, Mapping):
        raise ValueError("fields must map each field to its text")
    for key, value in asked.items():
        if key not in allowed:
            raise ValueError(f"{key} cannot be changed from the parent pages")
        if value is not None and not isinstance(value, str):
            raise ValueError(f"{key} must be sent as text")
        text = (value or "").strip()
        if text == written.get(key, "").strip():
            continue
        changes[key] = scalar(text) if text else None


def directory_changes(written: WrittenTask, asked: object) -> dict[str, object]:
    """Return the directory fields ``asked`` changes, as ``rewrite_task`` changes. A field set to its default is removed."""
    if asked is None:
        return {}
    before = spelling_directories.saved(written.body)
    after = spelling_directories.chosen(written.body, asked)
    return {
        field: None if path == spelling._DIRECTORIES[field] else spelling_directories.written(path)
        for field, path in after.items()
        if path != before[field]
    }


def _settings(written: WrittenTask, directories: Mapping[str, str] | None = None) -> spelling.Settings:
    """Return the spelling directories the file sets, with the defaults for the rest, and ``directories`` in their place."""
    body = {key: written.body[key] for key in SPELLING_DIRECTORIES if key in written.body}
    return spelling.parse_settings({**body, **(directories or {})})


def _due_warning(name: str, groups: list[str]) -> str:
    named = groups[0] if len(groups) == 1 else ", ".join(groups[:-1]) + f" and {groups[-1]}"
    return (
        f"{named} already {'has' if len(groups) == 1 else 'have'} a pass for {name}. "
        f"Saving does not ask {'it' if len(groups) == 1 else 'them'} to do the task again."
    )


def _moved_words(moved: list[tuple[str, str]]) -> str:
    if len(moved) == 1:
        key, pool = moved[0]
        return f"Moved {key} to {pool}."
    return f"Moved {len(moved)} words."


def _within(path: Path, directory: Path) -> str | None:
    try:
        return str(path.resolve().relative_to(directory.resolve()))
    except ValueError:
        return None


# Files


def replace_text(path: Path, text: str) -> None:
    """Replace a file's text in one step, keeping its owner and mode."""
    status = path.stat()
    temporary = path.with_name(f".{path.name}.{os.getpid()}.saving")
    try:
        with temporary.open("w", encoding="utf-8", newline="") as handle:
            handle.write(text)
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, stat.S_IMODE(status.st_mode))
        own_like(temporary, status)
        os.replace(temporary, path)
    except BaseException:
        temporary.unlink(missing_ok=True)
        raise


def move_files(moves: Sequence[tuple[Path, Path]]) -> list[tuple[Path, Path]]:
    """Rename each file into its new directory, never over another. If one fails, the ones before it move back."""
    done: list[tuple[Path, Path]] = []
    try:
        for source, target in moves:
            make_directory(target.parent)
            if target.exists():
                raise FileExistsError(f"{target} is already there")
            os.rename(source, target)
            done.append((source, target))
    except OSError:
        undo_moves(done)
        raise
    return done


def place_clip(source: Path, directory: Path, name: str) -> Path:
    """Rename a pending clip into place as ``<name>.opus``, then remove the entry's older clips of that kind.

    The new clip takes the owner of the clip it replaces, or of the directory.
    Where the pending clip is on another file system, it is copied to a hidden
    file beside its target first, so a scan never sees half a clip.
    """
    make_directory(directory)
    old = clips.existing_clips(directory, name)
    target = directory / (name + clips.EXTENSION)
    owner = (old[0] if old else directory).stat()
    try:
        os.replace(source, target)
    except OSError as error:
        if error.errno != errno.EXDEV:
            raise
        temporary = directory / f".{target.name}.{os.getpid()}.part"
        try:
            shutil.copyfile(source, temporary)
            os.replace(temporary, target)
        finally:
            temporary.unlink(missing_ok=True)
        source.unlink()
    own_like(target, owner)
    for path in old:
        if path.exists() and not path.samefile(target):
            path.unlink()
    return target


def undo_moves(done: Sequence[tuple[Path, Path]]) -> None:
    for source, target in reversed(done):
        try:
            os.rename(target, source)
        except OSError as error:
            print(f"could not move {target} back to {source}: {error}", flush=True)
