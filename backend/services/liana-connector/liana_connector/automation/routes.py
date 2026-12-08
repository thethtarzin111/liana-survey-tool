"""The Integrations page's API. Calls to Liana run outside the database transaction,
so a slow Liana never keeps a connection open."""

import logging
from collections.abc import Callable
from datetime import UTC, datetime
from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Response

from liana_survey_shared.config import get_settings
from liana_survey_shared.web.auth import CurrentUser, current_user
from liana_survey_shared.web.db import TenantDB, tenant_db

from ..ports.contact_directory import ContactDirectory
from . import contacts, domain, repo, secrets
from .client import AutomationClient, LianaError, build_client
from .schemas import (
    Channel,
    Connection,
    ConnectionChanges,
    CredentialsIn,
    IntegrationsStatus,
    NewChannel,
    SegmentSendResult,
    SyncEvent,
    TestEventIn,
)

router = APIRouter(prefix="/api/v1/integrations", tags=["integrations"])
log = logging.getLogger(__name__)

ClientFactory = Callable[[str, str, str], AutomationClient]


def demo_allowed() -> bool:
    return get_settings().auth_mode == "dev"


def client_factory() -> ClientFactory:
    """Builds the client for a host; the demo host only in dev mode. Tests replace this."""
    allow_demo = demo_allowed()

    def build(host: str, client_id: str, secret: str) -> AutomationClient:
        return build_client(host, client_id, secret, allow_demo=allow_demo)

    return build


def contact_directory() -> ContactDirectory:
    """LianaMailer, to look up a contact's email address before a Retry. Tests
    replace this."""
    from ..factory import build_contact_directory

    return build_contact_directory(get_settings())


def _key() -> str:
    """INTEGRATION_SECRET_KEY, refused outside dev mode if it is the default or short."""
    settings = get_settings()
    try:
        return secrets.check_key(settings.integration_secret_key, settings.auth_mode)
    except secrets.WeakKey as error:
        raise HTTPException(500, str(error)) from None


def _connection(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "settings": domain.merged_settings(row["settings"])}


def _event(row: dict[str, Any]) -> dict[str, Any]:
    contact = row.get("contact_hint") or domain.masked_email(domain.contact_of(row["payload"]))
    return {**row, "contact": contact}


def _saved(db: TenantDB) -> dict[str, Any]:
    with db() as conn:
        row = repo.get(conn)
    if row is None:
        raise HTTPException(404, "LianaAutomation is not connected")
    return row


def _client(row: dict[str, Any], build: ClientFactory, db: TenantDB) -> AutomationClient:
    try:
        secret = secrets.decrypt(row["secret_encrypted"], _key())
        return build(row["host"], row["client_id"], secret)
    except secrets.UnreadableSecret:
        message = "The saved secret can no longer be read. Enter the credentials again."
    except LianaError as error:  # e.g. a demo connection outside dev mode
        message = str(error)
    with db() as conn:
        repo.update(conn, status="error", last_error=message)
    raise HTTPException(409, message)


@router.get("", response_model=IntegrationsStatus)
def integrations(db: TenantDB = Depends(tenant_db), directory=Depends(contact_directory)) -> dict:
    """Card status for the Integrations page."""
    from ..adapters.lianamailer.directory import NotSetUp

    with db() as conn:
        row = repo.get(conn)
        counts = repo.event_counts(conn)
    return {
        "liana_automation": _connection(row) if row else None,
        "events": counts,
        "demo_available": demo_allowed(),
        "lianamailer_set_up": not isinstance(directory, NotSetUp),
    }


@router.put("/liana-automation", response_model=Connection)
def save_credentials(
    body: CredentialsIn,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
) -> dict:
    """Wizard step 1. The secret is encrypted before it is stored and never returned."""
    try:
        host = domain.clean_host(body.host, demo_allowed())
    except domain.InvalidInput as error:
        raise HTTPException(422, str(error)) from None
    encrypted = hint = None
    if body.client_secret:
        encrypted = secrets.encrypt(body.client_secret, _key())
        hint = domain.secret_hint(body.client_secret)
    with db() as conn:
        existing = repo.get(conn)
        if existing is None and encrypted is None:
            raise HTTPException(422, "Enter the client secret.")
        settings = domain.merged_settings(existing["settings"] if existing else None)
        row = repo.save_credentials(
            conn, user.tenant_id, host, body.client_id.strip(), encrypted, hint, settings
        )
    return _connection(row)


@router.post("/liana-automation/test", response_model=Connection)
def test_connection(db: TenantDB = Depends(tenant_db), build=Depends(client_factory)) -> dict:
    """Wizard step 2: ping Liana. The result is the connection's status and last_error."""
    row = _saved(db)
    client = _client(row, build, db)
    try:
        client.ping()
        changes: dict[str, Any] = {"status": "connected", "last_error": None}
    except LianaError as error:
        changes = {"status": "error", "last_error": str(error)}
    else:
        name = _channel_name(client, row["channel_id"])
        if name and name != row["channel_name"]:
            changes["channel_name"] = name  # renamed in LianaAutomation since it was chosen
    with db() as conn:
        return _connection(repo.update(conn, **changes))


