"""AI segment builder rules: how many segments, who is in them, and checks on the AI's
wording."""

import pytest

from data_analyzer.segments.adapters import MockSegmentWriter, build_segment_writer
from data_analyzer.segments.domain import (
    MAX_SEGMENTS,
    InvalidRule,
    Reader,
    clean_rule,
    label,
    members,
    named,
    readers,
    slug,
    suggest,
    unique_key,
    writer_input,
)
from liana_survey_shared.config import Settings

REASONS = ["Events", "Membership fee"]


def people(n, answer, start=0, anonymous=False, **facts):
    return [
        Reader(
            response_id=f"r{start + i}",
            contact_ref=None if anonymous else str(1000 + start + i),
            answer=answer,
            **facts,
        )
        for i in range(n)
    ]


def rules_of(result):
    return [s["rule"] for s in result["segments"]]


def test_the_answers_decide_how_many_segments():
    found = (
        # 10 detractors: 8 wrote about price, so that is the detractors' segment.
        people(8, 2, 0, theme="Price", reasons=("Membership fee",))
        + people(2, 5, 8)
        # 6 promoters, 3 passives (too few for a segment of their own).
        + people(6, 10, 20, reasons=("Events",))
        + people(3, 7, 30)
        # Anonymous answers count for nothing: they can't be reached.
        + people(20, 0, 40, anonymous=True, theme="Price")
    )
    result = suggest(found, "nps", REASONS)
    assert (result["responses"], result["reachable"]) == (39, 19)
    assert rules_of(result) == [
        # Narrower and almost all detractors: kept instead of all detractors.
        {"answer_group": "detractors", "reason": "Membership fee"},
        {"answer_group": "promoters", "reason": "Events"},
    ]
    assert [s["members"] for s in result["segments"]] == [8, 6]
    assert result["segments"][0]["percent"] == 42
    # Why only two: the passives are too small; the other detractor and promoter
    # candidates are nearly the same readers as the ones picked.
    assert result["too_small"] == 1
    assert result["overlapping"] == 3
    assert result["over_limit"] == 0
    assert result["considered"] == 6


def test_asked_to_be_contacted_is_its_own_segment():
    # 6 detractors, 6 promoters, of which 2 + 3 asked to be contacted.
    found = (
        people(2, 1, 0, contact_requested=True)
        + people(4, 1, 2)
        + people(3, 10, 10, contact_requested=True)
        + people(3, 10, 13)
    )
    result = suggest(found, "nps", [])
    assert rules_of(result) == [
        {"contact_requested": True},
        {"answer_group": "detractors"},
        {"answer_group": "promoters"},
    ]
    assert result["segments"][0]["tone"] == "contact"


def test_a_narrow_side_group_is_not_a_segment():
    # 30 detractors; 5 chose Events: enough readers, but under 20 % of the group.
    found = people(5, 1, 0, reasons=("Events",)) + people(25, 1, 5)
    result = suggest(found, "nps", REASONS)
    assert rules_of(result) == [{"answer_group": "detractors"}]
    assert result["too_small"] == 1


def test_at_most_six_segments():
    # A survey without a scale question: each of seven themes is its own group.
    themes = ["Price", "Events", "Website", "Schedule", "Content", "Staff", "Community"]
    found = []
    for i, theme in enumerate(themes):
        found += people(10 + i, None, i * 100, theme=theme)
    result = suggest(found, None, [])
    assert len(result["segments"]) == MAX_SEGMENTS
    assert result["over_limit"] == 1
    # The biggest six; the smallest (Price, 10 readers) is left out.
    assert {"theme": "Price"} not in rules_of(result)


def test_themes_under_a_fifth_of_their_group_stay_in_the_group():
    found = []
    for i, theme in enumerate(["Price", "Events", "Website", "Schedule", "Content", "Staff"]):
        found += people(10, 1, i * 100, theme=theme)
    result = suggest(found, "nps", [])
    assert rules_of(result) == [{"answer_group": "detractors"}]
    assert result["too_small"] == 6


def test_few_newsletter_answers_give_no_segments():
    found = people(4, 1) + people(50, 1, 10, anonymous=True)
    result = suggest(found, "nps", [])
    assert result["segments"] == []
    assert (result["reachable"], result["too_small"]) == (4, 1)


def test_without_a_scale_reasons_and_themes_make_the_segments():
    found = people(6, None, 0, reasons=("Events",)) + people(6, None, 10, theme="Price")
    assert rules_of(suggest(found, None, REASONS)) == [{"reason": "Events"}, {"theme": "Price"}]


def test_members_are_newsletter_readers_who_meet_every_condition():
    found = [
        Reader("a", "1", 2, ("Membership fee",), "Price"),
        Reader("b", "2", 2, ("Events",), "Price"),
        Reader("c", None, 2, ("Membership fee",), "Price"),  # anonymous
        Reader("d", "4", 9, ("Membership fee",), "Price"),  # a promoter
        Reader("e", "5", 2, ("Membership fee",), "price"),  # any case
    ]
    rule = {"answer_group": "detractors", "reason": "Membership fee", "theme": "Price"}
    assert [r.response_id for r in members(rule, found, "nps")] == ["a", "e"]


