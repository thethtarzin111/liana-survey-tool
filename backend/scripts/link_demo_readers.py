"""Link the demo survey's "Unhappy: Price" readers to real LianaMailer test contacts.

The showcase survey "Member experience 2026" (seed.sql) has made-up LianaMailer
contact ids (10101-10180), so LianaMailer can't give their addresses and nothing
can be sent to LianaAutomation for them. This gives each of the readers in the
"Unhappy: Price" rule (detractors, 0-6, who chose Price) the id of a different
existing LianaMailer contact whose address is test.<anything>@example.com, read
from one of the account's lists. Scores, reasons and comments stay as they are, so
the segment keeps its readers.

    # Which lists are there?
    python -m backend.scripts.link_demo_readers
    # What would change (nothing is written)?
    python -m backend.scripts.link_demo_readers --list 123
    # Write it.
    python -m backend.scripts.link_demo_readers --list 123 --apply

Run it where the app runs, with the app's settings (LIANAMAILER_API_*, DATABASE_URL).
It stops, writing nothing, when the list has fewer test contacts than there are
readers. Running it again changes nothing. Addresses are never printed in full.

For each linked reader it also updates what was made from the old id, so sending
works without deleting the segment: the contact id of the response, of its contact
request and of its segment members, and the survey_segment events that were not
sent (failed or skipped) become failed with the new id, for Retry. A member whose
event was sent, or is being sent right now (pending), keeps its id and its event,
so a member row and its event always name the same contact.

Readers are updated one by one, so for a moment a new id could be on two answers if
a test contact's id were another reader's old id. Nothing forbids that (there is no
unique index on responses.contact_ref) and the seed's ids (10101-10180) are far
below real LianaMailer ids.
"""

import argparse
import re
import sys
from typing import Any
from uuid import UUID

import psycopg
from psycopg.rows import dict_row

from liana_connector.automation.domain import masked_email
from liana_connector.factory import build_mailing_lists
from liana_connector.ports.contact_directory import DirectoryNotSetUp, DirectoryUnavailable
from liana_connector.ports.mailing_lists import MailingLists
from liana_survey_shared.config import get_settings
from liana_survey_shared.db import tenant_connection

DEMO_TENANT = UUID("00000000-0000-4000-8000-000000000001")
SHOWCASE_SURVEY = UUID("00000000-0000-4000-8000-000000000215")
#: Only test addresses, never real people.
TEST_ADDRESS = re.compile(r"^test\.[^@\s]+@example\.com$")
#: Members read from the list, at most.
LIST_LIMIT = 1000
LINKED = "Linked to a LianaMailer test contact. Press Retry to send."

# The "Unhappy: Price" readers: newsletter answers (a contact id) with an NPS answer
# of 0-6 and Price among the reasons, oldest first, so the order never changes.
_READERS = """
select r.id, r.contact_ref from responses r
where r.survey_id = %(survey)s and r.contact_ref is not null
  and exists (select 1 from answers a join questions q on q.id = a.question_id
              where a.response_id = r.id and q.kind = 'nps' and a.value_number <= 6)
  and exists (select 1 from answers a join questions q on q.id = a.question_id
              where a.response_id = r.id and q.kind = 'reasons'
                and a.value_choices ? 'Price')
order by r.submitted_at, r.id
"""


class Stop(Exception):
    """Nothing was written; the message says why."""


def test_contacts(lists: MailingLists, list_id: int) -> list[tuple[str, str]]:
    """The list's contacts with a test.*@example.com address, as (id, address), by id."""
    ids = lists.members(list_id, LIST_LIMIT)
    emails = lists.emails(ids)
    found = {cid: email for cid, email in emails.items() if TEST_ADDRESS.match(email.lower())}
    return sorted(found.items(), key=lambda item: int(item[0]))


def plan(conn: psycopg.Connection, contacts: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """Which reader gets which contact. Contacts that already answered the survey as
    someone else are not used, so no two answers share a reader. Raises Stop."""
    readers = conn.execute(_READERS, {"survey": SHOWCASE_SURVEY}).fetchall()
    if not readers:
        raise Stop("No 'Unhappy: Price' readers in the showcase survey: is the seed loaded?")
    mine = {r["contact_ref"] for r in readers}
    taken = {
        row["contact_ref"]
        for row in conn.execute(
            "select contact_ref from responses where survey_id = %s and contact_ref = any(%s)",
            (SHOWCASE_SURVEY, [cid for cid, _ in contacts]),
        ).fetchall()
    } - mine
    usable = [(cid, email) for cid, email in contacts if cid not in taken]
    if len(usable) < len(readers):
        raise Stop(
            f"The list has {len(usable)} usable test contacts (test.*@example.com) but "
            f"there are {len(readers)} readers. Add test contacts in LianaMailer, or pick "
            "another list. Nothing was changed."
        )
    return [
        {"response_id": r["id"], "old": r["contact_ref"], "new": cid, "email": email}
        for r, (cid, email) in zip(readers, usable[: len(readers)], strict=True)
    ]


def apply(conn: psycopg.Connection, links: list[dict[str, Any]]) -> int:
    """Write the links that change something; how many readers changed."""
    changed = 0
    for link in links:
        if link["old"] == link["new"]:
            continue
        changed += 1
        params = {"response": link["response_id"], "ref": link["new"]}
        conn.execute("update responses set contact_ref = %(ref)s where id = %(response)s", params)
        conn.execute(
            "update contact_requests set contact_ref = %(ref)s where response_id = %(response)s",
            params,
        )
        conn.execute(
            """update integration_events e
               set payload = jsonb_set(e.payload, '{identity}',
                                       jsonb_build_object('lianamailer_id', %(ref)s::text)),
                   status = 'failed', last_error = %(why)s, contact_hint = null
               from audience_segment_members m
               where m.response_id = %(response)s and m.event_id = e.id
                 and e.verb = 'survey_segment' and e.status in ('failed', 'skipped')""",
            {**params, "why": LINKED},
        )
        conn.execute(
            """update audience_segment_members m set contact_ref = %(ref)s
               where m.response_id = %(response)s
                 and (m.event_id is null or exists (
                   select 1 from integration_events e
                   where e.id = m.event_id and e.status in ('failed', 'skipped')))""",
            params,
        )
    return changed


def main(argv: list[str]) -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("--list", type=int, help="LianaMailer list to take test contacts from")
    parser.add_argument("--apply", action="store_true", help="write the changes")
    args = parser.parse_args(argv)
    settings = get_settings()
    lists = build_mailing_lists(settings)
    try:
        if args.list is None:
            print("LianaMailer lists (choose one with --list):")
            for item in lists.lists():
                print(f"  {item['id']}: {item['name']} ({item['members']} members)")
            return 0
        contacts = test_contacts(lists, args.list)
    except (DirectoryNotSetUp, DirectoryUnavailable) as error:
        print(f"LianaMailer: {error}", file=sys.stderr)
        return 1
    print(f"List {args.list}: {len(contacts)} test contacts (test.*@example.com).")
    try:
        with tenant_connection(DEMO_TENANT, settings.database_url) as conn:
            conn.row_factory = dict_row
            links = plan(conn, contacts)
            for link in links:
                same = " (already linked)" if link["old"] == link["new"] else ""
                print(f"  {link['old']} -> {link['new']} {masked_email(link['email'])}{same}")
            if not args.apply:
                print("Dry run: nothing was written. Add --apply to write it.")
                return 0
            changed = apply(conn, links)
    except Stop as error:
        print(error, file=sys.stderr)
        return 1
    print(f"Linked {changed} readers ({len(links) - changed} were linked already).")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