def _channel_name(client: AutomationClient, channel_id: str | None) -> str | None:
    """The chosen channel's name in LianaAutomation now, or None (no channel chosen, it
    is gone, or the list could not be read: the saved name stays)."""
    if not channel_id:
        return None
    try:
        channels = client.channels()
    except LianaError:
        return None
    return next((c["name"] for c in channels if str(c["id"]) == str(channel_id)), None)


@router.get("/liana-automation/channels", response_model=list[Channel])
def channels(db: TenantDB = Depends(tenant_db), build=Depends(client_factory)) -> list[dict]:
    """Wizard step 3: the account's channels."""
    try:
        return _client(_saved(db), build, db).channels()
    except LianaError as error:
        raise HTTPException(502, str(error)) from None


@router.post("/liana-automation/channels", response_model=Channel, status_code=201)
def create_channel(
    body: NewChannel, db: TenantDB = Depends(tenant_db), build=Depends(client_factory)
) -> dict:
    """Wizard step 3: create a channel, e.g. "Survey tool (test)"."""
    try:
        return _client(_saved(db), build, db).create_channel(body.name.strip())
    except LianaError as error:
        raise HTTPException(502, str(error)) from None


@router.patch("/liana-automation", response_model=Connection)
def change_connection(body: ConnectionChanges, db: TenantDB = Depends(tenant_db)) -> dict:
    """Wizard steps 3 and 4: the channel and the "what to send" switches."""
    with db() as conn:
        row = repo.get(conn)
        if row is None:
            raise HTTPException(404, "LianaAutomation is not connected")
        changes: dict[str, Any] = {}
        if body.channel_id is not None:
            changes["channel_id"] = body.channel_id
            changes["channel_name"] = body.channel_name or body.channel_id
        if body.settings is not None:
            changes["settings"] = domain.merged_settings(row["settings"], body.settings)
        if not changes:
            return _connection(row)
        return _connection(repo.update(conn, **changes))


#: Shown in the sync log when sending failed in an unexpected way (logged in full).
UNEXPECTED = "Sending failed unexpectedly. Try again."


def _sender(db: TenantDB, build: ClientFactory) -> tuple[dict[str, Any], AutomationClient]:
    """The connection and its client, or the HTTP error saying why events can't be sent.
    Runs before an event is created or claimed, so a refusal never leaves one pending."""
    row = _saved(db)
    if not row["channel_id"]:
        raise HTTPException(409, "Choose a channel first.")
    return row, _client(row, build, db)


def _send(
    event: dict[str, Any],
    row: dict[str, Any],
    client: AutomationClient,
    db: TenantDB,
    directory: ContactDirectory | None = None,
) -> dict[str, Any]:
    """Send one pending event and record the attempt. Every way out records an outcome,
    so the event never stays pending. A wrong host (404) or credentials also mark the
    connection as broken, so nothing more is sent until it is fixed.

    An event still waiting for the contact's email address (its lookup failed
    earlier) gets it from LianaMailer first, through `directory`."""
    if directory is not None:
        try:
            payload = contacts.with_email(event["payload"], directory, db, event["response_id"])
        except (contacts.NotSent, contacts.LookupFailed) as problem:
            status = "skipped" if isinstance(problem, contacts.NotSent) else "failed"
            with db() as conn:
                return _event(repo.mark_event(conn, event["id"], status, str(problem)))
        # Sent with the address; the row keeps the contact id and a shortened address.
        with db() as conn:
            repo.set_contact_hint(
                conn, event["id"], domain.masked_email(domain.contact_of(payload))
            )
        event = {**event, "payload": payload}
    status, error, answer = "sent", None, None
    try:
        answer = client.import_events(domain.import_body(row["channel_id"], [event["payload"]]))
    except LianaError as failure:
        status, error, answer = "failed", str(failure), failure.response
        if failure.kind in ("config", "auth"):
            with db() as conn:
                repo.update(conn, status="error", last_error=error)
    except Exception:
        log.exception("sending event %s failed unexpectedly", event["id"])
        with db() as conn:
            repo.finish_event(conn, event["id"], "failed", UNEXPECTED)
        raise
    with db() as conn:
        return _event(repo.finish_event(conn, event["id"], status, error, answer))


@router.post("/liana-automation/test-event", response_model=SyncEvent, status_code=201)
def send_test_event(
    body: TestEventIn,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    build=Depends(client_factory),
) -> dict:
    """Wizard step 5: a survey_answered event for a made-up @example.com contact."""
    try:
        email = domain.test_contact(body.email)
    except domain.InvalidInput as error:
        raise HTTPException(422, str(error)) from None
    row, client = _sender(db, build)
    payload = domain.test_event(email, datetime.now(UTC))
    with db() as conn:
        event = repo.add_event(conn, user.tenant_id, "survey_answered", payload, test=True)
    return _send(event, row, client, db)


