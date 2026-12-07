"""The AI step of the segment builder, as a port. Adapters live in `adapters.py`.

The finding of themes is Comment insights' AI step (insights.ports). This one only
words the segments the rules picked; it never decides who is in one."""

from typing import Protocol


class SegmentWriter(Protocol):
    #: Shown in the run details, e.g. "Mock (no LLM connected)".
    name: str

    def describe(self, segments: list[dict]) -> list[dict]:
        """`segments` are domain.writer_input items:

            {"segment_id": "S1", "label": "Detractors who wrote about Price",
             "tone": "negative", "scale": "nps", "readers": 12, "percent": 30,
             "rule": {"answer_group": "detractors", "theme": "Price"}}

        Returns one item per segment:

            {"segment_id": "S1", "name": "Unhappy about the price",
             "description": "Detractors whose comments are about the price.",
             "action": "Send an email explaining what the fee pays for."}

        The result is checked in code (domain.named). Only counts and conditions are
        sent, never comments, contact ids or response ids."""
        ...
