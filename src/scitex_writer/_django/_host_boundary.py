"""Leaf-owned authorization and session CSRF for standalone and plugin routes."""

from copy import copy
from functools import wraps
from urllib.parse import urlencode

from django.conf import settings
from django.http import HttpResponse, HttpResponseRedirect, JsonResponse
from django.shortcuts import resolve_url
from django.template.loader import render_to_string
from django.utils.translation import get_language
from django.views.decorators.csrf import csrf_protect
from scitex_sdk import host

from scitex_writer._compile._slot_queue import compiling_for

CAPABILITY_UNAVAILABLE = "Project capability is unavailable"

#: What somebody reads whose link does not open: what to do, and whom to ask.
_REFUSAL_WORDS = {
    "en": {
        "title": "Writer cannot open this paper",
        "invited": "Were you invited to it? Check that you are signed in with the "
        "account the invitation was sent to. If it still does not open, ask the "
        "person who invited you.",
        "ours": "This is not your fault. Please try again in a few minutes.",
        "again": "Try again",
        "home": "Home",
    },
    "ja": {
        "title": "この論文を開けません",
        "invited": "招待された方は、招待が届いたアカウントでサインインしているか確かめてください。"
        "それでも開けないときは、招待した人に聞いてください。",
        "ours": "あなたのせいではありません。数分後にもう一度お試しください。",
        "again": "もう一度開く",
        "home": "ホーム",
    },
}


def refusal_page(request, reason: str, status: int) -> HttpResponse:
    """A page navigation that cannot open the project gets a page, not JSON.

    The browser shows a response body as the whole page; a JSON body there
    reads as a crash (seen on a hub: ``{"error": "Writer workspace is not
    available"}`` on a project opened while it was still being created).
    API requests keep their JSON refusals.
    """
    language = "ja" if (get_language() or "").startswith("ja") else "en"
    words = _REFUSAL_WORDS[language]
    context = {
        "language": language,
        "words": words,
        "help": words["ours" if status >= 500 else "invited"],
        "reason": reason,
        "status": status,
    }
    html = render_to_string("writer/unavailable.html", context, request=request)
    response = HttpResponse(html, status=status)
    response["Cache-Control"] = "no-store"
    return response


def wants_page(request) -> bool:
    """True unless the client said it cannot take HTML (an API client).

    A browser navigation accepts text/html; a client that sends only
    ``Accept: application/json`` asked for JSON and keeps the JSON refusal,
    even on a page route. No Accept header means */*, which is a page.
    """
    return request.accepts("text/html")


def standalone() -> bool:
    # A host that forgets to declare its mode must never expose local paths.
    mode = getattr(settings, "SCITEX_APP_MODE", "hub")
    if mode not in ("hub", "standalone"):
        raise host.CapabilityUnavailable("Host mode is invalid")
    return mode == "standalone"


def works_on_it(request) -> bool:
    """Whether the person writes this paper with others, or only reads it.

    The right to write is the one sign of it: a public project lets everybody
    who is signed in comment, so ``role`` does not say who belongs to it.
    """
    access = getattr(request, "writer_project_access", None)
    return standalone() or getattr(access, "can_write", None) is True


#: The page words this refusal itself: the person is signed in, and may not write.
ONLY_READS = "only_reads"


def for_who_works_on_it() -> JsonResponse:
    said = {"error": "Only for who works on this paper", "code": ONLY_READS}
    return JsonResponse(said, status=403)


def _project_access(request, *, write: bool, remember: bool):
    """The host's answer; a refused write names itself, unlike a refused path."""
    try:
        return host.project_access(request, write=write, remember=remember)
    except host.AccessError as exc:
        if write and exc.status == 403:
            exc.code = ONLY_READS
        raise


def project_boundary(*, page=False, project_from_url=False, project_selector=None):
    """Authorize every request before loading cached state or invoking handlers.

    Host settings provide project identity, storage and permissions. HTTP
    working_dir values and process-global local defaults have no authority in
    plugin mode. CSRF also applies when included without host middleware.
    Page navigation remembers explicit selection; resource requests resolve
    their authorized project without replacing a newer navigation selection.
    """

    def decorate(view):
        @wraps(view)
        def authorized(request, *args, **kwargs):
            if not standalone():
                # Project resolution may remember an explicit selection. Keep
                # that side effect behind CSRF validation for unsafe requests.
                capability_request = request
                if project_selector is not None:
                    capability_request = project_selector(request, *args, **kwargs)
                if project_from_url:
                    # Numeric legacy URLs are an explicit selector, never an
                    # authorization grant or a fallback to the stored project.
                    project_id = str(kwargs["project_id"])
                    if any(
                        value != project_id for value in request.GET.getlist("project")
                    ):
                        raise host.AccessError(
                            "Project selector conflicts with URL", 400
                        )
                    capability_request = copy(request)
                    capability_request.GET = request.GET.copy()
                    capability_request.GET["project"] = project_id
                request.writer_project_access = _project_access(
                    capability_request,
                    write=request.method not in {"GET", "HEAD", "OPTIONS", "TRACE"},
                    remember=page,
                )
            # Whose compiles these are, in the queue of a server's compile places.
            user = getattr(request, "user", None)
            known = getattr(user, "is_authenticated", False)
            with compiling_for(user if known else None):
                return view(request, *args, **kwargs)

        protected = csrf_protect(authorized)

        @wraps(view)
        def guarded(request, *args, **kwargs):
            try:
                if not standalone() and not getattr(
                    getattr(request, "user", None), "is_authenticated", False
                ):
                    raise host.AccessError("Authentication required", 401)
                return protected(request, *args, **kwargs)
            except host.AccessError as exc:
                if page and exc.status == 401:
                    login_url = getattr(settings, "LOGIN_URL", "/accounts/login/")
                    target = resolve_url(login_url)
                    separator = "&" if "?" in target else "?"
                    return HttpResponseRedirect(
                        target
                        + separator
                        + urlencode({"next": request.get_full_path()})
                    )
                if page and wants_page(request):
                    return refusal_page(request, str(exc), exc.status)
                said = {"error": str(exc)}
                if getattr(exc, "code", None) == ONLY_READS:
                    said["code"] = ONLY_READS
                return JsonResponse(said, status=exc.status)
            except host.CapabilityUnavailable:
                if page and wants_page(request):
                    return refusal_page(request, CAPABILITY_UNAVAILABLE, 503)
                return JsonResponse({"error": CAPABILITY_UNAVAILABLE}, status=503)

        return guarded

    return decorate
