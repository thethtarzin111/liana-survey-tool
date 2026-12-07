"""Results -> Segment builder: suggestions and saved segments. Needs a migrated Postgres
reached as the app role; the fixtures delete the surveys they create."""

import os
from uuid import UUID, uuid4

import pytest
from fastapi.testclient import TestClient
from psycopg.types.json import Jsonb

from data_analyzer.insights.adapters import MockThemeWriter
from data_analyzer.insights.routes import writer as theme_writer
from data_analyzer.main import app
from data_analyzer.segments.adapters import MockSegmentWriter
from data_analyzer.segments.routes import segment_writer
from liana_survey_shared.db import ping, tenant_connection

DEMO_TENANT = UUID("00000000-0000-4000-8000-000000000001")
DEMO_USER = UUID("00000000-0000-4000-8000-000000000101")
HEADERS = {"X-Tenant-Id": str(DEMO_TENANT), "X-User-Id": str(DEMO_USER)}
pytestmark = pytest.mark.skipif(
    not os.environ.get("REQUIRE_DB") and not ping(), reason="no database (set DATABASE_URL)"
)
TITLE = "Survey tool (test) segments"


class RecordingWriter(MockSegmentWriter):
    def __init__(self):
        self.sent = []

    def describe(self, segments):
        self.sent.append(segments)
        return super().describe(segments)


@pytest.fixture
def recording():
    rec = RecordingWriter()
    app.dependency_overrides[segment_writer] = lambda: rec
    yield rec
    app.dependency_overrides.pop(segment_writer, None)


def _question(conn, survey_id, position, kind, prompt, options=()):
    return conn.execute(
        """insert into questions (tenant_id, survey_id, position, kind, prompt, options)
           values (%s, %s, %s, %s, %s, %s) returning id""",
        (DEMO_TENANT, survey_id, position, kind, prompt, Jsonb(list(options))),
    ).fetchone()[0]


def add_response(conn, survey, answer, reason, comment, contact_ref):
    response_id = conn.execute(
        """insert into responses (tenant_id, survey_id, link_token_hash, contact_ref)
           values (%s, %s, %s, %s) returning id""",
        (DEMO_TENANT, survey["id"], f"seg-{uuid4()}", contact_ref),
    ).fetchone()[0]
    conn.execute(
        """insert into answers (tenant_id, response_id, question_id, value_number)
           values (%s, %s, %s, %s)""",
        (DEMO_TENANT, response_id, survey["nps"], answer),
    )
    conn.execute(
        """insert into answers (tenant_id, response_id, question_id, value_choices)
           values (%s, %s, %s, %s)""",
        (DEMO_TENANT, response_id, survey["reasons"], Jsonb([reason])),
    )
    conn.execute(
        """insert into answers (tenant_id, response_id, question_id, value_text)
           values (%s, %s, %s, %s)""",
        (DEMO_TENANT, response_id, survey["text"], comment),
    )
    return response_id


@pytest.fixture
def survey():
    """8 newsletter detractors about the fee, 6 newsletter promoters about events, and
    5 anonymous detractors (public link)."""
    with tenant_connection(DEMO_TENANT) as conn:
        survey_id = conn.execute(
            """insert into surveys (tenant_id, title, type, status)
               values (%s, %s, 'nps', 'live') returning id""",
            (DEMO_TENANT, TITLE),
        ).fetchone()[0]
        made = {
            "id": survey_id,
            "nps": _question(conn, survey_id, 1, "nps", "Recommend us?"),
            "reasons": _question(
                conn, survey_id, 2, "reasons", "Why?", ["Events", "Membership fee"]
            ),
            "text": _question(conn, survey_id, 3, "text", "Anything else?"),
        }
        for i in range(8):
            add_response(conn, made, 2, "Membership fee", "The fee is too high", str(4000 + i))
        for i in range(6):
            add_response(conn, made, 10, "Events", "Great events this year", str(5000 + i))
        for _ in range(5):
            add_response(conn, made, 1, "Membership fee", "The fee is too high", None)
    yield made
    with tenant_connection(DEMO_TENANT) as conn:
        conn.execute("delete from surveys where id = %s", (survey_id,))


@pytest.fixture
def api():
    return TestClient(app, headers=HEADERS)


def test_suggestions_say_how_many_and_why(api, survey, recording):
    res = api.get(f"/api/v1/results/{survey['id']}/segment-builder")
    assert res.status_code == 200
    body = res.json()
    assert (body["responses"], body["reachable"], body["kind"]) == (19, 14, "nps")
    assert body["themes_used"] is True
    assert [(s["rule"], s["members"]) for s in body["segments"]] == [
        ({"answer_group": "detractors", "reason": "Membership fee"}, 8),
        ({"answer_group": "promoters", "reason": "Events"}, 6),
    ]
    first = body["segments"][0]
    assert first["name"] == "Unhappy: Membership fee"
    assert first["key"] == "survey-tool-test-segments-unhappy-membership-fee"
    assert first["saved_id"] is None
    assert (body["min_members"], body["max_segments"]) == (5, 6)
    assert body["overlapping"] >= 2
    assert body["run"]["writer"] == "Mock (no LLM connected)"

    # The AI got the conditions and counts: no comments, no contact ids.
    (sent,) = recording.sent
    assert "fee is too high" not in str(sent) and "4000" not in str(sent)


