"""Who has approved which version of a paper.

An approval names one version: the sums of all sources of the original. One
changed letter is another version, and open again for everybody. Whether all
have approved is worked out at each question and stored nowhere. What is said
once is never changed: taking back is a line of its own.

It is kept below the paper, with the texts of each approved version, so that
one can read later what was approved.
"""

from __future__ import annotations

import hashlib
import json
import time
import zlib
from contextlib import AbstractContextManager
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import BinaryIO, Callable, Iterator, Optional

import yaml
from scitex_sdk.file_versions import update_below
from scitex_sdk.files_below import (
    exists_below,
    open_file_below,
    read_below,
    write_below,
)
from scitex_sdk.host import AccessError

from .._ports.project_figures import PROJECT_FIGURE_EXTS, project_root_of
from ._in_use import hide_from_git
from ._known_sums import KnownSums
from ._workspace_files import UNREADABLE, WorkspaceFiles

FOLDER = "runtime/.approvals"
_EVENTS = f"{FOLDER}/events.json"

#: What is submitted. A translation is none of it: a change there comes into the
#: original, and then it counts.
_PLACES = (
    "00_shared",
    "01_manuscript/base.tex",
    "01_manuscript/contents",
    "02_supplementary/base.tex",
    "02_supplementary/contents",
)
_TEXTS = frozenset({".tex", ".bib", ".csv", ".mmd"})
_PICTURES = frozenset(
    {".png", ".jpg", ".jpeg", ".tif", ".tiff", ".svg", ".pdf", ".eps", ".pptx", ".xlsx"}
)
#: Made anew by each compilation, or only the look of the page.
_MADE = frozenset(
    {
        "compiled",
        "jpg_for_compilation",
        "latex_styles",
        "library",
        "templates",
        "wordcounts",
    }
)
_MADE_FILES = frozenset({"wordcount.tex", "scitex_writer_version.tex"})

APPROVED, TAKEN_BACK = "approved", "taken back"


class Changed(ValueError):
    """The paper is another one by now than the version that was read."""

    def __init__(self, paths: list[str]):
        super().__init__("the paper has changed: " + ", ".join(paths))
        self.paths = paths


class OnlyPeople(PermissionError):
    """An agent proposes. It never approves."""


class NotApproved(ValueError):
    """Somebody must still approve the paper as it is now."""


class Unreadable(ValueError):
    """A required manuscript source could not be read."""

    def __init__(self, path: str):
        super().__init__(f"a file of the paper cannot be read: {path}")
        self.path = path


class Broken(ValueError):
    """The file is there and holds no approvals. It is left as it is."""


@dataclass(frozen=True)
class Version:
    name: str
    #: The sum of each file.
    files: dict[str, str]


@dataclass(frozen=True)
class Event:
    number: int
    at: float
    #: The key the host knows a person by: an account, or a seat of a co-author.
    who: str
    what: str
    version: str


@dataclass(frozen=True)
class Standing:
    """What the last word of somebody means for the paper as it is now."""

    who: str
    at: float
    approved: bool
    #: Files that are not what they were when this person approved.
    changed: tuple[str, ...] = ()


