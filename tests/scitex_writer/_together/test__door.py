"""Who comes into a room, who may write there, and how much."""

import asyncio
import json

import pytest

pycrdt = pytest.importorskip("pycrdt")

from scitex_writer._together._door import Door, Rights  # noqa: E402

from scitex_writer._together import _door  # noqa: E402
from scitex_writer._together._room import ROOM, Room  # noqa: E402
from scitex_writer._together._store import PathStore  # noqa: E402

START = "We measured sleep.\n"
MEMBER = Rights("Ada", may_write=True)
READER = Rights("Ben", may_write=False)


def cursor(number: int, count: int, name: str) -> bytes:
    """What a page sends when its cursor moves: the ``count``-th word of ``number``."""
    state = json.dumps({"user": {"name": name, "color": "#000000"}}).encode()
    head = b"".join(pycrdt.write_var_uint(n) for n in (1, number, count, len(state)))
    return pycrdt.create_awareness_message(head + state)


class Page:
    """A page as it really speaks: its own text and its own messages."""

    def __init__(self, room, rights):
        self.rights, self.asked, self.heard = rights, 0, []
        self.closed, self.now = None, 0.0
        self.doc = pycrdt.Doc()
        self.text = self.doc.get("text", type=pycrdt.Text)
        self.door = Door(
            room, self.heard.append, self.close, self.ask, lambda: self.now
        )

    async def ask(self):
        self.asked += 1
        if isinstance(self.rights, Exception):
            raise self.rights
        return self.rights

    async def close(self, code):
        self.closed = code

    async def join(self):
        await self.door.come()
        numbers = [m for m in self.heard if m[0] == ROOM]
        if numbers:
            await self.door.hear(numbers[-1])
            await self.door.hear(pycrdt.create_sync_message(self.doc))
            for message in list(self.heard):
                if message[0] == pycrdt.YMessageType.SYNC:
                    pycrdt.handle_sync_message(message[1:], self.doc)
        return self

    async def type(self, text):
        had = self.doc.get_state()
        self.text += text
        update = self.doc.get_update(had)
        await self.door.hear(pycrdt.create_update_message(update))

    async def lose(self, rights):
        """The host changes the rights, and time goes by."""
        self.rights, self.now = rights, self.now + _door.ASK_AGAIN_S + 1


@pytest.fixture
def file(tmp_path, share_before):
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")
    share_before(PathStore(file))
    yield file


def run(file, scene):
    """Play ``scene(room)`` in a loop of its own and give back what it returns."""

    async def play():
        return await scene(Room(PathStore(file)))

    return asyncio.run(play())


def names(room):
    states = room.people.states.values()
    return [state["user"]["name"] for state in states if state.get("user")]


