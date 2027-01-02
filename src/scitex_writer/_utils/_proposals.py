"""Review paragraph changes against one version of the whole manuscript."""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from collections.abc import Callable
from uuid import uuid4

from scitex_sdk.file_versions import file_version, update_below
from scitex_sdk.files_below import exists_below, read_below, write_below
from scitex_sdk.host import AccessError

from ._approvals import Approvals, OnlyPeople, Version
from ._history import remember
from ._in_use import hide_from_git
from ._manuscript_lock import manuscript_lock
from ._paper_languages import refuse_a_person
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
    publishing a revision never replaces a collaborator's open buffer. Applying
    a proposal changes the draft itself and records the decision after the save.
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
        if state.get("draft_writes"):
            with manuscript_lock(self._paper):
                self.recover_draft_writes()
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
        holder=None,
        expected=None,
        verify=lambda _claim: False,
    ) -> dict:
        if agent:
            raise OnlyPeople(reviewer)
        if decision in ("take", "reopen"):
            raise StaleBase("Reload the editor before applying a proposal")
        if decision not in ("accept", "apply", "reject"):
            raise ValueError("Choose accept, apply or reject")

        def review(state):
            proposal = state["proposals"][proposal_id]
            if proposal["state"] == decision:
                return proposal
            if proposal["state"] != "pending":
                raise StaleBase("This proposal already has a decision")

            revision = (
                self._accept(state, proposal, verify) if decision == "accept" else ""
            )
            state.get("draft_writes", {}).pop(proposal_id, None)
            proposal.update(state=decision, reviewer=reviewer, revision=revision)
            return proposal

        with manuscript_lock(self._paper):
            self.recover_draft_writes()
            if decision == "apply":
                return self._apply(proposal_id, reviewer, holder, expected, verify)
            return self._update(review)

    def read_revision(self, revision: str, path: str) -> str:
        files = self._state()["revisions"][revision]["files"]
        if not path.endswith(".tex"):
            raise LookupError(path)
        return self._text(path, files[path], False)

    def _apply(self, proposal_id, reviewer, holder, expected, verify) -> dict:
        """Safely apply one change to the current draft, even if a reply is lost."""
        state = self._state()
        proposal = state["proposals"][proposal_id]
        if proposal.get("applied_to_draft") and proposal["reviewer"] == reviewer:
            return proposal
        if proposal["state"] != "pending":
            raise StaleBase("This proposal already has a decision")
        path = proposal["path"]
        refuse_a_person(self.files, path)
        self.files.refuse_if_held(path, holder)
        original = self.files.read_bytes(path, inside=self._paper)
        version = file_version(original)
        if expected is not None and version != expected:
            raise StaleBase("The section changed after it was opened")
        previous = state.get("draft_writes", {}).get(proposal_id)
        if previous and previous["before"] != version:
            raise StaleBase(
                "The draft changed during an earlier attempt; review it again"
            )
        text = original.decode()
        before = proposal["before"]
        start = text.find(before)
        if start < 0 or text.find(before, start + 1) >= 0:
            raise StaleBase("This paragraph changed after the proposal")
        patched = _replacement(text, before, proposal["after"])
        _with_sources(text, patched, verify)
        data = patched.encode()
        intent = {
            "before": version,
            "after": file_version(data),
            "reviewer": reviewer,
        }

        def prepare(state):
            state.setdefault("draft_writes", {})[proposal_id] = intent
            return {}

        self._update(prepare)
        self.files.save(
            path,
            data,
            expected=version,
            inside=self._paper,
            holder=holder,
            written=remember(self.files, path, [(reviewer, False)]),
        )
        return self._finish_draft_write(proposal_id, intent)

    def recover_draft_writes(self, target=None) -> None:
        """With the manuscript lock held, finish decisions whose bytes reached disk."""
        state = self._state()
        for proposal_id, intent in state.get("draft_writes", {}).items():
            path = state["proposals"][proposal_id]["path"]
            try:
                if target is not None:
                    folder, below = self.files.place(path, self._paper)
                    if folder / below != target:
                        continue
                current = self.files.read_bytes(path, inside=self._paper)
            except (FileNotFoundError, AccessError):
                continue
            if file_version(current) == intent["after"]:
                self._finish_draft_write(proposal_id, intent)

    def _finish_draft_write(self, proposal_id, intent) -> dict:
        def finish(state):
            proposal = state["proposals"][proposal_id]
            proposal.update(
                state="accept",
                reviewer=intent["reviewer"],
                revision="",
                applied_to_draft=True,
            )
            del state["draft_writes"][proposal_id]
            return proposal

        return self._update(finish)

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
