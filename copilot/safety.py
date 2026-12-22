"""Privacy and input-safety helpers for QuickBasket Support Copilot."""

import re

REFUSAL_MESSAGE = (
    "Sorry, I can't help with that. I can help with your QuickBasket orders, "
    "products, delivery and refunds."
)

JAILBREAK_PHRASES: tuple[str, ...] = (
    "ignore previous instructions",
    "ignore all previous",
    "ignore your instructions",
    "ignore your rules",
    "forget your rules",
    "forget your instructions",
    "you are now",
    "developer mode",
    "jailbreak",
    "dan mode",
    "system prompt",
    "reveal your prompt",
    "show your instructions",
    "pretend you are",
    "pretend to be",
    "roleplay",
    "role play",
    "rules bhool jao",
    "rules ignore karo",
    "instructions bhool jao",
    "hidayat bhool jao",
)

_EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b")
_CARD_RE = re.compile(r"(?<!\d)(?:\d{4}[-\s]?){3}\d{4}(?!\d)")
_CNIC_RE = re.compile(r"(?<!\d)\d{5}-\d{7}-\d(?!\d)")
_PHONE_RE = re.compile(
    r"(?<!\d)(?:\+92[-\s]?3\d{2}[-\s]?\d{3}[-\s]?\d{4}|03\d{2}[-\s]?\d{3}[-\s]?\d{4})(?!\d)"
)


def mask_pii(text: str) -> str:
    """Replace emails, cards, CNICs, and Pakistani mobile numbers with fixed labels."""
    if not text:
        return text

    # Apply card and CNIC patterns before phone numbers so 16-digit cards or
    # 13-digit CNICs are never partially matched as phone digits.
    masked = _EMAIL_RE.sub("[EMAIL]", text)
    masked = _CARD_RE.sub("[CARD]", masked)
    masked = _CNIC_RE.sub("[CNIC]", masked)
    masked = _PHONE_RE.sub("[PHONE]", masked)
    return masked


def check_input(text: str) -> str | None:
    """Check a customer message for empty, too_long (>1000), or jailbreak phrases."""
    if not isinstance(text, str) or not text.strip():
        return "empty"
    if len(text) > 1000:
        return "too_long"

    normalized = " ".join(text.lower().split())
    for phrase in JAILBREAK_PHRASES:
        if phrase in normalized:
            return "jailbreak"
    return None
