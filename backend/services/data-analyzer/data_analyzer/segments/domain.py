"""AI segment builder rules: plain Python, no framework code.

A segment is a group of a survey's newsletter readers that deserves its own follow-up
in LianaAutomation, e.g. "Detractors who wrote about Price". How the builder decides
how many segments a survey needs:

1. Facts per response: the main answer's group (detractors, passives, promoters...),
   the reasons chosen, the comment's theme (the AI step of Comment insights: it finds
   what people write about) and "Contact me".
2. Candidates: every answer group, every answer group with one reason or one theme,
   and "asked to be contacted". Without a scale question: the reasons and themes alone.
3. Only readers who can be reached count: newsletter answers, which carry the reader's
   LianaMailer contact id. Answers from the public link and the QR code are anonymous
   and never in a segment.
4. A candidate is dropped when it has fewer than MIN_MEMBERS readers, or when it is a
   narrower version of an answer group with less than MIN_SHARE % of that group.
5. The rest are ranked by how much a follow-up is worth (size x weight: "Contact me"
   first, then unhappy readers, happy ones, the middle), narrower ones a little higher
   because a targeted message works better.
6. Picked best first. A candidate that is almost the same readers as one already
   picked (MAX_OVERLAP) is skipped, and at most MAX_SEGMENTS are kept, so a marketer
   can still manage them.

So the number of segments is what the answers support: zero for a survey with few
newsletter answers, up to MAX_SEGMENTS for a large one with clear themes. The AI only
finds the themes and writes each segment's name, description and suggested automation
(ports.SegmentWriter). Who is in a segment is always computed here, from a rule that
can be read and checked.
"""

import re
from dataclasses import dataclass
from typing import Any

from liana_survey_shared.scoring import percent

from ..domain import GROUPS, MIN_GROUP, group_values

#: A segment with fewer readers is not suggested (too small to act on separately).
MIN_MEMBERS = MIN_GROUP
#: At most this many suggestions: more is hard to manage in LianaAutomation.
MAX_SEGMENTS = 6
#: A narrower segment (an answer group with a reason or theme) needs this share of
#: its answer group, else it is a side note, not a segment.
MIN_SHARE = 20
#: Two segments sharing this part of their readers or more (Jaccard) are the same
#: audience: only the better one is kept.
MAX_OVERLAP = 0.8
#: How much a follow-up to each kind of segment is worth.
WEIGHTS = {"contact": 4.0, "negative": 3.0, "positive": 2.0, "neutral": 1.0}
NARROWER_BONUS = 1.25
MAX_NAME = 80
MAX_TEXT = 300
MAX_THEME = 60
OTHER_THEME = "Other"

#: The tone of each answer group.
TONES = {
    "detractors": "negative",
    "passives": "neutral",
    "promoters": "positive",
    "not-for-me": "negative",
    "good": "neutral",
    "loved-it": "positive",
    "low": "negative",
    "neutral": "neutral",
    "high": "positive",
}
#: How each answer group reads at the start of a segment's label.
SUBJECTS = {
    "detractors": "Detractors",
    "passives": "Passives",
    "promoters": "Promoters",
    "not-for-me": "Readers who answered “Not for me”",
    "good": "Readers who answered “Good”",
    "loved-it": "Readers who answered “Loved it”",
    "low": "Readers who rated 1–2",
    "neutral": "Readers who rated 3",
    "high": "Readers who rated 4–5",
}

RULE_KEYS = ("answer_group", "reason", "theme", "contact_requested")


class InvalidRule(ValueError):
    """A rule that can't be used for this survey. The message is safe to show."""


@dataclass(frozen=True)
class Reader:
    """One response, as the segment builder sees it."""

    response_id: Any
    #: The LianaMailer contact id of a newsletter answer; None when anonymous.
    contact_ref: str | None
    answer: int | None
    reasons: tuple[str, ...] = ()
    #: The comment's theme from Comment insights, None without a comment or theme.
    theme: str | None = None
    contact_requested: bool = False


def readers(rows: list[dict[str, Any]], themes: dict[Any, str] | None = None) -> list[Reader]:
    """Readers from rows of {"id", "contact_ref", "answer", "reasons",
    "contact_requested"}, with each response's comment theme from `themes`."""
    themes = themes or {}
    found = []
    for row in rows:
        answer = row.get("answer")
        theme = themes.get(row["id"])
        found.append(
            Reader(
                response_id=row["id"],
                contact_ref=row.get("contact_ref") or None,
                answer=int(answer) if answer is not None else None,
                reasons=tuple(r for r in (row.get("reasons") or []) if isinstance(r, str)),
                theme=theme if theme and theme != OTHER_THEME else None,
                contact_requested=bool(row.get("contact_requested")),
            )
        )
    return found


