#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# File: src/scitex_writer/_compile/_slot_queue.py

"""Who is next at the compile places of a server.

One small file per compile, in a folder only the host may open, so every
process of the host sees the same queue. The order is fair between projects:
a project's first compile goes before any other project's second, and equals go
by the time they asked. A file whose owner stopped refreshing it (a process
that was killed) counts no longer.
"""

from __future__ import annotations

import hashlib
import json
import os
import secrets
import time
from pathlib import Path
from typing import Optional

#: A ticket that was not refreshed for this long is left over.
STALE_SECONDS = 15.0
REFRESH_SECONDS = 2.0

WAITING, RUNNING = "waiting", "running"


def _digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", "surrogateescape")).hexdigest()


class Ticket:
    """One compile's place in the queue, from asking until its end."""

    def __init__(self, folder: Path, project, kind: str, name: str):
        self.folder = Path(folder)
        #: The project in the queue is a digest: no name and no path.
        self.key, self.kind = _digest(str(project)), kind
        self.state = WAITING
        #: The same compile asked for again (the page repeats a preview whose
        #: turn did not come) finds its file and keeps its place.
        self.id = _digest(f"{self.key}\0{kind}\0{name}")[:32]
        earlier = next((t for t in tickets(self.folder) if t["id"] == self.id), None)
        self.asked = earlier["asked"] if earlier else time.time()
        self._written = float("-inf")
        self.refresh()

    @property
    def path(self) -> Path:
        return self.folder / f"{self.id}.json"

    def refresh(self, state: Optional[str] = None) -> None:
        """Say that this compile is still there (cheap to call often)."""
        now = time.monotonic()
        if state in (None, self.state) and now - self._written < REFRESH_SECONDS:
            return
        self.state = state or self.state
        self._written = now
        data = {
            "id": self.id,
            "key": self.key,
            "kind": self.kind,
            "asked": self.asked,
            "state": self.state,
            "seen": time.time(),
        }
        temp = self.folder / f".{secrets.token_hex(8)}.tmp"
        temp.write_text(json.dumps(data), encoding="utf-8")
        os.replace(temp, self.path)

    def place(self) -> int:
        """1 for the compile that is next."""
        self.refresh()
        ids = [ticket["id"] for ticket in waiting(self.folder)]
        return ids.index(self.id) + 1 if self.id in ids else len(ids) + 1

    def leave(self) -> None:
        self.path.unlink(missing_ok=True)


def tickets(folder: Path) -> list:
    """Every ticket whose owner is still there; leftovers are removed."""
    try:
        entries = [Path(entry.path) for entry in os.scandir(folder)]
    except OSError:
        return []
    found = []
    for path in entries:
        try:
            if path.suffix != ".json":
                if time.time() - path.stat().st_mtime > STALE_SECONDS:
                    path.unlink(missing_ok=True)
                continue
            data = json.loads(path.read_text("utf-8"))
            if time.time() - float(data["seen"]) > STALE_SECONDS:
                path.unlink(missing_ok=True)
                continue
            texts = {name: str(data[name]) for name in ("id", "key", "kind", "state")}
            found.append({**texts, "asked": float(data["asked"])})
        except (OSError, ValueError, KeyError, TypeError):
            continue  # its own process has just taken it away
    return found


def waiting(folder: Path) -> list:
    """The waiting tickets, the next one first."""
    every = tickets(folder)
    ahead: dict = {}
    for ticket in every:
        if ticket["state"] == RUNNING:
            ahead[ticket["key"]] = ahead.get(ticket["key"], 0) + 1
    ranked = []
    line = [ticket for ticket in every if ticket["state"] == WAITING]
    for ticket in sorted(line, key=lambda t: (t["asked"], t["id"])):
        turn = ahead.get(ticket["key"], 0)
        ahead[ticket["key"]] = turn + 1
        ranked.append(((turn, ticket["asked"], ticket["id"]), ticket))
    return [ticket for _, ticket in sorted(ranked, key=lambda entry: entry[0])]


def place_of(folder: Path, project, kind: str) -> Optional[dict]:
    """``{"place", "waiting"}`` of a project's waiting compile, else ``None``."""
    line = waiting(folder)
    key = _digest(str(project))
    for index, ticket in enumerate(line):
        if ticket["key"] == key and ticket["kind"] == kind:
            return {"place": index + 1, "waiting": len(line)}
    return None


__all__ = ["RUNNING", "WAITING", "Ticket", "place_of", "tickets", "waiting"]

# EOF
