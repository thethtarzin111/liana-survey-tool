"""LianaMailer adapter for the MailingLists port: read lists, make a survey's send list.

LianaMailer REST API v1 (https://rest.lianamailer.com/docs/), signed like
getRecipient (directory.signed_headers). v1 parameters are positional:

    getMailingLists          [include_deleted]                 -> [{"id", "name", "members", ...}]
    getMailingListMembers    [list_id, from, num, order, sort, filter] -> [recipient id, ...]
    getRecipientList         [ids]          -> [["member", "email", "sms", "property"], [..], ..]
    getRecipientByEmail      [email, include_deleted]          -> {"recipient": {"id", ..}, ..}
    createMailingList        [name, description, self_service, condition, site, cem_segment,
                              ext_id, ext_id_type]             -> list id
    importJSONToMailingList  [list_id, emails as a JSON string] -> true

At most four requests a second (the docs: more can answer 429), so the starts of
calls are spaced out by one throttle shared by every request in this process (run
one connector process per LianaMailer account, or the processes add up). Lists are
read and filled in batches of BATCH. The answers hold email addresses: only their
status is logged.

To check with Liana before production: that importJSONToMailingList puts existing
contacts on the list without changing their details or consents.
"""

import json
import logging
import threading
import time
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Any

import httpx

from ...ports.contact_directory import DirectoryNotSetUp, DirectoryUnavailable
from .directory import (
    SETTINGS,
    account_refused,
    excerpt,
    refused_account,
    signed_headers,
    unreadable,
)

log = logging.getLogger(__name__)

BATCH = 1000
#: The docs allow four requests a second.
MIN_INTERVAL = 0.25


class Refused(DirectoryUnavailable):
    """LianaMailer answered but refused the call (a 4xx other than 401, 403 or 429, or
    "succeed": false): for a lookup, usually an unknown address."""


