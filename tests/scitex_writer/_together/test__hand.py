"""An agent in a shared text: it reads, writes at a place it names, and knows it is saved."""

import asyncio

import pytest

pycrdt = pytest.importorskip("pycrdt")

from scitex_writer._together import _socket  # noqa: E402
from scitex_writer._together._door import ASK_AGAIN_S, Door  # noqa: E402
from scitex_writer._together._hand import Hand, NotWritten, _clocks  # noqa: E402
from scitex_writer._together._host import Place  # noqa: E402
from scitex_writer._together._rights import Rights  # noqa: E402
from scitex_writer._together._room import Room  # noqa: E402
from scitex_writer._together._store import PathStore  # noqa: E402

START = "We measured sleep.\nMice slept for 8 時間.\nMice ate.\n"


class Site:
    """The server's side of the line, as daphne stands before it."""

    def __init__(self, folder):
        self.file = folder / "methods.tex"
        self.file.write_text(START, encoding="utf-8")
        self.rights = Rights("Ada", True, True, account="17")
        self.serve = _socket.serve(self.ask, _socket.Rooms(stay=0.1))

    async def ask(self, scope):
        return self.rights and Place(PathStore(self.file), self.rights)

    def visit(self, work):
        """What ``work(hand)`` gives, and the file as it is at that moment."""

        async def scene():
            inbox = asyncio.Queue()
            inbox.put_nowait({"type": "websocket.connect"})
            hand = Hand(
                lambda said: inbox.put_nowait(
                    {"type": "websocket.receive", "bytes": bytes(said)}
                )
            )

            async def hear(message):
                if message["type"] == "websocket.close":
                    hand.over(message["code"])
                    inbox.put_nowait({"type": "websocket.disconnect", "code": 1000})
                elif message["type"] == "websocket.send":
                    if (
                        len(message["bytes"]) <= 1024 * 1024
                    ):  # daphne sends no longer one
                        hand.hear(message["bytes"])

            task = asyncio.ensure_future(self.serve({}, inbox.get, hear))
            try:
                return await work(hand), self.file.read_text(encoding="utf-8")
            finally:
                inbox.put_nowait({"type": "websocket.disconnect", "code": 1001})
                await task

        return asyncio.run(scene())


@pytest.fixture
def site(tmp_path, share_before):
    site = Site(tmp_path)
    share_before(PathStore(site.file))
    yield site


def test_it_reads_a_text_longer_than_a_message_may_be(site):
    # Arrange
    long = START * 40_000
    site.file.write_text(long, encoding="utf-8")

    async def work(hand):
        return await asyncio.wait_for(hand.read(), 20)

    # Act
    text, _file = site.visit(work)
    # Assert: not the texts themselves, which a red test would print
    assert (len(text), text == long) == (len(long), True)


def test_it_reads_the_text(site):
    # Arrange
    work = Hand.read
    # Act
    text, _file = site.visit(work)
    # Assert
    assert text == START


@pytest.mark.parametrize(
    "way, now",
    [
        ({"after": "measured "}, START.replace("measured ", "measured 深い ")),
        ({"after": "8 時間"}, START.replace("8 時間", "8 時間深い ")),
        ({"instead_of": "8 時間"}, START.replace("8 時間", "深い ")),
        ({}, START + "深い "),
    ],
    ids=["after", "after japanese", "instead", "end"],
)
def test_when_it_is_done_the_file_has_the_words(site, way, now):
    # Arrange
    def work(hand):
        return hand.write("深い ", **way, pause=0)

    # Act
    _done, file = site.visit(work)
    # Assert
    assert file == now


def test_a_place_can_be_looked_for_and_nothing_is_written(site):
    # Arrange
    def work(hand):
        return hand.find(after="8 時間")

    # Act
    at, file = site.visit(work)
    # Assert
    assert (at, file) == (START.index("8 時間") + len("8 時間"), START)


def test_words_can_be_removed_without_new_ones(site):
    # Arrange
    def work(hand):
        return hand.write("", instead_of="Mice ate.\n")

    # Act
    _done, file = site.visit(work)
    # Assert
    assert file == START.replace("Mice ate.\n", "")


@pytest.mark.parametrize("restore", [False, True], ids=["read-only", "write-restored"])
def test_a_refused_deletion_is_never_reported_saved(site, restore):
    # Arrange
    async def work():
        now = 0.0
        member = site.rights
        store = PathStore(site.file)
        room = Room(store)
        outgoing = asyncio.Queue()
        hand = Hand(outgoing.put_nowait)

        async def ask():
            return site.rights

        async def close(code):
            hand.over(code)

        door = Door(room, hand.hear, close, ask, lambda: now)
        removal = None
        try:
            await door.come()
            while not outgoing.empty():
                await door.hear(outgoing.get_nowait())
            await asyncio.wait_for(hand.read(), 1)

            site.rights = Rights("Ada", False, True, account="17")
            now += ASK_AGAIN_S
            removal = asyncio.create_task(hand.write("", instead_of="Mice ate.\n"))
            deletion = await asyncio.wait_for(outgoing.get(), 1)
            await door.hear(deletion)  # Refresh access and refuse the deletion.
            await door.hear(outgoing.get_nowait())  # Answer the save question.
            if restore:
                site.rights = member
                now += ASK_AGAIN_S
                await door.look()
            refusal = ""
            try:
                await asyncio.wait_for(removal, 1)
            except NotWritten as error:
                refusal = str(error)
            return refusal, str(room.text), site.file.read_text(encoding="utf-8")
        finally:
            if removal is not None and not removal.done():
                removal.cancel()
                await asyncio.gather(removal, return_exceptions=True)
            await door.leave()
            room.close()

    # Act
    seen = asyncio.run(work())
    # Assert
    assert seen == (
        "write access was withdrawn before the site confirmed the save",
        START,
        START,
    )


