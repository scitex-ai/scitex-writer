"""The steps a section went through, and how far each account has read them.

For the question everybody has who opens a paper after some days: what is new
since I last read it? It needs no git, so it is the same on a site, on a
customer's own server and on a person's own machine.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import time
import zlib
from dataclasses import asdict, dataclass
from typing import Callable, Iterable, Optional
from urllib.parse import quote

from scitex_logging import getLogger
from scitex_sdk.file_versions import file_version, update_below
from scitex_sdk.files_below import (
    open_folder_below,
    read_below,
    write_below,
)

from ._in_use import hide_from_git
from ._workspace_files import AccessError, PathLike, WorkspaceFiles, Written

logger = getLogger(__name__)

#: Below the paper, like the texts being shared: no file list, no export and no
#: git shows it. It holds deleted words too.
FOLDER = "runtime/.history"
#: What one account writes with no longer pause is one step: a reader wants the
#: work of an afternoon, not each save.
ONE_STEP_S = 600.0
STEPS = 200

#: What ``file_version`` says of a text. The name of its file is made from it.
_VERSION = re.compile(r"sha256:[0-9a-f]{64}")

#: An account, and whether an agent wrote with its key.
Hand = tuple[str, bool]


class Broken(ValueError):
    """The file is there and holds no steps. It is left as it is."""


@dataclass(frozen=True)
class Step:
    """One text of the section. ``by`` is empty when nobody knows who wrote."""

    at: float
    version: str
    by: tuple[Hand, ...]


class History:
    """Of the section ``name`` of a paper."""

    def __init__(
        self,
        files: WorkspaceFiles,
        name: PathLike,
        clock: Callable[[], float] = time.time,
    ):
        place = files.place_of_hold(name)
        if place is None:
            raise AccessError(str(name))
        self._paper, inside = place
        self._folder = f"{FOLDER}/{quote(inside, safe='')}"
        self._index = f"{self._folder}/steps.json"
        self._clock = clock

    # -- what there is ---------------------------------------------------------

    def steps(self) -> list[Step]:
        """The oldest first."""
        return self._read()[0]

    def text(self, version: str) -> bytes:
        """The section as it was then. ``LookupError``: there is no such step."""
        if version not in {step.version for step in self.steps()}:
            raise LookupError(version)
        return zlib.decompress(read_below(self._paper, self._text_of(version)))

    def read_until(self, account: str) -> Optional[str]:
        """The version up to which ``account`` said it has read."""
        return self._read()[1].get(_hidden(account))

    # -- what comes to it ------------------------------------------------------

    def record(
        self, before: Optional[bytes], after: bytes, by: Iterable[Hand] = ()
    ) -> None:
        """The section was ``before`` and is ``after``, by these hands."""
        hands = set(by)

        def change(steps: list[Step], read: dict) -> list[Step]:
            now, all_hands = self._clock(), hands
            if before is not None and not _ends_with(steps, before):
                # The beginning, or a change that did not come through here.
                steps = [*steps, self._keep(before, now, ())]
            if _ends_with(steps, after):
                return steps
            # Who goes back to an earlier text keeps the one that was left.
            back = file_version(after) in {step.version for step in steps}
            if not back and self._goes_on(steps, read, now, hands):
                *steps, last = steps
                all_hands = hands | set(last.by)
            return _within_limit([*steps, self._keep(after, now, all_hands)], read)

        self._change(change)

    def mark_read(self, account: str, version: str) -> None:
        def change(steps: list[Step], read: dict) -> list[Step]:
            if version not in {step.version for step in steps}:
                raise LookupError(version)
            read[_hidden(account)] = version
            return steps

        self._change(change)

    def _goes_on(self, steps, read, now, hands) -> bool:
        """Whether this is still the last step. The text at the beginning stays,
        and so does what somebody has read. Two who write together are in one
        step: their saves come in turns."""
        if len(steps) < 2 or steps[-1].version in read.values():
            return False
        last = steps[-1]
        return bool(hands & set(last.by)) and now - last.at <= ONE_STEP_S

    # -- the files -------------------------------------------------------------

    def _read(self) -> tuple[list[Step], dict]:
        try:
            return _taken_apart(read_below(self._paper, self._index))
        except FileNotFoundError:
            return [], {}

    def _change(self, change: Callable[[list[Step], dict], list[Step]]) -> None:
        """Nobody else changes the steps of this section meanwhile."""
        hide_from_git(self._paper, FOLDER)

        def changed(old: Optional[bytes]) -> bytes:
            had, read = _taken_apart(old) if old is not None else ([], {})
            steps = change(had, read)
            self._gone = {s.version for s in had} - {s.version for s in steps}
            said = {"steps": [asdict(step) for step in steps], "read": read}
            return json.dumps(said).encode()

        update_below(self._paper, self._index, changed, parents=True)
        self._remove(self._gone)

    def _keep(self, text: bytes, at: float, by: Iterable[Hand]) -> Step:
        version = file_version(text)
        write_below(
            self._paper, self._text_of(version), zlib.compress(text), parents=True
        )
        return Step(at, version, tuple(sorted(by)))

    def _remove(self, versions: set[str]) -> None:
        if not versions:
            return
        with open_folder_below(self._paper, f"{self._folder}/texts") as folder:
            for version in versions:
                try:
                    os.unlink(_file_name(version), dir_fd=folder)
                except FileNotFoundError:
                    pass

    def _text_of(self, version: str) -> str:
        return f"{self._folder}/texts/{_file_name(version)}"


def remember(files: WorkspaceFiles, name: PathLike, by: Iterable[Hand]) -> Written:
    """What a save calls when the text is in the file: it becomes a step.

    The text is saved by then. A step that cannot be kept is a line in the log
    and never a failed save.
    """

    def written(before: Optional[bytes], after: bytes) -> None:
        try:
            History(files, name).record(before, after, by)
        except (OSError, ValueError, KeyError, TypeError, AccessError) as reason:
            logger.warning(f"This save is not in the history: {reason!r}")

    return written


def _ends_with(steps: list[Step], text: bytes) -> bool:
    return bool(steps) and steps[-1].version == file_version(text)


def _file_name(version: str) -> str:
    return version.rpartition(":")[2] + ".z"


def _taken_apart(data: bytes) -> tuple[list[Step], dict]:
    try:
        said = json.loads(data)
        steps = [_step(**step) for step in said["steps"]]
        return steps, dict(said["read"])
    except (ValueError, TypeError, KeyError, RecursionError):
        raise Broken("the steps of this section cannot be read") from None


def _step(at, version, by) -> Step:
    if not _VERSION.fullmatch(version):
        raise ValueError(version)
    hands = tuple((str(who), bool(agent)) for who, agent in by)
    return Step(float(at), version, hands)


def _hidden(account: str) -> str:
    return hashlib.sha256(account.encode("utf-8")).hexdigest()


def _within_limit(steps: list[Step], read: dict) -> list[Step]:
    """The oldest go, but none that somebody has read until, nor the newest."""
    too_many = len(steps) - STEPS
    marked, kept = set(read.values()), []
    for number, step in enumerate(steps):
        if too_many > 0 and step.version not in marked and number < len(steps) - 1:
            too_many -= 1
            continue
        kept.append(step)
    return kept


# EOF