class Throttle:
    """Spaces the starts of calls `interval` seconds apart, across threads."""

    def __init__(
        self,
        interval: float = MIN_INTERVAL,
        sleep: Callable[[float], None] = time.sleep,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.interval = interval
        self.sleep = sleep
        self.clock = clock
        self._lock = threading.Lock()
        self._next: float | None = None

    def wait(self) -> None:
        with self._lock:
            now = self.clock()
            start = now if self._next is None else max(now, self._next)
            self._next = start + self.interval
        if start > now:
            self.sleep(start - now)


#: Shared by every LianaMailerLists in the process: one is built per request.
SHARED_THROTTLE = Throttle()


def _is_id(value: str) -> bool:
    return value.isascii() and value.isdigit()


class LianaMailerLists:
    def __init__(
        self,
        host: str,
        user: str,
        secret: str,
        realm: str = "EUR",
        *,
        http: httpx.Client | None = None,
        now: Callable[[], datetime] = lambda: datetime.now(UTC),
        throttle: Throttle | None = None,
    ) -> None:
        self.base = "https://" + host.strip().removeprefix("https://").rstrip("/")
        self.user = user.strip()
        self.secret = secret
        self.realm = realm.strip() or "EUR"
        self.http = http or httpx.Client(timeout=30)
        self.now = now
        self.throttle = throttle or SHARED_THROTTLE

    def _call(self, method: str, params: list[Any]) -> Any:
        """One signed v1 call; its `result`. Raises DirectoryNotSetUp (credentials
        refused), Refused (the call refused) or DirectoryUnavailable (down, slow, rate
        limited)."""
        self.throttle.wait()
        path = f"/api/v1/{method}"
        body = json.dumps(params, separators=(",", ":"))
        date = self.now().isoformat(timespec="seconds")
        headers = signed_headers(self.realm, self.user, self.secret, "POST", body, path, date)
        try:
            res = self.http.post(self.base + path, content=body.encode(), headers=headers)
        except httpx.HTTPError as error:
            raise DirectoryUnavailable("Could not reach LianaMailer. Try again later.") from error
        log.info("LianaMailer %s: HTTP %s", method, res.status_code)
        if res.status_code in (401, 403):
            raise DirectoryNotSetUp(
                f"LianaMailer refused the API credentials ({res.status_code}). Check {SETTINGS}"
                " and LIANAMAILER_API_REALM on the server."
            )
        if res.status_code == 429 or res.status_code >= 500:
            raise DirectoryUnavailable(f"LianaMailer answered {res.status_code}. Try again later.")
        try:
            answer = res.json()
        except ValueError:
            raise unreadable(res, method) from None
        if isinstance(answer, dict) and answer.get("succeed") is False:
            message = excerpt(str(answer.get("message") or ""))
            if message and account_refused(message):
                raise refused_account(message, res.status_code)
        if res.status_code >= 400 or not isinstance(answer, dict) or answer.get("succeed") is False:
            raise Refused(f"LianaMailer refused {method} ({res.status_code}).")
        return answer.get("result")

    def lists(self) -> list[dict]:
        result = self._call("getMailingLists", [0])
        found = []
        for item in result if isinstance(result, list) else []:
            if isinstance(item, dict) and item.get("id") is not None and not item.get("deleted"):
                members = str(item.get("members"))
                found.append(
                    {
                        "id": int(item["id"]),
                        "name": str(item.get("name") or item["id"]),
                        "members": int(members) if _is_id(members) else None,
                    }
                )
        return found

    def members(self, list_id: int, limit: int) -> list[str]:
        found: list[str] = []
        while len(found) < limit:
            num = min(BATCH, limit - len(found))
            page = self._call("getMailingListMembers", [list_id, len(found), num, None, None, None])
            ids = (
                [str(i) for i in page if isinstance(i, int | str)] if isinstance(page, list) else []
            )
            found += ids
            if len(ids) < num:
                break
        return found

    def emails(self, contact_ids: list[str]) -> dict[str, str]:
        found: dict[str, str] = {}
        for start in range(0, len(contact_ids), BATCH):
            ids = [int(i) for i in contact_ids[start : start + BATCH] if _is_id(i)]
            if ids:
                found |= _table_emails(self._call("getRecipientList", [ids]))
        return found

    def contact_by_email(self, email: str) -> str | None:
        try:
            result = self._call("getRecipientByEmail", [email, False])
        except Refused:
            return None  # the API refuses an unknown address; an outage is raised
        if not isinstance(result, dict):
            return None
        recipient = result.get("recipient")
        found = (recipient if isinstance(recipient, dict) else result).get("id")
        return str(found) if found is not None else None

    def create_list(self, name: str, description: str) -> int:
        result = self._call(
            "createMailingList", [name, description, False, None, None, None, None, None]
        )
        if not isinstance(result, int):
            raise DirectoryUnavailable("LianaMailer did not give the new list's id.")
        return result

    def add_to_list(self, list_id: int, emails: list[str]) -> None:
        for start in range(0, len(emails), BATCH):
            batch = emails[start : start + BATCH]
            self._call("importJSONToMailingList", [list_id, json.dumps(batch)])


def _table_emails(table: Any) -> dict[str, str]:
    """{id: email} from a getRecipientList answer: a header row, then one row each."""
    if not isinstance(table, list) or not table or not isinstance(table[0], list):
        return {}
    header = [str(h) for h in table[0]]
    if "member" not in header or "email" not in header:
        return {}
    member, email = header.index("member"), header.index("email")
    found = {}
    for row in table[1:]:
        if isinstance(row, list) and len(row) > max(member, email):
            address = row[email]
            if isinstance(address, str) and "@" in address:
                found[str(row[member])] = address.strip().lower()
    return found


class DemoLists:
    """A fake LianaMailer for local development (LIANAMAILER_API_HOST=demo): two lists
    of made-up contacts (contact.<id>@example.com, as DemoDirectory) and the lists
    made here, kept in memory until the connector restarts."""

    _made: dict[int, dict[str, Any]] = {}
    LISTS = {
        501: ("Members (demo)", [str(i) for i in range(10001, 10041)]),
        502: ("Volunteers (demo)", [str(i) for i in range(10031, 10051)]),
    }

    def lists(self) -> list[dict]:
        found = [{"id": i, "name": n, "members": len(m)} for i, (n, m) in self.LISTS.items()]
        found += [
            {"id": i, "name": made["name"], "members": len(made["emails"])}
            for i, made in self._made.items()
        ]
        return found

    def members(self, list_id: int, limit: int) -> list[str]:
        if list_id in self.LISTS:
            return self.LISTS[list_id][1][:limit]
        if list_id in self._made:
            return [e.split(".")[1].split("@")[0] for e in self._made[list_id]["emails"]][:limit]
        raise DirectoryUnavailable("LianaMailer refused getMailingListMembers (404).")

    def emails(self, contact_ids: list[str]) -> dict[str, str]:
        return {i: f"contact.{i}@example.com" for i in contact_ids if _is_id(i) and len(i) >= 5}

    def contact_by_email(self, email: str) -> str | None:
        name, _, domain = email.strip().lower().partition("@")
        number = name.removeprefix("contact.")
        return number if domain == "example.com" and _is_id(number) else None

    def create_list(self, name: str, description: str) -> int:
        list_id = 900 + len(self._made) + 1
        self._made[list_id] = {"name": name, "emails": []}
        return list_id

    def add_to_list(self, list_id: int, emails: list[str]) -> None:
        self._made[list_id]["emails"] += emails


class NoLists:
    """No LianaMailer API settings on this server."""

    def __init__(self, reason: str | None = None) -> None:
        self.reason = reason or (
            f"The LianaMailer API is not set up on the server ({SETTINGS}), so LianaMailer "
            "lists can't be read or made."
        )

    def _refuse(self, *_: Any) -> Any:
        raise DirectoryNotSetUp(self.reason)

    lists = members = emails = contact_by_email = create_list = add_to_list = _refuse
