#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""The emit seam (§4) — annotation → channel notification.

PROVISIONAL RAIL. The design doc (§4) recommends scitex-cards card events
as the durable notification rail, but the exact contract (card model,
body schema, resolve/close semantics) is pending **scitex-agentic-journal
ratification** (§5.4). This module keeps the whole mechanism behind a
single ``emit()`` function so the rail is a swappable impl detail, not an
API change. Do NOT hard-couple callers to scitex-cards.

Spike 0 behaviour: ``emit()`` PERSISTS the record (``_store``, on the shared
``scitex_dev.store`` primitive) and POSTS a one-line ``comment_task`` to the
manuscript's owning card. Both steps are fail-soft on the notify side — a
failed post never fails the persist (§3, POST sequence step 4).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any, Dict, Optional, Tuple, Union

from ._record import Annotation
from ._store import persist as _persist

PathLike = Union[str, Path]

# Provisional default card-id template (§4). One card per manuscript
# project; swappable once agentic-journal ratifies the card model.
_CARD_ID_TEMPLATE = "writer-annotations-{project}"
_EMIT_AUTHOR = "scitex-writer"


def default_card_id(project: str) -> str:
    """The provisional owning-card id for a manuscript project (§4).

    ``project`` is the manuscript project DIRECTORY — callers pass a path so
    two manuscripts sharing a basename stay distinct in the store. A card id
    has to stay short and human-typeable, so only the basename goes in it.
    """
    return _CARD_ID_TEMPLATE.format(project=Path(project).name)


def render_summary(record: Dict[str, Any]) -> str:
    """One-line human-readable render of an annotation (§4)."""
    text = ((record.get("payload") or {}).get("text") or "").strip()
    if len(text) > 120:
        text = text[:117] + "..."
    return (
        f"[annotation] p{record.get('page')} {record.get('kind')} "
        f'@ {record.get("source_ref")} — "{text}" '
        f"(id={record.get('annotation_id')})"
    )


def _notify(
    record: Dict[str, Any],
    *,
    card_id: str,
    store: Optional[PathLike] = None,
) -> Tuple[bool, Optional[str]]:
    """PROVISIONAL: post the annotation summary to a scitex-cards card.

    Returns ``(notified, notify_error)``. The scitex-cards import is LAZY so
    the module still imports where scitex-cards is absent (e.g. CI). This is
    fail-soft for PERSISTENCE (a failed notify never rolls back the row)
    but NOT silent: the reason is surfaced to the caller as ``notify_error``
    (no swallowed exception). ``store`` lets tests point at a tmp
    store so the real shared one is never written.
    """
    try:
        from scitex_cards import comment_task
    except ImportError:
        return False, "scitex-cards not installed — notification rail unavailable"

    try:
        comment_task(
            store,
            task_id=card_id,
            text=render_summary(record),
            by=_EMIT_AUTHOR,
        )
        return True, None
    except Exception as exc:  # noqa: BLE001 — surfaced, not swallowed
        return False, f"comment_task failed: {exc}"


def emit(
    annotation: Annotation,
    *,
    project: str,
    card_id: Optional[str] = None,
    store: Optional[PathLike] = None,
    on_board: bool = True,
) -> Dict[str, Any]:
    """Persist the annotation, then emit the provisional notification.

    ``project`` is both the store scope and the card-id source. Returns
    ``{annotation_id, source_ref, persisted, notified, notify_error}``.
    ``notified`` is fail-soft (§3 step 4): a failed notify still returns a
    persisted record, and ``notify_error`` names WHY (never silent).
    ``on_board=False`` keeps the comment with the paper and touches no card.
    """
    record = _persist(annotation, project=project)
    notified, notify_error = False, "this server sends comments to no card"
    if on_board:
        target_card = card_id or default_card_id(project)
        notified, notify_error = _notify(record, card_id=target_card, store=store)
    return {
        "annotation_id": record["annotation_id"],
        "source_ref": record["source_ref"],
        "persisted": True,
        "notified": notified,
        "notify_error": notify_error,
    }
