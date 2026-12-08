"""backend/scripts/check_lianamailer.py: read-only calls, a report that never shows the
secret or a whole address."""

import json
from datetime import UTC, datetime

import httpx

from backend.scripts.check_lianamailer import check
from liana_survey_shared.config import Settings

NOW = datetime(2026, 12, 8, 12, 0, tzinfo=UTC)
SETTINGS = Settings(
    lianamailer_api_host="rest.example.com",
    lianamailer_api_user="123",
    lianamailer_api_secret="s3cret-value",
)


def run(answer, ids):
    seen = []

    def handle(request):
        seen.append(request)
        return answer(request)

    http = httpx.Client(transport=httpx.MockTransport(handle))
    return check(SETTINGS, ids, http=http, now=lambda: NOW), seen


def test_a_working_account():
    def answer(request):
        if request.url.path.endswith("getMailingLists"):
            return httpx.Response(200, json={"succeed": True, "result": [{"id": 1}, {"id": 2}]})
        contact = json.loads(request.content)[0]
        if contact == 4084400:
            email = "Test.Anna@example.com"
            return httpx.Response(
                200, json={"succeed": True, "result": {"recipient": {"email": email}}}
            )
        return httpx.Response(200, json={"succeed": False, "message": "Recipient not found"})

    lines, seen = run(answer, ["4084400", "10106", "abc"])
    assert lines[1:] == [
        "getMailingLists: HTTP 200, application/json, 2 lists",
        "getRecipient 4084400: HTTP 200, application/json, found (te…@example.com)",
        "getRecipient 10106: HTTP 200, application/json, succeed: false, "
        'message: "Recipient not found"',
        "getRecipient abc: not a LianaMailer id (numbers only)",
    ]
    # Only reading calls, signed; the secret and the full address are never shown.
    assert [r.url.path for r in seen] == [
        "/api/v1/getMailingLists",
        "/api/v1/getRecipient",
        "/api/v1/getRecipient",
    ]
    assert all(r.headers["Authorization"].startswith("EUR 123:") for r in seen)
    report = "\n".join(lines)
    assert "s3cret-value" not in report and "Test.Anna" not in report


def test_invalid_customer_is_shown_and_explained():
    lines, _ = run(lambda request: httpx.Response(200, text="Invalid customer"), ["4084409"])
    said = 'HTTP 200, text/plain, not JSON: "Invalid customer" -> the API account is not accepted'
    assert lines[1:] == [f"getMailingLists: {said}", f"getRecipient 4084409: {said}"]


def test_an_html_page_or_an_unreachable_host():
    lines, _ = run(lambda request: httpx.Response(502, html="<html>Bad gateway</html>"), [])
    assert lines[1] == (
        "getMailingLists: HTTP 502, text/html, not JSON "
        "(not shown: empty, HTML or holds an address)"
    )

    def down(request):
        raise httpx.ConnectTimeout("slow", request=request)

    lines, _ = run(down, [])
    assert lines[1] == "getMailingLists: could not reach LianaMailer (ConnectTimeout)"


def test_missing_settings_are_named_and_nothing_is_called():
    lines = check(Settings(lianamailer_api_host="rest.example.com"), ["1"])
    assert lines[0].endswith("user: NOT SET  secret: NOT SET")
    assert lines[1] == "LIANAMAILER_API_HOST, _USER and _SECRET must all be set."
