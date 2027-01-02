"""The proposal route uses the project and account selected by Writer."""

import json
import os
from uuid import uuid4

import pytest

pytest.importorskip("django")

from django.test import Client, override_settings  # noqa: E402
from scitex_sdk.host import StoreAccess  # noqa: E402

from .test_approvals import METHODS, text  # noqa: E402, F401
from .test_together import host, urlpatterns  # noqa: E402, F401

WAY = "/apps/writer/api/proposals?project=17"


def _client(account):
    client = Client(HTTP_HOST="writer.example")
    client.cookies["account"] = account
    return client


def _submit(client, after="We observed sleep.", **headers):
    return client.post(
        WAY,
        {
            "base": client.get(WAY).json()["base"],
            "path": METHODS,
            "before": "We measured sleep.",
            "after": after,
            "thread": "thread-a",
            "author": "Untrusted name",
        },
        content_type="application/json",
        **headers,
    )


def _decide(client, proposal_id, decision="accept", **headers):
    return client.generic(
        "PATCH",
        WAY,
        json.dumps({"id": proposal_id, "decision": decision}),
        "application/json",
        **headers,
    )


def test_a_human_can_open_the_accepted_section(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    sent = _submit(ada).json()
    # Act
    decision = _decide(ada, sent["id"]).json()
    read = ada.get(f"{WAY}&revision={decision['revision']}&path={METHODS}")
    # Assert
    assert (sent["author"], sent["thread"], read.json()["text"], text.read_text()) == (
        "Ada (ada)",
        "thread-a",
        "We observed sleep.",
        "We measured sleep.",
    )


def test_an_agent_cannot_accept_the_proposal(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    sent = _submit(ada).json()
    # Act
    decision = _decide(ada, sent["id"], HTTP_AUTHORIZATION="Bearer ada")
    # Assert
    assert (decision.status_code, ada.get(WAY).json()["revisions"]) == (403, [])


def test_apply_returns_only_after_the_draft_has_the_change(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    number = _submit(ada).json()["id"]
    # Act
    decision = _decide(ada, number, "apply")
    # Assert
    assert (
        decision.status_code,
        decision.json()["state"],
        text.read_text(),
    ) == (200, "accept", "We observed sleep.")


def test_an_old_page_cannot_record_acceptance_before_writing(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    number = _submit(ada).json()["id"]
    # Act
    decision = _decide(ada, number, "take")
    # Assert
    assert (
        decision.status_code,
        ada.get(WAY).json()["proposals"][0]["state"],
        text.read_text(),
    ) == (409, "pending", "We measured sleep.")


def test_an_unsourced_result_is_visible_as_a_pending_proposal(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    sent = _submit(ada, "We observed sleep for 12 seconds.").json()
    # Act
    decision = _decide(ada, sent["id"])
    review = ada.get(WAY).json()
    # Assert
    assert (
        decision.status_code,
        review["proposals"][0]["state"],
        review["revisions"],
    ) == (
        422,
        "pending",
        [],
    )


class ManuscriptClaimStore:
    def __init__(self, access):
        self.access = access

    def store_access(self, project_id, request):
        return self.access


def test_a_verified_result_can_be_accepted_into_a_revision(text, host, clew_store):  # noqa: F811
    # Arrange
    import scitex_clew as clew

    from scitex_writer.claim import add

    study = host.paper.parent.parent
    (study / "pyproject.toml").write_text("[project]\nname = 'made-up-study'\n")
    raw = study / "raw.txt"
    raw.write_text("5\n7\n")
    output = host.paper / "duration.json"
    tenant = uuid4()
    scope = str(tenant)
    dsn = os.environ["SCITEX_STORE_DSN"]
    access = StoreAccess(tenant, dsn, scope, "writer_test")
    with clew.project_store(dsn, project_scope=scope):
        with clew.session(script_path=__file__) as run:
            run.record_input(str(raw))
            duration = sum(int(value) for value in raw.read_text().splitlines())
            output.write_text(json.dumps({"seconds": duration}))
            run.record_output(str(output))
        registered = add(
            str(host.paper),
            "duration",
            "value",
            {"value": duration},
            output_file=output.name,
            source_keys={"value": "/seconds"},
        )
    paragraph = r"We observed sleep for \clewval{duration} seconds."
    ada, bob = _client("ada"), _client("bob")
    # Act
    with override_settings(SCITEX_PROJECT_STORE=ManuscriptClaimStore(access)):
        sent = _submit(ada, paragraph).json()
        decision = _decide(bob, sent["id"])
        revision = decision.json().get("revision", "")
        accepted = bob.get(f"{WAY}&revision={revision}&path={METHODS}").json()
    # Assert
    assert (
        registered["success"],
        decision.status_code,
        accepted.get("text"),
        text.read_text(),
    ) == (True, 200, paragraph, "We measured sleep.")


def test_a_cited_result_stays_pending_without_a_claim_store(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    sent = _submit(ada, r"We observed sleep for \clewval{duration} seconds.").json()
    # Act
    decision = _decide(ada, sent["id"])
    review = ada.get(WAY).json()
    # Assert
    assert (
        decision.status_code,
        decision.json()["code"],
        review["proposals"][0]["state"],
        review["revisions"],
    ) == (422, "missing_source", "pending", [])


def test_a_reader_cannot_open_proposals(text):  # noqa: F811
    # Arrange
    rita = _client("rita")
    # Act
    reply = rita.get(WAY)
    # Assert
    assert reply.status_code == 403


def test_an_agent_submits_to_the_same_human_review(text):  # noqa: F811
    # Arrange
    ada = _client("ada")
    # Act
    response = _submit(ada, HTTP_AUTHORIZATION="Bearer ada")
    waiting = ada.get(WAY).json()["proposals"]
    # Assert
    assert (response.status_code, waiting[0]["agent"], waiting[0]["state"]) == (
        201,
        True,
        "pending",
    )
