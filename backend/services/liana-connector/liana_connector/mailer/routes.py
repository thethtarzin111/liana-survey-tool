"""LianaMailer on the Integrations page and a live survey's page: lists, send lists
without repeat surveys, a contact's survey history and the rest period. Calls to
LianaMailer run outside the database transaction. Email addresses from LianaMailer
are only held in memory to fill a list: never stored, logged or returned."""

import logging
from datetime import UTC, datetime
from typing import Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Response

from liana_survey_shared.config import get_settings
from liana_survey_shared.web.auth import CurrentUser, current_user
from liana_survey_shared.web.db import TenantDB, tenant_db

from ..automation.domain import masked_email
from ..ports.contact_directory import DirectoryNotSetUp, DirectoryUnavailable
from ..ports.mailing_lists import MailingLists
from . import domain, repo
from .schemas import (
    AudienceCheck,
    ContactHistory,
    ContactLookup,
    ContactRules,
    ContactRulesIn,
    ListChoice,
    LookupCheck,
    MailerList,
    SendList,
)

log = logging.getLogger(__name__)
router = APIRouter(prefix="/api/v1/integrations/lianamailer", tags=["integrations"])


def mailing_lists() -> MailingLists:
    """LianaMailer from LIANAMAILER_API_*. Tests replace this."""
    from ..factory import build_mailing_lists

    return build_mailing_lists(get_settings())


def now() -> datetime:
    return datetime.now(UTC)


def _set_up(lists: MailingLists) -> bool:
    from ..adapters.lianamailer.lists import NoLists

    return not isinstance(lists, NoLists)


def _mailer(call, *args: Any) -> Any:
    """A LianaMailer call, its errors as HTTP errors with a message to show."""
    try:
        return call(*args)
    except DirectoryNotSetUp as error:
        raise HTTPException(409, str(error)) from None
    except DirectoryUnavailable as error:
        raise HTTPException(502, str(error)) from None


@router.post("/test", response_model=LookupCheck)
def test_lookup(lists=Depends(mailing_lists)) -> dict:
    """One read-only LianaMailer call (getMailingLists) with the server's API settings:
    the same account the contact lookup for LianaAutomation uses. Answers 200 either
    way; `message` says what LianaMailer answered or what to fix."""
    try:
        found = lists.lists()
    except (DirectoryNotSetUp, DirectoryUnavailable) as error:
        log.info("LianaMailer lookup test failed: %s", type(error).__name__)
        return {"ok": False, "message": str(error)}
    count = len(found)
    return {
        "ok": True,
        "message": f"LianaMailer accepts the API settings ({count} "
        f"{'list' if count == 1 else 'lists'} in the account).",
    }


@router.get("/settings", response_model=ContactRules)
def settings(db: TenantDB = Depends(tenant_db), lists=Depends(mailing_lists)) -> dict:
    with db() as conn:
        return {"rest_days": repo.rest_days(conn), "set_up": _set_up(lists)}


@router.put("/settings", response_model=ContactRules)
def save_settings(
    body: ContactRulesIn,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    lists=Depends(mailing_lists),
) -> dict:
    """The rest period: how many days a contact is left out of new send lists after a
    survey. 0 turns it off; the same survey is never sent twice either way."""
    with db() as conn:
        days = repo.save_rest_days(conn, user.tenant_id, domain.clean_rest_days(body.rest_days))
    return {"rest_days": days, "set_up": _set_up(lists)}


@router.get("/lists", response_model=list[MailerList])
def mailer_lists(lists=Depends(mailing_lists)) -> list[dict]:
    """The organisation's LianaMailer lists."""
    return _mailer(lists.lists)


