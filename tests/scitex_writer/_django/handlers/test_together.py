"""A live connection asks the host by the way every page asks: its own middleware.

Django's real ASGI handler, a small host of this file, real files.
"""

import asyncio
from functools import partial

import pytest

pytest.importorskip("django")

from django.core.handlers.asgi import ASGIHandler  # noqa: E402
from django.test import Client, override_settings  # noqa: E402
from django.urls import include, path  # noqa: E402
from scitex_sdk.ui import project_scope  # noqa: E402

from scitex_writer._django import live_editing, services  # noqa: E402
from scitex_writer._together._host import HostAway, ask  # noqa: E402
from scitex_writer._utils._together_files import WriterStore  # noqa: E402
from scitex_writer._utils._workspace_files import WorkspaceFiles  # noqa: E402

urlpatterns = [path("apps/writer/", include("scitex_writer._django.urls"))]
SECTION = "01_manuscript/contents/methods.tex"
signed_in = {"ada": "Ada", "bob": "Bob", "rita": "Rita"}


class Account:
    is_authenticated = True

    def __init__(self, name):
        self.pk = name

    def get_username(self):
        return self.pk

    def get_full_name(self):
        return signed_in[self.pk]

    class _default_manager:
        @staticmethod
        def get(pk):
            return Account(pk)


class Nobody:
    is_authenticated = False


class SignedIn:
    """The host's own middleware: a cookie of a person or the key of a program."""

    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        key = request.headers.get("Authorization", "").removeprefix("Bearer ")
        name = key or request.COOKIES.get("account")
        request.user = Account(name) if name in signed_in else Nobody()
        return self.get_response(request)


class Projects:
    def list_projects(self, request):
        return [project_scope.ProjectEntry("17", "Shared project")]

    def last_visited(self, request):
        return "17"

    def remember(self, request, project_id):
        raise AssertionError("a live connection chooses no project")


class Storage:
    broken = False

    def __init__(self, root):
        self.root = root

    def project_path(self, project_id, request):
        return self.root

    def can_write(self, project_id, request):
        if self.broken:
            raise OSError("the host does not know now")
        return request.user.pk in ("ada", "bob")


projects = Projects()


@pytest.fixture
def host(tmp_path):
    paper = tmp_path.resolve() / "project/.scitex/writer"
    (paper / "00_shared").mkdir(parents=True)
    (paper / SECTION).parent.mkdir(parents=True)
    (paper / SECTION).write_text("We measured sleep.")
    (paper / "notes.sh").write_text("echo")
    (tmp_path / "other.tex").write_text("Of somebody else.")
    (paper / "01_manuscript/contents/link.tex").symlink_to(tmp_path / "other.tex")
    services._project_cache.clear()
    storage = Storage(tmp_path / "project")
    with override_settings(
        SCITEX_APP_MODE="hub",
        ROOT_URLCONF=__name__,
        ALLOWED_HOSTS=["writer.example"],
        MIDDLEWARE=[__name__ + ".SignedIn"],
        SCITEX_PROJECT_PROVIDER=__name__ + ".projects",
        SCITEX_PROJECT_STORAGE=storage,
    ):
        storage.paper = paper
        yield storage
    services._project_cache.clear()


def handshake(
    account="ada", section=SECTION, origin="https://writer.example", project="17", **more
):
    """What the server is given when a page or a program opens the connection."""
    headers = {
        "host": "writer.example",
        "connection": "Upgrade",
        "upgrade": "websocket",
        "sec-websocket-key": "x",
        "cookie": f"account={account}",
        **({"origin": origin} if origin else {}),
        **more,
    }
    return {
        "type": "websocket",
        "path": "/apps/writer/api/together",
        "raw_path": b"/apps/writer/api/together",
        "query_string": f"project={project}&path={section}".encode(),
        "root_path": "",
        "scheme": "wss",
        "headers": [(k.encode(), v.encode()) for k, v in headers.items()],
        "client": ("127.0.0.1", 5000),
        "server": ("127.0.0.1", 80),
        "subprotocols": [],
    }


def answer(scope):
    return asyncio.run(ask(ASGIHandler(), scope))


@pytest.mark.parametrize(
    "wire", [b"", b"&writer_wire=1", b"&writer_wire=2&writer_wire=1"]
)
def test_an_incompatible_writer_gets_no_room_frames(host, wire):
    # Arrange
    pytest.importorskip("pycrdt")
    from asgiref.testing import ApplicationCommunicator

    scope = handshake()
    scope["query_string"] += wire

    async def connect():
        was_on = live_editing.is_on()
        try:
            line = ApplicationCommunicator(
                live_editing.with_live_editing(ASGIHandler()), scope
            )
            await line.send_input({"type": "websocket.connect"})
            accepted = await line.receive_output(timeout=3)
            next_message = await line.receive_output(timeout=3)
            await line.send_input({"type": "websocket.disconnect"})
            await line.wait(timeout=3)
            return accepted, next_message
        finally:
            live_editing._on = was_on

    # Act
    messages = asyncio.run(connect())

    # Assert
    assert messages == (
        {"type": "websocket.accept"},
        {"type": "websocket.close", "code": 4400},
    )