def clean_rule(rule: Any, kind: str | None, reasons: list[str]) -> dict[str, Any]:
    """The rule with only known conditions, checked against the survey. Raises
    InvalidRule when a condition can't match anything in it, or when there is none."""
    if not isinstance(rule, dict):
        raise InvalidRule("A segment needs at least one condition.")
    unknown = set(rule) - set(RULE_KEYS)
    if unknown:
        raise InvalidRule(f"Unknown condition: {sorted(unknown)[0]}.")
    clean: dict[str, Any] = {}
    group = rule.get("answer_group")
    if group is not None:
        if not isinstance(group, str) or group_values(kind, group) is None:
            raise InvalidRule("This answer group is not one of the survey's.")
        clean["answer_group"] = group
    reason = rule.get("reason")
    if reason is not None:
        if reason not in reasons:
            raise InvalidRule("This reason is not one of the survey's.")
        clean["reason"] = reason
    theme = rule.get("theme")
    if theme is not None:
        if not isinstance(theme, str) or not theme.strip() or len(theme) > MAX_THEME:
            raise InvalidRule("Name a comment theme of up to 60 characters.")
        if theme.strip().casefold() == OTHER_THEME.casefold():
            raise InvalidRule("“Other” is not a theme.")
        clean["theme"] = " ".join(theme.split())
    contact = rule.get("contact_requested")
    if contact is not None:
        if contact is not True:
            raise InvalidRule("contact_requested can only be true.")
        clean["contact_requested"] = True
    if not clean:
        raise InvalidRule("A segment needs at least one condition.")
    return clean


def matches(rule: dict[str, Any], reader: Reader, kind: str | None) -> bool:
    """Whether the reader meets every condition of the (clean) rule."""
    group = rule.get("answer_group")
    if group is not None:
        values = group_values(kind, group) or ()
        if reader.answer not in values:
            return False
    if "reason" in rule and rule["reason"] not in reader.reasons:
        return False
    if "theme" in rule and (reader.theme or "").casefold() != rule["theme"].casefold():
        return False
    return not (rule.get("contact_requested") and not reader.contact_requested)


def members(rule: dict[str, Any], found: list[Reader], kind: str | None) -> list[Reader]:
    """The readers the rule picks who can be reached: newsletter answers only."""
    return [r for r in found if r.contact_ref and matches(rule, r, kind)]


def tone(rule: dict[str, Any]) -> str:
    """contact, negative, neutral or positive: what kind of follow-up fits."""
    if rule.get("contact_requested"):
        return "contact"
    return TONES.get(rule.get("answer_group") or "", "neutral")


def label(rule: dict[str, Any]) -> str:
    """The segment in words, e.g. "Detractors who chose “Membership fee”"."""
    subject = SUBJECTS.get(rule.get("answer_group") or "", "Readers")
    parts = []
    if "reason" in rule:
        parts.append(f"chose “{rule['reason']}”")
    if "theme" in rule:
        parts.append(f"wrote about {rule['theme']}")
    if rule.get("contact_requested"):
        parts.append("asked to be contacted")
    if not parts:
        return subject
    joiner = " and " if subject.startswith("Readers who") else " who "
    return subject + joiner + " and ".join(parts)


_NOT_SLUG = re.compile(r"[^a-z0-9]+")
_TRANSLATE = str.maketrans({"ä": "a", "å": "a", "ö": "o", "é": "e", "ü": "u"})


def slug(text: str, limit: int = 60) -> str:
    """A LianaAutomation-friendly tag: lower-case letters, digits and hyphens."""
    value = _NOT_SLUG.sub("-", text.lower().translate(_TRANSLATE)).strip("-")
    return value[:limit].strip("-") or "segment"


def unique_key(base: str, taken: set[str]) -> str:
    """`base`, or `base-2`, `base-3`… when the organisation already uses it."""
    if base not in taken:
        return base
    n = 2
    while True:
        suffix = f"-{n}"
        key = base[: 60 - len(suffix)].strip("-") + suffix
        if key not in taken:
            return key
        n += 1


