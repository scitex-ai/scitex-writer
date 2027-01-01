"""Who has approved this version of the paper: asked, said, and taken back."""

import json

from django.conf import settings
from django.http import JsonResponse
from django.utils.module_loading import import_string

from ..._utils._approvals import (
    Approvals,
    Broken,
    Changed,
    OnlyPeople,
    Unreadable,
)
from ..._utils._known_sums import KnownSums
from .._editing_now import account_of, is_program, name_of
from .._host_boundary import for_who_works_on_it, works_on_it


#: Of all papers this server shows.
_SUMS = KnownSums()


def handle_approvals(request, project):
    """GET the version and who stands how; POST ``{version}`` approves; DELETE takes back.

    Who it is the server says, never the request. ``version`` is the one the
    person has read: when the paper is another one by now, nothing is approved
    and the answer names the files that changed. Who only reads the paper is
    not shown who stands how.
    """
    if not works_on_it(request):
        return for_who_works_on_it()
    approvals, account = Approvals(project.files, sums=_SUMS), account_of(request)
    try:
        if request.method == "POST":
            asked = json.loads(request.body)
            version = asked.get("version") if isinstance(asked, dict) else None
            if not isinstance(version, str):
                raise ValueError("Say which version")
            authors = _authors(request, project)
            if authors is not None and _key(account) not in {a["key"] for a in authors}:
                said = {"error": "Only an author approves", "code": "not_an_author"}
                return JsonResponse(said, status=403)
            approvals.approve(_key(account), version, is_program(request))
        elif request.method == "DELETE":
            if is_program(request):
                raise OnlyPeople(account)
            approvals.take_back(_key(account))
        return JsonResponse(_said(request, project, approvals, account))
    except Changed as error:
        said = {"error": str(error), "code": "changed", "changed": error.paths}
        return JsonResponse(said, status=409)
    except Unreadable as error:
        said = {"error": str(error), "code": "unreadable", "path": error.path}
        return JsonResponse(said, status=409)
    except OnlyPeople:
        said = {"error": "Only a person approves", "code": "only_a_person"}
        return JsonResponse(said, status=403)
    except LookupError:
        said = {"error": "There is no approval of yours", "code": "none"}
        return JsonResponse(said, status=404)
    except Broken as error:
        return JsonResponse({"error": str(error), "code": "broken"}, status=500)
    except (ValueError, RecursionError) as error:
        return JsonResponse({"error": str(error)}, status=400)


def _key(account: str) -> str:
    """A co-author without an account has a seat, and a key ``seat:...``."""
    return f"account:{account}"


def _authors(request, project):
    """``[{"key", "name"}]`` of all who must approve, from the host.

    ``None``: this host does not know them. Then nobody says "all approved".
    """
    ask = getattr(settings, "SCITEX_WRITER_AUTHORS_OF_PAPER", None)
    return import_string(ask)(request, project) if ask else None


def _all(names, standing) -> bool:
    """A paper without authors is approved by nobody."""
    return bool(names) and all(w in standing and standing[w].approved for w in names)


def _said(request, project, approvals: Approvals, account: str) -> dict:
    now, authors = approvals.version(), _authors(request, project)
    standing = approvals.standing(now)
    names = {author["key"]: author["name"] for author in authors or ()}
    people = []
    for who in [*names, *(who for who in standing if who not in names)]:
        said = standing.get(who)
        people.append(
            {
                "name": names.get(who) or name_of(request, who.partition(":")[2]),
                "me": who == _key(account),
                "author": who in names if authors is not None else None,
                "approved": bool(said and said.approved),
                "at": said.at if said else None,
                "changed": list(said.changed) if said else [],
            }
        )
    return {
        "version": now.name,
        "people": people,
        "all": None if authors is None else _all(names, standing),
    }


# EOF
