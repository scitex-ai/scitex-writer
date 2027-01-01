"""One room for one file, also when several server processes run."""

import asyncio
import json
import subprocess
import sys
import time

import pytest

pytest.importorskip("pycrdt")

from scitex_writer._together._crdt import Doc, Text  # noqa: E402
from scitex_writer._together._room import (  # noqa: E402
    LOOK_EVERY_S,
    ROOM,
    SAVE_AFTER_S,
    SAVED,
    Room,
    RoomClosed,
    all_in_the_file,
)
from scitex_writer._together._store import (  # noqa: E402
    COPIES,
    PathStore,
    RoomElsewhere,
    version_of,
)

START = "We measured sleep.\n"

HOLD = """
import sys
from pathlib import Path
from scitex_writer._together._room import Room
from scitex_writer._together._store import PathStore
room = Room(PathStore(Path(sys.argv[1])))
print("open", flush=True)
sys.stdin.read()
"""


@pytest.fixture
def file(tmp_path, share_before):
    file = tmp_path / "methods.tex"
    file.write_text(START, encoding="utf-8")
    share_before(PathStore(file))
    yield file


@pytest.fixture
def other_process(file):
    """Another server process that has the room of this file."""
    process = subprocess.Popen(
        [sys.executable, "-c", HOLD, str(file)],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
    )
    process.stdout.readline()
    yield process
    process.kill()
    process.wait()


def test_a_second_process_opens_no_room_for_the_same_file(file, other_process):
    # Arrange
    opened = Room
    # Act
    # Assert
    with pytest.raises(RoomElsewhere):
        opened(PathStore(file))


def test_when_the_other_process_dies_the_room_can_be_opened(file, other_process):
    # Arrange
    other_process.kill()
    other_process.wait()
    # Act
    room = Room(PathStore(file), again=0.05)
    # Assert
    assert str(room.text) == START


def test_a_closed_room_can_be_opened_again(file):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        room.text += "More."
        room.close()
        return str(Room(PathStore(file)).text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == START + "More."


def test_a_room_that_is_opened_again_knows_the_version_of_its_file(file):
    # Arrange
    async def scene():
        Room(PathStore(file)).close()
        room = Room(PathStore(file))
        version = room.version
        room.close()
        return version

    # Act
    version = asyncio.run(scene())
    # Assert
    assert version == version_of(file.read_bytes())


def test_closing_saves_what_was_not_yet_saved(file):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        room.text += "More."
        room.close()

    # Act
    asyncio.run(scene())
    # Assert
    assert file.read_text(encoding="utf-8") == START + "More."


# ---- a save that does not succeed


class Page:
    who = ("ada", False)

    def __init__(self):
        self.told = []

    def tell(self, message):
        if message[0] == SAVED:
            said = json.loads(message[1:])["saved"]
            if [said] != self.told[-1:]:
                self.told.append(said)


def shut(file):
    """The section cannot be written now: a folder stands in its place."""
    file.rename(file.with_name("aside"))
    file.mkdir()


def opened_up(file):
    file.rmdir()
    file.with_name("aside").rename(file)


async def typed_while_shut(file, page=None):
    room = Room(PathStore(file), again=0.05)
    if page:
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
    shut(file)
    room.text += "More."
    room.save()
    return room


def test_a_page_hears_that_the_text_is_not_saved(file):
    # Arrange
    page = Page()
    # Act
    asyncio.run(typed_while_shut(file, page))
    # Assert
    assert page.told == [True, False]


def test_who_comes_later_hears_it_too(file):
    # Arrange
    page = Page()

    async def scene():
        room = await typed_while_shut(file)
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)

    # Act
    asyncio.run(scene())
    # Assert
    assert page.told == [False]


def test_it_is_tried_again_without_another_letter(file):
    # Arrange
    async def scene():
        await typed_while_shut(file)
        opened_up(file)
        await asyncio.sleep(0.3)

    # Act
    asyncio.run(scene())
    # Assert
    assert file.read_text(encoding="utf-8") == START + "More."


def test_a_page_hears_when_it_is_saved_again(file):
    # Arrange
    page = Page()

    async def scene():
        await typed_while_shut(file, page)
        opened_up(file)
        for _ in range(500):  # a busy machine takes its time
            if len(page.told) > 2:
                break
            await asyncio.sleep(0.02)

    # Act
    asyncio.run(scene())
    # Assert
    assert page.told == [True, False, True]


