from datetime import datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, Field

Tone = Literal["contact", "negative", "neutral", "positive"]


class SegmentRule(BaseModel):
    """Every condition given must match. At least one is needed."""

    answer_group: str | None = Field(
        None, description="An answer group of the main question, e.g. detractors, low, loved-it"
    )
    reason: str | None = Field(None, description="One of the survey's reasons")
    theme: str | None = Field(None, description="A Comment insights theme")
    contact_requested: Literal[True] | None = None


class SuggestedSegment(BaseModel):
    key: str
    name: str
    description: str
    suggested_action: str
    label: str
    tone: Tone
    rule: dict
    members: int
    percent: int | None
    #: The saved segment with the same rule, if there is one.
    saved_id: UUID | None


class BuilderRun(BaseModel):
    themes: str | None
    writer: str


class SegmentSuggestions(BaseModel):
    survey_id: UUID
    kind: Literal["nps", "thumbs", "rating"] | None
    responses: int
    reachable: int
    considered: int
    too_small: int
    overlapping: int
    over_limit: int
    min_members: int
    min_share: int
    max_segments: int
    #: Whether comment themes could be used (enough comments for Comment insights).
    themes_used: bool
    segments: list[SuggestedSegment]
    run: BuilderRun


class AudienceSegment(BaseModel):
    id: UUID
    survey_id: UUID
    key: str
    name: str
    description: str
    suggested_action: str
    rule: dict
    label: str
    tone: Tone
    source: Literal["ai", "manual"]
    created_at: datetime
    members_updated_at: datetime | None
    last_sent_at: datetime | None
    #: Readers who meet the rule now (sent or not).
    members: int
    #: Sent earlier but no longer meeting the rule (their answer changed): LianaAutomation
    #: still has them in the segment.
    sent_earlier: int
    sent: int
    waiting: int
    not_sent: int


class NewSegment(BaseModel):
    name: str = Field(min_length=1, max_length=80)
    rule: SegmentRule
    description: str = Field("", max_length=300)
    suggested_action: str = Field("", max_length=300)
    source: Literal["ai", "manual"] = "ai"


class SegmentChanges(BaseModel):
    name: str | None = Field(None, min_length=1, max_length=80)
    description: str | None = Field(None, max_length=300)
    suggested_action: str | None = Field(None, max_length=300)
