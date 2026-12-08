"""POST /api/v1/integrations/lianamailer/test: the Integrations page's "Test lookup".
One read-only LianaMailer call; it always answers 200 and says what to fix."""

from uuid import UUID

import httpx
import pytest
from fastapi.testclient import TestClient

from liana_connector.adapters.lianamailer.lists import (
    DemoLists,
    LianaMailerLists,
    NoLists,
    Throttle,
)
from liana_connector.api import app
from liana_connector.mailer import routes

HEADERS = {
    "X-Tenant-Id": str(UUID("00000000-0000-4000-8000-000000000001")),
    "X-User-Id": str(UUID("00000000-0000-4000-8000-000000000101")),
}
URL = "/api/v1/integrations/lianamailer/test"


def answering(answer):
    """A real LianaMailerLists whose API answers with `answer`."""
    return LianaMailerLists(
        "rest.example.com",
        "123",
        "s3cret",
        http=httpx.Client(transport=httpx.MockTransport(lambda request: answer)),
        throttle=Throttle(sleep=lambda _: None),
    )


@pytest.fixture
def check():
    def run(lists):
        app.dependency_overrides[routes.mailing_lists] = lambda: lists
        res = TestClient(app, headers=HEADERS).post(URL)
        assert res.status_code == 200
        return res.json()

    yield run
    app.dependency_overrides.clear()


def test_lianamailer_accepts_the_settings(check):
    assert check(DemoLists()) == {
        "ok": True,
        "message": "LianaMailer accepts the API settings (2 lists in the account).",
    }


def test_invalid_customer_says_what_to_fix(check):
    result = check(answering(httpx.Response(200, text="Invalid customer")))
    assert result["ok"] is False
    assert '"Invalid customer" (HTTP 200)' in result["message"]
    assert "LIANAMAILER_API_USER" in result["message"]


@pytest.mark.parametrize(
    ("lists", "says"),
    [
        (NoLists(), "not set up on the server"),
        (answering(httpx.Response(401, json={"succeed": False})), "refused the API credentials"),
        (answering(httpx.Response(503)), "answered 503"),
    ],
)
def test_other_failures_say_what_happened(check, lists, says):
    result = check(lists)
    assert result["ok"] is False and says in result["message"]
