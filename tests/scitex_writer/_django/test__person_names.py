"""Under which name the browser keeps unsaved text, and under which it did before."""

import threading
import time
from concurrent.futures import ThreadPoolExecutor
from types import SimpleNamespace

import pytest

pytest.importorskip("django")

from django.test import RequestFactory, override_settings  # noqa: E402

from scitex_writer._django import _person_names  # noqa: E402

HERE = f"{__name__}."
WORDS = {
    1: ["w-one-" + "a" * 20, "earlier-one-" + "b" * 20],
    2: ["w-two-" + "c" * 20],
}
released = threading.Event()


def of_the_host(request):
    return WORDS[request.user.pk]


def nothing(request):
    return []


def first_word(request):
    return [WORDS[1][0]]


def another_word_in_front(request):
    return ["w-newer-" + "d" * 20, WORDS[1][0]]


def the_same_for_all(request):
    return ["the-same-word-for-everybody"]


def broken(request):
    raise RuntimeError("the host has a fault")


def no_words(request):
    return ["short", None, 7]


def slow(request):
    released.wait(30)
    return WORDS[1]


def healthy(request):
    time.sleep(0.005)
    return WORDS[1]


def many_at_once(function, pages=30):
    """As when a class opens its papers together: the names, and how long it took."""
    asked = RequestFactory().get("/")
    asked.user = SimpleNamespace(pk=1)
    began = time.monotonic()
    with override_settings(
        SCITEX_APP_MODE="hub", SCITEX_WRITER_PERSON_NAMES=HERE + function.__name__
    ):
        with ThreadPoolExecutor(pages) as pool:
            names = list(pool.map(_person_names.names_of, [asked] * pages))
    return names, time.monotonic() - began


def ask(function, account=1, **request):
    """As the page does it on a site with accounts."""
    asked = RequestFactory().get("/", request)
    asked.user = SimpleNamespace(pk=account)
    asked.COOKIES.update(request)
    with override_settings(
        SCITEX_APP_MODE="hub",
        SCITEX_WRITER_PERSON_NAMES=function and HERE + function.__name__,
    ):
        return _person_names.names_of(asked)


@pytest.fixture
def slow_host():
    released.clear()
    yield slow
    released.set()


def test_without_the_setting_the_name_is_the_one_of_today():
    # Arrange
    today = _person_names.from_the_key(1)
    # Act
    names = ask(None)
    # Assert
    assert (names.now, names.earlier, names.sure) == (today, [], True)


def test_with_an_empty_list_nothing_is_kept_and_nothing_looked_for():
    # Arrange
    account = 1
    # Act
    names = ask(nothing, account)
    # Assert
    assert (names.now, names.earlier, names.sure) == ("", [], True)


def test_a_word_that_was_the_one_to_use_is_still_looked_for():
    # Arrange
    before = ask(first_word).now
    # Act
    names = ask(another_word_in_front)
    # Assert
    assert before in names.earlier and before != names.now


def test_with_a_word_of_the_host_another_key_changes_no_name():
    # Arrange
    before = ask(of_the_host).now
    # Act
    with override_settings(SECRET_KEY="another key"):
        after = ask(of_the_host).now
    # Assert
    assert after == before


def test_earlier_names_are_looked_up_as_the_host_gives_them():
    # Arrange
    given = WORDS[1][1]
    # Act
    names = ask(of_the_host)
    # Assert
    assert given in names.earlier


def test_the_name_of_today_is_an_earlier_one_too():
    # Arrange: it was the one before the setting
    today = _person_names.from_the_key(1)
    # Act
    names = ask(of_the_host)
    # Assert
    assert today in names.earlier


def test_two_people_never_get_the_same_name():
    # Arrange
    one = ask(the_same_for_all, 1)
    # Act
    two = ask(the_same_for_all, 2)
    # Assert
    assert not {one.now, *one.earlier} & {two.now, *two.earlier}


def test_a_name_the_browser_sends_is_not_taken():
    # Arrange
    two = ask(of_the_host, 2)
    # Act
    one = ask(of_the_host, 1, person=two.now, names=WORDS[2][0])
    # Assert
    assert one == ask(of_the_host, 1)


def test_the_word_of_the_host_does_not_stand_in_the_page():
    # Arrange
    word = WORDS[1][0]
    # Act
    names = ask(of_the_host)
    # Assert
    assert word not in [names.now, *names.earlier]


@pytest.mark.parametrize("function", [broken, no_words])
def test_without_an_answer_of_the_host_nothing_is_kept_and_that_is_known(function):
    # Arrange
    account = 1
    # Act
    names = ask(function, account)
    # Assert
    assert (names.now, names.earlier, names.sure) == ("", [], False)


def test_a_host_that_takes_long_is_not_waited_for(slow_host):
    # Arrange
    account = 1
    # Act
    names = ask(slow_host, account)
    # Assert
    assert (names.now, names.earlier, names.sure) == ("", [], False)


def test_thirty_pages_at_once_all_get_a_name():
    # Arrange
    pages = 30
    # Act
    names, _ = many_at_once(healthy, pages)
    # Assert
    assert [name.sure for name in names] == [True] * pages


def test_thirty_pages_wait_no_longer_than_one_for_a_host_that_hangs(slow_host):
    # Arrange
    at_most = _person_names.ANSWERS_WITHIN_S + 1
    # Act
    _, took = many_at_once(slow_host)
    # Assert
    assert took < at_most


def test_who_is_signed_out_has_no_name():
    # Arrange
    nobody = None
    # Act
    names = ask(of_the_host, nobody)
    # Assert
    assert (names.now, names.earlier) == ("", [])
