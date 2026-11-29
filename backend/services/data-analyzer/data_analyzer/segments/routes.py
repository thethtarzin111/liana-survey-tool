"""Results -> Segment builder. The AI steps (comment themes, segment wording) run
outside the database transaction, as calls to Liana do."""

import hashlib
import json
import logging
from collections import OrderedDict
from functools import lru_cache
from threading import Lock
from typing import Any
from uuid import UUID

import psycopg
from fastapi import APIRouter, Depends, HTTPException, Response

from liana_survey_shared.config import get_settings
from liana_survey_shared.web.auth import CurrentUser, current_user
from liana_survey_shared.web.db import TenantDB, tenant_db

from ..insights import domain as insights
from ..insights import repo as insights_repo
from ..insights.ports import CommentGrouper, ThemeWriter
from ..insights.routes import grouper, writer
from . import domain, repo
from .adapters import build_segment_writer
from .ports import SegmentWriter
from .schemas import AudienceSegment, NewSegment, SegmentChanges, SegmentSuggestions

router = APIRouter(prefix="/api/v1/results", tags=["results"])
log = logging.getLogger(__name__)


@lru_cache
def segment_writer() -> SegmentWriter:
    return build_segment_writer(get_settings())


#: Comment themes from earlier requests, by what they were made from (see Themes.of).
#: With a real LLM a theme run is slow and costs money; opening the tab, saving and
#: updating readers would each run it again without this.
_THEMES: "OrderedDict[str, tuple[dict[str, str], bool]]" = OrderedDict()
_THEMES_LOCK = Lock()
THEME_CACHE_SIZE = 64


def _theme_key(comments: list, info: dict[str, Any], grouper: Any, writer: Any) -> str:
    """A hash of everything the themes depend on: each comment's id, text and score,
    the scale, the reasons and the AI adapters. A new or changed answer gives a new
    key, so a cached result is never out of date."""
    parts = [grouper.name, writer.name, info["kind"], list(info["reasons"])]
    parts += [[str(c.response_id), c.text, c.answer] for c in comments]
    return hashlib.sha256(json.dumps(parts, ensure_ascii=False).encode()).hexdigest()


class Themes:
    """The comment insights step, as one dependency: which theme each response's
    comment has."""

    def __init__(
        self,
        group_with: CommentGrouper = Depends(grouper),
        write_with: ThemeWriter = Depends(writer),
    ) -> None:
        self.grouper = group_with
        self.writer = write_with

    def of(self, data: dict[str, Any] | None, info: dict[str, Any]) -> tuple[dict, bool]:
        """{response id: theme label}, and whether there were enough comments. The same
        comments give the cached result (per process, the last THEME_CACHE_SIZE). A
        failing AI step leaves the themes out rather than failing the page, and is
        not cached, so the next request tries again."""
        if data is None:
            return {}, False
        comments, _ = insights.collect(data["rows"])
        key = _theme_key(comments, info, self.grouper, self.writer)
        with _THEMES_LOCK:
            cached = _THEMES.get(key)
            if cached is not None:
                _THEMES.move_to_end(key)
        if cached is None:
            try:
                result = insights.analyse(
                    comments, info["kind"], list(info["reasons"]), self.grouper, self.writer
                )
            except Exception:
                log.exception("comment themes for the segment builder failed")
                return {}, False
            cached = (result["assignments"], result["status"] == "ready")
            with _THEMES_LOCK:
                _THEMES[key] = cached
                while len(_THEMES) > THEME_CACHE_SIZE:
                    _THEMES.popitem(last=False)
        assigned, ready = cached
        themes = {
            c.response_id: assigned[c.comment_id] for c in comments if c.comment_id in assigned
        }
        return themes, ready


def _info(conn: psycopg.Connection, survey_id: UUID) -> dict[str, Any]:
    info = repo.survey(conn, survey_id)
    if info is None:
        raise HTTPException(404, "Survey not found")
    return {**info, "reasons": [r for r in info["reasons"] if isinstance(r, str)]}


def _shown(row: dict[str, Any]) -> dict[str, Any]:
    return {**row, "label": domain.label(row["rule"]), "tone": domain.tone(row["rule"])}


def _base_key(title: str, name: str) -> str:
    return domain.slug(f"{domain.slug(title, 30)} {name}")


@router.get("/{survey_id}/segment-builder", response_model=SegmentSuggestions)
def suggest_segments(
    survey_id: UUID,
    db: TenantDB = Depends(tenant_db),
    themes: Themes = Depends(),
    words: SegmentWriter = Depends(segment_writer),
) -> dict:
    """Segments worth making for the survey, and why that many (see segments.domain).
    Membership comes from rules in code; the AI finds comment themes and words the
    segments."""
    with db() as conn:
        info = _info(conn, survey_id)
        rows = repo.reader_rows(conn, survey_id)
        comments = insights_repo.comment_rows(conn, survey_id, None)
        saved = repo.segments(conn, survey_id)
    by_theme, themes_used = themes.of(comments, info)
    found = domain.readers(rows, by_theme)
    result = domain.suggest(found, info["kind"], info["reasons"])
    picked = result["segments"]
    items: Any = []
    if picked:
        try:
            items = words.describe(domain.writer_input(picked, info["kind"]))
        except Exception:
            log.exception("wording the suggested segments failed")
    saved_rules = {_rule_id(row["rule"]): row["id"] for row in saved}
    segments = [
        {
            **s,
            "key": _base_key(info["title"], s["name"]),
            "saved_id": saved_rules.get(_rule_id(s["rule"])),
        }
        for s in domain.named(picked, items)
    ]
    return {
        **result,
        "segments": segments,
        "survey_id": survey_id,
        "kind": info["kind"],
        "min_members": domain.MIN_MEMBERS,
        "min_share": domain.MIN_SHARE,
        "max_segments": domain.MAX_SEGMENTS,
        "themes_used": themes_used,
        "run": {"themes": themes.writer.name if themes_used else None, "writer": words.name},
    }