def test_a_long_text_does_not_take_minutes(site):
    # Arrange
    words = "Each word of it. " * 500

    def work(hand):
        return hand.write(words, pause=0.005)

    # Act
    _done, file = site.visit(work)
    # Assert
    assert file == START + words


@pytest.mark.parametrize(
    "place, reason", [("Rats", "is not in the section"), ("Mice", "is there 2 times")]
)
def test_a_place_that_is_not_clear_is_refused(site, place, reason):
    # Arrange
    def work(hand):
        return hand.write("words", after=place)

    # Act
    with pytest.raises(NotWritten) as refusal:
        site.visit(work)
    # Assert
    refusal.match(reason)


@pytest.mark.parametrize(
    "rights, reason",
    [
        (Rights("Rita", False, True), "and not write it"),
        (None, "may not open the section"),
    ],
    ids=["reader", "stranger"],
)
def test_who_may_not_write_is_told_why(site, rights, reason):
    # Arrange
    site.rights = rights

    def work(hand):
        return hand.write("words")

    # Act
    with pytest.raises(NotWritten) as refusal:
        site.visit(work)
    # Assert
    refusal.match(reason)


@pytest.mark.parametrize(
    "way",
    [{}, {"after": "8 時間"}, {"instead_of": "Mice ate."}],
    ids=["at the end", "within", "instead"],
)
def test_who_writes_above_meanwhile_does_not_tear_the_words_apart(site, way):
    # Arrange
    other = pycrdt.Doc()

    async def work(hand):
        writing = asyncio.ensure_future(hand.write("深い眠りabcd", **way, pause=0.02))
        await asyncio.sleep(0.07)
        other.apply_update(hand._doc.get_update())
        had = other.get_state()
        other.get("text", type=pycrdt.Text).insert(0, "見出し。")
        hand.hear(pycrdt.create_update_message(other.get_update(had)))
        await writing
        return await hand.read()

    # Act
    text, _file = site.visit(work)
    # Assert
    assert text.startswith("見出し。") and "深い眠りabcd" in text


def test_the_clock_of_a_japanese_letter_is_the_one_the_pages_count(site):
    # Arrange
    doc = pycrdt.Doc()
    # Act
    doc.get("text", type=pycrdt.Text).insert(0, "時間です")
    # Assert
    assert _clocks(doc.get_state()) == {doc.client_id: 4}


@pytest.fixture
def removal_on_its_way(tmp_path):
    """Whether an agent calls its removal saved while that is still on the line,
    and somebody else's words have just been saved; and the file at the end."""
    site = Site(tmp_path)
    site.file.write_text("Keep this. REMOVE THIS. End.\n", encoding="utf-8")
    on_its_way = []
    lines = []

    def join(slow):
        inbox = asyncio.Queue()
        inbox.put_nowait({"type": "websocket.connect"})
        ways = {True: on_its_way.append, False: inbox.put_nowait}

        def say(said):
            ways[slow.is_set()]({"type": "websocket.receive", "bytes": bytes(said)})

        hand = Hand(say)

        async def hear(message):
            if message["type"] == "websocket.send":
                hand.hear(message["bytes"])

        lines.append((inbox, asyncio.ensure_future(site.serve({}, inbox.get, hear))))
        return hand, inbox

    async def scene():
        slow = asyncio.Event()
        person, _ = join(asyncio.Event())
        agent, arrives = join(slow)
        await person.read()
        await agent.read()
        slow.set()
        removal = asyncio.ensure_future(agent.write("", instead_of="REMOVE THIS. "))
        await person.write("Bob.", after="End.")
        await asyncio.sleep(0.2)
        too_early = removal.done()
        slow.clear()
        for message in on_its_way:
            arrives.put_nowait(message)
        await removal
        text = site.file.read_text(encoding="utf-8")
        for inbox, line in lines:
            inbox.put_nowait({"type": "websocket.disconnect", "code": 1001})
            await line
        return too_early, text

    yield scene


def test_somebody_elses_save_is_not_taken_for_that_of_a_removal(removal_on_its_way):
    # Arrange
    scene = removal_on_its_way()
    # Act
    seen = asyncio.run(scene)
    # Assert: not called saved too early, and gone from the file in the end
    assert seen == (False, "Keep this. End.Bob.\n")
