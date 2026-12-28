"""Structured JSON Lines logging and log summary helpers for QuickBasket."""

from datetime import datetime
import json
from pathlib import Path
from typing import Any

from copilot.safety import mask_pii


def _mask_value(value: Any) -> Any:
    """Recursively mask personal data inside strings, dicts, and lists."""
    if isinstance(value, str):
        return mask_pii(value)
    if isinstance(value, dict):
        return {k: _mask_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_mask_value(item) for item in value]
    return value


def log_event(
    path: str | Path,
    event: str,
    level: str = "INFO",
    **fields: Any,
) -> dict[str, Any]:
    """Mask PII, enforce text limits, append one JSON line, and return the record."""
    record: dict[str, Any] = {
        "time": datetime.now().replace(microsecond=0).isoformat(),
        "level": level,
        "event": event,
    }

    for key, value in fields.items():
        if key == "thread_id" and value is None:
            continue
        masked = _mask_value(value)
        if key == "text" and isinstance(masked, str):
            limit = 200 if event == "guardrail_blocked" else 500
            masked = masked[:limit]
        record[key] = masked

    target = Path(path)
    target.parent.mkdir(parents=True, exist_ok=True)
    with target.open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(record, ensure_ascii=False) + "\n")

    return record


def summarize_logs(path: str | Path) -> dict[str, int]:
    """Count log events and outcomes from a JSON Lines file (zeros if missing)."""
    counts = {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }
    target = Path(path)
    if not target.exists():
        return counts

    with target.open("r", encoding="utf-8") as fh:
        for raw_line in fh:
            line = raw_line.strip()
            if not line:
                continue
            record = json.loads(line)
            event = record.get("event")

            if event == "message_in":
                counts["messages_in"] += 1
            elif event == "message_out":
                counts["messages_out"] += 1
            elif event == "tool_call":
                counts["tool_calls"] += 1
                if record.get("ok") is False:
                    counts["tool_errors"] += 1
            elif event in ("guardrail_blocked", "prompt_leak_blocked"):
                counts["blocked"] += 1
            elif event == "approval" and record.get("tool") == "issue_refund":
                decision = record.get("decision")
                if decision in ("approve", "auto"):
                    counts["refunds_approved"] += 1
                elif decision == "reject":
                    counts["refunds_rejected"] += 1

            if record.get("level") == "ERROR":
                counts["errors"] += 1

    return counts
