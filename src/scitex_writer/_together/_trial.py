"""A server for 127.0.0.1 only: ``python -m scitex_writer._together._trial PORT FILE PAGE`` (PAGE = the built page).

NOBODY SIGNS IN: a page says who it is. Never put it on a site. The rights stand in ``FILE.rights`` (JSON, name ->
"write", "read" or nothing), so that they can be changed while somebody writes; without that file everybody writes.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import parse_qs

import django
from django.conf import settings

try:
    from channels.routing import ProtocolTypeRouter, URLRouter
    from daphne.server import Server
except ImportError as missing:
    sys.exit(f'The trial server needs {missing.name}: pip install "scitex-writer[all]"')

PORT, FILE, PAGE = int(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3])
settings.configure(ALLOWED_HOSTS=["127.0.0.1"], ROOT_URLCONF=__name__, INSTALLED_APPS=["channels"], SECRET_KEY="trial")
django.setup()

from django.core.asgi import get_asgi_application  # noqa: E402
from django.http import FileResponse, HttpResponse  # noqa: E402
from django.urls import path  # noqa: E402

from ._host import Place  # noqa: E402
from ._rights import Rights  # noqa: E402
from ._socket import Rooms, serve  # noqa: E402
from ._store import PathStore  # noqa: E402

FILES = ("index.html", "page.js", "page.css")


async def ask(scope):
    name = parse_qs(scope["query_string"].decode()).get("name", ["?"])[0]
    try:
        said = json.loads(FILE.with_name(FILE.name + ".rights").read_text()).get(name)
    except FileNotFoundError:
        said = "write"
    return Place(PathStore(FILE), Rights(name, said == "write", name == "AI")) if said else None


def page(request, name="index.html"):
    if name not in FILES:
        return HttpResponse(status=404)
    return FileResponse((PAGE / name).open("rb"))


urlpatterns = [path("", page), path("<str:name>", page)]
application = ProtocolTypeRouter(
    {"http": get_asgi_application(), "websocket": URLRouter([path("write", serve(ask, Rooms()))])}
)

if __name__ == "__main__":
    Server(application=application, endpoints=[f"tcp:port={PORT}:interface=127.0.0.1"], signal_handlers=True).run()
