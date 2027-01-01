"""May this live connection be here? Answered as for any other request."""

from urllib.parse import urlsplit

from django.http import HttpResponse, JsonResponse

from ..._together._host import ANSWER, Place
from ..._together._rights import Rights
from ..._utils._paper_languages import is_kept
from ..._utils._together_files import WriterStore
from ..._utils._workspace_files import AccessError
from .._editing_now import account_of, is_program, name_of_sender
from .._host_boundary import standalone


def handle_together(request, project):
    """Only for ``_together._host.ask``: an ordinary request learns nothing."""
    answer = getattr(request, "scope", {}).get(ANSWER)
    if answer is None:
        return JsonResponse({"error": "Not found"}, status=404)
    if not _from_our_page(request):
        return JsonResponse({"error": "Access denied"}, status=403)
    files = project.files
    path = request.GET.get("path", "")
    try:
        folder, name = files.place(path, files.workspace)
    except AccessError:
        return JsonResponse({"error": "Access denied"}, status=403)
    file = folder / name
    if file.suffix != ".tex" or not file.is_file():
        return JsonResponse({"error": "Not found"}, status=404)
    may_write = standalone() or request.writer_project_access.can_write is True
    if is_kept(files, path) and not is_program(request):
        may_write = False  # a person sees how an agent writes the original
    name = name_of_sender(request)
    rights = Rights(name, may_write, is_program(request), account_of(request))
    answer["place"] = Place(WriterStore(files, path), rights)
    return JsonResponse({"success": True})


def handle_kept_text(request, project):
    """GET what a section had before another program removed words from it.

    For who may write: it holds words that are no longer in the paper.
    """
    if not (standalone() or request.writer_project_access.can_write is True):
        return JsonResponse({"error": "Access denied"}, status=403)
    try:
        files, path = project.files, request.GET.get("path", "")
        if not path:
            return JsonResponse({"error": "Not found"}, status=404)
        files.place(path, files.workspace)  # refuses what leads out of the paper
        store = WriterStore(files, path)
        text = store.copy(request.GET.get("name", ""))
    except AccessError:
        return JsonResponse({"error": "Access denied"}, status=403)
    except (OSError, ValueError):
        return JsonResponse({"error": "Not found"}, status=404)
    answer = HttpResponse(text, content_type="text/plain; charset=utf-8")
    answer["X-Content-Type-Options"] = "nosniff"
    answer["Cache-Control"] = "no-store"
    return answer


def _from_our_page(request) -> bool:
    """A browser names the page that opens a connection; it must be of this site.

    The browser sends its cookies from any page, and no other check of the browser
    stands before a live connection. A program names no page and shows a key.
    """
    origin = request.headers.get("Origin")
    if origin is None:
        return is_program(request)
    return urlsplit(origin).netloc == request.get_host()