def test_a_member_writes_into_the_room(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.type("More.")
        return str(room.text)

    # Act
    text = run(file, scene)
    # Assert
    assert text == START + "More."


def test_who_may_not_see_the_project_is_sent_away(file):
    # Arrange
    async def scene(room):
        return (await Page(room, None).join()).closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.NOT_ALLOWED


def test_who_may_not_see_the_project_hears_nothing(file):
    # Arrange
    async def scene(room):
        return (await Page(room, None).join()).heard

    # Act
    heard = run(file, scene)
    # Assert
    assert heard == []


def test_when_the_rights_cannot_be_asked_nobody_comes_in(file):
    # Arrange
    async def scene(room):
        return (await Page(room, RuntimeError("the host is away")).join()).heard

    # Act
    heard = run(file, scene)
    # Assert
    assert heard == []


def test_a_reader_sees_the_text(file):
    # Arrange
    async def scene(room):
        return str((await Page(room, READER).join()).text)

    # Act
    text = run(file, scene)
    # Assert
    assert text == START


def test_what_a_reader_sends_changes_nothing(file):
    # Arrange
    async def scene(room):
        page = await Page(room, READER).join()
        await page.type("I was never asked.")
        return str(room.text)

    # Act
    text = run(file, scene)
    # Assert
    assert text == START


def test_a_right_that_was_withdrawn_ends_the_writing(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.lose(READER)
        await page.type("Too late.")
        return str(room.text)

    # Act
    text = run(file, scene)
    # Assert
    assert text == START


def test_who_lost_the_project_is_sent_away_without_typing(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.lose(None)
        await page.door.look()
        return page.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.NOT_ALLOWED


def test_who_was_sent_away_hears_nothing_more(file):
    # Arrange
    async def scene(room):
        gone = await Page(room, MEMBER).join()
        other = await Page(room, MEMBER).join()
        await gone.lose(None)
        await gone.door.look()
        before = len(gone.heard)
        await other.type("Among us.")
        return len(gone.heard) - before

    # Act
    more = run(file, scene)
    # Assert
    assert more == 0


def test_the_rights_are_not_asked_for_each_letter(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        for letter in "abcdefgh":
            await page.type(letter)
        return page.asked

    # Act
    asked = run(file, scene)
    # Assert
    assert asked == 1


def test_the_name_at_a_cursor_is_that_of_the_account(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.door.hear(cursor(5, 1, "The editor in chief"))
        return names(room)

    # Act
    shown = run(file, scene)
    # Assert
    assert shown == ["Ada"]


def test_others_hear_the_name_of_the_account_too(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        other = await Page(room, READER).join()
        await page.door.hear(cursor(5, 1, "The editor in chief"))
        return b"".join(other.heard)

    # Act
    heard = run(file, scene)
    # Assert
    assert (b"Ada" in heard, b"editor in chief" in heard) == (True, False)


@pytest.mark.parametrize("is_agent", [True, False])
def test_the_server_says_whose_cursor_is_an_agents(file, is_agent):
    # Arrange
    async def scene(room):
        page = await Page(room, Rights("Ada", True, is_agent)).join()
        await page.door.hear(cursor(5, 1, "Ada"))
        return room.people.states[5]["user"]["agent"]

    # Act
    said = run(file, scene)
    # Assert
    assert said is is_agent


def test_nobody_moves_the_cursor_of_somebody_else(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        other = await Page(room, READER).join()
        await page.door.hear(cursor(5, 1, ""))
        await other.door.hear(cursor(5, 2, ""))  # the later word wins in Yjs
        return names(room)

    # Act
    shown = run(file, scene)
    # Assert
    assert shown == ["Ada"]


def back_again(room):
    """The line of a page broke, and it is back before the server noticed."""
    return Page(room, MEMBER).join(), Page(room, MEMBER).join()


def test_a_page_that_is_back_before_its_old_line_is_gone_may_stay(file):
    # Arrange
    async def scene(room):
        old, new = [await page for page in back_again(room)]
        await old.door.hear(cursor(5, 1, ""))
        await new.door.hear(cursor(5, 2, ""))
        return new.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code is None


def test_a_page_that_is_back_has_its_cursor_when_the_old_line_is_gone(file):
    # Arrange
    async def scene(room):
        old, new = [await page for page in back_again(room)]
        await old.door.hear(cursor(5, 1, ""))
        await old.door.leave()
        await new.door.hear(cursor(5, 3, ""))
        return names(room)

    # Act
    shown = run(file, scene)
    # Assert
    assert shown == ["Ada"]


def test_one_page_has_one_cursor(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        for number in range(5, 50):
            await page.door.hear(cursor(number, 1, ""))
        return names(room)

    # Act
    shown = run(file, scene)
    # Assert
    assert shown == ["Ada"]


@pytest.mark.parametrize("kind", [0, 1, 7, 100, 255])
def test_a_broken_message_harms_only_who_sent_it(file, kind):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        other = await Page(room, MEMBER).join()
        await page.door.hear(bytes([kind]) + b"\xff\xff\xff\xff\xff")
        await other.type("Still here.")
        return str(room.text)

    # Act
    text = run(file, scene)
    # Assert
    assert text == START + "Still here."


def test_a_message_that_is_too_large_sends_away(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.door.hear(bytes(_door.MESSAGE_BYTES + 1))
        return page.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.TOO_MUCH


def test_a_flood_of_messages_sends_away(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        for _ in range(_door.AT_ONCE + 1):
            await page.door.hear(cursor(5, 1, ""))
        return page.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.TOO_MUCH


def test_fast_typing_is_no_flood(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        for _ in range(_door.AT_ONCE * 2):
            page.now += 0.04
            await page.type("a")
        return page.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code is None


def test_a_full_room_takes_nobody_more(file):
    # Arrange
    async def scene(room):
        for _ in range(_door.IN_ONE_ROOM):
            await Page(room, MEMBER).join()
        return (await Page(room, MEMBER).join()).closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.FULL


def test_the_text_does_not_grow_without_end(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        for _ in range(_door.TEXT_BYTES // 1_000_000 + 2):
            await page.type("x" * 1_000_000)
        return len(str(room.text))

    # Act
    size = run(file, scene)
    # Assert
    assert size <= _door.TEXT_BYTES


def test_a_page_hears_whether_it_may_write(file):
    # Arrange
    async def scene(room):
        page = await Page(room, READER).join()
        return [json.loads(m[1:]) for m in page.heard if m[0] == _door.RIGHTS]

    # Act
    said = run(file, scene)
    # Assert
    assert said == [{"name": "Ben", "write": False}]


def test_a_page_hears_that_its_right_to_write_is_gone(file):
    # Arrange
    async def scene(room):
        page = await Page(room, MEMBER).join()
        await page.lose(READER)
        await page.door.look()
        return [json.loads(m[1:]) for m in page.heard if m[0] == _door.RIGHTS]

    # Act
    said = run(file, scene)
    # Assert
    assert [rights["write"] for rights in said] == [True, False]


def test_as_many_writers_as_there_are_colors_have_one_each(tmp_path):
    # Arrange: all with one name, which alone would give one color
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")
    numbers = range(5, 5 + len(_door.COLORS))

    async def scene():
        room = Room(PathStore(file))
        for number in numbers:
            page = await Page(room, Rights("Ada", True, False)).join()
            await page.door.hear(cursor(number, 1, "Ada"))
        return [room.people.states[n]["user"]["color"] for n in numbers]

    # Act
    colors = asyncio.run(scene())
    # Assert
    assert sorted(colors) == sorted(_door.COLORS)


def test_a_writer_keeps_the_color_when_the_cursor_moves(tmp_path):
    # Arrange
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")

    async def scene():
        room = Room(PathStore(file))
        page = await Page(room, Rights("Ada", True, False)).join()
        colors = []
        for count in (1, 2, 3):
            await page.door.hear(cursor(5, count, "Ada"))
            colors.append(room.people.states[5]["user"]["color"])
        return colors

    # Act
    colors = asyncio.run(scene())
    # Assert
    assert len(set(colors)) == 1


def test_an_agent_has_another_color_than_the_person_it_writes_for(tmp_path):
    # Arrange
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")

    async def scene():
        room = Room(PathStore(file))
        for number, is_agent in ((5, False), (6, True)):
            page = await Page(room, Rights("Ada", True, is_agent)).join()
            await page.door.hear(cursor(number, 1, "Ada"))
        return [room.people.states[n]["user"]["color"] for n in (5, 6)]

    # Act
    person, agent = asyncio.run(scene())
    # Assert
    assert person != agent


# ---- a cursor as it is passed on


AT_ITEM = {"type": None, "tname": "text", "item": {"client": 7, "clock": 2}, "assoc": 0}
AT_END = {"type": None, "tname": "text", "item": None, "assoc": -1}


@pytest.mark.parametrize(
    "sent, passed_on",
    [
        ({"anchor": AT_ITEM, "head": AT_END}, {"anchor": AT_ITEM, "head": AT_END}),
        (
            {"anchor": {"item": {"client": 7, "clock": 2}, "assoc": 0}, "head": AT_END},
            {"anchor": AT_ITEM, "head": AT_END},
        ),
        ({"anchor": {}, "head": {}}, None),
        ({"anchor": AT_ITEM}, None),
        ({"anchor": AT_ITEM, "head": {**AT_ITEM, "tname": "other", "item": None}}, None),
        ({"anchor": AT_ITEM, "head": {**AT_ITEM, "item": {"client": -1, "clock": 0}}}, None),
        ({"anchor": AT_ITEM, "head": {**AT_ITEM, "item": {"client": True, "clock": 0}}}, None),
        ({"anchor": AT_ITEM, "head": {**AT_ITEM, "assoc": "x"}}, None),
        ("text", None),
        (None, None),
    ],
)
def test_only_a_real_place_is_passed_on_as_a_cursor(sent, passed_on):
    # Arrange
    selection = sent
    # Act
    place = _door.place_of(selection)
    # Assert
    assert place == passed_on


def test_the_whole_text_is_not_sent_again_and_again(file):
    # Arrange
    async def scene(room):
        page = await Page(room, READER).join()
        for _ in range(_door.WHOLE_TEXTS + 1):
            await page.door.hear(pycrdt.create_sync_message(page.doc))
        return page.closed

    # Act
    code = run(file, scene)
    # Assert
    assert code == _door.TOO_MUCH


def test_a_message_the_page_may_send_fits_through_the_server_program():
    # Arrange
    most_that_daphne_takes = 1024 * 1024
    # Act
    ours = _door.MESSAGE_BYTES
    # Assert
    assert ours < most_that_daphne_takes


def test_who_comes_when_the_room_has_just_closed_is_told_to_come_again(tmp_path):
    # Arrange
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")

    async def scene():
        room = Room(PathStore(file))
        page = Page(room, MEMBER)
        room.close()
        await page.door.come()
        return page.closed

    # Act
    code = asyncio.run(scene())
    # Assert
    assert code == _door.HOST_AWAY
