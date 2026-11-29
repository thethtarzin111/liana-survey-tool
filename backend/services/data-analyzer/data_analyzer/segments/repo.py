from typing import Any
from uuid import UUID

import psycopg
from psycopg.types.json import Jsonb

from ..repo import SCALE_KINDS


def survey(conn: psycopg.Connection, survey_id: UUID) -> dict[str, Any] | None:
    """The survey's title, main scale kind and reasons. None when it is not found."""
    return conn.execute(
        """select s.title,
             (select kind::text from questions where survey_id = s.id
              and kind::text = any(%(scale)s) order by position limit 1) as kind,
             coalesce((select options from questions where survey_id = s.id
              and kind::text = 'reasons' order by position limit 1), '[]'::jsonb) as reasons
           from surveys s where s.id = %(survey)s""",
        {"survey": survey_id, "scale": list(SCALE_KINDS)},
    ).fetchone()


def reader_rows(conn: psycopg.Connection, survey_id: UUID) -> list[dict[str, Any]]:
    """Every response with what a segment rule can use: the main answer, the reasons
    chosen, "Contact me" and the LianaMailer contact id (null when anonymous)."""
    return conn.execute(
        """with q as (
             select
               (select id from questions where survey_id = %(survey)s
                and kind::text = any(%(scale)s) order by position limit 1) as scale,
               (select id from questions where survey_id = %(survey)s
                and kind::text = 'reasons' order by position limit 1) as reasons
           )
           select r.id, r.contact_ref, r.contact_requested,
             (select a.value_number::integer from answers a
              where a.response_id = r.id and a.question_id = q.scale limit 1) as answer,
             (select a.value_choices from answers a
              where a.response_id = r.id and a.question_id = q.reasons limit 1) as reasons
           from responses r cross join q
           where r.survey_id = %(survey)s
           order by r.submitted_at, r.id""",
        {"survey": survey_id, "scale": list(SCALE_KINDS)},
    ).fetchall()


_SEGMENT = """s.id, s.survey_id, s.key, s.name, s.description, s.suggested_action, s.rule,
  s.source, s.created_at, s.members_updated_at, s.last_sent_at,
  (select count(*) from audience_segment_members m
   where m.segment_id = s.id and m.matches)::int as members,
  (select count(*) from audience_segment_members m
   where m.segment_id = s.id and not m.matches)::int as sent_earlier,
  (select count(*) from audience_segment_members m join integration_events e on e.id = m.event_id
   where m.segment_id = s.id and e.status = 'sent')::int as sent,
  (select count(*) from audience_segment_members m
   where m.segment_id = s.id and m.event_id is null)::int as waiting,
  (select count(*) from audience_segment_members m join integration_events e on e.id = m.event_id
   where m.segment_id = s.id and e.status in ('failed', 'skipped'))::int as not_sent"""


def segments(conn: psycopg.Connection, survey_id: UUID) -> list[dict[str, Any]]:
    """The survey's saved segments, oldest first, with their member counts."""
    return conn.execute(
        f"""select {_SEGMENT} from audience_segments s where s.survey_id = %s
            order by s.created_at, s.id""",
        (survey_id,),
    ).fetchall()


def segment(conn: psycopg.Connection, survey_id: UUID, segment_id: UUID) -> dict[str, Any] | None:
    return conn.execute(
        f"select {_SEGMENT} from audience_segments s where s.survey_id = %s and s.id = %s",
        (survey_id, segment_id),
    ).fetchone()


def keys_like(conn: psycopg.Connection, base: str) -> set[str]:
    """The organisation's segment keys that are `base` or start with it."""
    rows = conn.execute(
        "select key from audience_segments where key = %s or key like %s",
        (base, base[:50] + "%"),
    ).fetchall()
    return {row["key"] for row in rows}


def add_segment(
    conn: psycopg.Connection,
    tenant_id: UUID,
    survey_id: UUID,
    user_id: UUID | None,
    fields: dict[str, Any],
) -> UUID:
    return conn.execute(
        """insert into audience_segments
             (tenant_id, survey_id, key, name, description, suggested_action, rule, source,
              created_by)
           values (%(tenant)s, %(survey)s, %(key)s, %(name)s, %(description)s, %(action)s,
                   %(rule)s, %(source)s, %(user)s)
           returning id""",
        {
            "tenant": tenant_id,
            "survey": survey_id,
            "user": user_id,
            "key": fields["key"],
            "name": fields["name"],
            "description": fields["description"],
            "action": fields["suggested_action"],
            "rule": Jsonb(fields["rule"]),
            "source": fields["source"],
        },
    ).fetchone()["id"]


def change_segment(
    conn: psycopg.Connection, survey_id: UUID, segment_id: UUID, changes: dict[str, Any]
) -> bool:
    """Rename or reword a segment. Its key and rule never change."""
    allowed = {k: v for k, v in changes.items() if k in ("name", "description", "suggested_action")}
    if not allowed:
        return segment(conn, survey_id, segment_id) is not None
    sets = ", ".join(f"{column} = %({column})s" for column in allowed)
    row = conn.execute(
        f"""update audience_segments set {sets}
            where survey_id = %(survey)s and id = %(id)s returning id""",
        {**allowed, "survey": survey_id, "id": segment_id},
    ).fetchone()
    return row is not None


def delete_segment(conn: psycopg.Connection, survey_id: UUID, segment_id: UUID) -> bool:
    """Delete a segment and its member list. Its events stay in the sync log."""
    row = conn.execute(
        "delete from audience_segments where survey_id = %s and id = %s returning id",
        (survey_id, segment_id),
    ).fetchone()
    return row is not None


def set_members(
    conn: psycopg.Connection,
    tenant_id: UUID,
    segment_id: UUID,
    picked: list[tuple[UUID, str]],
) -> None:
    """Make the member list match `picked` (response id, contact id). New readers are
    added, waiting to be sent; readers who no longer match are removed unless their
    event was made already (LianaAutomation has it; the sync log keeps it). Those
    stay with matches = false, so they are counted as "sent earlier", not as members."""
    ids = [response_id for response_id, _ in picked]
    conn.execute(
        """delete from audience_segment_members
           where segment_id = %s and event_id is null and not (response_id = any(%s))""",
        (segment_id, ids),
    )
    # Sent members stay; whether they still match is counted apart (sent_earlier).
    conn.execute(
        """update audience_segment_members set matches = (response_id = any(%s))
           where segment_id = %s""",
        (ids, segment_id),
    )
    if picked:
        with conn.cursor() as cur:
            cur.executemany(
                """insert into audience_segment_members
                     (segment_id, tenant_id, response_id, contact_ref)
                   values (%s, %s, %s, %s)
                   on conflict (segment_id, response_id) do update set matches = true""",
                [(segment_id, tenant_id, response_id, ref) for response_id, ref in picked],
            )
    conn.execute(
        "update audience_segments set members_updated_at = now() where id = %s", (segment_id,)
    )