@pytest.mark.parametrize("account, may_write", [("ada", True), ("rita", False)])
def test_the_right_is_the_one_of_the_project(host, account, may_write):
    # Arrange
    scope = handshake(account)
    # Act
    place = answer(scope)
    # Assert
    assert place.rights.may_write is may_write


def test_the_name_is_the_one_of_the_account(host):
    # Arrange
    scope = handshake("rita")
    # Act
    place = answer(scope)
    # Assert
    assert place.rights.name == "Rita (rita)"


def test_the_account_goes_into_the_record_and_not_the_name(host):
    # Arrange
    scope = handshake("rita")
    # Act
    place = answer(scope)
    # Assert
    assert place.rights.account == "rita"


def test_the_file_is_the_one_of_this_paper(host):
    # Arrange
    scope = handshake()
    # Act
    place = answer(scope)
    # Assert
    assert place.store.key == host.paper / SECTION


def test_the_state_of_the_room_lies_where_no_git_and_no_export_looks(host):
    # Arrange
    scope = handshake()
    # Act
    answer(scope).store.keep(b"state")
    # Assert
    kept = [f.parent for f in host.paper.rglob("*.room")]
    assert kept == [host.paper / "runtime/.together"]


def test_a_program_with_a_key_comes_in_by_the_same_door_as_an_agent(host):
    # Arrange
    scope = handshake("", origin="", authorization="Bearer ada")
    # Act
    place = answer(scope)
    # Assert
    assert (place.rights.is_agent, place.rights.may_write) == (True, True)


@pytest.mark.parametrize(
    "who, may_write",
    [
        ({}, False),
        ({"account": "", "origin": "", "authorization": "Bearer ada"}, True),
    ],
    ids=["person", "agent"],
)
def test_into_a_kept_original_only_an_agent_writes(host, who, may_write):
    # Arrange
    (host.paper / "config.yaml").write_text("languages: {original: en, master: ai}")
    # Act
    place = answer(handshake(**who))
    # Assert
    assert place.rights.may_write is may_write


def test_a_person_is_no_agent(host):
    # Arrange
    scope = handshake()
    # Act
    place = answer(scope)
    # Assert
    assert place.rights.is_agent is False


@pytest.mark.parametrize(
    "asked",
    [
        {"account": "nobody"},
        {"project": "18"},
        {"origin": "https://elsewhere.example"},
        {"origin": "null"},
        {"section": "../../../other.tex"},
        {"section": "01_manuscript/contents/link.tex"},
        {"section": "01_manuscript/contents/none.tex"},
        {"section": "01_manuscript/contents"},
        {"section": "notes.sh"},
        {"section": ""},
    ],
    ids=lambda asked: " ".join(f"{k}={v or 'nothing'}" for k, v in asked.items()),
)
def test_no_place_for(host, asked):
    # Arrange
    scope = handshake(**asked)
    # Act
    place = answer(scope)
    # Assert
    assert place is None


def test_who_signs_out_has_no_place_at_the_next_question(host):
    # Arrange
    scope = handshake("rita")
    answer(scope)
    name = signed_in.pop("rita")
    # Act
    place = answer(scope)
    signed_in["rita"] = name
    # Assert
    assert place is None


def test_a_host_that_does_not_know_is_no_yes(host):
    # Arrange
    host.broken = True
    # Act
    ask = partial(answer, handshake())
    # Assert
    with pytest.raises(HostAway, match="503"):
        ask()


def test_an_ordinary_request_learns_nothing_here(host):
    # Arrange
    from django.test import Client

    client = Client(headers={"host": "writer.example"})
    client.cookies["account"] = "ada"
    # Act
    response = client.get("/apps/writer/api/together", {"path": SECTION, "project": "17"})
    # Assert
    assert response.status_code == 404


# ---- the text before another program removed words


def _kept(host, account="ada", name=None, section=SECTION):
    store = WriterStore(WorkspaceFiles(host.paper), SECTION)
    store.set_aside("前の文章。".encode())
    client = Client(HTTP_HOST="writer.example")
    client.cookies["account"] = account
    way = {"project": "17", "path": section, "name": name or store.newest_copy()}
    return client.get("/apps/writer/api/kept-text", way)


def test_who_may_write_can_read_what_was_removed(host):
    # Arrange
    account = "ada"
    # Act
    said = _kept(host, account)
    # Assert
    assert (said.content.decode(), said["Content-Type"]) == (
        "前の文章。",
        "text/plain; charset=utf-8",
    )


@pytest.mark.parametrize(
    "ask, code",
    [
        ({"account": "rita"}, 403),
        ({"name": "../../../../01_manuscript/contents/methods.tex"}, 404),
        ({"name": "1.tex"}, 404),
        ({"section": "../../../../other.tex"}, 403),
        ({"section": "01_manuscript/contents/link.tex"}, 403),
        ({"section": ""}, 404),
        ({"section": "01_manuscript"}, 404),
    ],
    ids=["reader", "another file", "no such copy", "outside", "link", "none", "folder"],
)
def test_nothing_else_can_be_read_there(host, ask, code):
    # Arrange
    way = ask
    # Act
    said = _kept(host, **way)
    # Assert
    assert said.status_code == code
