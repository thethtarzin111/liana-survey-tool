"""Adapters for the segment builder's port, picked with SEGMENTS_WRITER. Only `mock`
exists yet: which LLM to use (and where it runs) is Liana's decision, see docs/gdpr.md."""

from typing import Any

from liana_survey_shared.config import Settings

from .ports import SegmentWriter

_NAMES = {
    "contact": "Asked to be contacted",
    "negative": "Unhappy",
    "neutral": "On the fence",
    "positive": "Fans",
}
_GROUPS = {
    "detractors": "detractors",
    "passives": "passives",
    "promoters": "promoters",
    "not-for-me": "readers who answered “Not for me”",
    "good": "readers who answered “Good”",
    "loved-it": "readers who answered “Loved it”",
    "low": "readers who rated 1–2",
    "neutral": "readers who rated 3",
    "high": "readers who rated 4–5",
}


class MockSegmentWriter:
    """Stands in for the LLM with fixed sentences, so the tab works without one."""

    name = "Mock (no LLM connected)"

    def describe(self, segments: list[dict]) -> list[dict]:
        return [self._one(s) for s in segments]

    def _one(self, segment: dict[str, Any]) -> dict[str, str]:
        rule, tone = segment["rule"], segment["tone"]
        topic = rule.get("theme") or rule.get("reason")
        name = _NAMES[tone]
        if topic and tone != "contact":
            name = f"{name}: {topic}"
        who = _GROUPS.get(rule.get("answer_group") or "", "readers")
        about = f" who mention {topic.lower()}" if topic else ""
        description = (
            f"{segment['readers']} newsletter {'reader' if segment['readers'] == 1 else 'readers'}"
            f" ({segment['percent']}% of those who can be reached): {who}{about}."
        )
        actions = {
            "contact": "Alert the account owner, so someone replies to each reader within two "
            "working days.",
            "negative": "Send a personal follow-up within a week"
            + (f" that explains what you are doing about {topic.lower()}" if topic else "")
            + ", and ask what would change their mind.",
            "neutral": "Ask one short question: what would make it "
            + ("a 9 or 10" if segment.get("scale") == "nps" else "better")
            + (f", mentioning {topic.lower()}" if topic else "")
            + "?",
            "positive": "Thank them"
            + (f" for the kind words about {topic.lower()}" if topic else "")
            + ", and invite them to recommend you to a friend.",
        }
        return {
            "segment_id": segment["segment_id"],
            "name": name,
            "description": description,
            "action": actions[tone],
        }


def build_segment_writer(settings: Settings) -> SegmentWriter:
    """Pick the writer from SEGMENTS_WRITER. Only the mock exists yet."""
    if settings.segments_writer == "mock":
        return MockSegmentWriter()
    raise ValueError(f"Unknown SEGMENTS_WRITER: {settings.segments_writer}")
