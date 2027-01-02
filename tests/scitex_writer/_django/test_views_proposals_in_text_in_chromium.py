"""A proposed change is seen in colour in its place, and taken or left there."""

import os
from importlib.util import find_spec

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from .test_views_in_use_in_chromium import shared  # noqa: E402, F401
from .test_views_since_read_in_chromium import browser, site  # noqa: E402, F401
from .test_views_two_editors_in_chromium import (  # noqa: E402
    TEXT,
    wait_saved,
    wait_shown,
    write,
    writer_server,
)

BEFORE = "We measured sleep in mice."
AFTER = "We observed sleep in mice during the day."

PROPOSE = """async ([before, after]) => {
  const path = document.querySelector("#section-tabs select").value;
  const { base } = await (await fetch("api/proposals")).json();
  const token = document.querySelector("meta[name=writer-csrf-token]").content;
  const sent = await fetch("api/proposals", {
    method: "POST",
    headers: { "Content-Type": "application/json", "X-CSRFToken": token },
    body: JSON.stringify({ base, path, before, after }),
  });
  return sent.status;
}"""


@pytest.fixture
def reviewer(site):  # noqa: F811
    """Bob, on a phone, in the section for which Ada has proposed a change."""
    ada = site.visit("1", width=390, height=844)
    assert ada.evaluate(PROPOSE, [BEFORE, AFTER]) == 201
    bob = site.visit("2", width=390, height=844)
    bob.locator(".proposed-row").wait_for()
    if pictures := os.environ.get("SCITEX_WRITER_TEST_PICTURES"):
        bob.screenshot(path=f"{pictures}/change-in-colour-390.png")
    return bob


def test_the_words_that_go_out_and_come_in_have_their_colours(reviewer):
    # Arrange
    words = "nodes => nodes.map((node) => node.textContent.trim()).join(' ')"
    # Act
    seen = [
        reviewer.locator(f".view-line .{kind}").evaluate_all(words)
        for kind in ("proposed-gone", "proposed-new")
    ]
    # Assert
    assert ("measured" in seen[0], "observed" in seen[1]) == (True, True)


def test_seeing_a_change_writes_nothing(site, reviewer):  # noqa: F811
    # Arrange
    reviewer.wait_for_timeout(2000)
    # Act
    text = site.section.read_text()
    # Assert
    assert text == TEXT


def test_a_taken_change_is_in_the_file(site, reviewer):  # noqa: F811
    # Arrange
    reviewer.locator(".proposed-take").click()
    reviewer.locator(".proposed-row").wait_for(state="detached")
    # Act
    wait_saved(reviewer)
    # Assert
    assert site.section.read_text() == TEXT.replace(BEFORE, AFTER)


@pytest.fixture
def live_site(tmp_path, browser, share_before):  # noqa: F811
    from .test_views_live_editing_in_chromium import _shared_site

    with _shared_site(
        tmp_path,
        browser,
        share_before,
        "",
        lambda project: writer_server(project, "live_host", str(tmp_path)),
    ) as open_site:
        yield open_site


@pytest.mark.skipif(
    find_spec("pycrdt") is None or find_spec("daphne") is None,
    reason="Live editing requires pycrdt and daphne",
)
def test_an_open_collaborator_sees_the_applied_proposal(live_site):
    # Arrange
    ada = live_site.open("1")
    write(ada, "Ada added a note.")
    wait_saved(ada)
    draft = live_site.section.read_text()
    submitted = ada.evaluate(PROPOSE, [BEFORE, AFTER])
    bob = live_site.open("2")
    bob.locator(".proposed-take").wait_for()

    # Act
    bob.locator(".proposed-take").click()
    wait_shown(ada, AFTER)
    wait_shown(bob, AFTER)

    # Assert
    assert (submitted, live_site.section.read_text()) == (
        201,
        draft.replace(BEFORE, AFTER),
    )


def test_a_lost_take_response_keeps_the_decision_and_draft_in_step(site, reviewer):  # noqa: F811
    # Arrange
    recorded = []

    def lose_answer(route):
        if route.request.method != "PATCH":
            return route.continue_()
        if route.request.post_data_json["decision"] in ("take", "apply"):
            recorded.append(route.fetch().status)
        route.abort("connectionreset")

    reviewer.route("**/api/proposals*", lose_answer)

    # Act
    with reviewer.expect_event(
        "requestfailed",
        predicate=lambda request: (
            request.method == "PATCH"
            and request.post_data_json["decision"] in ("take", "apply")
        ),
    ):
        reviewer.locator(".proposed-take").click()
    reviewer.context.close()
    reopened = site.visit("2", width=390, height=844)
    state = reopened.evaluate(
        "async () => (await (await fetch('api/proposals')).json()).proposals[0].state"
    )

    # Assert
    assert (recorded, state, site.section.read_text()) == (
        [200],
        "accept",
        TEXT.replace(BEFORE, AFTER),
    )


def test_a_change_that_is_left_goes_away_and_the_text_stays(site, reviewer):  # noqa: F811
    # Arrange
    reviewer.locator(".proposed-leave").click()
    # Act
    reviewer.locator(".proposed-row").wait_for(state="detached")
    # Assert
    assert site.section.read_text() == TEXT


def test_the_buttons_are_high_enough_for_a_finger_and_on_the_screen(reviewer):
    # Arrange
    buttons = reviewer.locator(".proposed-row button")
    # Act
    boxes = [button.bounding_box() for button in buttons.all()]
    # Assert
    assert boxes and all(
        box["height"] >= 40 and box["x"] >= 0 and box["x"] + box["width"] <= 390
        for box in boxes
    )