def _audience(
    db: TenantDB, survey_id: UUID, list_id: int, lists: MailingLists, at: datetime
) -> tuple[dict[str, Any], dict[str, Any]]:
    """The survey and who on the list may get it. Raises 404, 409, 422 or 502."""
    with db() as conn:
        survey = repo.survey(conn, survey_id)
        if survey is None:
            raise HTTPException(404, "Survey not found")
        days = repo.rest_days(conn)
    if survey["status"] != "live":
        raise HTTPException(409, "Publish the survey first: only a live survey can be sent.")
    source = next((x for x in _mailer(lists.lists) if x["id"] == list_id), None)
    if source is None:
        raise HTTPException(404, "This list is not in LianaMailer (any more).")
    members = _mailer(lists.members, list_id, domain.MAX_LIST_SIZE + 1)
    if len(members) > domain.MAX_LIST_SIZE:
        raise HTTPException(
            422,
            f"Lists of more than {domain.MAX_LIST_SIZE} contacts are not supported yet. "
            "Choose a smaller list or segment.",
        )
    with db() as conn:
        rows = repo.history(conn, list(dict.fromkeys(members)))
    found = domain.audience(members, domain.touches(rows), survey_id, days, at)
    return survey, {**found, "list_id": list_id, "list_name": source["name"], "rest_days": days}


@router.post("/surveys/{survey_id}/audience", response_model=AudienceCheck)
def check_audience(
    survey_id: UUID,
    body: ListChoice,
    db: TenantDB = Depends(tenant_db),
    lists=Depends(mailing_lists),
    at: datetime = Depends(now),
) -> dict:
    """Who on a LianaMailer list would get the survey, and why the others would not.
    Nothing is made or recorded."""
    _, found = _audience(db, survey_id, body.list_id, lists, at)
    return {**found, "survey_id": survey_id, "eligible": len(found["eligible"])}


@router.post("/surveys/{survey_id}/send-lists", response_model=SendList, status_code=201)
def make_send_list(
    survey_id: UUID,
    body: ListChoice,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    lists=Depends(mailing_lists),
    at: datetime = Depends(now),
) -> dict:
    """Make a list in LianaMailer with the contacts who may get the survey, and record
    them as asked. Send the newsletter with the survey snippet to that list."""
    survey, found = _audience(db, survey_id, body.list_id, lists, at)
    eligible = found["eligible"]
    if not eligible:
        raise HTTPException(
            409,
            "Nobody on this list can get the survey now: everyone got it already or "
            "was surveyed within the rest period.",
        )
    emails = _mailer(lists.emails, eligible)
    try:
        return _make(db, user, survey, survey_id, body, found, eligible, emails, lists, at)
    finally:
        emails.clear()  # the addresses are not needed any more


