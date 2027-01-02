"""One connection from the first message of the server to the last."""

import asyncio
import json
import time
from pathlib import Path

import pytest

pycrdt = pytest.importorskip("pycrdt")

from scitex_writer._together import _door, _socket  # noqa: E402
from scitex_writer._together._host import Place  # noqa: E402
from scitex_writer._together._rights import Rights  # noqa: E402
from scitex_writer._together._room import LAST, PART, ROOM  # noqa: E402
from scitex_writer._together._store import PathStore  # noqa: E402

START = "We measured sleep.\n"
#: daphne sends no longer message, and says so only in its own log.
DAPHNE_BYTES = 1024 * 1024


class Browser:
    """The other end of the line, as a server program (daphne) stands before us."""

    def __init__(self, serve, scope=None):
        self.inbox, self.said, self.code = asyncio.Queue(), [], None
        self.begun = b""
        self.doc = pycrdt.Doc()
        self.text = self.doc.get("text", type=pycrdt.Text)
        self.inbox.put_nowait({"type": "websocket.connect"})
        self.task = asyncio.ensure_future(serve(scope or {}, self.inbox.get, self.hear))

    async def hear(self, message):
        self.said.append(message["type"])
        if message["type"] == "websocket.close":
            self.code = message["code"]
            self.inbox.put_nowait({"type": "websocket.disconnect", "code": self.code})
        elif message["type"] == "websocket.send":
            if len(message["bytes"]) <= DAPHNE_BYTES:
                self.take(message["bytes"])

    def say(self, message):
        self.inbox.put_nowait({"type": "websocket.receive", "bytes": message})

    def take(self, message):
        if message[0] == PART:
            self.begun += message[2:]
            if message[1] != LAST:
                return
            message, self.begun = self.begun, b""
        if message[0] == ROOM:
            self.say(message)
            self.say(pycrdt.create_sync_message(self.doc))
        elif message[0] == pycrdt.YMessageType.SYNC:
            answer = pycrdt.handle_sync_message(message[1:], self.doc)
            if answer:
                self.say(answer)

    def type(self, text):
        had = self.doc.get_state()
        self.text += text
        self.say(pycrdt.create_update_message(self.doc.get_update(had)))

    async def go(self):
        self.inbox.put_nowait({"type": "websocket.disconnect", "code": 1001})
        await self.task


async def until(true, seconds=3):
    for _ in range(int(seconds / 0.02)):
        if true():
            return True
        await asyncio.sleep(0.02)
    return False


class Paper:
    """The host's answer, which a test changes while somebody writes."""

    def __init__(self, folder: Path):
        self.file = folder / "methods.tex"
        self.file.write_text(START, encoding="utf-8")
        self.keep = folder / "runtime" / "methods.room"
        self.answer, self.store = Rights("Ada", True), PathStore
        self.rooms = _socket.Rooms(stay=0.1)
        self.serve = _socket.serve(self.ask, self.rooms)

    async def ask(self, scope):
        if isinstance(self.answer, Exception):
            raise self.answer
        return self.answer and Place(self.store(self.file, self.keep), self.answer)


@pytest.fixture
def paper(tmp_path, share_before):
    paper = Paper(tmp_path)
    share_before(PathStore(paper.file, paper.keep))
    yield paper