def test_save_rename_refresh_and_delete(api, survey):
    url = f"/api/v1/results/{survey['id']}/audience-segments"
    rule = {"answer_group": "detractors", "reason": "Membership fee"}
    saved = api.post(
        url,
        json={
            "name": "Unhappy: Membership fee",
            "rule": rule,
            "suggested_action": "Explain the fee.",
        },
    )
    assert saved.status_code == 201, saved.text
    segment = saved.json()
    assert (segment["key"], segment["members"], segment["waiting"], segment["sent"]) == (
        "survey-tool-test-segments-unhappy-membership-fee",
        8,
        8,
        0,
    )
    assert (segment["label"], segment["tone"]) == (
        "Detractors who chose “Membership fee”",
        "negative",
    )

    # Once saved, the suggestion points at it, and the same rule can't be saved twice.
    builder = api.get(f"/api/v1/results/{survey['id']}/segment-builder").json()
    assert builder["segments"][0]["saved_id"] == segment["id"]
    assert api.post(url, json={"name": "Again", "rule": rule}).status_code == 409

    # Renaming keeps the key LianaAutomation filters on.
    renamed = api.patch(f"{url}/{segment['id']}", json={"name": "  Fee   complaints "}).json()
    assert (renamed["name"], renamed["key"]) == ("Fee complaints", segment["key"])

    # A new detractor about the fee joins on refresh; a sent member stays even if
    # their answer changes, an unsent one who no longer matches leaves.
    with tenant_connection(DEMO_TENANT) as conn:
        add_response(conn, survey, 3, "Membership fee", "Too expensive", "4100")
        members = conn.execute(
            "select response_id from audience_segment_members where segment_id = %s "
            "order by contact_ref limit 2",
            (segment["id"],),
        ).fetchall()
        event_id = conn.execute(
            """insert into integration_events (tenant_id, verb, payload, status, segment_id)
               values (%s, 'survey_segment', '{}', 'sent', %s) returning id""",
            (DEMO_TENANT, segment["id"]),
        ).fetchone()[0]
        conn.execute(
            "update audience_segment_members set event_id = %s where response_id = %s",
            (event_id, members[0][0]),
        )
        conn.execute(
            "update answers set value_number = 10 where response_id = any(%s) and question_id = %s",
            ([m[0] for m in members], survey["nps"]),
        )
    refreshed = api.post(f"{url}/{segment['id']}/refresh").json()
    # 7 meet the rule now (6 old + 1 new); the sent one who changed their answer is
    # counted apart, not as a member.
    assert (
        refreshed["members"],
        refreshed["sent_earlier"],
        refreshed["sent"],
        refreshed["waiting"],
    ) == (7, 1, 1, 7)
    assert refreshed["members_updated_at"] is not None

    assert [s["id"] for s in api.get(url).json()] == [segment["id"]]
    assert api.delete(f"{url}/{segment['id']}").status_code == 204
    assert api.delete(f"{url}/{segment['id']}").status_code == 404
    with tenant_connection(DEMO_TENANT) as conn:
        kept = conn.execute(
            "select segment_id from integration_events where id = %s", (event_id,)
        ).fetchone()
        conn.execute("delete from integration_events where id = %s", (event_id,))
    assert kept == (None,)  # the sync log keeps the event


def test_a_theme_rule_uses_comment_insights(api, survey):
    url = f"/api/v1/results/{survey['id']}/audience-segments"
    saved = api.post(
        url,
        json={
            "name": "Event fans",
            "source": "manual",
            "rule": {"answer_group": "promoters", "theme": "Events"},
        },
    )
    assert saved.status_code == 201
    assert (saved.json()["members"], saved.json()["source"]) == (6, "manual")


@pytest.mark.parametrize(
    "rule",
    [{}, {"answer_group": "low"}, {"reason": "Parking"}, {"theme": "Other"}],
)
def test_rules_that_do_not_fit_the_survey_are_refused(api, survey, rule):
    res = api.post(
        f"/api/v1/results/{survey['id']}/audience-segments", json={"name": "Bad", "rule": rule}
    )
    assert res.status_code == 422


def test_unknown_surveys_and_segments(api, survey):
    assert api.get(f"/api/v1/results/{uuid4()}/segment-builder").status_code == 404
    assert api.get(f"/api/v1/results/{uuid4()}/audience-segments").status_code == 404
    url = f"/api/v1/results/{survey['id']}/audience-segments/{uuid4()}"
    assert api.patch(url, json={"name": "x"}).status_code == 404
    assert api.post(f"{url}/refresh").status_code == 404


class CountingThemeWriter(MockThemeWriter):
    calls = 0

    def describe(self, comments, known_themes):
        CountingThemeWriter.calls += 1
        return super().describe(comments, known_themes)


def test_themes_are_worked_out_again_only_when_the_comments_change(api, survey):
    CountingThemeWriter.calls = 0
    app.dependency_overrides[theme_writer] = CountingThemeWriter
    try:
        url = f"/api/v1/results/{survey['id']}/segment-builder"
        first = api.get(url).json()
        assert api.get(url).json() == first
        # Saving a theme segment uses the same themes: no new AI run.
        saved = api.post(
            f"/api/v1/results/{survey['id']}/audience-segments",
            json={"name": "Event fans", "rule": {"answer_group": "promoters", "theme": "Events"}},
        )
        assert saved.status_code == 201
        assert CountingThemeWriter.calls == 1
        # A new comment: the themes are worked out again.
        with tenant_connection(DEMO_TENANT) as conn:
            add_response(conn, survey, 9, "Events", "Lovely events", "5100")
        assert api.get(url).json()["reachable"] == 15
        assert CountingThemeWriter.calls == 2
    finally:
        app.dependency_overrides.pop(theme_writer, None)