def _make(db, user, survey, survey_id, body, found, eligible, emails, lists, at) -> dict:
    reachable = [c for c in eligible if c in emails]
    if not reachable:
        raise HTTPException(409, "LianaMailer has no email address for these contacts.")
    fields = {
        "source_id": body.list_id,
        "source_name": found["list_name"],
        "name": domain.list_name(survey["title"], found["list_name"], at),
        "members": found["members"],
        "this_survey": found["this_survey"],
        "recently": found["recently"],
        "no_email": len(eligible) - len(reachable),
        "rest_days": found["rest_days"],
    }
    # Reserve the contacts first: record them as asked before anything is sent to
    # LianaMailer. Under the organisation's lock the history is read again, so a send
    # list made meanwhile (a double click, a colleague) is taken into account.
    with db() as conn:
        repo.lock_sending(conn, user.tenant_id)
        again = domain.audience(
            reachable,
            domain.touches(repo.history(conn, reachable)),
            survey_id,
            found["rest_days"],
            at,
        )["eligible"]
        if not again:
            raise HTTPException(
                409, "These contacts were just put on another send list. Check again."
            )
        row = repo.add_send_list(conn, user.tenant_id, survey_id, user.user_id, fields)
        reserved = repo.reserve(conn, user.tenant_id, survey_id, row["id"], again)
    list_id = None
    try:
        list_id = lists.create_list(
            fields["name"],
            f"Made by the survey tool for “{survey['title']}”, without contacts who got it "
            f"already or were surveyed in the last {found['rest_days']} days.",
        )
        lists.add_to_list(list_id, [emails[c] for c in reserved])
    except Exception as error:
        known = isinstance(error, DirectoryNotSetUp | DirectoryUnavailable)
        # Logged before the release, so a database error there can't hide it. The
        # messages hold no addresses.
        if known:
            log.warning("Making LianaMailer send list %s failed: %s", row["id"], error)
        else:
            log.exception("Making LianaMailer send list %s failed", row["id"])
        message = str(error) if known else "Something went wrong while the list was made."
        if list_id is not None:
            message += f" Delete the list “{fields['name']}” in LianaMailer: it may be half full."
        # If this fails too, the list stays "filling" and shows as not finished later,
        # with its contacts still counted as asked: never sent twice.
        with db() as conn:
            repo.release(conn, row["id"], list_id, message)
        raise HTTPException(502, f"{message} The send list was not finished.") from None
    with db() as conn:
        if not repo.finish_send_list(conn, row["id"], list_id):
            # Forgotten while it was being made (it looked stopped): the contacts are on
            # the list in LianaMailer now, so record them as asked again.
            # Under the organisation's lock, like any reservation. Contacts another send
            # list took meanwhile stay counted there, so `invited` can be lower than
            # the list in LianaMailer; nobody is left uncounted.
            log.warning("Send list %s was forgotten while it was made: restored", row["id"])
            repo.lock_sending(conn, user.tenant_id)
            row = repo.add_send_list(conn, user.tenant_id, survey_id, user.user_id, fields)
            repo.reserve(conn, user.tenant_id, survey_id, row["id"], reserved)
            # Just inserted in this transaction, so it is there to mark ready.
            repo.finish_send_list(conn, row["id"], list_id)
        return repo.send_list(conn, row["id"])


@router.get("/surveys/{survey_id}/send-lists", response_model=list[SendList])
def survey_send_lists(survey_id: UUID, db: TenantDB = Depends(tenant_db)) -> list[dict]:
    """The survey's send lists, newest first, with how many of the asked answered."""
    with db() as conn:
        if repo.survey(conn, survey_id) is None:
            raise HTTPException(404, "Survey not found")
        return repo.send_lists(conn, survey_id)


@router.delete("/send-lists/{send_list_id}", status_code=204)
def forget_send_list(send_list_id: UUID, db: TenantDB = Depends(tenant_db)) -> Response:
    """For a list that was not sent after all: its contacts no longer count as asked.
    Delete the list in LianaMailer yourself. A list with answers was sent: kept."""
    with db() as conn:
        result = repo.delete_send_list(conn, send_list_id)
    if result == "missing":
        raise HTTPException(404, "Send list not found")
    if result == "answered":
        raise HTTPException(
            409, "Contacts on this list have answered, so it was sent: it can't be forgotten."
        )
    if result == "making":
        raise HTTPException(409, "This send list is still being made. Try again in a moment.")
    return Response(status_code=204)


@router.post("/contact-history", response_model=ContactHistory)
def contact_history(
    body: ContactLookup,
    db: TenantDB = Depends(tenant_db),
    lists=Depends(mailing_lists),
    at: datetime = Depends(now),
) -> dict:
    """Which surveys one contact was asked or answered, by email address (looked up
    in LianaMailer, not stored) or by contact id."""
    shown: str
    if body.contact_id:
        contact_id = body.contact_id.strip()
        if not domain.is_contact_id(contact_id):
            raise HTTPException(422, "A LianaMailer contact id is a number.")
        shown = contact_id
    else:
        try:
            email = domain.clean_email(body.email or "")
        except domain.InvalidInput as error:
            raise HTTPException(422, str(error)) from None
        contact_id = _mailer(lists.contact_by_email, email)
        if contact_id is None:
            raise HTTPException(404, "LianaMailer has no contact with this address.")
        shown = masked_email(email) or contact_id
    with db() as conn:
        rows = repo.history(conn, [contact_id])
        days = repo.rest_days(conn)
    found = domain.contact_history(domain.touches(rows), days, at)
    return {**found, "contact_id": contact_id, "contact": shown, "rest_days": days}
