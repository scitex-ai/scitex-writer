#!/usr/bin/env python3
# File: src/scitex_writer/rounding/_state.py

r"""The settings of siunitx that hold at one place, and who chose them."""

import re
from dataclasses import dataclass, replace

from ._number import Rounding
from ._tex import settings


@dataclass(frozen=True)
class State:
    rule: Rounding = Rounding()
    #: Who chose the kind of rounding and the number of figures.
    mode_by_author: bool = False
    precision_by_author: bool = False
    #: The template's line was read before.
    old_line: bool = False
    #: The author said how a comma is read or printed.
    comma_by_author: bool = False
    comma_ignored: bool = False

    @property
    def relies(self) -> bool:
        """One of the two is the author's, the other the template's."""
        return (
            self.old_line
            and self.rule.mode in ("figures", "places")
            and self.mode_by_author != self.precision_by_author
        )

    def after(self, given: str, by_author: bool) -> "State":
        """The state after these settings of ``\\sisetup`` or an option."""
        state = self
        for key, value in settings(given):
            rule = state.rule
            if key == "round-mode":
                rule = replace(rule, mode=value)
                state = replace(state, mode_by_author=by_author)
            elif key == "round-precision" and re.fullmatch(r"-?\d{1,3}", value):
                rule = replace(rule, precision=int(value))
                state = replace(state, precision_by_author=by_author)
            elif key == "round-pad":
                rule = replace(rule, pad=value == "true")
            elif key == "round-half":
                rule = replace(rule, even=value == "even")
            elif key == "parse-numbers":
                rule = replace(rule, parse=value == "true")
            elif key in ("input-ignore", "input-decimal-markers"):
                state = replace(state, comma_by_author=True)
                if key == "input-ignore":
                    state = replace(state, comma_ignored="," in value)
            elif key == "output-decimal-marker":
                state = replace(state, comma_by_author="," in value)
            state = replace(state, rule=rule)
        return state


__all__ = ["State"]

# EOF
