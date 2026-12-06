"""LianaMailer send lists, survey history and the rest period, with a fake LianaMailer.
Needs a migrated Postgres reached as the app role; removes what it made."""

import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient

from liana_connector.adapters.lianamailer.lists import DemoLists, NoLists
from liana_connector.api import app
from liana_connector.mailer import domain, routes
from liana_survey_shared.db import ping, tenant_connection

DEMO_TENANT = UUID("00000000-0000-4000-8000-000000000001")
DEMO_USER = UUID("00000000-0000-4000-8000-000000000101")
HEADERS = {"X-Tenant-Id": str(DEMO_TENANT), "X-User-Id": str(DEMO_USER)}
pytestmark = pytest.mark.skipif(
    not os.environ.get("REQUIRE_DB") and not ping(), reason="no database (set DATABASE_URL)"
)
URL = "/api/v1/integrations/lianamailer"
PREFIX = "Survey tool (test) mailer"
MEMBERS, VOLUNTEERS = 501, 502  # 10001-10040 and 10031-10050


class FakeLists(DemoLists):
    """The demo LianaMailer, with its own made lists for each test."""

    def __init__(self):
        self._made = {}


def _clean():
    with tenant_connection(DEMO_TENANT) as conn:
        conn.execute("delete from surveys where title like %s", (PREFIX + "%",))
        conn.execute("delete from survey_contact_rules")


def _survey(title, status="live"):
    with tenant_connection(DEMO_TENANT) as conn:
        return conn.execute(
            """insert into surveys (tenant_id, title, type, status) values (%s, %s, 'nps', %s)
               returning id""",
            (DEMO_TENANT, f"{PREFIX} {title}", status),
        ).fetchone()[0]


def _answer(survey_id, contact_ref):
    with tenant_connection(DEMO_TENANT) as conn:
        conn.execute(
            """insert into responses (tenant_id, survey_id, link_token_hash, contact_ref)
               values (%s, %s, %s, %s)""",
            (DEMO_TENANT, survey_id, f"mailer-{uuid4()}", contact_ref),
        )


@pytest.fixture
def mailer():
    _clean()
    fake = FakeLists()
    app.dependency_overrides[routes.mailing_lists] = lambda: fake
    yield fake
    app.dependency_overrides.clear()
    _clean()


@pytest.fixture
def api():
    return TestClient(app, headers=HEADERS)


def test_no_repeat_surveys_and_a_rest_period(api, mailer):
    a, b = _survey("A"), _survey("B")
    assert api.get(f"{URL}/settings").json() == {"rest_days": 30, "set_up": True}
    assert {"id": MEMBERS, "name": "Members (demo)", "members": 40} in api.get(
        f"{URL}/lists"
    ).json()

    # Survey A to the members: nobody has been surveyed yet.
    check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert (check["members"], check["this_survey"], check["recently"], check["eligible"]) == (
        40,
        0,
        0,
        40,
    )
    made = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert made.status_code == 201, made.text
    sent = made.json()
    assert (sent["status"], sent["invited"], sent["source_list_name"]) == (
        "ready",
        40,
        "Members (demo)",
    )
    assert sent["list_name"].startswith(f"Survey tool: {PREFIX} A – Members (demo) (")
    assert len(mailer._made[sent["list_id"]]["emails"]) == 40
    assert "@" not in made.text  # addresses are never returned

    # The same survey again: everyone got it already.
    again = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert (again["this_survey"], again["eligible"]) == (40, 0)
    assert api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}).status_code == 409

    # Survey B to the volunteers: 10 of them got A today, within the rest period.
    _answer(b, "10050")  # one answered B from a newsletter already
    check_b = api.post(f"{URL}/surveys/{b}/audience", json={"list_id": VOLUNTEERS}).json()
    assert (
        check_b["members"],
        check_b["this_survey"],
        check_b["recently"],
        check_b["eligible"],
    ) == (
        20,
        1,
        10,
        9,
    )
    assert check_b["recent_surveys"] == [
        {"survey_id": str(a), "title": f"{PREFIX} A", "contacts": 10}
    ]

    # Rest period off: only those who got B already are left out.
    assert api.put(f"{URL}/settings", json={"rest_days": 0}).json()["rest_days"] == 0
    off = api.post(f"{URL}/surveys/{b}/audience", json={"list_id": VOLUNTEERS}).json()
    assert (off["recently"], off["eligible"]) == (0, 19)
    assert api.put(f"{URL}/settings", json={"rest_days": 400}).status_code == 422

    # How many of the asked answered.
    _answer(a, "10001")
    (listed,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert (listed["invited"], listed["answered"]) == (40, 1)


def test_a_contacts_survey_history(api, mailer):
    a = _survey("A")
    api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    found = api.post(f"{URL}/contact-history", json={"email": "Contact.10035@example.com"}).json()
    assert (found["contact_id"], found["contact"], found["rest_days"]) == (
        "10035",
        "co…@example.com",
        30,
    )
    assert [(s["title"], s["answered_at"]) for s in found["surveys"]] == [(f"{PREFIX} A", None)]
    assert found["rest_until"] is not None
    by_id = api.post(f"{URL}/contact-history", json={"contact_id": "10045"}).json()
    assert (by_id["surveys"], by_id["rest_until"]) == ([], None)
    assert (
        api.post(f"{URL}/contact-history", json={"email": "nobody@elsewhere.fi"}).status_code == 404
    )
    assert api.post(f"{URL}/contact-history", json={"email": "nope"}).status_code == 422
    assert api.post(f"{URL}/contact-history", json={"contact_id": "abc"}).status_code == 422
    assert api.post(f"{URL}/contact-history", json={"contact_id": "²"}).status_code == 422


def test_an_outage_is_not_reported_as_an_unknown_contact(api, mailer):
    from liana_connector.ports.contact_directory import DirectoryUnavailable

    def down(*args):
        raise DirectoryUnavailable("LianaMailer answered 503. Try again later.")

    mailer.contact_by_email = down
    r = api.post(f"{URL}/contact-history", json={"email": "contact.10001@example.com"})
    assert r.status_code == 502 and "503" in r.json()["detail"]


def test_a_send_list_that_was_not_sent_can_be_forgotten(api, mailer):
    a = _survey("A")
    sent = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}).json()
    assert api.delete(f"{URL}/send-lists/{sent['id']}").status_code == 204
    assert api.delete(f"{URL}/send-lists/{sent['id']}").status_code == 404
    # A list with answers was sent: it can't be forgotten.
    again = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}).json()
    _answer(a, "10001")
    kept = api.delete(f"{URL}/send-lists/{again['id']}")
    assert kept.status_code == 409 and "answered" in kept.json()["detail"]
    _clean()
    a = _survey("A")
    check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert check["eligible"] == 40
    assert api.get(f"{URL}/surveys/{a}/send-lists").json() == []