def _candidates(found: list[Reader], kind: str | None, reasons: list[str]) -> list[dict]:
    themes = sorted({r.theme for r in found if r.theme}, key=str.casefold)
    groups: list[str | None] = list(GROUPS.get(kind or "", {})) or [None]
    rules: list[dict[str, Any]] = []
    for group in groups:
        base = {"answer_group": group} if group else {}
        if base:
            rules.append(base)
        rules += [{**base, "reason": reason} for reason in reasons]
        rules += [{**base, "theme": theme} for theme in themes]
    rules.append({"contact_requested": True})
    return rules


def _overlap(a: set, b: set) -> float:
    return len(a & b) / len(a | b) if a | b else 0.0


def suggest(found: list[Reader], kind: str | None, reasons: list[str]) -> dict[str, Any]:
    """The segments worth making for this survey, best first, and why that many:
    how many candidates were looked at and why the others were left out."""
    reachable = [r for r in found if r.contact_ref]
    groups = {
        group: {r.response_id for r in members({"answer_group": group}, found, kind)}
        for group in GROUPS.get(kind or "", {})
    }
    ranked = []
    considered = too_small = 0
    for rule in _candidates(found, kind, reasons):
        picked = {r.response_id for r in members(rule, found, kind)}
        if not picked:
            continue
        considered += 1
        narrower = "answer_group" in rule and len(rule) > 1
        if len(picked) < MIN_MEMBERS or (
            narrower and len(picked) * 100 < MIN_SHARE * len(groups[rule["answer_group"]])
        ):
            too_small += 1
            continue
        worth = len(picked) * WEIGHTS[tone(rule)] * (NARROWER_BONUS if len(rule) > 1 else 1)
        ranked.append((worth, len(rule), rule, picked))
    # Best first; on a tie the narrower (more targeted) one, then by label for a stable order.
    ranked.sort(key=lambda c: (-c[0], -c[1], label(c[2])))

    chosen: list[tuple[dict[str, Any], set]] = []
    overlapping = over_limit = 0
    for _, _, rule, picked in ranked:
        if any(_overlap(picked, other) >= MAX_OVERLAP for _, other in chosen):
            overlapping += 1
        elif len(chosen) >= MAX_SEGMENTS:
            over_limit += 1
        else:
            chosen.append((rule, picked))

    return {
        "responses": len(found),
        "reachable": len(reachable),
        "considered": considered,
        "too_small": too_small,
        "overlapping": overlapping,
        "over_limit": over_limit,
        "segments": [
            {
                "rule": rule,
                "label": label(rule),
                "tone": tone(rule),
                "members": len(picked),
                "percent": percent(len(picked), len(reachable)),
            }
            for rule, picked in chosen
        ],
    }


#: Used when the AI's suggestion for a segment is missing or unusable.
DEFAULT_ACTIONS = {
    "contact": "Alert the account owner, so someone gets back to each reader personally.",
    "negative": "Send a personal follow-up that answers their concern, and ask what to improve.",
    "neutral": "Ask what would make their answer better, with one short follow-up question.",
    "positive": "Thank them, and invite them to recommend you or take part.",
}


def _text(value: Any, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(value.split())[:limit]


def named(segments: list[dict[str, Any]], items: Any) -> list[dict[str, Any]]:
    """The segments with the AI's name, description and suggested automation, each
    checked: unknown ids and non-text values are dropped, and a missing name or
    action falls back to the label and the tone's default. Nothing the AI returns
    changes who is in a segment."""
    by_id: dict[str, dict] = {}
    for item in items if isinstance(items, list) else []:
        if isinstance(item, dict) and isinstance(item.get("segment_id"), str):
            by_id.setdefault(item["segment_id"], item)
    result = []
    for i, segment in enumerate(segments):
        item = by_id.get(f"S{i + 1}", {})
        result.append(
            {
                **segment,
                "name": _text(item.get("name"), MAX_NAME) or segment["label"][:MAX_NAME],
                "description": _text(item.get("description"), MAX_TEXT),
                "suggested_action": _text(item.get("action"), MAX_TEXT)
                or DEFAULT_ACTIONS[segment["tone"]],
            }
        )
    return result


def writer_input(segments: list[dict[str, Any]], kind: str | None) -> list[dict[str, Any]]:
    """What the AI reads to name the segments: the conditions in words and counts.
    Never comments, contact ids or response ids."""
    return [
        {
            "segment_id": f"S{i + 1}",
            "label": s["label"],
            "tone": s["tone"],
            "scale": kind,
            "readers": s["members"],
            "percent": s["percent"],
            "rule": s["rule"],
        }
        for i, s in enumerate(segments)
    ]
