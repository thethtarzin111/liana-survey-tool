"""POST /api/v1/integrations/liana-automation/segments/{id}/send: an audience segment
(Results -> Segment builder) goes to LianaAutomation, each reader once. Needs a
migrated Postgres reached as the app role; removes what it made."""

import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from liana_connector.api import app
from liana_connector.automation import routes
from liana_survey_shared.db import ping, tenant_connection

DEMO_TENANT = UUID("00000000-0000-4000-8000-000000000001")
DEMO_USER = UUID("00000000-0000-4000-8000-000000000101")
HEADERS = {"X-Tenant-Id": str(DEMO_TENANT), "X-User-Id": str(DEMO_USER)}
pytestmark = pytest.mark.skipif(
    not os.environ.get("REQUIRE_DB") and not ping(), reason="no database (set DATABASE_URL)"
)
URL = "/api/v1/integrations"
DEMO = {"host": "demo", "client_id": "demo-client", "client_secret": "demo-secret"}


class Directory:
    """A fake LianaMailer: contact.<id>@example.com, 999 is unknown."""

    def email_for(self, contact_id):
        from liana_connector.ports.contact_directory import ContactNotFound

        if contact_id == "999":
            raise ContactNotFound(contact_id)
        return f"contact.{contact_id}@example.com"


class Recording:
    """A LianaAutomation that accepts everything and records what it got."""

    def __init__(self):
        self.bodies = []

    def import_events(self, body):
        self.bodies.append(body)
        return 'HTTP 200 {"succeed": true} (test)'


def _clean():
    with tenant_connection(DEMO_TENANT) as conn:
        conn.execute("delete from integrations")
        conn.execute("delete from integration_events where test or verb = 'survey_segment'")
        conn.execute("delete from surveys where title = 'Survey tool (test) segments'")


def _add_member(conn, segment_id, survey_id, contact_ref, n):
    response_id = conn.execute(
        """insert into responses (tenant_id, survey_id, link_token_hash, contact_ref)
           values (%s, %s, %s, %s) returning id""",
        (DEMO_TENANT, survey_id, f"seg-send-{n}-{uuid4()}", contact_ref),
    ).fetchone()[0]
    conn.execute(
        """insert into audience_segment_members (segment_id, tenant_id, response_id, contact_ref)
           values (%s, %s, %s, %s)""",
        (segment_id, DEMO_TENANT, response_id, contact_ref),
    )


@pytest.fixture
def segment():
    """A saved segment with three members: a known contact, one LianaMailer does not
    know (999) and an id that can't be a contact (abc)."""
    _clean()
    with tenant_connection(DEMO_TENANT) as conn:
        survey_id = conn.execute(
            """insert into surveys (tenant_id, title, type, status)
               values (%s, 'Survey tool (test) segments', 'nps', 'live') returning id""",
            (DEMO_TENANT,),
        ).fetchone()[0]
        segment_id = conn.execute(
            """insert into audience_segments (tenant_id, survey_id, key, name, rule)
               values (%s, %s, 'survey-tool-test-detractors', 'Unhappy: Price',
                       '{"answer_group": "detractors"}') returning id""",
            (DEMO_TENANT, survey_id),
        ).fetchone()[0]
        for n, ref in enumerate(["4084399", "999", "abc"]):
            _add_member(conn, segment_id, survey_id, ref, n)
    yield {"id": segment_id, "survey_id": survey_id}
    app.dependency_overrides.clear()
    _clean()


@pytest.fixture
def api():
    return TestClient(app, headers=HEADERS)


def _connect(api):
    api.put(f"{URL}/liana-automation", json=DEMO)
    api.post(f"{URL}/liana-automation/test")
    api.patch(f"{URL}/liana-automation", json={"channel_id": "demo-1"})


def test_each_reader_is_sent_once(api, segment):
    _connect(api)
    liana = Recording()
    app.dependency_overrides[routes.contact_directory] = Directory
    app.dependency_overrides[routes.client_factory] = lambda: lambda *args: liana
    send = f"{URL}/liana-automation/segments/{segment['id']}/send"

    first = api.post(send).json()
    assert (first["sent"], first["skipped"], first["failed"], first["remaining"]) == (1, 2, 0, 0)
    # Sent with the address looked up; only the segment and the survey, no answers.
    ((body,),) = [b["data"] for b in liana.bodies]
    assert body["identity"] == {"email": "contact.4084399@example.com"}
    assert body["events"] == [
        {
            "verb": "survey_segment",
            "items": {
                "segment_key": "survey-tool-test-detractors",
                "segment_name": "Unhappy: Price",
                "survey_id": str(segment["survey_id"]),
                "survey_name": "Survey tool (test) segments",
            },
        }
    ]
    # The sync log keeps the contact id, never the address.
    log = api.get(f"{URL}/liana-automation/events").json()
    assert sorted((e["verb"], e["status"]) for e in log) == [
        ("survey_segment", "sent"),
        ("survey_segment", "skipped"),
        ("survey_segment", "skipped"),
    ]
    assert "contact.4084399@example.com" not in str(log)

    # A second press sends nothing; a new reader in the segment is sent on the next.
    again = api.post(send).json()
    assert (again["sent"], again["skipped"], again["remaining"]) == (0, 0, 0)
    with tenant_connection(DEMO_TENANT) as conn:
        _add_member(conn, segment["id"], segment["survey_id"], "5000001", 9)
    new = api.post(send).json()
    assert (new["sent"], new["remaining"]) == (1, 0)
    assert len(liana.bodies) == 2
    with tenant_connection(DEMO_TENANT) as conn:
        sent_at = conn.execute(
            "select last_sent_at from audience_segments where id = %s", (segment["id"],)
        ).fetchone()[0]
    assert sent_at is not None


