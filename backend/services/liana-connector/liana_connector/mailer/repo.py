from typing import Any
from uuid import UUID

import psycopg

from .domain import DEFAULT_REST_DAYS, STALE_MINUTES

#: A send list still "filling" after STALE_MINUTES stopped half way (a crash, a
#: timeout): it shows as not finished. Its contacts stay counted as asked, since they
#: may be on the list in LianaMailer already; forget it if it was not sent.
_STALE = f"l.status = 'filling' and l.created_at < now() - interval '{STALE_MINUTES} minutes'"
_SEND_LIST = f"""l.id, l.survey_id, l.source_list_id, l.source_list_name, l.list_id, l.list_name,
  l.members, l.this_survey, l.recently, l.no_email, l.invited, l.rest_days,
  case when {_STALE} then 'failed' else l.status end as status,
  case when {_STALE}
    then 'Stopped before it was finished. Check the list in LianaMailer: if the '
         || 'newsletter was not sent to it, forget it here.'
    else l.last_error end as last_error,
  l.created_at,
  (select count(distinct i.contact_ref) from survey_invitations i join responses r
     on r.survey_id = i.survey_id and r.contact_ref = i.contact_ref
   where i.send_list_id = l.id)::int as answered"""


def rest_days(conn: psycopg.Connection) -> int:
    row = conn.execute("select rest_days from survey_contact_rules").fetchone()
    return row["rest_days"] if row else DEFAULT_REST_DAYS


def save_rest_days(conn: psycopg.Connection, tenant_id: UUID, days: int) -> int:
    return conn.execute(
        """insert into survey_contact_rules (tenant_id, rest_days) values (%s, %s)
           on conflict (tenant_id) do update set rest_days = excluded.rest_days,
             updated_at = now()
           returning rest_days""",
        (tenant_id, days),
    ).fetchone()["rest_days"]


def survey(conn: psycopg.Connection, survey_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        "select id, title, status::text as status from surveys where id = %s", (survey_id,)
    ).fetchone()


def history(conn: psycopg.Connection, contact_refs: list[str]) -> list[dict[str, Any]]:
    """Every survey of the organisation these contacts were put on a send list for or
    answered from a newsletter, with the latest time of each."""
    return conn.execute(
        """select x.contact_ref, x.survey_id, s.title,
             max(x.invited_at) as invited_at, max(x.answered_at) as answered_at
           from (
             select contact_ref, survey_id, invited_at, null::timestamptz as answered_at
             from survey_invitations where contact_ref = any(%(refs)s)
             union all
             select contact_ref, survey_id, null, submitted_at
             from responses where contact_ref = any(%(refs)s)
           ) x join surveys s on s.id = x.survey_id
           group by x.contact_ref, x.survey_id, s.title""",
        {"refs": contact_refs},
    ).fetchall()


def lock_sending(conn: psycopg.Connection, tenant_id: UUID) -> None:
    """One send list at a time per organisation, until the transaction ends, so two
    people (or a double click) can't put the same contacts on two lists."""
    conn.execute(
        "select pg_advisory_xact_lock(hashtextextended('lianamailer-send:' || %s, 0))",
        (str(tenant_id),),
    )


def add_send_list(
    conn: psycopg.Connection,
    tenant_id: UUID,
    survey_id: UUID,
    user_id: UUID | None,
    fields: dict[str, Any],
) -> dict[str, Any]:
    row = conn.execute(
        """insert into lianamailer_send_lists
             (tenant_id, survey_id, source_list_id, source_list_name, list_name, members,
              this_survey, recently, no_email, rest_days, created_by)
           values (%(tenant)s, %(survey)s, %(source_id)s, %(source_name)s, %(name)s,
                   %(members)s, %(this_survey)s, %(recently)s, %(no_email)s, %(rest_days)s,
                   %(user)s)
           returning id""",
        {"tenant": tenant_id, "survey": survey_id, "user": user_id, **fields},
    ).fetchone()
    return send_list(conn, row["id"])


def reserve(
    conn: psycopg.Connection,
    tenant_id: UUID,
    survey_id: UUID,
    send_list_id: UUID,
    contact_refs: list[str],
) -> list[str]:
    """Record the contacts as asked for this survey before they are put on the list
    in LianaMailer; returns the ones that were new. The primary key (survey_id,
    contact_ref) keeps a contact from being asked twice for one survey."""
    rows = conn.execute(
        """insert into survey_invitations (survey_id, tenant_id, contact_ref, send_list_id)
           select %s, %s, ref, %s from unnest(%s::text[]) as ref
           on conflict (survey_id, contact_ref) do nothing
           returning contact_ref""",
        (survey_id, tenant_id, send_list_id, contact_refs),
    ).fetchall()
    reserved = [r["contact_ref"] for r in rows]
    conn.execute(
        "update lianamailer_send_lists set invited = %s where id = %s",
        (len(reserved), send_list_id),
    )
    return reserved


def finish_send_list(conn: psycopg.Connection, send_list_id: UUID, list_id: int) -> bool:
    """Mark the send list ready; False if it was forgotten while it was being made."""
    row = conn.execute(
        """update lianamailer_send_lists set status = 'ready', list_id = %s, last_error = null
           where id = %s returning id""",
        (list_id, send_list_id),
    ).fetchone()
    return row is not None


def release(conn: psycopg.Connection, send_list_id: UUID, list_id: int | None, error: str) -> None:
    """Making the list failed: the send list is not finished and nobody on it counts
    as asked."""
    conn.execute("delete from survey_invitations where send_list_id = %s", (send_list_id,))
    conn.execute(
        """update lianamailer_send_lists set status = 'failed', invited = 0,
             list_id = coalesce(%s, list_id), last_error = %s
           where id = %s""",
        (list_id, error, send_list_id),
    )


def send_list(conn: psycopg.Connection, send_list_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        f"select {_SEND_LIST} from lianamailer_send_lists l where l.id = %s", (send_list_id,)
    ).fetchone()


def send_lists(conn: psycopg.Connection, survey_id: UUID) -> list[dict[str, Any]]:
    return conn.execute(
        f"""select {_SEND_LIST} from lianamailer_send_lists l where l.survey_id = %s
            order by l.created_at desc""",
        (survey_id,),
    ).fetchall()


def delete_send_list(conn: psycopg.Connection, send_list_id: UUID) -> str:
    """Forget a send list that was not sent: its contacts are no longer counted as
    asked (their invitations go with it). The list in LianaMailer stays. A list with
    answers was sent, so it is kept, and so is one still being made. Returns
    "deleted", "answered", "making" or "missing"."""
    row = conn.execute(
        f"select {_SEND_LIST} from lianamailer_send_lists l where l.id = %s for update of l",
        (send_list_id,),
    ).fetchone()
    if row is None:
        return "missing"
    if row["answered"]:
        return "answered"
    if row["status"] == "filling":  # not stale yet: shown as "failed" once it is
        return "making"
    conn.execute("delete from lianamailer_send_lists where id = %s", (send_list_id,))
    return "deleted"
