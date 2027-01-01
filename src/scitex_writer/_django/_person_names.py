"""Under which name the browser keeps the unsaved text of a person.

The page puts it before every text it keeps, so nobody else at the same browser
is shown it. A name made from the server's key would change with that key, and the
text would be out of sight. A host with accounts can therefore name a function::

    SCITEX_WRITER_PERSON_NAMES = "path.to.function"  # function(request) -> list[str]

It gives the words of the signed-in person: the one to use now first, then those
the page had before. A word is 16 to 200 characters and best a random one, made
once for each account. With an empty list the page keeps nothing. When the function
fails or takes long it keeps nothing either, and says so. Without the setting the name
is made from the key. Nothing that the browser sends is asked.
"""

from __future__ import annotations

import hashlib
import json
import threading
import time
from dataclasses import dataclass, field
from typing import Optional

from django.conf import settings
from django.db import connections
from django.utils.crypto import salted_hmac
from django.utils.module_loading import import_string
from scitex_logging import getLogger

from ._host_boundary import standalone

logger = getLogger(__name__)

#: The page does not wait longer for the host.
ANSWERS_WITHIN_S = 3.0
_LENGTHS = range(16, 201)
#: A host that hangs is not asked by more requests than these at once. The others
#: wait for a free place, within the same time.
_asking = threading.BoundedSemaphore(4)


@dataclass(frozen=True)
class Names:
    #: Empty: the page keeps nothing, and shows nothing of before.
    now: str
    earlier: list[str] = field(default_factory=list)
    #: False: the host gave no answer. The page says that it keeps nothing.
    sure: bool = True


def names_of(request) -> Names:
    if standalone():
        return Names("local")
    account = getattr(getattr(request, "user", None), "pk", None)
    if account is None:
        return Names("")
    today = from_the_key(account)
    if not getattr(settings, "SCITEX_WRITER_PERSON_NAMES", None):
        return Names(today)
    words = _from_the_host(request)
    if not words:
        return Names("", sure=words is not None)
    now, *before = [_made(account, word) for word in words]
    # An earlier word was used as it is, or like the one of now.
    earlier = dict.fromkeys([*words[1:], *before, today])
    earlier.pop(now, None)
    return Names(now, list(earlier))


def from_the_key(account) -> str:
    """The name without the setting. It changes when the key of the server does."""
    return salted_hmac("scitex_writer.unsaved-text", str(account)).hexdigest()


def _made(account, word: str) -> str:
    """Two accounts have two names, also when the host gives them the same word."""
    text = json.dumps(["scitex_writer.person", str(account), word])
    return hashlib.sha256(text.encode()).hexdigest()


def _from_the_host(request) -> Optional[list[str]]:
    """The words, or None when there is no answer that can be used."""
    until = time.monotonic() + ANSWERS_WITHIN_S
    if not _asking.acquire(timeout=ANSWERS_WITHIN_S):
        logger.warning("the names of a person: too many ask at once")
        return None
    said = []

    def ask():
        try:
            of_the_host = import_string(settings.SCITEX_WRITER_PERSON_NAMES)
            said.append(list(of_the_host(request)))
        except Exception as error:  # whatever the host's function can raise
            logger.warning("the names of a person: %s", type(error).__name__)
        finally:
            connections.close_all()  # those of this thread
            _asking.release()

    thread = threading.Thread(target=ask, daemon=True)
    thread.start()
    thread.join(max(0.0, until - time.monotonic()))
    if not said or not all(_is_word(word) for word in said[0]):
        return None
    return said[0]


def _is_word(word) -> bool:
    return isinstance(word, str) and len(word) in _LENGTHS
