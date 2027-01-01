"""Review paragraph changes against one version of the whole manuscript."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from uuid import uuid4

from scitex_sdk.file_versions import update_below
from scitex_sdk.files_below import exists_below, read_below, write_below

from ._approvals import Approvals, OnlyPeople, Version
from ._in_use import hide_from_git
from ._manuscript_lock import manuscript_lock
from ._workspace_files import WorkspaceFiles

_FOLDER = "runtime/.proposals"
_INDEX = f"{_FOLDER}/book.json"
_CLAIM = re.compile(r"\\(?:clewval|vclaim(?:\[[a-z]+\])?)\{([\w.:-]+)\}")
_NUMBER = re.compile(r"[+−-]?(?:\d*[.,])?\d+(?:[.,]\d+)*(?:\s*\\?%)?")


class StaleBase(ValueError):
    """The full manuscript or the accepted head changed during review."""


class MissingSource(ValueError):
    """A new number needs a verified claim instead of an unbound literal."""


def _hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _base(draft: str, head: str) -> str:
    return _hash(f"{draft}:{head}".encode())


def _read(data: bytes | None) -> dict:
    return json.loads(data) if data is not None else {"proposals": {}, "revisions": {}}


def _head(state: dict) -> str:
    return next(reversed(state["revisions"]), "")


def _replacement(text: str, before: str, after: str) -> str:
    start = text.find(before)
    if start < 0 or text.find(before, start + 1) >= 0:
        raise ValueError("Select text that occurs once in the section")
    return text.replace(before, after, 1)


def _with_sources(before: str, after: str, verify: Callable[[str], bool]) -> None:
    # Unchanged lines can carry numbers already in the draft. A changed line
    # must cite a source, even if it happens to reuse the same numeric value.
    changed = Counter(after.splitlines()) - Counter(before.splitlines())
    added = set()
    for line in changed:
        if _NUMBER.search(_CLAIM.sub("", line)):
            raise MissingSource(r"Use \clewval{claim-id} for changed results")
        added.update(_CLAIM.findall(line))
    for claim in added:
        if not verify(claim):
            raise MissingSource(f"Claim {claim} has no verified source")


class ProposalBook:
    """One ledger commit publishes the decision and its full manuscript snapshot.

    Accepted revisions are immutable. The open editor remains a working draft;
    publishing a revision never replaces a collaborator's open buffer. A proposal
    that is taken makes no revision: its words go into the draft itself.
    """

    def __init__(self, files: WorkspaceFiles):
        self.files = files
        self._paper = files.workspace
        self._manuscript = Approvals(files)

    def base_for(self, path: str, version: str) -> str | None:
        """Bind a proposal base to the section actually returned to the editor."""
        draft = self._manuscript.version()
        digest = draft.files.get(path)
        if digest is None or version != f"sha256:{digest}":
            return None
        return _base(draft.name, _head(self._state()))

    def status(self) -> dict:
        state = self._state()
        draft = self._manuscript.version()
        return {
            "base": _base(draft.name, _head(state)),
            "proposals": list(state["proposals"].values()),
            "revisions": [
                {"id": revision_id, "proposal": revision["proposal"]}
                for revision_id, revision in state["revisions"].items()
            ],
        }

    def propose(
        self, base, path, before, after, author, *, thread="", agent=False
    ) -> dict:
        if not all(isinstance(x, str) for x in (base, path, before, after, thread)):
            raise ValueError("A proposal needs a base, section, and both texts")
        if not before.strip() or before == after:
            raise ValueError("Select the original text and write a change")
        if len(before) > 24_000 or len(after) > 24_000 or len(thread) > 200:
            raise ValueError("The proposal must be a paragraph")
        if not path.endswith(".tex"):
            raise ValueError("Select an editable manuscript section")

        def submit(state):
            draft, files = self._source(state, base)
            if path not in files:
                raise ValueError("Select a section from this manuscript version")
            current = self._text(
                path, files[path], files[path] == draft.files.get(path)
            )
            _replacement(current, before, after)
            proposal = {
                "id": uuid4().hex,
                "base": base,
                "path": path,
                "before": before,
                "after": after,
                "author": author,
                "agent": agent,
                "thread": thread,
                "claims": sorted(set(_CLAIM.findall(after))),
                "state": "pending",
                "revision": "",
            }
            state["proposals"][proposal["id"]] = proposal
            return proposal

        return self._update(submit)

    def decide(
        self,
        proposal_id,
        decision,
        reviewer,
        *,
        agent=False,
        verify=lambda _claim: False,
    ) -> dict:
        if agent:
            raise OnlyPeople(reviewer)
        if decision not in ("accept", "take", "reopen", "reject"):
            raise ValueError("Choose accept, take, reopen or reject")

        def review(state):
            proposal = state["proposals"][proposal_id]
            if decision == "take":
                return self._take(proposal, reviewer, verify)
            if decision == "reopen":
                return self._reopen(proposal, reviewer)
            if proposal["state"] == decision:
                return proposal
            if proposal["state"] != "pending":
                raise StaleBase("This proposal already has a decision")

            revision = (
                self._accept(state, proposal, verify) if decision == "accept" else ""
            )
            proposal.update(state=decision, reviewer=reviewer, revision=revision)
            return proposal

        with manuscript_lock(self._paper):
            return self._update(review)

    def read_revision(self, revision: str, path: str) -> str:
        files = self._state()["revisions"][revision]["files"]
        if not path.endswith(".tex"):
            raise LookupError(path)
        return self._text(path, files[path], False)

    def _take(self, proposal, reviewer, verify) -> dict:
        """Say yes to one paragraph of the text as it is now, whatever changed elsewhere.

        The page of who said yes writes the words, as an edit of that person, so
        nobody's open text is written over. Only one person gets this yes: two
        would put the words in twice.
        """
        if proposal["state"] != "pending":
            raise StaleBase("This proposal already has a decision")
        text = self.files.read_bytes(proposal["path"], inside=self._paper).decode()
        if text.count(proposal["before"]) != 1:
            raise StaleBase("This paragraph changed after the proposal")
        patched = _replacement(text, proposal["before"], proposal["after"])
        _with_sources(text, patched, verify)
        proposal.update(state="accept", reviewer=reviewer, revision="", taken=True)
        return proposal

    def _reopen(self, proposal, reviewer) -> dict:
        """The words could not be written after all: the question stands again."""
        if not proposal.get("taken") or proposal["reviewer"] != reviewer:
            raise StaleBase("Only who took a proposal can open it again")
        proposal.update(state="pending", reviewer="", taken=False)
        return proposal

    def _accept(self, state, proposal, verify) -> str:
        draft, files = self._source(state, proposal["base"])
        path, before, after = (proposal[key] for key in ("path", "before", "after"))
        current = files[path]
        text = self._text(path, current, current == draft.files.get(path))
        patched = _replacement(text, before, after)
        _with_sources(text, patched, verify)
        for name, data in self._manuscript.sources():
            digest = _hash(data)
            if draft.files.get(name) != digest:
                raise StaleBase("The manuscript changed during review")
            if files.get(name) == digest:
                self._keep(data)
        files = {**files, path: self._keep(patched.encode())}
        if self._manuscript.version().name != draft.name:
            raise StaleBase("The manuscript changed during review")
        revision = uuid4().hex
        state["revisions"][revision] = {
            "draft": draft.files,
            "files": files,
            "proposal": proposal["id"],
        }
        return revision

    def _source(self, state, base) -> tuple[Version, dict[str, str]]:
        draft = self._manuscript.version()
        head = _head(state)
        if _base(draft.name, head) != base:
            raise StaleBase("Review the proposal against the current manuscript")
        accepted = state["revisions"].get(head)
        if accepted is None:
            return draft, draft.files

        # Keep accepted changes when another section of the draft moves.
        # An edit to the same file needs a person to reconcile the two texts.
        prior, approved = accepted["draft"], accepted["files"]
        files = {}
        for name in sorted(draft.files.keys() | prior.keys() | approved.keys()):
            current, before, revised = (
                draft.files.get(name),
                prior.get(name),
                approved.get(name),
            )
            if current != before and revised not in (before, current):
                raise StaleBase(f"Reconcile the draft and accepted revision of {name}")
            digest = revised if current == before else current
            if digest is not None:
                files[name] = digest
        return draft, files

    def _text(self, path, digest, from_draft) -> str:
        data = (
            self.files.read_bytes(path, inside=self._paper)
            if from_draft
            else read_below(self._paper, self._blob(digest))
        )
        if _hash(data) != digest:
            raise StaleBase("The section changed during review")
        return data.decode()

    def _blob(self, digest: str) -> str:
        if not re.fullmatch(r"[0-9a-f]{64}", digest):
            raise ValueError("Invalid revision reference")
        return f"{_FOLDER}/blobs/{digest}"

    def _keep(self, data: bytes) -> str:
        digest = _hash(data)
        path = self._blob(digest)
        if not exists_below(self._paper, path):
            write_below(self._paper, path, data, parents=True)
        return digest

    def _state(self) -> dict:
        try:
            return _read(read_below(self._paper, _INDEX))
        except FileNotFoundError:
            return _read(None)

    def _update(self, operation) -> dict:
        hide_from_git(self._paper, _FOLDER)
        result = {}

        def write(old):
            state = _read(old)
            result.update(operation(state))
            return json.dumps(state, ensure_ascii=False).encode()

        update_below(self._paper, _INDEX, write, parents=True)
        return result