@router.get("/liana-automation/events", response_model=list[SyncEvent])
def sync_log(
    status: Annotated[str | None, Query(pattern="^(pending|sent|retrying|failed|skipped)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
    db: TenantDB = Depends(tenant_db),
) -> list[dict]:
    """The sync log, newest first."""
    with db() as conn:
        return [_event(row) for row in repo.events(conn, status, limit)]


@router.post("/events/{event_id}/retry", response_model=SyncEvent)
def retry_event(
    event_id: UUID,
    db: TenantDB = Depends(tenant_db),
    build=Depends(client_factory),
    directory=Depends(contact_directory),
) -> dict:
    """Send a failed event again, with the same data. One still waiting for the
    contact's email address gets it from LianaMailer first."""
    with db() as conn:
        event = repo.get_event(conn, event_id)
    if event is None:
        raise HTTPException(404, "Event not found")
    if event["status"] == "sent":
        raise HTTPException(409, "This event was already sent.")
    if event["status"] == "skipped":
        raise HTTPException(409, "This answer is not sent on purpose (see the reason).")
    # Checks first: if the connection is gone or broken, the event stays failed and
    # can be retried once it is fixed.
    row, client = _sender(db, build)
    with db() as conn:
        # Atomic, so a double click sends once: only one request moves it to pending.
        event = repo.claim_event(conn, event_id)
    if event is None:
        raise HTTPException(409, "This event is already being sent.")
    return _send(event, row, client, db, directory)


#: Members sent by one press of "Send to LianaAutomation"; the rest wait for the next.
#: Each takes 2-3 short transactions and a LianaMailer lookup (cached for a day): if
#: the real lookup is slow, lower this or move sending to the worker.
SEGMENT_BATCH = 200


@router.post("/liana-automation/segments/{segment_id}/send", response_model=SegmentSendResult)
def send_segment(
    segment_id: UUID,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    build=Depends(client_factory),
    directory=Depends(contact_directory),
) -> dict:
    """Send an audience segment's new members (Results -> Segment builder) to
    LianaAutomation: one survey_segment event per reader, with the email address
    looked up in LianaMailer, each in the sync log. Members sent before are not sent
    again. Sending stops when the connection breaks; the rest wait for the next press."""
    with db() as conn:
        segment = repo.audience_segment(conn, segment_id)
    if segment is None:
        raise HTTPException(404, "Segment not found")
    row, client = _sender(db, build)
    if domain.not_ready(row):
        raise HTTPException(
            409, "LianaAutomation is not connected. Test the connection on the Integrations page."
        )
    from ..adapters.lianamailer.directory import NotSetUp

    if isinstance(directory, NotSetUp):
        # Every member is a LianaMailer contact id: without the lookup none could be sent.
        raise HTTPException(
            409,
            "Contact lookup (the LianaMailer API) is not set up on the server, so "
            "LianaAutomation can't be told who the readers are.",
        )
    with db() as conn:
        waiting = repo.unsent_members(conn, segment_id, SEGMENT_BATCH)
    counts = {"sent": 0, "skipped": 0, "failed": 0}
    for member in waiting:
        payload, reason = domain.segment_event(member["contact_ref"], segment)
        with db() as conn:
            event = repo.claim_member(
                conn,
                user.tenant_id,
                segment_id,
                member["response_id"],
                payload,
                "skipped" if reason else "pending",
                reason,
            )
        # The claim is committed before the send. If the process dies in between, the
        # event stays pending in the sync log with the member claimed: it is sent from
        # there (Retry), not by the next Send, so nothing is lost or sent twice.
        if event is None:  # another press is sending this member
            continue
        if reason:
            # Claimed with a skipped event and never sent by Send again, as elsewhere
            # in the sync log. The only reasons here are lasting ones: the contact id
            # is not a LianaMailer id. (A contact LianaMailer doesn't know is skipped
            # by _send the same way.) A missing address can't happen: members are
            # identified by contact id, and LianaMailer gives the address.
            counts["skipped"] += 1
            continue
        # A failed member keeps its event: it is retried from the sync log (Retry),
        # not by the next Send, so `remaining` does not count it; the segment card
        # shows it under "not sent".
        result = _send(event, row, client, db, directory)
        counts[result["status"] if result["status"] in counts else "failed"] += 1
        if result["status"] == "failed":
            # One extra query per failure: a broken connection would fail every
            # member, so the rest wait (unclaimed) for the next Send.
            with db() as conn:
                broken = (repo.get(conn) or {}).get("status") != "connected"
            if broken:
                break
    with db() as conn:
        if counts["sent"]:
            repo.segment_sent(conn, segment_id)
        remaining = repo.count_unsent(conn, segment_id)
    return {"segment_id": segment_id, **counts, "remaining": remaining}


@router.delete("/liana-automation", status_code=204)
def disconnect(db: TenantDB = Depends(tenant_db)) -> Response:
    """Forget the credentials and the channel. The sync log stays."""
    with db() as conn:
        if not repo.delete(conn):
            raise HTTPException(404, "LianaAutomation is not connected")
    return Response(status_code=204)