def test_what_could_not_be_saved_is_there_when_the_room_opens_again(file):
    # Arrange
    async def scene():
        room = await typed_while_shut(file)
        room.close()
        opened_up(file)
        room = Room(PathStore(file))
        room.close()

    # Act
    asyncio.run(scene())
    # Assert
    assert file.read_text(encoding="utf-8") == START + "More."


def test_a_room_that_could_not_save_lets_go_of_its_lock(file):
    # Arrange
    async def scene():
        room = await typed_while_shut(file)
        room.close()
        opened_up(file)

    asyncio.run(scene())
    # Act
    with PathStore(file).lock() as lock:
        had = lock.writable()
    # Assert
    assert had


class DiesAfterWriting(PathStore):
    """The process ends between the file and what comes after it."""

    dead = False

    def change(self, change):
        version = super().change(change)
        self.dead = True
        return version

    def keep(self, state):
        if not self.dead:
            super().keep(state)


def test_a_letter_is_not_doubled_when_the_server_dies_while_saving(file):
    # Arrange: a page has the letters, and brings them again
    async def scene():
        room = Room(DiesAfterWriting(file))
        room.text += "More."
        room.save()
        letters = room.doc.get_update()
        room.close()
        again = Room(PathStore(file))
        again.doc.apply_update(letters)
        return str(again.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == START + "More."


def test_a_page_learns_which_version_has_its_letters(file):
    # Arrange
    page, said = Page(), []
    page.tell = lambda message: message[0] == SAVED and said.append(json.loads(message[1:]))

    async def scene():
        room = Room(PathStore(file))
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
        room.text += "More."
        room.save()
        return room.doc.get_state().hex()

    # Act
    has = asyncio.run(scene())
    # Assert
    assert said[-1] == {
        "saved": True,
        "version": version_of(file.read_bytes()),
        "has": has,
        "open": False,
        "copy": "",
    }


def test_a_page_learns_the_version_another_program_wrote(file):
    # Arrange
    page, said = Page(), []
    page.tell = lambda message: message[0] == SAVED and said.append(json.loads(message[1:]))

    async def scene():
        room = Room(PathStore(file))
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
        file.write_text("Outside.", encoding="utf-8")
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert said[-1]["version"] == version_of(b"Outside.")


def test_a_page_gets_the_words_of_another_program_before_their_version(file):
    # Arrange: the line can break between any two messages
    page, heard = Page(), []
    page.tell = heard.append

    async def scene():
        room = Room(PathStore(file))
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
        file.write_text(START + "Outside.", encoding="utf-8")
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    version = version_of((START + "Outside.").encode()).encode()
    words = next(n for n, message in enumerate(heard) if b"Outside." in message)
    assert words < next(n for n, message in enumerate(heard) if version in message)


# ---- is a kept state still needed


class _FullDisk(PathStore):
    def change(self, change):
        raise OSError("no space left")


@pytest.mark.parametrize(
    "kind, needless", [(PathStore, True), (_FullDisk, False)], ids=["saved", "not saved"]
)
def test_a_state_is_needed_while_the_file_lacks_a_letter(file, kind, needless):
    # Arrange
    store = kind(file)

    async def write():
        room = Room(store)
        room.text += "One more."
        room.close()

    # Act
    asyncio.run(write())
    # Assert
    assert all_in_the_file(store.kept()) is needless


# ---- another program writes the file


def copies(file):
    folder = file.with_name(file.name + ".room.copies")
    return [copy.read_text() for copy in sorted(folder.iterdir())] if folder.exists() else []


async def typed_and_saved(file, text="Typed by a person."):
    room = Room(PathStore(file))
    room.text += text
    room.save()
    return room


def test_what_another_program_removes_is_kept_as_a_copy(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        file.write_text(START + "From an older copy.")
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert copies(file) == [START + "Typed by a person."]


def test_a_program_that_only_adds_leaves_no_copy(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        file.write_text(file.read_text() + "Added.")
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert copies(file) == []


def test_the_copies_do_not_grow_without_end(file):
    # Arrange
    store = PathStore(file)
    # Act
    for number in range(COPIES + 3):
        store.set_aside(b"%d" % number)
    # Assert
    assert copies(file)[-1:] + [len(copies(file))] == [str(COPIES + 2), COPIES]


def test_a_file_seen_half_written_removes_nothing(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        looking = asyncio.ensure_future(room.look())
        whole = file.read_text()
        file.write_text("")
        await asyncio.sleep(LOOK_EVERY_S * 1.3)
        file.write_text(whole)
        await asyncio.sleep(LOOK_EVERY_S * 2.5)
        looking.cancel()
        return str(room.text), copies(file)

    # Act
    text, kept = asyncio.run(scene())
    # Assert
    assert (text, kept) == (START + "Typed by a person.", [])


def test_a_save_does_not_take_a_half_written_file_for_an_edit(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        file.write_text("")
        room.text += "More."
        room.save()
        return str(room.text), file.read_text()

    # Act
    seen = asyncio.run(scene())
    # Assert
    assert seen == (START + "Typed by a person.More.", "")


def test_what_another_program_wrote_for_good_arrives(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        looking = asyncio.ensure_future(room.look())
        file.write_text("All new.")
        await asyncio.sleep(LOOK_EVERY_S * 3.5)
        looking.cancel()
        return str(room.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == "All new."


def test_an_edit_from_outside_just_before_a_crash_is_not_doubled(file):
    # Arrange
    class Between(DiesAfterWriting):
        def change(self, change):
            self.key.write_text(START + "Outside.")
            return super().change(change)

    async def scene():
        room = Room(Between(file))
        room.text.insert(0, "Mine. ")
        room.save(sure=True)
        letters = room.doc.get_update()
        room.close()
        again = Room(PathStore(file))
        again.doc.apply_update(letters)
        return str(again.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == "Mine. " + START + "Outside."


def test_when_the_merge_is_only_rough_both_texts_are_kept(file):
    # Arrange
    gap = "\n" * 460
    file.write_text("1." + gap + "2.")

    async def scene():
        room = Room(PathStore(file))
        room.text.insert(0, "Typed. ")
        room.text += "\n Typed too."
        room.text.insert(len("Typed. 1."), "\n\n\n")
        file.write_text("1." + gap[:200] + "Outside." + gap[200:] + "2.")
        room.take_in()
        return "Typed. 1.\n\n\n" + gap + "2.\n Typed too."

    # Act
    mine = asyncio.run(scene())
    # Assert
    assert copies(file)[-2:] == [file.read_text(), mine]  # the page shows the last one


@pytest.mark.parametrize(
    "written",
    [b"We measured sleep.\r\nMice.\r\n", b"We measured sleep.\r\nMice.\n", b"We measured sleep.\rMice.\r"],
    ids=["windows", "mixed", "old mac"],
)
def test_line_ends_of_another_program_are_made_equal(file, written):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        room.text += "Typed.\n"
        file.write_bytes(written)
        room.save(sure=True)
        return str(room.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    words = sorted(text.split("\n"))
    assert (words, file.read_bytes().decode()) == (["", "Mice.", "Typed.", "We measured sleep."], text)


def test_a_kept_text_with_other_line_ends_is_made_equal(file):
    # Arrange: kept by a release that shared such a text; the file is even since
    async def scene():
        Room(PathStore(file)).close()
        store, state = PathStore(file), Doc()
        text = state.get("text", type=Text)
        text += "We measured sleep.\r\nMice.\r"
        disk = "We measured sleep.\nMice.\n"
        file.write_text(disk)
        size = len(disk).to_bytes(4, "big")
        store.keep(store.kept()[:16] + size + disk.encode() + state.get_update())
        room = Room(store)
        room.save(sure=True)
        return str(room.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert (text, file.read_bytes()) == ("We measured sleep.\nMice.\n", text.encode())


def test_line_ends_alone_are_no_words_that_went_away(file):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        before = len(copies(file))
        file.write_bytes(START.replace("\n", "\r\n").encode())
        room.save(sure=True)
        return len(copies(file)) - before

    # Act
    more = asyncio.run(scene())
    # Assert
    assert more == 0


def test_a_program_that_saves_often_does_not_push_out_the_copy_of_a_person(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        for number in range(COPIES + 5):
            file.write_text(f"{START}Version {number}.")
            room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert copies(file) == [START + "Typed by a person."]


def test_a_program_that_removes_most_of_the_text_leaves_a_copy(file):
    # Arrange
    async def scene():
        room = await typed_and_saved(file)
        file.write_text(START * 4)
        room.take_in()
        file.write_text(START)
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert copies(file)[-1] == START * 4


async def _typing_without_a_pause(file):
    """The file, as soon as it is another one; until then there is no pause."""
    room = Room(PathStore(file), longest=0.6)
    for _ in range(200):  # a busy machine takes its time
        room.text += "a"
        await asyncio.sleep(0.05)
        if file.read_text() != START:
            break
    return file.read_text()


def test_the_file_follows_while_somebody_types_without_a_pause(file):
    # Arrange
    typing = _typing_without_a_pause(file)
    # Act
    saved = asyncio.run(typing)
    # Assert
    assert saved.startswith(START + "a")


# ---- the server goes on while a file is written


class Slow(PathStore):
    """A file another program holds for a while."""

    def change(self, change):
        time.sleep(0.4)
        return super().change(change)


async def _longest_stop(room):
    """How long nothing else could be done, while the room saves by itself."""
    longest, last = 0.0, time.monotonic()
    until = last + SAVE_AFTER_S + 0.8
    while last < until:
        await asyncio.sleep(0.01)
        now = time.monotonic()
        longest, last = max(longest, now - last), now
    return longest


def test_nobody_waits_for_a_slow_file(file):
    # Arrange
    async def scene():
        room = Room(Slow(file))
        room.text += "More."
        return await _longest_stop(room), file.read_text()

    # Act
    stop, saved = asyncio.run(scene())
    # Assert
    assert (stop < 0.2, saved) == (True, START + "More.")


def test_what_is_typed_while_a_file_is_written_stands_there_once(file):
    # Arrange
    async def scene():
        room = Room(Slow(file))
        room.text += "One."
        saving = asyncio.ensure_future(room.save_beside())
        await asyncio.sleep(0.2)
        room.text += "Two."
        await saving
        await room.save_beside()
        return str(room.text), file.read_text()

    # Act
    both = asyncio.run(scene())
    # Assert
    assert both == (START + "One.Two.", START + "One.Two.")


def test_a_page_learns_the_name_of_the_copy(file):
    # Arrange
    page, said = Page(), []
    page.tell = lambda message: message[0] == SAVED and said.append(json.loads(message[1:]))

    async def scene():
        room = await typed_and_saved(file)
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
        file.write_text(START)
        room.take_in()

    # Act
    asyncio.run(scene())
    # Assert
    assert said[-1]["copy"] == PathStore(file).newest_copy() != ""


def test_a_deletion_is_open_until_it_is_in_the_file(file):
    # Arrange
    page, said = Page(), []
    page.tell = lambda message: message[0] == SAVED and said.append(json.loads(message[1:]))

    async def scene():
        room = Room(PathStore(file))
        del room.text[0:3]
        room.enter(page)
        room.hear(page, bytes([ROOM]) + room.number)
        room.save()

    # Act
    asyncio.run(scene())
    # Assert
    assert [one["open"] for one in said] == [True, False]


class SlowToRead(DiesAfterWriting):
    """There is time to type between the kept state and the file."""

    slow = False

    def read(self):
        time.sleep(0.3 if self.slow else 0)
        return super().read()


def test_letters_typed_just_before_the_server_dies_are_not_doubled(file):
    # Arrange: the page has all letters, and brings them again
    async def scene():
        store = SlowToRead(file)
        room = Room(store)
        store.slow = True
        room.text += "One."
        saving = asyncio.ensure_future(room.save_beside())
        await asyncio.sleep(0.1)
        room.text += "Two."
        await saving
        letters = room.doc.get_update()
        store.slow = False
        room.close()
        again = Room(PathStore(file))
        again.doc.apply_update(letters)
        return str(again.text)

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == START + "One.Two."


class NoRoomForACopy(PathStore):
    full = True

    def set_aside(self, text):
        if self.full:
            raise OSError("no space")
        super().set_aside(text)


def test_after_a_copy_that_failed_the_next_try_leaves_one(file):
    # Arrange
    async def scene():
        store = NoRoomForACopy(file)
        room = Room(store)
        room.text += "Typed by a person."
        room.save()
        file.write_text(START)
        room.save(sure=True)
        store.full = False
        room.save(sure=True)

    # Act
    asyncio.run(scene())
    # Assert
    assert copies(file) == [START + "Typed by a person."]


class NoInsert:
    """A shared text that takes no letters while ``fails``."""

    def __init__(self, text):
        self.text, self.fails = text, True

    def __str__(self):
        return str(self.text)

    def __delitem__(self, where):
        del self.text[where]

    def insert(self, at, words):
        if self.fails:
            raise RuntimeError("no letters")
        self.text.insert(at, words)


def test_words_of_another_program_that_could_not_be_merged_stay_in_the_file(file):
    # Arrange
    outside = START + "Outside."

    async def scene():
        room = Room(PathStore(file))
        room.text = NoInsert(room.text)
        file.write_text(outside, encoding="utf-8")
        room.save(sure=True)
        room.save(sure=True)
        room.text.fails = False
        room.save(sure=True)

    # Act
    asyncio.run(scene())
    # Assert
    assert file.read_text(encoding="utf-8") == outside


def test_the_version_is_known_when_another_program_wrote_the_same_words(file):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        room.text += "More."
        file.write_text(START + "More.")
        room.take_in()
        return room.version

    # Act
    version = asyncio.run(scene())
    # Assert
    assert version == version_of(file.read_bytes())


@pytest.mark.parametrize("use", [Room.save, lambda room: room.enter(Page())])
def test_a_closed_room_takes_nothing_any_more(file, use):
    # Arrange
    async def scene():
        room = Room(PathStore(file))
        room.close()
        use(room)

    # Act
    trying = scene()
    # Assert
    with pytest.raises(RoomClosed):
        asyncio.run(trying)


def test_thousands_of_edits_in_a_long_japanese_text_hold_nobody_up(file):
    # Arrange: another program changes every second line in three places, while a page has written too
    line = "葉の重さを毎日はかり、温度と湿度を記録した。" * 5
    lines = [f"{line}{number}" for number in range(1500)]
    file.write_text("\n".join(lines), encoding="utf-8")
    changed = "\n".join(
        f"新{one[:30]}新{one[30:60]}新{one[60:]}" if number % 2 else one
        for number, one in enumerate(lines)
    )

    async def scene():
        room = Room(PathStore(file))
        room.text += "\nTyped by a person."
        file.write_text(changed, encoding="utf-8")
        begun = time.monotonic()
        room.take_in()
        return time.monotonic() - begun, str(room.text)

    # Act
    took, text = asyncio.run(scene())
    # Assert
    assert (took < 0.5, text) == (True, changed + "\nTyped by a person.")


def _steps_of(room, between=lambda: None):
    """Goes through ``take_in`` as a thread would: seconds in the steps, and between them."""
    steps, result, beside, here = room._take_in(), None, 0.0, 0.0
    while True:
        began = time.perf_counter()
        try:
            step = steps.send(result)
        except StopIteration:
            return beside, here + time.perf_counter() - began
        here += time.perf_counter() - began
        began = time.perf_counter()
        result = step()
        beside += time.perf_counter() - began
        between()


def test_comparing_with_the_text_of_another_program_is_no_work_of_the_loop(file):
    # Arrange
    file.write_text("x\n" * 440, encoding="utf-8")

    async def scene():
        room = Room(PathStore(file))
        file.write_text("".join(f"x\ny{n}\n" for n in range(440)), encoding="utf-8")
        return _steps_of(room)

    # Act
    beside, here = asyncio.run(scene())
    # Assert
    assert here < beside / 3


def test_what_is_typed_while_the_texts_are_compared_stands_in_its_place(file):
    # Arrange
    file.write_text("One.\nTwo.\nThree.\n", encoding="utf-8")

    async def scene():
        room = Room(PathStore(file))
        file.write_text("One.\nTwo.\nNew.\nThree!\n", encoding="utf-8")
        _steps_of(room, lambda: room.text.insert(0, "a"))
        return str(room.text).lstrip("a")

    # Act
    text = asyncio.run(scene())
    # Assert
    assert text == "One.\nTwo.\nNew.\nThree!\n"
