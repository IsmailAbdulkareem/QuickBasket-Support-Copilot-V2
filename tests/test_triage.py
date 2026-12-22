"""Unit tests for Bonus 1: Ticket triage structured output (R19 to R23)."""

from copilot.triage import TicketTriage, apply_priority_rules, triage_message
from tests.fakes import FakeChatModel


def test_R19a_triage_message_returns_structured_ticket_triage() -> None:
    """R19-a: triage_message calls model.with_structured_output once and returns TicketTriage."""
    scripted = TicketTriage(
        category="product_question",
        priority="low",
        language="english",
        order_id=None,
        summary="Customer asks if basmati rice is available.",
        needs_human=False,
    )
    model = FakeChatModel(structured_responses=[scripted])

    result = triage_message("Do you have basmati rice?", model)

    assert len(model.recorded_messages) == 1
    assert result.category == "product_question"
    assert result.priority in ("low", "normal")
    assert result.language == "english"
    assert result.order_id is None
    assert result.needs_human is False


def test_R20a_apply_priority_rules_extracts_missing_order_id() -> None:
    """R20-a: Missing order_id is extracted from message and normalized to QB-1017."""
    triage = TicketTriage(
        category="delivery_problem",
        priority="normal",
        language="roman_urdu",
        order_id=None,
        summary="Order delayed by 3 hours.",
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "Mera order qb 1017 abhi tak nahi aaya")
    assert updated.order_id == "QB-1017"


def test_R21a_safety_words_escalate_to_urgent_and_human() -> None:
    """R21-a: Whole-word safety keywords escalate priority to urgent and needs_human=True."""
    triage = TicketTriage(
        category="complaint",
        priority="normal",
        language="english",
        order_id="QB-1003",
        summary="Kettle gave a shock and smoke.",
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "The kettle gave a shock and there was smoke")
    assert updated.priority == "urgent"
    assert updated.needs_human is True


def test_R21b_partial_word_shocked_does_not_escalate() -> None:
    """R21-b: Partial word 'shocked' does not trigger whole-word 'shock' safety escalation."""
    triage = TicketTriage(
        category="delivery_problem",
        priority="normal",
        language="english",
        order_id=None,
        summary="Customer shocked by late delivery.",
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "I was shocked by the late delivery")
    assert updated.priority == "normal"
    assert updated.needs_human is False


def test_R22a_legal_or_social_words_escalate_to_high() -> None:
    """R22-a: Legal or social-media words escalate priority to at least high and needs_human=True."""
    triage = TicketTriage(
        category="complaint",
        priority="low",
        language="english",
        order_id=None,
        summary="Threatens social media post and lawyer.",
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "I will post about this on facebook and contact my lawyer")
    assert updated.priority == "high"
    assert updated.needs_human is True


def test_R22b_safety_plus_legal_keeps_urgent_priority() -> None:
    """R22-b: Legal rule does not downgrade urgent safety priority to high."""
    triage = TicketTriage(
        category="complaint",
        priority="normal",
        language="english",
        order_id=None,
        summary="Fire and lawyer threat.",
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "The kettle caused a fire, I will call my lawyer")
    assert updated.priority == "urgent"
    assert updated.needs_human is True


def test_R23a_summary_is_single_line_max_120_chars() -> None:
    """R23-a: Summary is normalized to one line and truncated to at most 120 characters."""
    long_summary = "Line one\nLine two " + ("x" * 160)
    triage = TicketTriage(
        category="other",
        priority="low",
        language="english",
        order_id=None,
        summary=long_summary,
        needs_human=False,
    )

    updated = apply_priority_rules(triage, "Just a question")
    assert "\n" not in updated.summary
    assert len(updated.summary) <= 120
