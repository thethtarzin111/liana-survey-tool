from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field


class ContactRules(BaseModel):
    #: A contact asked, or who answered, within this many days is left out of new send
    #: lists. 0 = off.
    rest_days: int
    #: The server has the LianaMailer API settings.
    set_up: bool


class ContactRulesIn(BaseModel):
    rest_days: int = Field(ge=0, le=365)


class MailerList(BaseModel):
    id: int
    name: str
    members: int | None


class ListChoice(BaseModel):
    list_id: int


class RecentSurvey(BaseModel):
    survey_id: UUID
    title: str
    contacts: int


class AudienceCheck(BaseModel):
    survey_id: UUID
    list_id: int
    list_name: str
    rest_days: int
    members: int
    #: Got this survey already.
    this_survey: int
    #: Asked or answered another survey within rest_days.
    recently: int
    eligible: int
    recent_surveys: list[RecentSurvey]


class SendList(BaseModel):
    id: UUID
    survey_id: UUID
    source_list_id: int
    source_list_name: str
    list_id: int | None
    list_name: str
    members: int
    this_survey: int
    recently: int
    no_email: int
    invited: int
    #: Of the invited contacts, how many answered.
    answered: int
    rest_days: int
    status: Literal["filling", "ready", "failed"]
    last_error: str | None
    created_at: datetime


class ContactLookup(BaseModel):
    email: str | None = Field(None, max_length=254)
    contact_id: str | None = Field(None, max_length=20)


class ContactSurvey(BaseModel):
    survey_id: UUID
    title: str
    invited_at: datetime | None
    answered_at: datetime | None


class ContactHistory(BaseModel):
    contact_id: str
    #: Shortened, e.g. an…@example.com; the address is never stored.
    contact: str
    rest_days: int
    #: Until then the rest period keeps the contact off new send lists.
    rest_until: datetime | None
    surveys: list[ContactSurvey]


class LookupCheck(BaseModel):
    """The Integrations page's "Test lookup": whether LianaMailer accepts the API
    settings, and what to fix when it doesn't."""

    ok: bool
    message: str