def _rule_id(rule: dict[str, Any]) -> tuple:
    """The same for two rules that pick the same readers. Values are compared in any
    case on purpose: themes match in any case (domain.matches), so "Price" and "price"
    are one rule."""
    return tuple(sorted((k, str(v).casefold()) for k, v in rule.items()))


def _members(
    db: TenantDB, survey_id: UUID, rule: Any, themes: Themes
) -> tuple[dict[str, Any], dict[str, Any], list[tuple[UUID, str]]]:
    """The survey, the clean rule and who it picks now. Raises 404 or 422."""
    with db() as conn:
        info = _info(conn, survey_id)
        try:
            clean = domain.clean_rule(rule, info["kind"], info["reasons"])
        except domain.InvalidRule as error:
            raise HTTPException(422, str(error)) from None
        rows = repo.reader_rows(conn, survey_id)
        comments = insights_repo.comment_rows(conn, survey_id, None) if "theme" in clean else None
    by_theme, _ = themes.of(comments, info)
    found = domain.members(clean, domain.readers(rows, by_theme), info["kind"])
    return info, clean, [(r.response_id, r.contact_ref) for r in found if r.contact_ref]


@router.get("/{survey_id}/audience-segments", response_model=list[AudienceSegment])
def saved_segments(survey_id: UUID, db: TenantDB = Depends(tenant_db)) -> list[dict]:
    """The survey's saved segments with their member and sending counts."""
    with db() as conn:
        _info(conn, survey_id)
        return [_shown(row) for row in repo.segments(conn, survey_id)]


@router.post("/{survey_id}/audience-segments", response_model=AudienceSegment, status_code=201)
def save_segment(
    survey_id: UUID,
    body: NewSegment,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    themes: Themes = Depends(),
) -> dict:
    """Save a segment (a suggestion, or one made by hand) and fill its member list.
    Its key, the tag to filter on in LianaAutomation, is fixed from now on."""
    info, clean, picked = _members(db, survey_id, body.rule.model_dump(exclude_none=True), themes)
    name = " ".join(body.name.split())
    if not name:
        raise HTTPException(422, "Name the segment.")
    with db() as conn:
        if any(_rule_id(row["rule"]) == _rule_id(clean) for row in repo.segments(conn, survey_id)):
            raise HTTPException(409, "This segment is saved already.")
        base = _base_key(info["title"], name)
        fields = {
            "key": domain.unique_key(base, repo.keys_like(conn, base)),
            "name": name,
            "description": body.description.strip(),
            "suggested_action": body.suggested_action.strip(),
            "rule": clean,
            "source": body.source,
        }
        try:
            segment_id = repo.add_segment(conn, user.tenant_id, survey_id, user.user_id, fields)
        except psycopg.errors.UniqueViolation:
            raise HTTPException(
                409, "A segment with this name was just saved. Try again."
            ) from None
        repo.set_members(conn, user.tenant_id, segment_id, picked)
        return _shown(repo.segment(conn, survey_id, segment_id))


@router.patch("/{survey_id}/audience-segments/{segment_id}", response_model=AudienceSegment)
def change_segment(
    survey_id: UUID, segment_id: UUID, body: SegmentChanges, db: TenantDB = Depends(tenant_db)
) -> dict:
    """Rename a segment or change its texts. The key and the rule stay, so a segment
    built on it in LianaAutomation keeps working."""
    changes = {k: " ".join(v.split()) for k, v in body.model_dump(exclude_none=True).items()}
    if changes.get("name") == "":
        raise HTTPException(422, "Name the segment.")
    with db() as conn:
        if not repo.change_segment(conn, survey_id, segment_id, changes):
            raise HTTPException(404, "Segment not found")
        return _shown(repo.segment(conn, survey_id, segment_id))


@router.post("/{survey_id}/audience-segments/{segment_id}/refresh", response_model=AudienceSegment)
def refresh_segment(
    survey_id: UUID,
    segment_id: UUID,
    db: TenantDB = Depends(tenant_db),
    user: CurrentUser = Depends(current_user),
    themes: Themes = Depends(),
) -> dict:
    """Match the member list to the latest answers: new readers wait to be sent."""
    with db() as conn:
        row = repo.segment(conn, survey_id, segment_id)
    if row is None:
        raise HTTPException(404, "Segment not found")
    try:
        _, _, picked = _members(db, survey_id, row["rule"], themes)
    except HTTPException as error:
        if error.status_code != 422:
            raise
        raise HTTPException(
            409,
            f"This segment no longer fits the survey: {error.detail} Delete it and save a new one.",
        ) from None
    with db() as conn:
        repo.set_members(conn, user.tenant_id, segment_id, picked)
        return _shown(repo.segment(conn, survey_id, segment_id))


@router.delete("/{survey_id}/audience-segments/{segment_id}", status_code=204)
def delete_segment(
    survey_id: UUID, segment_id: UUID, db: TenantDB = Depends(tenant_db)
) -> Response:
    """Delete the segment here. What was sent stays in LianaAutomation and the sync log."""
    with db() as conn:
        if not repo.delete_segment(conn, survey_id, segment_id):
            raise HTTPException(404, "Segment not found")
    return Response(status_code=204)
