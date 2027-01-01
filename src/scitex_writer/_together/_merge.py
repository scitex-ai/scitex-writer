"""What somebody else wrote into the file, as single edits for a text that has gone on meanwhile."""

from __future__ import annotations

from bisect import bisect_left
from collections import Counter
from difflib import SequenceMatcher
from typing import NamedTuple, Optional

Edit = tuple[int, int, str]
#: A changed piece longer than this is taken as a whole: comparing its letters would take too long.
LETTERS_AT_MOST = 4000
#: So many pairs of equal lines or letters are compared for one edit, all in
#: all. The time grows much faster than they do, and the whole site waits.
PAIRS_AT_MOST = 200_000
#: And so many steps: the lines, times those that both texts have.
STEPS_AT_MOST = 500_000
#: More edits than this are taken as one: each is a change of the shared text of its own.
EDITS_AT_MOST = 500


def alike(old, new) -> tuple[int, int]:
    """How much both have in common at the beginning, and behind that at the end."""
    most = min(len(old), len(new))
    head = _most(most, lambda n, m: old[n:m] == new[n:m])
    a, b = len(old), len(new)
    tail = _most(most - head, lambda n, m: old[a - m : a - n] == new[b - m : b - n])
    return head, tail


def _most(most: int, same) -> int:
    """The largest n for which all is the same up to n. Halves, for one by one is slow."""
    known = 0
    while known < most:
        size = most - known
        while size and not same(known, known + size):
            size //= 2
        if not size:
            break
        known += size
    return known


def _landmarks(old, new, size: int) -> list[tuple[int, int]]:
    """Places of the runs of ``size`` that both have exactly once, in one order."""

    def once(text) -> dict:
        found: dict = {}
        for n in range(len(text) - size + 1):
            run = text[n : n + size]
            run = run if isinstance(run, str) else tuple(run)
            found[run] = None if run in found else n
        return found

    there = once(new)
    both = [(n, there.get(run)) for run, n in once(old).items() if n is not None]
    ends: list[int] = []  # the longest row that goes forward in both texts
    last: list[tuple[int, int]] = []
    before: dict = {}
    for n, m in both:
        if m is None:
            continue
        k = bisect_left(ends, m)
        before[n, m] = last[k - 1] if k else None
        ends[k : k + 1], last[k : k + 1] = [m], [(n, m)]
    row, here = [], last[-1] if last else None
    while here:
        row.append(here)
        here = before[here]
    return row[::-1]


class Compare:
    """``SequenceMatcher`` between the first and the last difference, within a budget.

    What is too long for it is compared between landmarks: runs of ``run``
    lines, words or letters that both texts have exactly once.
    """

    def __init__(self):
        self.left, self.steps = PAIRS_AT_MOST, STEPS_AT_MOST
        #: A piece was taken as a whole, though parts of it may be equal.
        self.rough = False

    def __call__(self, old, new, run: int) -> list[tuple[int, int, int, int]]:
        """``(from, to, from in new, to in new)`` of each piece that differs."""
        found = self._within(old, new)
        if found is not None:
            return found
        result, i, k = [], 0, 0
        for n, m in [*_landmarks(old, new, run), (len(old), len(new))]:
            if n < i or m < k:
                continue  # inside what is known to be the same
            a, b = old[i:n], new[k:m]
            gap = self._within(a, b)
            if gap is None:
                self.rough = True
                head, tail = alike(a, b)
                gap = [(head, len(a) - tail, head, len(b) - tail)]
            result += [(i + p, i + q, k + r, k + s) for p, q, r, s in gap]
            same = _most(
                min(len(old) - n, len(new) - m),
                lambda p, q: old[n + p : n + q] == new[m + p : m + q],
            )
            i, k = n + same, m + same
        return result

    def _within(self, old, new) -> Optional[list[tuple[int, int, int, int]]]:
        """``None``: that would take too long."""
        head, tail = alike(old, new)
        a, b = old[head : len(old) - tail], new[head : len(new) - tail]
        if not a and not b:
            return []
        if not a or not b:
            return [(head, head + len(a), head, head + len(b))]
        in_a, in_b = Counter(a), Counter(b)
        pairs = sum(count * in_b[one] for one, count in in_a.items())
        steps = len(a) * sum(min(count, in_b[one]) for one, count in in_a.items())
        if pairs > self.left or steps > self.steps:
            return None
        self.left -= pairs
        self.steps -= steps
        return [
            (head + i, head + j, head + k, head + m)
            for tag, i, j, k, m in SequenceMatcher(None, a, b, False).get_opcodes()
            if tag != "equal"
        ]


def edits(old: str, new: str) -> list[Edit]:
    """``(from, to, text)`` that turn ``old`` into ``new``, the last place first."""
    return _edits(old, new, Compare())


def _edits(old: str, new: str, compare: Compare) -> list[Edit]:
    a, b = old.splitlines(True), new.splitlines(True)
    at = [0]
    for line in a:
        at.append(at[-1] + len(line))
    found = []
    for i, j, k, m in compare(a, b, 1):
        x, y = "".join(a[i:j]), "".join(b[k:m])
        if len(x) + len(y) > LETTERS_AT_MOST:
            compare.rough = compare.rough or bool(x and y)
            found.append((at[i], at[j], y))
            continue
        for p, q, r, s in compare(x, y, 8):
            found.append((at[i] + p, at[i] + q, y[r:s]))
    if len(found) > EDITS_AT_MOST:
        compare.rough = True
        head, tail = alike(old, new)
        return [(head, len(old) - tail, new[head : len(new) - tail])]
    return sorted(found, reverse=True)


class Plan(NamedTuple):
    """How a text that has gone on takes what another program wrote."""

    #: From the text before to the one now, at the places they have in the text that has gone on.
    edits: list[Edit]
    #: A word may come to another place than it had.
    rough: bool
    #: Something is taken away.
    removes: bool


def plan(before: str, now: str, mine: str) -> Plan:
    """May take a while, and needs only the three texts: it is for a thread."""
    found, compare = edits(before, now), Compare()
    removes = any(j > i for i, j, _ in found)
    return Plan(_moved(found, _edits(before, mine, compare)), compare.rough, removes)


def rebased(found: list[Edit], mine: str, later: str) -> list[Edit]:
    """The same edits when ``mine`` has become ``later``, by a few letters."""
    return found if mine == later else _moved(found, edits(mine, later))


def _moved(found: list[Edit], through: list[Edit]) -> list[Edit]:
    """``found`` at the places it has after the edits ``through``, both of one text."""
    through = through[::-1]
    starts, moved = [i for i, _, _ in through], [0]
    for i, j, text in through:
        moved.append(moved[-1] + len(text) - (j - i))

    def place(n: int) -> int:
        k = bisect_left(starts, n)
        if k and n < through[k - 1][1]:  # in the middle of what is no longer there
            return starts[k - 1] + moved[k - 1]
        return n + moved[k]

    return [(place(i), max(place(i), place(j)), text) for i, j, text in found]


def in_bytes(text: str, found: list[Edit]) -> list[Edit]:
    """The same edits with places counted in bytes, as pycrdt does. One way through the text."""
    at, last, size = {}, 0, 0
    for place in sorted({place for i, j, _ in found for place in (i, j)}):
        size += len(text[last:place].encode())
        at[place], last = size, place
    return [(at[i], at[j], new) for i, j, new in found]
