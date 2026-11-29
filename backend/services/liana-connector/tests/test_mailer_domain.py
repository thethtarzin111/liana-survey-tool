"""Who gets a survey through LianaMailer: no repeat surveys, the rest period."""

from datetime import UTC, datetime, timedelta

import pytest

from liana_connector.mailer.domain import (
    InvalidInput,
    Touch,
    audience,
    clean_email,
    clean_rest_days,
    contact_history,
    is_contact_id,
    list_name,
    touches,
)

NOW = datetime(2026, 11, 29, 12, tzinfo=UTC)
THIS = "survey-this"


def days_ago(n):
    return NOW - timedelta(days=n)


def touch(contact, survey, title, invited=None, answered=None):
    return Touch(contact, survey, title, invited, answered)


HISTORY = [
    touch("1", THIS, "Member NPS", invited=days_ago(60)),  # got this survey long ago
    touch("2", THIS, "Member NPS", answered=days_ago(3)),  # answered this one from elsewhere
    touch("3", "other", "Event feedback", invited=days_ago(10)),  # within the rest period
    touch("4", "other", "Event feedback", answered=days_ago(45)),  # rested long enough
    touch("5", "older", "Course feedback", invited=days_ago(20)),
    touch("5", "other", "Event feedback", answered=days_ago(5)),  # the latest counts
]


def test_nobody_gets_the_same_survey_twice_or_surveys_too_often():
    found = audience(["1", "2", "3", "4", "5", "6", "6"], HISTORY, THIS, 30, NOW)
    assert (found["members"], found["this_survey"], found["recently"]) == (6, 2, 2)
    assert found["eligible"] == ["4", "6"]
    assert found["recent_surveys"] == [
        {"survey_id": "other", "title": "Event feedback", "contacts": 2}
    ]


def test_without_a_rest_period_only_the_same_survey_is_left_out():
    found = audience(["1", "2", "3", "4", "5", "6"], HISTORY, THIS, 0, NOW)
    assert (found["this_survey"], found["recently"]) == (2, 0)
    assert found["eligible"] == ["3", "4", "5", "6"]


def test_the_rest_period_counts_whole_days_back():
    history = [
        touch("7", "other", "X", invited=days_ago(30)),
        touch("8", "other", "X", invited=days_ago(31)),
    ]
    assert audience(["7", "8"], history, THIS, 30, NOW)["eligible"] == ["8"]
    # Exactly 30 days ago still counts; a second more does not.
    edge = [
        touch("9", "other", "X", invited=days_ago(30)),
        touch("10", "other", "X", invited=days_ago(30) - timedelta(seconds=1)),
    ]
    assert audience(["9", "10"], edge, THIS, 30, NOW)["eligible"] == ["10"]


def test_contact_ids_are_ascii_digits():
    assert is_contact_id("4084399")
    assert not any(is_contact_id(v) for v in ["²", "１２", "12a", ""])


def test_a_contacts_history_and_rest():
    mine = [t for t in HISTORY if t.contact_ref == "5"]
    found = contact_history(mine, 30, NOW)
    assert [s["title"] for s in found["surveys"]] == ["Event feedback", "Course feedback"]
    assert found["rest_until"] == days_ago(5) + timedelta(days=30)
    assert contact_history(mine, 0, NOW)["rest_until"] is None
    assert contact_history(mine, 3, NOW)["rest_until"] is None  # rested already
    assert contact_history([], 30, NOW) == {"surveys": [], "rest_until": None}


def test_touches_from_rows_leave_empty_ones_out():
    rows = [
        {"contact_ref": 7, "survey_id": "s", "title": "T", "invited_at": None, "answered_at": NOW},
        {
            "contact_ref": "8",
            "survey_id": "s",
            "title": "T",
            "invited_at": None,
            "answered_at": None,
        },
    ]
    (one,) = touches(rows)
    assert (one.contact_ref, one.last) == ("7", NOW)


def test_list_names_say_what_they_are():
    assert list_name("Member NPS 2026", "Members", NOW) == (
        "Survey tool: Member NPS 2026 – Members (29 Nov 2026)"
    )
    assert len(list_name("x" * 200, "Members", NOW)) == 100


@pytest.mark.parametrize("value", [-1, 366, 1.5, "30", True, None])
def test_rest_days_are_whole_days_up_to_a_year(value):
    with pytest.raises(InvalidInput):
        clean_rest_days(value)


def test_rest_days_accepts_off_and_a_year():
    assert (clean_rest_days(0), clean_rest_days(365)) == (0, 365)


def test_emails_for_lookup():
    assert clean_email("  Anna.Virtanen@Example.com ") == "anna.virtanen@example.com"
    for bad in ["", "anna", "a@b", "a@@b.fi"]:
        with pytest.raises(InvalidInput):
            clean_email(bad)