def test_refusals(api, mailer, monkeypatch):
    draft = _survey("draft", status="draft")
    live = _survey("live")
    r = api.post(f"{URL}/surveys/{draft}/audience", json={"list_id": MEMBERS})
    assert r.status_code == 409 and "Publish" in r.json()["detail"]
    assert (
        api.post(f"{URL}/surveys/{uuid4()}/audience", json={"list_id": MEMBERS}).status_code == 404
    )
    assert api.post(f"{URL}/surveys/{live}/audience", json={"list_id": 999}).status_code == 404
    assert api.get(f"{URL}/surveys/{uuid4()}/send-lists").status_code == 404

    monkeypatch.setattr(domain, "MAX_LIST_SIZE", 10)
    big = api.post(f"{URL}/surveys/{live}/audience", json={"list_id": MEMBERS})
    assert big.status_code == 422 and "10 contacts" in big.json()["detail"]

    app.dependency_overrides[routes.mailing_lists] = NoLists
    assert api.get(f"{URL}/settings").json()["set_up"] is False
    not_set_up = api.get(f"{URL}/lists")
    assert not_set_up.status_code == 409 and "LIANAMAILER_API_HOST" in not_set_up.json()["detail"]


def test_a_failure_in_lianamailer_leaves_nobody_counted_as_asked(api, mailer):
    from liana_connector.ports.contact_directory import DirectoryUnavailable

    def down(*args):
        raise DirectoryUnavailable("LianaMailer answered 503. Try again later.")

    mailer.add_to_list = down
    a = _survey("A")
    failed = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert failed.status_code == 502 and "not finished" in failed.json()["detail"]
    (row,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert (row["status"], row["invited"]) == ("failed", 0)
    assert "503" in row["last_error"]
    assert "Delete the list" in row["last_error"]  # it may be half full in LianaMailer
    check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert check["eligible"] == 40


def test_two_send_lists_at_once_never_share_contacts(api, mailer):
    """A double click: a second send list is made while the first is read from
    LianaMailer. The first one, reserving its contacts later, finds them taken."""
    a = _survey("A")
    read_emails = mailer.emails
    inner = []

    def emails_and_a_second_click(ids):
        if not inner:
            inner.append(None)
            inner[0] = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
        return read_emails(ids)

    mailer.emails = emails_and_a_second_click
    outer = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert inner[0].status_code == 201 and inner[0].json()["invited"] == 40
    assert outer.status_code == 409 and "another send list" in outer.json()["detail"]
    assert len(mailer._made) == 1  # only one list was made in LianaMailer
    (listed,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert listed["invited"] == 40


def test_contacts_are_counted_as_asked_before_lianamailer_is_called(api, mailer):
    a = _survey("A")
    seen = []

    def add_to_list(list_id, emails):
        seen.append(
            api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()["eligible"]
        )
        mailer._made[list_id]["emails"] += emails

    mailer.add_to_list = add_to_list
    assert api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}).status_code == 201
    assert seen == [0]


