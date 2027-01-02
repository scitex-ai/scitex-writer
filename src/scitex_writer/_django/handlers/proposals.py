"""Review proposed paragraphs in the context of one manuscript version."""

import json
from pathlib import Path

from django.http import JsonResponse
from scitex_sdk.file_versions import FileBusy, FileChanged
from scitex_sdk.host import AccessError, CapabilityUnavailable

from ..._utils._approvals import OnlyPeople, Unreadable
from ..._utils._in_use import InUse
from ..._utils._paper_languages import OriginalIsKept
from ..._utils._proposals import MissingSource, ProposalBook, StaleBase
from .._editing_now import is_program, name_of_sender, sent_holder
from .._host_boundary import for_who_works_on_it, works_on_it
from .._saving import refused_save, sent_version
from .claim import _project_store


def _response(data, status=200):
    return JsonResponse(
        data, status=status, headers={"Cache-Control": "private, no-store"}
    )


def _error(status, code, message):
    return _response({"code": code, "error": message}, status)


@_project_store
def handle_proposals(request, project):
    if not works_on_it(request):
        return for_who_works_on_it()
    book = ProposalBook(project.files)
    try:
        if request.method == "GET":
            revision = request.GET.get("revision")
            if revision:
                path = request.GET.get("path", "")
                return _response({"text": book.read_revision(revision, path)})
            return _response({**book.status(), "may_review": not is_program(request)})

        body = json.loads(request.body)
        if not isinstance(body, dict):
            raise ValueError("Send a proposal or a decision")
        author = name_of_sender(request)
        if request.method == "POST":
            return _response(
                book.propose(
                    body.get("base"),
                    body.get("path"),
                    body.get("before"),
                    body.get("after"),
                    author,
                    thread=body.get("thread", ""),
                    agent=is_program(request),
                ),
                201,
            )

        proposal_id = body.get("id")
        if not isinstance(proposal_id, str):
            raise ValueError("Choose a proposal")
        return _response(
            book.decide(
                proposal_id,
                body.get("decision"),
                author,
                agent=is_program(request),
                holder=sent_holder(body),
                expected=sent_version(body) if "version" in body else None,
                verify=lambda claim: _verified(project, claim),
            )
        )
    except (StaleBase, Unreadable) as error:
        return _error(409, "stale_base", str(error))
    except MissingSource as error:
        return _error(422, "missing_source", str(error))
    except OnlyPeople:
        return _error(403, "only_a_person", "Only a person can decide")
    except LookupError:
        return _error(404, "not_found", "Proposal, revision or section not found")
    except (ValueError, RecursionError) as error:
        return _error(400, "invalid_proposal", str(error))
    except (FileChanged, InUse, OriginalIsKept) as error:
        return refused_save(error, request)
    except (OSError, FileBusy, CapabilityUnavailable):
        return _error(503, "unavailable", "Could not read or save the proposal")
    except AccessError:
        return _error(403, "file_not_allowed", "This section cannot be edited")


def _verified(project, claim_id):
    from ..._mcp.handlers._claim_clew import (
        ClaimsStoreUnavailableError,
        ClewUnavailableError,
        _clew_root,
        _clew_store,
    )
    from ..._mcp.handlers._claim_store import load_store_claims

    paper = Path(project.project_dir)
    try:
        if claim_id not in load_store_claims(paper):
            return False
        with _clew_store() as clew:
            check = clew.verify_claim(claim_id, project_root=_clew_root(clew, paper))
    except (ClaimsStoreUnavailableError, ClewUnavailableError):
        return False
    return bool(check.get("source_verified") and check.get("chain_verified"))
