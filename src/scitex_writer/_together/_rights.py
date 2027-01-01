"""What a host says about one person and one paper."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Rights:
    """``None`` in place of it: the person may not see the paper.

    An agent comes in by the same door, with the rights of the one it works for.
    """

    name: str
    may_write: bool
    is_agent: bool = False
    #: The host's own word for the account, for the record. Never sent to a page.
    account: str = ""
