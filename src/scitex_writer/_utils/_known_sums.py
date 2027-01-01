"""The sums of files, without reading again what nobody touched.

Whoever looks at a page wants to know whether a paper is still the approved
one. All its figures would be read for each look. The system says when a file
was last written, and no ordinary program can turn that time back.
"""

from __future__ import annotations

import hashlib
import os
import time
from collections import OrderedDict
from threading import Lock
from typing import BinaryIO

#: A file written just now may be written again at what the clock of the disk
#: calls the same moment. Its sum is not kept yet.
SETTLED_S = 2.0
AT_MOST = 20_000


class KnownSums:
    def __init__(self, settled_s: float = SETTLED_S, at_most: int = AT_MOST):
        self._settled_s, self._at_most = settled_s, at_most
        self._known: OrderedDict[tuple, tuple[tuple, str]] = OrderedDict()
        self._lock = Lock()

    def of(self, stream: BinaryIO) -> str:
        """The sum of an open file, read from its beginning."""
        state = os.fstat(stream.fileno())
        file = (state.st_dev, state.st_ino)
        written = (state.st_size, state.st_mtime_ns, state.st_ctime_ns)
        with self._lock:
            known = self._known.get(file)
        if known and known[0] == written:
            return known[1]
        found = hashlib.sha256(stream.read()).hexdigest()
        if time.time() - state.st_ctime >= self._settled_s:
            with self._lock:
                self._known[file] = (written, found)
                self._known.move_to_end(file)
                while len(self._known) > self._at_most:
                    self._known.popitem(last=False)
        return found


# EOF