def test_what_one_writes_the_other_has(paper):
    # Arrange
    async def scene():
        ada, bob = Browser(paper.serve), Browser(paper.serve)
        await until(lambda: str(ada.text) == str(bob.text) == START)
        ada.type("More.")
        await until(lambda: str(bob.text) == START + "More.")
        return str(bob.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == START + "More."


def test_a_text_longer_than_a_message_may_be_reaches_the_page(paper):
    # Arrange
    long = START * (2 * DAPHNE_BYTES // len(START))
    paper.file.write_text(long, encoding="utf-8")

    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: len(str(ada.text)) >= len(long))
        return str(ada.text)

    # Act
    text = asyncio.run(scene())
    # Assert: not the texts themselves, which a red test would print
    assert (len(text), text == long) == (len(long), True)


def test_a_page_from_before_there_were_pieces_does_not_take_one_for_the_text():
    # Arrange: it reads the second number as the kind of a sync message
    known = {int(kind) for kind in pycrdt.YSyncMessageType}
    # Act
    pieces = _socket.in_pieces(bytes(DAPHNE_BYTES + 1))
    # Assert
    assert len(pieces) > 1 and known.isdisjoint(piece[1] for piece in pieces)


def test_what_a_page_from_before_got_whole_it_still_gets_whole():
    # Arrange: it refuses pieces, and would go on without the words in them
    longest = bytes(_door.MESSAGE_BYTES)
    # Act
    pieces = _socket.in_pieces(longest)
    # Assert
    assert pieces == [longest]


def test_who_has_no_place_gets_no_word_of_the_text(paper):
    # Arrange
    paper.answer = None

    async def scene():
        page = Browser(paper.serve)
        await page.task
        return page

    # Act
    page = asyncio.run(scene())
    # Assert
    assert (page.said, page.code) == (["websocket.accept", "websocket.close"], 4403)


@pytest.mark.parametrize("line_end", [b"\r\n", b"\r"])
def test_a_text_with_other_line_ends_is_not_shared_yet(paper, line_end):
    # Arrange: the pages count places in a text whose line ends are one letter
    paper.file.write_bytes(b"One." + line_end + b"Two.\n")
    before = paper.file.read_bytes()

    async def scene():
        page = Browser(paper.serve)
        await until(lambda: page.code)
        code = page.code
        await page.go()
        return code

    # Act
    code = asyncio.run(scene())
    # Assert
    assert (code, paper.file.read_bytes(), paper.rooms.open) == (4415, before, {})


def test_a_host_without_an_answer_is_not_a_no_for_ever(paper):
    # Arrange
    paper.answer = OSError("away")

    async def scene():
        page = Browser(paper.serve)
        await page.task
        return page.code

    # Act
    code = asyncio.run(scene())
    # Assert
    assert code == 4503


def test_the_paper_is_another_one_at_the_next_question(paper, tmp_path):
    # Arrange: the same address, but the project behind it was exchanged
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        paper.file = tmp_path / "another.tex"
        await page.task
        return page.code

    paper.rooms.look_every = 0.1
    # Act
    code = asyncio.run(scene())
    # Assert
    assert code == 4403


def test_the_room_is_closed_after_the_last_page(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        await page.go()
        return await until(lambda: not paper.rooms.open)

    # Act
    closed = asyncio.run(scene())
    # Assert
    assert closed


def test_a_closed_room_has_saved_the_last_letter(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        page.type("End.")
        await page.go()
        await until(lambda: not paper.rooms.open)

    # Act
    asyncio.run(scene())
    # Assert
    assert paper.file.read_text(encoding="utf-8") == START + "End."


def test_who_comes_back_soon_finds_the_same_room(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        [before] = paper.rooms.open.values()
        await page.go()
        again = Browser(paper.serve)
        await until(lambda: str(again.text) == START)
        await asyncio.sleep(0.3)
        [after] = paper.rooms.open.values()
        return after is before

    # Act
    same = asyncio.run(scene())
    # Assert
    assert same


def test_nothing_lies_beside_the_section(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        page.type("End.")
        await asyncio.sleep(0.8)

    # Act
    asyncio.run(scene())
    # Assert
    assert [f.name for f in paper.file.parent.iterdir() if f.is_file()] == [
        "methods.tex"
    ]


def test_when_the_file_is_taken_away_the_page_is_told(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        paper.file.unlink()
        await until(lambda: page.code is not None)
        return page.code

    # Act
    code = asyncio.run(scene())
    # Assert
    assert code == 4503


def test_a_page_that_takes_nothing_is_sent_away(paper):
    # Arrange: its line is up, but nothing goes through
    async def scene():
        stuck, ada = Browser(paper.serve), Browser(paper.serve)
        await until(lambda: str(stuck.text) == str(ada.text) == START)
        blocked = asyncio.Event()
        hear = stuck.hear

        async def nothing(message):
            if message["type"] == "websocket.send":
                await blocked.wait()
            await hear(message)

        for connection in list(paper.rooms.connections):
            if connection.send.__self__ is stuck:
                connection.send = nothing
        for _ in range(5):
            ada.type("x" * 1000)
        await until(lambda: stuck.code is not None)
        return stuck.code

    # Act
    _socket.WAITING_BYTES, before = 2000, _socket.WAITING_BYTES
    code = asyncio.run(scene())
    _socket.WAITING_BYTES = before
    # Assert
    assert code == 4413


# ---- who wrote


def notes(paper):
    lines = paper.keep.with_name("methods.room.edits").read_text(encoding="utf-8")
    return [json.loads(line) for line in lines.splitlines()]


def written(paper, *texts):
    """One page writes ``texts``, each saved before the next; the record of it."""

    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        record = paper.keep.with_name("methods.room.edits")
        for number, text in enumerate(texts, 1):
            page.type(text)
            await until(lambda: paper.file.read_text().endswith(text))
            await until(lambda: record.exists() and len(notes(paper)) == number)
        await page.go()

    asyncio.run(scene())
    return notes(paper)


@pytest.mark.parametrize("is_agent", [True, False])
def test_the_record_says_whose_letters_were_saved(paper, is_agent):
    # Arrange
    paper.answer = Rights("Ada", True, is_agent, account="17")
    # Act
    [note] = written(paper, "More.")
    # Assert
    assert note["by"] == [{"account": "17", "agent": is_agent}]


def test_the_record_holds_no_name_and_no_text(paper):
    # Arrange
    paper.answer = Rights("Ada", True, account="17")
    # Act
    record = json.dumps(written(paper, "Secret."))
    # Assert
    assert ("Ada" in record, "Secret" in record) == (False, False)


def test_each_save_has_its_line_with_how_much_changed(paper):
    # Arrange
    texts = ("One.", "Three.")
    # Act
    record = written(paper, *texts)
    # Assert
    assert [(note["added"], note["removed"]) for note in record] == [(4, 0), (6, 0)]


def test_what_came_from_outside_is_in_the_record_without_a_name(paper):
    # Arrange
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        paper.file.write_text("We measured sleep.\nOutside.\n")
        await until(lambda: "Outside" in str(page.text))
        await until(paper.keep.with_name("methods.room.edits").exists)
        await page.go()

    # Act
    asyncio.run(scene())
    # Assert
    assert [note["by"] for note in notes(paper)] == [[]]


class SlowToKeep(PathStore):
    def keep(self, state):
        time.sleep(0.4)
        super().keep(state)


def test_a_room_used_again_after_it_lost_its_file_looks_at_it_again(paper):
    # Arrange
    place = Place(SlowToKeep(paper.file, paper.keep), paper.answer)
    aside = paper.file.with_name("aside")

    async def scene():
        room = paper.rooms.of(place)
        paper.file.rename(aside)
        await until(lambda: paper.rooms._looking[paper.file].done())
        aside.rename(paper.file)
        same = paper.rooms.of(place) is room
        await until(lambda: not room._busy)  # the last save would see it too
        paper.file.write_text(START + "Outside.")
        await until(lambda: str(room.text) == START + "Outside.")
        return same, str(room.text)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (True, START + "Outside.")


# ---- closing while a file is slow


class Slow(PathStore):
    def change(self, change):
        time.sleep(0.4)
        return super().change(change)


@pytest.mark.parametrize("comes_back_after", [None, 0.25])
def test_a_room_that_closes_during_a_slow_save_doubles_nothing(paper, comes_back_after):
    # Arrange
    paper.store = Slow
    paper.rooms = _socket.Rooms(stay=0.05)
    paper.serve = _socket.serve(paper.ask, paper.rooms)

    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        ada.type("More.")
        await asyncio.sleep(0.6)  # the save has begun, and is not over
        await ada.go()
        if comes_back_after:
            await asyncio.sleep(comes_back_after)
            bob = Browser(paper.serve)
            await until(lambda: "More." in str(bob.text))
            bob.type("And Bob.")
            await until(lambda: "Bob" in paper.file.read_text())
            await bob.go()
        await until(lambda: not paper.rooms.open)
        return paper.file.read_text(), len(paper.rooms.open)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (START + "More." + ("And Bob." if comes_back_after else ""), 0)


# ---- the server is about to stop


def server(paper, **asked):
    """A server process that starts anew on the same paper."""
    paper.rooms = _socket.Rooms(**asked)
    paper.serve = _socket.serve(paper.ask, paper.rooms)


def test_a_stop_in_the_middle_of_writing_loses_and_doubles_nothing(paper):
    # Arrange
    words = [f"w{n} " for n in range(60)]

    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        for n, word in enumerate(words):
            ada.type(word)
            if n == 20:
                stop = asyncio.ensure_future(paper.rooms.save_and_close())
            await asyncio.sleep(0.005)
        unsaved = await stop
        before = paper.file.read_text()
        server(paper)
        back = Browser(paper.serve)
        back.doc, back.text = ada.doc, ada.text  # the page has kept its letters
        await until(lambda: paper.file.read_text() == str(ada.text))
        return unsaved, ada.code, "w19 " in before, paper.file.read_text()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([], _door.HOST_AWAY, True, START + "".join(words))


def test_a_stop_waits_for_the_save_that_is_under_way(paper):
    # Arrange
    paper.store = Slow

    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        ada.type("More.")
        await asyncio.sleep(0.6)  # the save has begun, and is not over
        ada.type("And more.")
        await asyncio.sleep(0.05)
        unsaved = await paper.rooms.save_and_close()
        return unsaved, paper.file.read_text(), len(paper.rooms.open)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([], START + "More.And more.", 0)


class Refused(PathStore):
    def change(self, change):
        raise PermissionError("this file may not be written")


def test_a_stop_names_the_room_that_could_not_be_saved_and_saves_the_others(paper):
    # Arrange
    other = paper.file.with_name("results.tex")
    other.write_text(START, encoding="utf-8")

    async def ask(scope):
        if scope.get("other"):
            return Place(
                PathStore(other, other.with_name("results.room")), paper.answer
            )
        return Place(Refused(paper.file, paper.keep), paper.answer)

    serve = _socket.serve(ask, paper.rooms)

    async def scene():
        ada, bob = Browser(serve), Browser(serve, {"other": True})
        await until(lambda: str(ada.text) == str(bob.text) == START)
        ada.type("Ada.")
        bob.type("Bob.")
        received = await until(
            lambda: (
                str(paper.rooms.open[paper.file].text) == START + "Ada."
                and str(paper.rooms.open[other].text) == START + "Bob."
            )
        )
        unsaved = await paper.rooms.save_and_close(within=0.5)
        return received, unsaved, other.read_text(), list(paper.rooms.open)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (True, [(paper.file, True)], START + "Bob.", [paper.file])


class Hangs(PathStore):
    hangs = False

    def keep(self, state):
        if self.hangs:
            time.sleep(1)
        super().keep(state)


def test_a_stop_ends_in_time_and_says_when_letters_are_kept_nowhere(paper, request):
    # Arrange
    paper.store = Hangs
    request.addfinalizer(lambda: setattr(Hangs, "hangs", False))

    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        Hangs.hangs = True
        ada.type("More.")
        await asyncio.sleep(0.05)
        began = time.monotonic()
        unsaved = await paper.rooms.save_and_close(within=0.3)
        return unsaved, time.monotonic() - began < 0.9

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([(paper.file, False)], True)


def test_nobody_comes_in_between_the_signal_and_the_stop(paper):
    # Arrange
    async def scene():
        await paper.rooms.save_and_close()
        early = Browser(paper.serve)
        await until(lambda: early.code)
        paper.rooms.open_again()  # the stop was called off
        late = Browser(paper.serve)
        await until(lambda: str(late.text) == START)
        return early.code, str(late.text)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (_door.HOST_AWAY, START)


def test_a_room_that_could_not_be_saved_is_saved_by_the_next_signal(paper):
    # Arrange
    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        [room] = paper.rooms.open.values()
        room.store = Refused(paper.file, paper.keep)
        ada.type("More.")
        await asyncio.sleep(0.05)
        first = await paper.rooms.save_and_close(within=0.3)
        room.store = PathStore(paper.file, paper.keep)
        return len(first), await paper.rooms.save_and_close(), paper.file.read_text()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (1, [], START + "More.")


def test_the_signal_may_come_from_another_thread(paper):
    # Arrange
    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        ada.type("More.")
        await asyncio.sleep(0.05)
        signal = lambda: asyncio.run(paper.rooms.save_and_close())  # noqa: E731
        return await asyncio.to_thread(signal), paper.file.read_text()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([], START + "More.")


def test_a_stop_names_the_room_that_was_closed_before_it_could_be_saved(paper):
    # Arrange
    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        [room] = paper.rooms.open.values()
        room.store = Refused(paper.file, paper.keep)
        ada.type("More.")
        await asyncio.sleep(0.05)
        await ada.go()
        closed = await until(lambda: not paper.rooms.open)
        return closed, await paper.rooms.save_and_close()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (True, [(paper.file, True)])


def test_a_stop_waits_for_a_program_that_is_writing_the_file(paper):
    # Arrange
    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        ada.type("More.")
        await until(lambda: paper.file.read_text() == START + "More.")
        await asyncio.sleep(0.1)
        paper.file.write_text("")
        later = asyncio.get_running_loop().call_later
        later(0.3, paper.file.write_text, START + "More. Theirs.")
        return await paper.rooms.save_and_close(), paper.file.read_text()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == ([], START + "More. Theirs.")


class FullAtTheEnd(PathStore):
    def change(self, change):
        raise OSError(28, "No space left on device")

    set_aside = change


def test_a_last_save_that_fails_in_the_closing_is_named(paper):
    # Arrange: another program changed the file, and now the disk is full
    async def scene():
        ada = Browser(paper.serve)
        await until(lambda: str(ada.text) == START)
        ada.type("More.")
        await until(lambda: paper.file.read_text() == START + "More.")
        await asyncio.sleep(0.1)
        [room] = paper.rooms.open.values()
        room.store = FullAtTheEnd(paper.file, paper.keep)
        paper.file.write_text("Theirs. " + START)
        return await paper.rooms.save_and_close(within=0.5)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == [(paper.file, True)]


# ---- a host that does not answer


def test_a_host_that_does_not_answer_is_no_yes(paper):
    # Arrange
    async def never(scope):
        await asyncio.sleep(60)

    async def scene():
        serve = _socket.serve(never, paper.rooms, answer_within=0.05)
        page = Browser(serve)
        await until(lambda: page.code is not None)
        page.task.cancel()
        return page.code, str(page.text)

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (4503, "")


def test_questions_of_one_person_that_hang_keep_nobody_else_out(paper):
    # Arrange
    async def ask(scope):
        if scope["headers"] == [(b"cookie", b"ada")]:
            await asyncio.sleep(60)
        return await paper.ask(scope)

    def page_of(serve, who):
        return Browser(serve, {"path": "/x", "headers": [(b"cookie", who)]})

    async def scene():
        serve = _socket.serve(ask, paper.rooms, answer_within=0.05)
        for _ in range(_socket.UNANSWERED + 5):
            page = page_of(serve, b"ada")
            await until(lambda: page.code is not None)
        bob = page_of(serve, b"bob")
        await until(lambda: bob.code or str(bob.text) == START)
        return bob.code

    # Act
    code = asyncio.run(scene())
    # Assert
    assert code is None


def test_questions_that_hang_at_the_door_send_nobody_away_who_is_inside(paper):
    # Arrange
    paper.rooms.look_every = 0.05

    async def ask(scope):
        if scope["headers"] == [(b"cookie", b"in")]:
            return await paper.ask(scope)
        await asyncio.sleep(60)

    def page_of(serve, who, text):
        return Browser(serve, {"path": text, "headers": [(b"cookie", who)]})

    async def scene():
        serve = _socket.serve(ask, paper.rooms, answer_within=0.05)
        inside = page_of(serve, b"in", "/0")
        await until(lambda: str(inside.text) == START)
        for n in range(_socket.UNANSWERED + 2):
            page = page_of(serve, b"out %d" % n, f"/{n % 7}")
            await until(lambda: page.code is not None)
        (connection,) = paper.rooms.connections
        connection.door._asked_at -= 60
        await asyncio.sleep(0.3)
        return inside.code, connection.door._asked_at > time.monotonic() - 5

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (None, True)


def test_a_right_that_was_taken_away_ends_the_line_in_time(paper):
    # Arrange: the page only reads, so nothing but the clock asks
    async def after_a_moment(scope):
        await asyncio.sleep(0.1)
        return await paper.ask(scope)

    async def scene():
        page = Browser(_socket.serve(after_a_moment, _socket.Rooms()))
        await until(lambda: str(page.text) == START)
        paper.answer = None
        await until(lambda: page.code is not None, 6)
        return page.code

    # Act
    code = asyncio.run(scene())
    # Assert
    assert code == 4403


# ---- how much one person may have open


@pytest.mark.parametrize("account, code", [("17", 4429), ("18", None)])
def test_one_person_has_so_many_texts_open_and_no_more(paper, account, code):
    # Arrange
    paper.rooms.of_one_person = 2

    async def scene():
        paper.answer = Rights("Ada", True, account="17")
        first = [Browser(paper.serve) for _ in range(2)]
        await until(lambda: all(str(page.text) == START for page in first))
        paper.answer = Rights("Ada", True, account=account)
        third = Browser(paper.serve)
        await until(lambda: third.code or str(third.text) == START)
        return third.code

    # Act
    said = asyncio.run(scene())
    # Assert
    assert said == code


# ---- the server starts again


def test_after_a_new_start_of_the_server_no_letter_is_lost_or_doubled(paper):
    # Arrange: the page stays, with all its letters, and joins the room of the new process
    async def scene():
        page = Browser(paper.serve)
        await until(lambda: str(page.text) == START)
        page.type("One.")
        await until(lambda: paper.file.read_text().endswith("One."))
        page.type("Two.")
        await page.go()
        for room in paper.rooms.open.values():
            room._saving and room._saving.cancel()  # the process ended without a word
            room._lock.close()
        again = Browser(_socket.serve(paper.ask, _socket.Rooms(stay=0.1)))
        again.doc, again.text = page.doc, page.text
        await until(lambda: paper.file.read_text().endswith("Two."))
        return paper.file.read_text()

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == START + "One.Two."


async def ask_at_the_door(paper, page, began):
    await until(lambda: len(began) == 1)


async def ask_for_a_letter(paper, page, began):
    await until(lambda: str(page.text) == START)
    asked = len(began)
    paper.rooms.connections.copy().pop().door._asked_at -= 60
    page.type("More.")
    await until(lambda: len(began) > asked)


async def ask_again(paper, page, began):
    await until(lambda: str(page.text) == START)
    asked = len(began)
    paper.rooms.connections.copy().pop().door._asked_at -= 60
    await until(lambda: len(began) > asked)


@pytest.mark.parametrize("when", [ask_at_the_door, ask_for_a_letter, ask_again])
def test_a_connection_ends_after_its_question_to_the_host(paper, when):
    """The server stops when all connections have ended. A thread of the host that
    still waits for a part of its answer from here would then wait for ever."""
    # Arrange
    paper.rooms.look_every = 0.05 if when is ask_again else 60
    began, ended = [], []

    async def slow(scope):
        began.append(1)
        await asyncio.sleep(0.2)
        ended.append(1)
        return await paper.ask(scope)

    async def scene():
        page = Browser(_socket.serve(slow, paper.rooms))
        await when(paper, page, began)
        page.task.cancel()  # as daphne does when it stops
        await asyncio.wait({page.task})
        return len(began) - len(ended)

    # Act
    still_asked = asyncio.run(scene())
    # Assert
    assert still_asked == 0