def test_an_unexpected_error_leaves_nobody_counted_as_asked(api, mailer):
    def broken(*args):
        raise KeyError("x")

    mailer.add_to_list = broken
    a = _survey("A")
    failed = TestClient(app, headers=HEADERS, raise_server_exceptions=False).post(
        f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}
    )
    assert failed.status_code == 502
    (row,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert (row["status"], row["invited"]) == ("failed", 0)
    assert "KeyError" not in row["last_error"]


def test_a_send_list_that_stopped_half_way_shows_as_not_finished(api, mailer):
    a = _survey("A")
    sent = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS}).json()
    with tenant_connection(DEMO_TENANT) as conn:
        conn.execute(
            """update lianamailer_send_lists set status = 'filling',
                 created_at = now() - interval '1 hour' where id = %s""",
            (sent["id"],),
        )
    (row,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert row["status"] == "failed" and "Stopped before" in row["last_error"]
    # Its contacts may be on the list in LianaMailer: they still count as asked.
    check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert check["eligible"] == 0


def _list_id(survey_id):
    with tenant_connection(DEMO_TENANT) as conn:
        return conn.execute(
            "select id from lianamailer_send_lists where survey_id = %s", (survey_id,)
        ).fetchone()[0]


def test_a_send_list_being_made_cant_be_forgotten(api, mailer):
    a = _survey("A")
    tried = []

    def add_to_list(list_id, emails):
        tried.append(api.delete(f"{URL}/send-lists/{_list_id(a)}"))  # from a second tab
        mailer._made[list_id]["emails"] += emails

    mailer.add_to_list = add_to_list
    made = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert tried[0].status_code == 409 and "being made" in tried[0].json()["detail"]
    assert made.status_code == 201 and made.json()["invited"] == 40


def test_a_slow_list_forgotten_as_stopped_is_restored_when_it_finishes(api, mailer):
    a = _survey("A")

    def slow(list_id, emails):
        with tenant_connection(DEMO_TENANT) as conn:
            conn.execute("update lianamailer_send_lists set created_at = now() - interval '1 hour'")
        assert api.delete(f"{URL}/send-lists/{_list_id(a)}").status_code == 204
        mailer._made[list_id]["emails"] += emails

    mailer.add_to_list = slow
    made = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert made.status_code == 201, made.text
    assert (made.json()["status"], made.json()["invited"]) == ("ready", 40)
    check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": MEMBERS}).json()
    assert check["eligible"] == 0  # still never sent twice


def test_answers_count_once_per_contact(api, mailer):
    a = _survey("A")
    api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    _answer(a, "10001")
    _answer(a, "10001")
    (listed,) = api.get(f"{URL}/surveys/{a}/send-lists").json()
    assert listed["answered"] == 1


def test_a_restored_list_leaves_contacts_taken_meanwhile_to_the_other_list(api, mailer):
    """Forgotten as stopped, then a send list to the volunteers (10031-10050) takes
    10 of the members (10001-10040) before the slow run finishes: the restored list
    records the other 30, and every member still counts as asked once."""
    a = _survey("A")
    other = []

    def slow(list_id, emails):
        mailer._made[list_id]["emails"] += emails
        if other:
            return
        other.append(None)
        with tenant_connection(DEMO_TENANT) as conn:
            conn.execute("update lianamailer_send_lists set created_at = now() - interval '1 hour'")
        assert api.delete(f"{URL}/send-lists/{_list_id(a)}").status_code == 204
        other[0] = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": VOLUNTEERS})

    mailer.add_to_list = slow
    made = api.post(f"{URL}/surveys/{a}/send-lists", json={"list_id": MEMBERS})
    assert other[0].status_code == 201 and other[0].json()["invited"] == 20
    assert made.status_code == 201 and made.json()["invited"] == 30
    for source in (MEMBERS, VOLUNTEERS):
        check = api.post(f"{URL}/surveys/{a}/audience", json={"list_id": source}).json()
        assert check["eligible"] == 0
    with tenant_connection(DEMO_TENANT) as conn:
        asked = conn.execute(
            "select count(*), count(distinct contact_ref) from survey_invitations "
            "where survey_id = %s",
            (a,),
        ).fetchone()
    assert tuple(asked) == (50, 50)