def test_nothing_is_sent_without_a_connection_or_contact_lookup(api, segment):
    send = f"{URL}/liana-automation/segments/{segment['id']}/send"
    assert api.post(send).status_code == 404  # not connected at all
    api.put(f"{URL}/liana-automation", json=DEMO)
    api.patch(f"{URL}/liana-automation", json={"channel_id": "demo-1"})
    untested = api.post(send)
    assert untested.status_code == 409 and "not connected" in untested.json()["detail"]
    api.post(f"{URL}/liana-automation/test")
    # The tests' settings have no LIANAMAILER_API_*: readers can't be named.
    no_lookup = api.post(send)
    assert no_lookup.status_code == 409 and "LianaMailer" in no_lookup.json()["detail"]
    with tenant_connection(DEMO_TENANT) as conn:
        waiting = conn.execute(
            "select count(*) from audience_segment_members where segment_id = %s "
            "and event_id is null",
            (segment["id"],),
        ).fetchone()[0]
    assert waiting == 3


def test_an_unknown_segment_is_not_found(api, segment):
    _connect(api)
    app.dependency_overrides[routes.contact_directory] = Directory
    assert api.post(f"{URL}/liana-automation/segments/{uuid4()}/send").status_code == 404


def test_a_member_gets_one_event_however_often_it_is_claimed(segment):
    from psycopg.rows import dict_row

    from liana_connector.automation import repo

    with tenant_connection(DEMO_TENANT) as conn:
        conn.row_factory = dict_row
        member = conn.execute(
            "select response_id from audience_segment_members where segment_id = %s limit 1",
            (segment["id"],),
        ).fetchone()
        args = (DEMO_TENANT, segment["id"], member["response_id"], {"events": []}, "pending", None)
        first = repo.claim_member(conn, *args)
        assert first["status"] == "pending" and first["verb"] == "survey_segment"
        # The second press (a double click) gets nothing and makes no event.
        assert repo.claim_member(conn, *args) is None
        events = conn.execute(
            "select count(*) as n from integration_events where segment_id = %s", (segment["id"],)
        ).fetchone()["n"]
        linked = conn.execute(
            "select event_id from audience_segment_members where response_id = %s",
            (member["response_id"],),
        ).fetchone()["event_id"]
    assert events == 1 and linked == first["id"]


class Refusing:
    """A LianaMailer that refuses the API account, as in December 2026."""

    def email_for(self, contact_id):
        from liana_connector.ports.contact_directory import DirectoryNotSetUp

        raise DirectoryNotSetUp('LianaMailer does not accept the API account: "Invalid customer"')


def test_a_reader_whose_lookup_failed_is_sent_by_retry_and_never_twice(api, segment):
    _connect(api)
    liana = Recording()
    app.dependency_overrides[routes.client_factory] = lambda: lambda *args: liana
    send = f"{URL}/liana-automation/segments/{segment['id']}/send"

    with tenant_connection(DEMO_TENANT) as conn:
        # No address kept from an earlier test: this send must ask LianaMailer.
        conn.execute("delete from lianamailer_contacts where contact_id in ('4084399', '999')")
    app.dependency_overrides[routes.contact_directory] = Refusing
    first = api.post(send).json()
    # 4084399 and 999 wait for their address; abc is no LianaMailer id, so skipped.
    assert (first["sent"], first["failed"], first["skipped"]) == (0, 2, 1)
    log = api.get(f"{URL}/liana-automation/events").json()
    failed = {e["payload"]["identity"]["lianamailer_id"]: e for e in log if e["status"] == "failed"}
    assert sorted(failed) == ["4084399", "999"]
    assert "Invalid customer" in failed["4084399"]["last_error"]
    assert failed["4084399"]["attempts"] == 0
    assert liana.bodies == []

    # Fixed: Retry looks the address up again and sends it.
    app.dependency_overrides[routes.contact_directory] = Directory
    retried = api.post(f"{URL}/events/{failed['4084399']['id']}/retry").json()
    assert retried["status"] == "sent"
    # A contact LianaMailer doesn't know is "not sent", not failed.
    unknown = api.post(f"{URL}/events/{failed['999']['id']}/retry").json()
    assert (unknown["status"], unknown["last_error"]) == (
        "skipped",
        "Not sent: contact not found in LianaMailer (r=999).",
    )
    assert [b["data"][0]["identity"] for b in liana.bodies] == [
        {"email": "contact.4084399@example.com"}
    ]
    # Send again: the reader was sent by Retry, so nothing goes twice.
    again = api.post(send).json()
    assert (again["sent"], again["failed"], again["remaining"]) == (0, 0, 0)
    assert len(liana.bodies) == 1
