"""Serialize Writer source saves with the publication of an accepted revision."""

from contextlib import contextmanager
from os import W_OK, access, getpid
from pathlib import Path
from stat import S_ISREG
from threading import local
from time import monotonic, sleep

from scitex_sdk.file_versions import FileBusy
from scitex_sdk.files_below import open_folder_below
from scitex_sdk.host import CapabilityUnavailable

from ._in_use import hide_from_git

try:
    import fcntl
except ImportError:
    fcntl = None

FOLDER = "runtime/.proposal-lock"
_owners = local()


class RuntimeClosed(PermissionError):
    """This account may not write in ``runtime``; nothing was saved."""

    def __init__(self):
        super().__init__(
            "Nothing was saved: this account may not write in the folder "
            '"runtime" of the paper. Ask whoever owns the paper to allow it, '
            "then save again."
        )


def _make_place(paper):
    try:
        hide_from_git(paper, FOLDER)
        with open_folder_below(paper, FOLDER):
            pass
    except PermissionError as error:
        raise RuntimeClosed from error


def has_no_place_for_revisions(paper):
    """Whether this paper cannot keep a proposal, so nothing is published over a save.

    A link in the place of ``runtime`` is not such a paper: it is refused.
    """
    paper = Path(paper)
    try:
        return S_ISREG((paper / FOLDER).parent.lstat().st_mode)
    except FileNotFoundError:
        return not access(paper, W_OK)


@contextmanager
def manuscript_lock(paper, *, required=True):
    """Serialize writers, sharing an acquired lock within one thread."""
    if fcntl is None:
        if required:
            raise CapabilityUnavailable("This system cannot lock the manuscript")
        yield
        return
    paper = Path(paper).resolve()
    key = (getpid(), paper)
    held = getattr(_owners, "papers", None)
    if held is None:
        held = _owners.papers = set()
    if key in held:
        # A table or figure save replaces its media during the caption update.
        # Opening the lock again would contend with our own file descriptor.
        yield
        return
    _make_place(paper)
    with open_folder_below(paper, FOLDER) as folder:
        end = monotonic() + 5
        while True:
            try:
                fcntl.flock(folder, fcntl.LOCK_EX | fcntl.LOCK_NB)
                break
            except BlockingIOError:
                if monotonic() >= end:
                    raise FileBusy("manuscript") from None
                sleep(0.02)
            except OSError as exc:
                if required:
                    raise CapabilityUnavailable(
                        "This system cannot lock the manuscript"
                    ) from exc
                yield
                return
        held.add(key)
        try:
            yield
        finally:
            held.remove(key)
            fcntl.flock(folder, fcntl.LOCK_UN)
