"""Check the LianaMailer API settings with read-only calls, and show what LianaMailer
answers for some contact ids. Run it where the app runs, with the app's settings:

    python -m backend.scripts.check_lianamailer 4084400 4084409 10106

It calls getMailingLists once (are the credentials accepted?) and getRecipient once
per id (POST, but it only reads). It prints the HTTP status, the content type and
what the answer means. It never prints the secret, and shows addresses shortened
("te…@example.com"). An answer that is not JSON is shown only when it is short and
holds no "@" or "<" (directory.excerpt). It changes nothing in LianaMailer or the
database.
"""

import json
import sys
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from liana_connector.adapters.lianamailer.directory import (
    GET_RECIPIENT,
    OPTIONS,
    account_refused,
    excerpt,
    signed_headers,
)
from liana_connector.automation.domain import masked_email
from liana_survey_shared.config import Settings, get_settings


def _post(
    settings: Settings, http: httpx.Client, path: str, params: list[Any], now: datetime
) -> httpx.Response:
    host = settings.lianamailer_api_host.strip().removeprefix("https://").rstrip("/")
    body = json.dumps(params, separators=(",", ":"))
    headers = signed_headers(
        settings.lianamailer_api_realm.strip() or "EUR",
        settings.lianamailer_api_user.strip(),
        settings.lianamailer_api_secret,
        "POST",
        body,
        path,
        now.isoformat(timespec="seconds"),
    )
    return http.post(f"https://{host}{path}", content=body.encode(), headers=headers)


def describe(res: httpx.Response, read: Callable[[Any], str]) -> str:
    """One line about an answer: its status, its type and what it means."""
    kind = res.headers.get("content-type", "no content type").split(";")[0]
    head = f"HTTP {res.status_code}, {kind}"
    try:
        answer = res.json()
    except ValueError:
        text = excerpt(res.text)
        said = f': "{text}"' if text else " (not shown: empty, HTML or holds an address)"
        meaning = " -> the API account is not accepted" if account_refused(text) else ""
        return f"{head}, not JSON{said}{meaning}"
    if not isinstance(answer, dict):
        return f"{head}, JSON but not an object"
    if answer.get("succeed") is False:
        message = excerpt(str(answer.get("message") or ""))
        return f'{head}, succeed: false, message: "{message}"'
    return f"{head}, {read(answer.get('result'))}"


def _lists(result: Any) -> str:
    return f"{len(result)} lists" if isinstance(result, list) else "no list in the answer"


def _recipient(result: Any) -> str:
    recipient = result.get("recipient") if isinstance(result, dict) else None
    email = recipient.get("email") if isinstance(recipient, dict) else None
    if isinstance(email, str) and "@" in email:
        return f"found ({masked_email(email.strip().lower())})"
    return "no recipient with an email address (counts as not found)"


def check(
    settings: Settings,
    contact_ids: list[str],
    http: httpx.Client | None = None,
    now: Callable[[], datetime] = lambda: datetime.now(UTC),
) -> list[str]:
    """The report, one line each."""
    host = settings.lianamailer_api_host.strip()
    lines = [
        f"Host: {host or '(not set)'}  realm: {settings.lianamailer_api_realm or 'EUR'}  "
        f"user: {'set' if settings.lianamailer_api_user else 'NOT SET'}  "
        f"secret: {'set' if settings.lianamailer_api_secret else 'NOT SET'}"
    ]
    if not (host and settings.lianamailer_api_user and settings.lianamailer_api_secret):
        return [*lines, "LIANAMAILER_API_HOST, _USER and _SECRET must all be set."]
    if host == "demo":
        return [*lines, "Host 'demo' is the local fake: nothing to check."]
    http = http or httpx.Client(timeout=15)

    def call(name: str, path: str, params: list[Any], read: Callable[[Any], str]) -> str:
        try:
            return f"{name}: {describe(_post(settings, http, path, params, now()), read)}"
        except httpx.HTTPError as error:
            return f"{name}: could not reach LianaMailer ({type(error).__name__})"

    lines.append(call("getMailingLists", "/api/v1/getMailingLists", [0], _lists))
    for contact_id in contact_ids:
        if not contact_id.isdigit():
            lines.append(f"getRecipient {contact_id}: not a LianaMailer id (numbers only)")
            continue
        params = [int(contact_id), OPTIONS]
        lines.append(call(f"getRecipient {contact_id}", GET_RECIPIENT, params, _recipient))
    return lines


def main(argv: list[str]) -> int:
    for line in check(get_settings(), argv):
        print(line)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