def test_readers_from_rows_leave_other_out():
    rows = [
        {
            "id": 1,
            "contact_ref": "7",
            "answer": 3,
            "reasons": ["Events"],
            "contact_requested": True,
        },
        {"id": 2, "contact_ref": "", "answer": None, "reasons": None},
    ]
    one, two = readers(rows, {1: "Other", 2: "Price"})
    assert (one.theme, one.reasons, one.contact_requested) == (None, ("Events",), True)
    assert (two.contact_ref, two.theme) == (None, "Price")


@pytest.mark.parametrize(
    "rule, message",
    [
        ({}, "at least one condition"),
        ("detractors", "at least one condition"),
        ({"answer_group": "fans"}, "answer group"),
        ({"answer_group": "low"}, "answer group"),  # a rating group, the survey is NPS
        ({"reason": "Parking"}, "reason"),
        ({"theme": "Other"}, "not a theme"),
        ({"theme": " "}, "60 characters"),
        ({"contact_requested": False}, "only be true"),
        ({"score": 3}, "Unknown condition"),
    ],
)
def test_rules_are_checked_against_the_survey(rule, message):
    with pytest.raises(InvalidRule, match=message):
        clean_rule(rule, "nps", REASONS)


def test_a_clean_rule_keeps_only_what_is_given():
    rule = {"answer_group": "promoters", "theme": "  Price   level ", "contact_requested": True}
    assert clean_rule(rule, "nps", REASONS) == {
        "answer_group": "promoters",
        "theme": "Price level",
        "contact_requested": True,
    }


def test_labels_read_as_a_sentence():
    assert label({"answer_group": "detractors"}) == "Detractors"
    assert label({"answer_group": "detractors", "reason": "Membership fee"}) == (
        "Detractors who chose “Membership fee”"
    )
    assert label({"answer_group": "loved-it", "theme": "Events"}) == (
        "Readers who answered “Loved it” and wrote about Events"
    )
    assert label({"contact_requested": True}) == "Readers who asked to be contacted"


def test_the_ai_wording_is_checked_and_has_defaults():
    segments = [
        {
            "rule": {"answer_group": "detractors"},
            "label": "Detractors",
            "tone": "negative",
            "members": 8,
            "percent": 40,
        },
        {
            "rule": {"contact_requested": True},
            "label": "Readers who asked to be contacted",
            "tone": "contact",
            "members": 5,
            "percent": 25,
        },
    ]
    items = [
        {"segment_id": "S1", "name": "  Unhappy   members ", "description": 5, "action": "x" * 400},
        {"segment_id": "S9", "name": "Invented"},
        "not a dict",
    ]
    first, second = named(segments, items)
    assert (first["name"], first["description"], len(first["suggested_action"])) == (
        "Unhappy members",
        "",
        300,
    )
    assert second["name"] == "Readers who asked to be contacted"
    assert second["suggested_action"].startswith("Alert the account owner")
    # Who is in them is untouched.
    assert (first["members"], second["rule"]) == (8, {"contact_requested": True})


def test_the_ai_reads_conditions_and_counts_only():
    segments = [
        {
            "rule": {"theme": "Price"},
            "label": "Readers who wrote about Price",
            "tone": "neutral",
            "members": 6,
            "percent": 50,
        }
    ]
    assert writer_input(segments, None) == [
        {
            "segment_id": "S1",
            "label": "Readers who wrote about Price",
            "tone": "neutral",
            "scale": None,
            "readers": 6,
            "percent": 50,
            "rule": {"theme": "Price"},
        }
    ]


def test_the_mock_writer_names_every_segment():
    batch = [
        {
            "segment_id": "S1",
            "label": "Detractors who wrote about Price",
            "tone": "negative",
            "scale": "nps",
            "readers": 8,
            "percent": 40,
            "rule": {"answer_group": "detractors", "theme": "Price"},
        },
        {
            "segment_id": "S2",
            "label": "Passives",
            "tone": "neutral",
            "scale": "nps",
            "readers": 1,
            "percent": 5,
            "rule": {"answer_group": "passives"},
        },
    ]
    one, two = MockSegmentWriter().describe(batch)
    assert one["name"] == "Unhappy: Price"
    assert "8 newsletter readers (40%" in one["description"]
    assert "price" in one["action"]
    assert two["name"] == "On the fence" and "9 or 10" in two["action"]
    assert "1 newsletter reader " in two["description"]
    assert isinstance(build_segment_writer(Settings(segments_writer="mock")), MockSegmentWriter)
    with pytest.raises(ValueError):
        build_segment_writer(Settings(segments_writer="unknown"))


def test_keys_are_tags_liana_can_filter_on():
    assert (
        slug("Member NPS 2026 · Unhappy: Hinta ja määrä!")
        == "member-nps-2026-unhappy-hinta-ja-maara"
    )
    assert slug("!!!") == "segment"
    assert len(slug("x" * 100)) == 60
    assert unique_key("nps-fans", {"nps-fans", "nps-fans-2"}) == "nps-fans-3"
    assert unique_key("a" * 60, {"a" * 60}) == "a" * 58 + "-2"
