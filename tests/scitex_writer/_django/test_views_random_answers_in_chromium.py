#!/usr/bin/env python3
"""Two people and a program write one section at random, and each question gets an answer.

Every word that anybody wrote stands in the file once; or the file had it, and a
person chose another text: then it is in the text before, or in a copy.
"""

import random
import re
import time

import pytest

pytest.importorskip("django")
pytest.importorskip("playwright.sync_api")

from playwright.sync_api import TimeoutError as TooLate  # noqa: E402

from .test_views_live_editing_in_chromium import (  # noqa: E402, F401
    Player,
    _program_writes,
    browser,
    shown,
    site,
)

pytestmark = pytest.mark.timeout(400)

QUESTION = ".changed-file-line.needs-choice"
KEPT_HERE = """() => Object.entries(localStorage)
  .filter(([key]) => key.startsWith('writer-unsaved')).map(([, kept]) => kept).join(' ')"""
WORD = r"[abp]\d\d;"


class Answering(Player):
    """Answers each question by chance: my side, both, the other, or a load."""

    def __init__(self, page, name, dice, section):
        self.dice, self.section = dice, section
        self.given_up, self.answers, self.at_the_end = set(), [], False
        super().__init__(page, name)

    def answer(self):
        question = self.page.locator(f"{QUESTION}:visible").first
        if not question.is_visible():
            return
        if self.at_the_end:
            way = "keepCopy"
        else:
            way = self.dice.choice(["saveThis", "keepBoth", "other", "load"])
        self.answers.append(way)
        try:
            getattr(self, f"_{way}")(question)
        except TooLate:  # the question went by itself just then
            self.answers.append("too late")
            if self.page.locator(".compare-texts").is_visible():
                self._press(self.page, "back")
        self.page.wait_for_timeout(300)

    @staticmethod
    def _press(where, choice):
        where.locator(f'[data-choice="{choice}"]').first.click(timeout=4000)

    def _keepCopy(self, question):  # noqa: N802
        self._press(question, "keepCopy")

    def _in_the_comparison(self, question, choice):
        self._press(question, "compare")
        self.page.locator(".compare-texts .modified .view-line").first.wait_for(
            timeout=8000
        )
        self.page.wait_for_timeout(300)
        self._press(self.page.locator(".compare-texts"), choice)

    def _saveThis(self, question):  # noqa: N802
        self._in_the_comparison(question, "saveThis")

    def _keepBoth(self, question):  # noqa: N802
        self._in_the_comparison(question, "keepBoth")

    def _other(self, question):
        """The own words go: those that the file does not have."""
        here = shown(self.page) + self.page.evaluate(KEPT_HERE)
        own = set(re.findall(WORD, here)) - set(
            re.findall(WORD, self.section.read_text())
        )
        choices = '[data-choice="takeTheirs"], [data-choice="giveUp"]'
        question.locator(choices).first.click(timeout=4000)
        self._press(question, "sureYes")
        self.given_up |= {word for word in own if word.startswith(self.name)}

    def _load(self, _question):
        self.load()

    def comes_to_rest(self):
        """The page asks some seconds after a load: until this browser keeps no word."""
        until = time.monotonic() + 90
        super().comes_to_rest()
        while self.page.evaluate(KEPT_HERE) and time.monotonic() < until:
            self.page.wait_for_timeout(500)
            super().comes_to_rest()


def _everything_below(folder):
    return " ".join(
        path.read_bytes().decode("utf-8", "ignore")
        for path in folder.rglob("*")
        if path.is_file()
    )


@pytest.mark.parametrize("seed", [1, 2, 3])
def test_with_every_answer_each_word_is_there_once_or_in_the_text_before(site, seed):  # noqa: F811
    # Arrange
    dice = random.Random(seed)
    players = [
        Answering(site.open(str(n)), name, dice, site.section)
        for n, name in ((1, "a"), (2, "b"))
    ]
    moves = ["write"] * 5 + ["write_above"] * 2 + ["load"] * 4 + ["cut"] * 2
    programs, play = [], []
    # Act
    for _ in range(40):
        who, move = dice.choice(players), dice.choice([*moves, "wait", "program"])
        play.append(f"{len(play)} {time.monotonic() % 1000:.1f} {who.name} {move}")
        if move == "program":
            programs.append(f"p{len(programs):02d};")
            _program_writes(site.section, programs[-1])
        else:
            getattr(who, move)(None)
        play[-1] += f" {len(who.words)} {who.answers}"
    for player in players:
        player.at_the_end = True
        player.comes_to_rest()
    # Assert
    written = site.section.read_text()
    paper = site.section.parents[2]
    before = _everything_below(paper / "runtime/.history")
    copies = " ".join(
        p.read_text() for p in site.section.parent.glob("introduction (*).tex")
    )
    given_up = players[0].given_up | players[1].given_up
    words = [*players[0].words, *players[1].words, *programs]
    doubled = {word for word in words if written.count(word) > 1}
    lost = {word for word in words if word not in written + before + copies} - given_up
    assert (doubled, lost) == (set(), set()), "\n".join(
        [*play, written, f"given up {sorted(given_up)}"]
    )


# EOF
