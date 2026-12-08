"""backend/scripts/link_demo_readers.py on the seeded showcase survey: the "Unhappy: Price"
readers get real test contacts, a second run changes nothing, and too few test contacts
stop it before anything is written. Needs the seeded database (DATABASE_URL); puts the
seed's contact ids back afterwards."""

import os

import pytest
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb

from backend.scripts import link_demo_readers as script
from liana_survey_shared.db import ping, tenant_connection

pytestmark = pytest.mark.skipif(
    not os.environ.get("REQUIRE_DB") and not ping(), reason="no database (set DATABASE_URL)"
)
TENANT = script.DEMO_TENANT
SURVEY = script.SHOWCASE_SURVEY


class FakeLists:
    """A LianaMailer list: 20 test contacts and 5 other people, ids 9000001...."""

    def members(self, list_id, limit):
        return [str(9000001 + i) for i in range(25)][:limit]

    def emails(self, ids):
        return {
            cid: (f"test.reader{cid}@example.com" if int(cid) <= 9000020 else f"p{cid}@example.org")
            for cid in ids
        }


@pytest.fixture
def readers():
    """The seed's price readers and their contact ids, put back after the test."""
    with tenant_connection(TENANT) as conn:
        conn.row_factory = dict_row
        before = conn.execute(script._READERS, {"survey": SURVEY}).fetchall()
    if not before:
        pytest.skip("the showcase survey is not seeded")
    yield before
    with tenant_connection(TENANT) as conn:
        for row in before:
            params = (row["contact_ref"], row["id"])
            conn.execute("update responses set contact_ref = %s where id = %s", params)
            conn.execute(
                "update contact_requests set contact_ref = %s where response_id = %s", params
            )


def test_only_test_addresses_are_used():
    contacts = script.test_contacts(FakeLists(), 1)
    assert len(contacts) == 20
    assert all(
        email.startswith("test.") and email.endswith("@example.com") for _, email in contacts
    )


def test_links_each_reader_once_and_a_second_run_changes_nothing(readers):
    contacts = script.test_contacts(FakeLists(), 1)
    with tenant_connection(TENANT) as conn:
        conn.row_factory = dict_row
        links = script.plan(conn, contacts)
        assert script.apply(conn, links) == len(readers)
    assert len(readers) == 14  # the seed's "Unhappy: Price"
    with tenant_connection(TENANT) as conn:
        conn.row_factory = dict_row
        after = conn.execute(script._READERS, {"survey": SURVEY}).fetchall()
        # The same readers (answers unchanged), each with a different test contact.
        assert [r["id"] for r in after] == [r["id"] for r in readers]
        assert [r["contact_ref"] for r in after] == [cid for cid, _ in contacts[: len(readers)]]
        again = script.plan(conn, contacts)
        assert script.apply(conn, again) == 0


def test_a_failed_segment_event_is_moved_to_the_new_contact_for_retry(readers):
    first = readers[0]
    with tenant_connection(TENANT) as conn:
        segment = conn.execute(
            """insert into audience_segments (tenant_id, survey_id, key, name, rule)
               values (%s, %s, 'survey-tool-test-link', 'Survey tool (test) link',
                       '{"answer_group": "detractors"}') returning id""",
            (TENANT, SURVEY),
        ).fetchone()[0]
        event = conn.execute(
            """insert into integration_events (tenant_id, verb, payload, test, segment_id,
                                               status, last_error)
               values (%s, 'survey_segment', %s, false, %s, 'skipped', 'not found')
               returning id""",
            (TENANT, Jsonb({"identity": {"lianamailer_id": first["contact_ref"]}}), segment),
        ).fetchone()[0]
        conn.execute(
            """insert into audience_segment_members
                 (segment_id, tenant_id, response_id, contact_ref, event_id)
               values (%s, %s, %s, %s, %s)""",
            (segment, TENANT, first["id"], first["contact_ref"], event),
        )
    try:
        with tenant_connection(TENANT) as conn:
            conn.row_factory = dict_row
            script.apply(conn, script.plan(conn, script.test_contacts(FakeLists(), 1)))
            row = conn.execute(
                "select payload, status, last_error from integration_events where id = %s",
                (event,),
            ).fetchone()
            member = conn.execute(
                "select contact_ref from audience_segment_members where event_id = %s", (event,)
            ).fetchone()
        assert row["payload"]["identity"] == {"lianamailer_id": "9000001"}
        assert (row["status"], row["last_error"]) == ("failed", script.LINKED)
        assert member["contact_ref"] == "9000001"
    finally:
        with tenant_connection(TENANT) as conn:
            conn.execute("delete from integration_events where id = %s", (event,))
            conn.execute("delete from audience_segments where id = %s", (segment,))


def test_too_few_test_contacts_stop_before_anything_is_written(readers):
    few = script.test_contacts(FakeLists(), 1)[:5]
    with tenant_connection(TENANT) as conn:
        conn.row_factory = dict_row
        with pytest.raises(script.Stop, match="5 usable test contacts .* 14 readers"):
            script.plan(conn, few)
        unchanged = conn.execute(script._READERS, {"survey": SURVEY}).fetchall()
    assert unchanged == readers
