"""Who gets a survey through LianaMailer: plain Python, no framework code.

A survey's send list is made from one of the organisation's LianaMailer lists. A
contact is left out when they
- got this survey already (put on one of its send lists, or answered it from any
  newsletter), so nobody gets the same survey twice, or
- were asked, or answered, any other survey within the organisation's rest period
  (`rest_days`, default 30; 0 turns the rule off), so nobody gets surveys too often.

The history comes from the survey tool itself: survey_invitations (send lists made
here) and responses (newsletter answers carry the contact id). A survey whose snippet
was pasted into a newsletter sent to some other list only shows up once people answer.
"""

from collections import Counter
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any

DEFAULT_REST_DAYS = 30
MAX_REST_DAYS = 365
#: A bigger list is refused for now: it is read and filled in one request. At four
#: calls a second, 10000 contacts take about 10 s to check and as long again to make,
#: so a proxy in front of the connector must allow requests of a minute or so.
MAX_LIST_SIZE = 10000
MAX_LIST_NAME = 100
#: A send list still being filled after this long stopped half way.
STALE_MINUTES = 15


def is_contact_id(value: str) -> bool:
    """A LianaMailer contact id: ASCII digits only ("²" is a digit to str.isdigit)."""
    return value.isascii() and value.isdigit()


class InvalidInput(ValueError):
    """Bad input from the admin. The message is safe to show."""


@dataclass(frozen=True)
class Touch:
    """A contact's history with one survey."""

    contact_ref: str
    survey_id: Any
    title: str
    invited_at: datetime | None
    answered_at: datetime | None

    @property
    def last(self) -> datetime:
        return max(t for t in (self.invited_at, self.answered_at) if t is not None)


def touches(rows: list[dict[str, Any]]) -> list[Touch]:
    return [
        Touch(str(r["contact_ref"]), r["survey_id"], r["title"], r["invited_at"], r["answered_at"])
        for r in rows
        if r["invited_at"] is not None or r["answered_at"] is not None
    ]


def clean_rest_days(value: Any) -> int:
    """Whole days from 0 (off) to 365. Raises InvalidInput."""
    if isinstance(value, bool) or not isinstance(value, int) or not 0 <= value <= MAX_REST_DAYS:
        raise InvalidInput(f"Choose a rest period from 0 to {MAX_REST_DAYS} days.")
    return value


def audience(
    members: list[str],
    history: list[Touch],
    survey_id: Any,
    rest_days: int,
    now: datetime,
) -> dict[str, Any]:
    """Which contacts of a list get the survey, and why the others are left out:
    {"members", "this_survey", "recently", "eligible": [ids], "recent_surveys":
    [{"survey_id", "title", "contacts"}]} (the survey each recently surveyed contact
    last had, most contacts first)."""
    by_contact: dict[str, list[Touch]] = {}
    for touch in history:
        by_contact.setdefault(touch.contact_ref, []).append(touch)
    since = now - timedelta(days=rest_days)
    unique = list(dict.fromkeys(members))
    this_survey = recently = 0
    eligible: list[str] = []
    last_surveys: Counter = Counter()
    titles: dict[str, str] = {}
    for contact in unique:
        seen = by_contact.get(contact, [])
        if any(str(t.survey_id) == str(survey_id) for t in seen):
            this_survey += 1
            continue
        latest = max(seen, key=lambda t: t.last, default=None)
        if rest_days and latest is not None and latest.last >= since:
            recently += 1
            last_surveys[str(latest.survey_id)] += 1
            titles[str(latest.survey_id)] = latest.title
            continue
        eligible.append(contact)
    return {
        "members": len(unique),
        "this_survey": this_survey,
        "recently": recently,
        "eligible": eligible,
        "recent_surveys": [
            {"survey_id": sid, "title": titles[sid], "contacts": n}
            for sid, n in sorted(last_surveys.items(), key=lambda kv: (-kv[1], titles[kv[0]]))
        ],
    }


def contact_history(history: list[Touch], rest_days: int, now: datetime) -> dict[str, Any]:
    """One contact's surveys, latest first, and until when the rest period keeps
    them off new send lists (None when it does not)."""
    surveys = sorted(history, key=lambda t: t.last, reverse=True)
    rest_until = None
    if surveys and rest_days:
        until = surveys[0].last + timedelta(days=rest_days)
        rest_until = until if until > now else None
    return {
        "surveys": [
            {
                "survey_id": t.survey_id,
                "title": t.title,
                "invited_at": t.invited_at,
                "answered_at": t.answered_at,
            }
            for t in surveys
        ],
        "rest_until": rest_until,
    }


def list_name(survey_title: str, source_name: str, now: datetime) -> str:
    """The new LianaMailer list's name, e.g. "Survey tool: Member NPS 2026 – Members
    (29 Nov 2026)"."""
    date = f"{now.day} {now:%b %Y}"
    return f"Survey tool: {survey_title} – {source_name} ({date})"[:MAX_LIST_NAME]


def clean_email(value: str) -> str:
    """A typed address, for looking a contact up. Raises InvalidInput."""
    email = value.strip().lower()
    if email.count("@") != 1 or "." not in email.split("@")[1] or len(email) > 254:
        raise InvalidInput("Enter the contact's email address.")
    return email