class Approvals:
    """``sums`` spares who only looks the reading of files nobody touched. What
    is approved, exported or handed over is always read."""

    def __init__(
        self,
        files: WorkspaceFiles,
        clock: Callable[[], float] = time.time,
        sums: Optional[KnownSums] = None,
    ):
        self._files, self._paper, self._clock = files, files.workspace, clock
        self._sums = sums

    # -- what there is ---------------------------------------------------------

    def version(self) -> Version:
        """The paper as it is now. ``Unreadable`` names a source that hides."""
        if self._sums is None:
            return _named({path: _sum(data) for path, data in self.sources()})
        return _named({path: self._sum_of(path) for path in sorted(self._paths())})

    def events(self) -> list[Event]:
        """The oldest first."""
        try:
            return _read(read_below(self._paper, _EVENTS))
        except FileNotFoundError:
            return []

    def standing(self, now: Optional[Version] = None) -> dict[str, Standing]:
        """By person. Who never said anything is not in it."""
        now = now or self.version()
        last = {event.who: event for event in self.events()}
        return {who: self._stands(event, now) for who, event in last.items()}

    def all_approved(self, authors: list[str]) -> bool:
        """A paper without authors is approved by nobody."""
        standing = self.standing()
        return bool(authors) and all(
            who in standing and standing[who].approved for who in authors
        )

    def waits_for(self) -> list[str]:
        """Who must still approve before the paper is submitted.

        Those named in config.yaml (``approvals: ["account:ada"]``), and
        everybody who ever said something here. Nobody: the paper is free.
        """
        asked = {*self._named_in_settings(), *(event.who for event in self.events())}
        standing = self.standing() if asked else {}
        return sorted(
            who for who in asked if who not in standing or not standing[who].approved
        )

    def handover(self, names: dict[str, str]) -> dict:
        """What a journal gets: this version, its files, and who approved it.

        ``names`` holds every author, by key. No PDF is named: nothing here
        shows which one an author looked at.
        """
        now, standing = self.version(), self.standing()
        missing = [
            name
            for who, name in names.items()
            if who not in standing or not standing[who].approved
        ]
        if missing or not names:
            raise NotApproved("not approved by: " + (", ".join(missing) or "anybody"))
        return {
            "schema": "scitex-writer-approvals/1",
            "version": now.name,
            "files": now.files,
            "approvals": [
                {"key": who, "name": name, "at": standing[who].at}
                for who, name in names.items()
            ],
        }

    def _named_in_settings(self) -> list[str]:
        try:
            text = self._files.read_text("config.yaml", inside=self._paper)
            settings = yaml.safe_load(text)
        except FileNotFoundError:
            return []
        except (*UNREADABLE, ValueError, yaml.YAMLError):
            raise Broken("config.yaml cannot be read") from None
        named = settings.get("approvals") if isinstance(settings, dict) else None
        if named is None:
            return []
        if not isinstance(named, list) or not all(isinstance(n, str) for n in named):
            raise Broken("approvals in config.yaml is no list of names")
        return named

    def text(self, version: str, path: str) -> bytes:
        """A text as it was approved. ``LookupError``: none of that version."""
        return zlib.decompress(self._kept(self._files_of(version)[path]))

    # -- what is said ----------------------------------------------------------

    def approve(self, who: str, version: str, agent: bool = False) -> Event:
        """``version`` is the one this person has read, not the one there is."""
        if agent:
            raise OnlyPeople(who)
        texts, sums = {}, {}
        for path, data in self.sources():
            sums[path] = _sum(data)
            if _suffix(path) in _TEXTS:
                texts[sums[path]] = data
        now = _named(sums)
        if now.name != version:
            raise Changed(self._changed(version, now))
        hide_from_git(self._paper, FOLDER)
        for name, data in texts.items():
            self._keep(name, zlib.compress(data))
        self._keep(now.name, json.dumps(now.files).encode())
        return self._say(who, APPROVED, now.name)

    def take_back(self, who: str) -> Event:
        said = {event.who: event for event in self.events()}.get(who)
        if said is None or said.what != APPROVED:
            raise LookupError(who)
        return self._say(who, TAKEN_BACK, said.version)

    # -- the files -------------------------------------------------------------

    def sources(self) -> Iterator[tuple[str, bytes]]:
        """The original manuscript source files as (path, bytes), in path order."""
        for path in sorted(self._paths()):
            try:
                with self._open_source(path) as source:
                    data = source.read()
            except UNREADABLE:
                raise Unreadable(path) from None
            yield path, data

    def _sum_of(self, path: str) -> str:
        try:
            with self._open_source(path) as source:
                return self._sums.of(source)
        except UNREADABLE:
            raise Unreadable(path) from None

    def _open_source(self, path: str) -> AbstractContextManager[BinaryIO]:
        try:
            return self._files.open(path, inside=self._paper)
        except AccessError:
            # A linked project figure is part of the paper by its image bytes.
            # Other sources still have to resolve inside the paper.
            media = Path(path)
            parts = media.parts
            if (
                len(parts) != 5
                or parts[0] not in {"01_manuscript", "02_supplementary"}
                or parts[1:3] != ("contents", "figures")
                or parts[3] not in {"caption_and_media", "legacy"}
                or media.suffix.lower() not in PROJECT_FIGURE_EXTS
                or not (self._paper / media).is_symlink()
            ):
                raise
            project = project_root_of(self._paper)
            folder, below = self._files.place(path, inside=project)
            target = folder / below
            if target.suffix.lower() not in PROJECT_FIGURE_EXTS or any(
                part.startswith(".") for part in target.relative_to(project).parts
            ):
                raise
            return open_file_below(folder, below)

    def _paths(self) -> Iterator[str]:
        for place in _PLACES:
            start = self._paper / place
            for path in [start] if start.is_file() else start.rglob("*"):
                if path.is_dir() and not path.is_symlink():
                    continue  # the template has a folder called ".tex"
                inside = path.relative_to(self._paper)
                if (
                    _suffix(path.name) in _TEXTS | _PICTURES
                    and path.name not in _MADE_FILES
                    and not _MADE & set(inside.parts)
                ):
                    yield inside.as_posix()

    def _stands(self, event: Event, now: Version) -> Standing:
        if event.what != APPROVED:
            return Standing(event.who, event.at, False)
        if event.version == now.name:
            return Standing(event.who, event.at, True)
        changed = tuple(self._changed(event.version, now))
        return Standing(event.who, event.at, False, changed)

    def _changed(self, version: str, now: Version) -> list[str]:
        """Empty when that version was never approved: its files are not known."""
        try:
            then = self._files_of(version)
        except LookupError:
            return []
        paths = sorted(then.keys() | now.files.keys())
        return [path for path in paths if then.get(path) != now.files.get(path)]

    def _files_of(self, version: str) -> dict[str, str]:
        if version not in {event.version for event in self.events()}:
            raise LookupError(version)
        return json.loads(self._kept(version))

    def _kept(self, name: str) -> bytes:
        return read_below(self._paper, f"{FOLDER}/kept/{name}")

    def _keep(self, name: str, data: bytes) -> None:
        place = f"{FOLDER}/kept/{name}"
        if not exists_below(self._paper, place):
            write_below(self._paper, place, data, parents=True)

    def _say(self, who: str, what: str, version: str) -> Event:
        said: list[Event] = []

        def add(old: Optional[bytes]) -> bytes:
            events = _read(old) if old is not None else []
            said[:] = [Event(len(events) + 1, self._clock(), who, what, version)]
            lines = [asdict(event) for event in [*events, *said]]
            return json.dumps({"events": lines}, ensure_ascii=False, indent=1).encode()

        update_below(self._paper, _EVENTS, add, parents=True)
        return said[0]


def _named(files: dict[str, str]) -> Version:
    return Version(_sum(json.dumps(sorted(files.items())).encode()), files)


def _suffix(name: str) -> str:
    return "." + name.rpartition(".")[2].lower()


def _sum(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _read(data: bytes) -> list[Event]:
    try:
        return [Event(**line) for line in json.loads(data)["events"]]
    except (ValueError, TypeError, KeyError, RecursionError):
        raise Broken("the approvals of this paper cannot be read") from None


# EOF
