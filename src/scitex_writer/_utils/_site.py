"""Asking a site as a program of an account, over the address a browser shows.

The key goes to that site only: over https, or to this machine itself, and to no
address the site sends on to.
"""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from typing import Optional
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit

ANSWER_WITHIN_S = 30.0
#: A key goes over an open line only to this machine itself.
_HERE = {"localhost", "127.0.0.1", "::1"}


class NotAsked(ValueError):
    """The site was not asked, or did not do it. Says why."""


def api_address(page: str, name: str, with_key: bool = False, **more: str) -> str:
    """The address of ``api/<name>`` for the paper at the address ``page``."""
    where = urlsplit(page)
    if where.scheme not in ("http", "https") or not where.hostname:
        raise NotAsked("the address must begin with https:// and name a site")
    if with_key and where.scheme == "http" and where.hostname not in _HERE:
        raise NotAsked("the key would be readable on the way: use https://")
    chosen = [(key, value) for key, value in parse_qsl(where.query) if key == "project"]
    return urlunsplit(
        (
            where.scheme,
            where.netloc.rpartition("@")[2],
            f"{where.path.rpartition('/')[0]}/api/{name}",
            urlencode([*chosen, *more.items()]),
            "",
        )
    )


class _Stay(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *_words):
        return None


def ask(
    page: str, name: str, key: Optional[str], method="GET", body: Optional[dict] = None
) -> dict:
    """What the site answers. ``NotAsked`` when it refuses or is not there."""
    request = urllib.request.Request(
        api_address(page, name, bool(key)),
        data=None if body is None else json.dumps(body).encode(),
        method=method,
        headers={"Accept": "application/json", "Content-Type": "application/json"},
    )
    if key:
        request.add_header("Authorization", f"Bearer {key}")
    try:
        opener = urllib.request.build_opener(_Stay)
        with opener.open(request, timeout=ANSWER_WITHIN_S) as answer:
            return json.load(answer)
    except urllib.error.HTTPError as refusal:
        raise NotAsked(_reason(refusal)) from None
    except OSError:
        raise NotAsked("the site cannot be reached") from None
    except ValueError:
        raise NotAsked("the site does not answer as a Writer") from None


def _reason(refusal: urllib.error.HTTPError) -> str:
    try:
        return str(json.load(refusal)["error"])
    except (OSError, ValueError, KeyError, TypeError):
        return f"the site refuses ({refusal.code})"


# EOF
