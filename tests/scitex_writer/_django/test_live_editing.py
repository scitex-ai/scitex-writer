"""What a site puts around its live connections, and asks before it stops."""

import asyncio

import pytest

pytest.importorskip("pycrdt")

from scitex_writer._django import live_editing  # noqa: E402
from scitex_writer._together import WIRE_REVISION  # noqa: E402
from scitex_writer._together._host import ANSWER, Place  # noqa: E402
from scitex_writer._together._rights import Rights  # noqa: E402
from scitex_writer._together._store import PathStore  # noqa: E402

LINE = {
    "type": "websocket",
    "path": "/apps/writer/api/together",
    "query_string": f"writer_wire={WIRE_REVISION}".encode(),
    "headers": [],
}


@pytest.fixture
def site(tmp_path):
    """The application of a site with one text, which Ada may write."""
    file = tmp_path / "methods.tex"
    file.write_text("We measured sleep.\n", encoding="utf-8")

    async def whole_application(scope, receive, send):
        scope[ANSWER]["place"] = Place(PathStore(file), Rights("Ada", True))
        await send({"type": "http.response.start", "status": 200, "headers": []})

    before = live_editing._on, live_editing._rooms
    yield live_editing.with_live_editing(whole_application)
    live_editing._on, live_editing._rooms = before


async def code_of_a_page(site, signal=None):
    """With which code the line of a page ends; before it the call of ``signal``, if any."""
    inbox, closed = asyncio.Queue(), asyncio.Event()
    codes = []
    inbox.put_nowait({"type": "websocket.connect"})

    async def send(message):
        if message["type"] == "websocket.close":
            codes.append(message["code"])
            inbox.put_nowait({"type": "websocket.disconnect", "code": message["code"]})
            closed.set()
        elif message["type"] == "websocket.send" and signal and not codes:
            codes.append(asyncio.ensure_future(signal()))

    line = asyncio.ensure_future(site(dict(LINE), inbox.get, send))
    await asyncio.wait_for(closed.wait(), 5)
    await line
    return codes


def test_a_site_saves_all_and_sends_the_pages_away_before_it_stops(site):
    # Arrange
    signal = live_editing.save_and_close_rooms

    async def scene():
        asked, code = await code_of_a_page(site, signal)
        return await asked, code

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([], 4503)


def test_after_the_signal_a_page_is_told_that_the_server_is_away(site):
    # Arrange
    async def scene():
        await live_editing.save_and_close_rooms()
        return await code_of_a_page(site)

    # Act
    codes = asyncio.run(scene())
    # Assert
    assert codes == [4503]


def test_a_second_application_forgets_no_room_of_the_first(site):
    # Arrange
    first = live_editing._rooms
    # Act
    live_editing.with_live_editing(site)
    # Assert
    assert live_editing._rooms is first


def test_a_process_without_the_rooms_does_not_say_that_all_is_saved():
    # Arrange
    signal = live_editing.save_and_close_rooms
    # Act
    with pytest.raises(live_editing.NoRoomsHere) as refused:
        asyncio.run(signal())
    # Assert
    assert "server process" in str(refused.value)
