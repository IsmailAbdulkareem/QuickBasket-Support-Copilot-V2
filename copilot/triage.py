"""Structured ticket triage and deterministic escalation rules (R19 to R23)."""

import re
from typing import Literal

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel

from copilot.store import normalize_order_id

_SAFETY_WORDS_RE = re.compile(
    r"\b(?:fire|smoke|sparks?|shock|burnt?|poison(?:ing)?|vomit(?:ing)?|sick|hospital|aag|dhua+n|bima+r|ulti)\b",
    re.IGNORECASE,
)
_LEGAL_WORDS_RE = re.compile(
    r"\b(?:lawyer|wakeel|court|police|legal|viral|social\s+media|facebook|tiktok)\b",
    re.IGNORECASE,
)
_ORDER_IN_TEXT_RE = re.compile(r"#?\s*qb[-\s]?\d{4}\b", re.IGNORECASE)

_TRIAGE_PROMPT = (
    "You classify QuickBasket customer support messages into structured tickets.\n"
    "Allowed categories: order_status, refund, delivery_problem, product_question, complaint, other.\n"
    "Allowed priorities: low, normal, high, urgent.\n"
    "Allowed languages: english, urdu, roman_urdu, mixed.\n"
    "Extract order_id in QB-1001 format if present, else null. "
    "Write a concise one-line summary (max 120 chars) and set needs_human."
)


class TicketTriage(BaseModel):
    """Structured triage classification for a single customer message."""

    category: Literal[
        "order_status",
        "refund",
        "delivery_problem",
        "product_question",
        "complaint",
        "other",
    ]
    priority: Literal["low", "normal", "high", "urgent"]
    language: Literal["english", "urdu", "roman_urdu", "mixed"]
    order_id: str | None = None
    summary: str
    needs_human: bool


def apply_priority_rules(triage: TicketTriage, text: str) -> TicketTriage:
    """Apply deterministic R20-R23 order ID, safety, legal, and summary rules."""
    order_id = normalize_order_id(triage.order_id) if triage.order_id else None
    if order_id is None and text:
        match = _ORDER_IN_TEXT_RE.search(text)
        if match:
            order_id = normalize_order_id(match.group(0))

    priority = triage.priority
    needs_human = triage.needs_human

    if _SAFETY_WORDS_RE.search(text or ""):
        priority = "urgent"
        needs_human = True
    elif _LEGAL_WORDS_RE.search(text or ""):
        if priority in ("low", "normal"):
            priority = "high"
        needs_human = True

    single_line_summary = " ".join(triage.summary.split())[:120]

    return triage.model_copy(
        update={
            "order_id": order_id,
            "priority": priority,
            "summary": single_line_summary,
            "needs_human": needs_human,
        }
    )


def triage_message(text: str, model: BaseChatModel) -> TicketTriage:
    """Classify a customer message once with structured output, then apply R20-R23."""
    structured = model.with_structured_output(TicketTriage)
    raw = structured.invoke(
        [
            SystemMessage(content=_TRIAGE_PROMPT),
            HumanMessage(content=text),
        ]
    )
    if not isinstance(raw, TicketTriage):
        raw = TicketTriage.model_validate(raw)
    return apply_priority_rules(raw, text)
