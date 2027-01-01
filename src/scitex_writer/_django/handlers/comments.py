"""The comments beside the PDF, kept with the paper."""

import hashlib
import json
import os

from django.http import JsonResponse
from django.utils.cache import get_conditional_response

from ..._utils._comments import Broken, Comments, NotYours, TooMany
from .._editing_now import account_of, is_program, name_of
from .._host_boundary import for_who_works_on_it, works_on_it
from .compile import pdfs_made


def handle_comments(request, project):
    """GET all; POST a new one; PATCH ``{id, text|category|status|answer}``; DELETE ``{id}``.

    Who wrote it, and when, the server says. The words belong to their writer;
    whether something is done, everybody says who may write in the paper. Who
    only reads the paper is not shown them.
    """
    if not works_on_it(request):
        return for_who_works_on_it()
    comments, account = Comments(project.files), account_of(request)
    try:
        if request.method == "GET":
            return _all(request, comments.all(), account, _versions(project))
        asked = json.loads(request.body)
        if not isinstance(asked, dict):
            raise ValueError("Invalid JSON")
        if request.method == "POST":
            new = comments.add(asked, account, is_program(request))
            return JsonResponse(_said(request, new, account), status=201)
        number = str(asked.get("id", ""))
        if request.method == "DELETE":
            comments.remove(number, account)
            return JsonResponse({"id": number})
        changed = comments.edit(number, asked, account, is_program(request))
        return JsonResponse(_said(request, changed, account))
    except NotYours:
        said = {"error": "Only who wrote a comment changes it", "code": "not_yours"}
        return JsonResponse(said, status=403)
    except LookupError:
        said = {"error": "This comment was deleted", "code": "gone"}
        return JsonResponse(said, status=404)
    except TooMany as error:
        return JsonResponse({"error": str(error), "code": "full"}, status=409)
    except Broken as error:
        return JsonResponse({"error": str(error), "code": "broken"}, status=500)
    except (ValueError, RecursionError) as error:
        return JsonResponse({"error": str(error)}, status=400)


def _versions(project) -> dict[str, str]:
    """Another one after each compilation: a mark on an earlier PDF is known by it."""
    found = {}
    for name, path in pdfs_made(project).items():
        try:
            with project.files.open(path) as pdf:
                state = os.fstat(pdf.fileno())
        except FileNotFoundError:  # a compilation is just putting a new one there
            continue
        found[name] = f"{state.st_mtime_ns:x}-{state.st_size:x}"
    return found


def _all(request, found: list, account: str, pdfs: dict):
    """An open window asks again and again: it gets nothing while nothing is new."""
    said = [_said(request, one, account) for one in found]
    answer = JsonResponse({"comments": said, "pdfs": pdfs})
    answer["Cache-Control"] = "private, no-cache"
    answer["ETag"] = etag = f"\"{hashlib.sha256(answer.content).hexdigest()}\""
    return get_conditional_response(request, etag=etag, response=answer)


def _said(request, comment: dict, account: str) -> dict:
    """No account goes out: a name, and whether it is the reader's own."""
    said = _named(request, comment, account)
    answers = [_named(request, one, account) for one in comment.get("answers", [])]
    return {**said, "answers": answers}


def _named(request, words: dict, account: str) -> dict:
    said = {name: value for name, value in words.items() if name != "by"}
    by = words["by"]
    return {**said, "name": name_of(request, by), "me": by == account}
