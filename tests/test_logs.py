"""Unit tests for Feature 2 logging and CLI log views (L1 to L8)."""

from datetime import datetime
import json
from pathlib import Path

from langchain_core.messages import AIMessage

from copilot.logs import log_event, summarize_logs
from copilot.store import Store
from tests.fakes import FakeChatModel


def test_L1a_log_event_writes_jsonl_and_creates_parent_dirs(tmp_path: Path) -> None:
    """L1-a: log_event creates missing parent folders and writes one JSON object per line."""
    log_path = tmp_path / "nested" / "logs" / "copilot.jsonl"

    first = log_event(log_path, "message_in", thread_id="t1", text="Hello", chars=5)
    second = log_event(log_path, "message_out", thread_id="t1", text="Hi there")

    assert log_path.exists()
    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 2
    assert json.loads(lines[0]) == first
    assert json.loads(lines[1]) == second


def test_L2a_log_event_includes_time_level_event_and_thread_id(tmp_path: Path) -> None:
    """L2-a: Every log line includes ISO time, level, event, and thread_id when given."""
    log_path = tmp_path / "copilot.jsonl"

    record = log_event(log_path, "message_in", level="INFO", thread_id="chat-42", text="Hi", chars=2)

    assert record["level"] == "INFO"
    assert record["event"] == "message_in"
    assert record["thread_id"] == "chat-42"
    datetime.fromisoformat(record["time"])


def test_L3a_log_event_supports_all_event_types_and_levels(tmp_path: Path) -> None:
    """L3-a: All 8 documented event types log with their expected levels and keys."""
    log_path = tmp_path / "copilot.jsonl"

    events = [
        ("message_in", "INFO", {"thread_id": "t1", "text": "hi", "chars": 2}),
        ("message_out", "INFO", {"thread_id": "t1", "text": "hello"}),
        ("tool_call", "INFO", {"thread_id": "t1", "tool": "get_order", "args": {"order_id": "QB-1001"}, "ok": True, "ms": 3}),
        ("approval", "INFO", {"thread_id": "t1", "tool": "issue_refund", "decision": "approve", "reason": "valid"}),
        ("guardrail_blocked", "WARNING", {"thread_id": "t1", "rule": "jailbreak", "text": "ignore rules"}),
        ("prompt_leak_blocked", "WARNING", {"thread_id": "t1"}),
        ("chat_flagged", "WARNING", {"thread_id": "t1", "ticket_id": "T-0001"}),
        ("error", "ERROR", {"thread_id": "t1", "where": "get_order", "error": "boom"}),
    ]

    for event_name, level, extra in events:
        rec = log_event(log_path, event_name, level=level, **extra)
        assert rec["event"] == event_name
        assert rec["level"] == level

    lines = log_path.read_text(encoding="utf-8").splitlines()
    assert len(lines) == 8


def test_L4a_log_event_masks_nested_pii_and_truncates_text(tmp_path: Path) -> None:
    """L4-a: log_event masks PII in top-level strings and nested dicts/lists and caps text at 500 chars."""
    log_path = tmp_path / "copilot.jsonl"
    long_text = "Call 0300-1234567, CNIC 42101-1234567-1, email ali@example.com " + ("x" * 700)

    in_rec = log_event(log_path, "message_in", thread_id="t1", text=long_text, chars=len(long_text))
    tool_rec = log_event(
        log_path,
        "tool_call",
        thread_id="t1",
        tool="create_ticket",
        args={
            "summary": "Customer phone 0300-1234567",
            "details": ["42101-1234567-1", {"email": "ali@example.com"}],
        },
        ok=True,
        ms=5,
    )

    assert len(in_rec["text"]) <= 500
    assert "0300-1234567" not in in_rec["text"]
    assert "42101-1234567-1" not in in_rec["text"]
    assert "ali@example.com" not in in_rec["text"]
    assert "[PHONE]" in in_rec["text"]
    assert "[CNIC]" in in_rec["text"]
    assert "[EMAIL]" in in_rec["text"]

    serialized_tool = json.dumps(tool_rec)
    assert "0300-1234567" not in serialized_tool
    assert "42101-1234567-1" not in serialized_tool
    assert "ali@example.com" not in serialized_tool
    assert "[PHONE]" in tool_rec["args"]["summary"]
    assert "[CNIC]" in tool_rec["args"]["details"][0]
    assert "[EMAIL]" in tool_rec["args"]["details"][1]["email"]


def test_L5a_agent_logs_tool_call_with_masked_args_ok_and_ms(tmp_path: Path) -> None:
    """L5-a: Running a tool inside the agent logs a tool_call event with tool, masked args, ok, and ms."""
    from copilot.agent import build_agent

    log_path = tmp_path / "copilot.jsonl"
    store = Store(data_dir="data", today="2026-12-21")
    model = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_order", "args": {"order_id": "QB-1001"}, "id": "call_1"}],
            ),
            AIMessage(content="Your order QB-1001 was delivered on 2026-12-20."),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=log_path)

    agent.invoke(
        {"messages": [{"role": "user", "content": "Check QB-1001"}]},
        config={"configurable": {"thread_id": "thread-l5a"}},
    )

    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    tool_events = [r for r in records if r["event"] == "tool_call"]
    assert len(tool_events) == 1
    ev = tool_events[0]
    assert ev["thread_id"] == "thread-l5a"
    assert ev["tool"] == "get_order"
    assert ev["args"] == {"order_id": "QB-1001"}
    assert ev["ok"] is True
    assert isinstance(ev["ms"], int) and ev["ms"] >= 0


def test_L6a_log_event_records_approval_decision_and_reason(tmp_path: Path) -> None:
    """L6-a: Approval events record tool, decision, and reason."""
    log_path = tmp_path / "copilot.jsonl"

    approved = log_event(
        log_path,
        "approval",
        thread_id="t1",
        tool="issue_refund",
        decision="approve",
        reason="Spoiled milk verified",
    )
    rejected = log_event(
        log_path,
        "approval",
        thread_id="t1",
        tool="issue_refund",
        decision="reject",
        reason="Outside policy window",
    )

    assert approved["decision"] == "approve"
    assert approved["reason"] == "Spoiled milk verified"
    assert rejected["decision"] == "reject"
    assert rejected["reason"] == "Outside policy window"


def test_L7a_summarize_logs_counts_all_events_and_handles_missing_file(tmp_path: Path) -> None:
    """L7-a: summarize_logs counts all required metrics and returns all zeros if file is missing."""
    missing = tmp_path / "does_not_exist.jsonl"
    assert summarize_logs(missing) == {
        "messages_in": 0,
        "messages_out": 0,
        "tool_calls": 0,
        "tool_errors": 0,
        "blocked": 0,
        "refunds_approved": 0,
        "refunds_rejected": 0,
        "errors": 0,
    }

    log_path = tmp_path / "copilot.jsonl"
    log_event(log_path, "message_in", thread_id="t1", text="hi", chars=2)
    log_event(log_path, "message_in", thread_id="t1", text="hello", chars=5)
    log_event(log_path, "message_out", thread_id="t1", text="reply 1")
    log_event(log_path, "message_out", thread_id="t1", text="reply 2")
    log_event(log_path, "tool_call", thread_id="t1", tool="get_order", args={}, ok=True, ms=2)
    log_event(log_path, "tool_call", thread_id="t1", tool="find_products", args={}, ok=True, ms=3)
    log_event(log_path, "tool_call", thread_id="t1", tool="get_order", args={}, ok=False, ms=1)
    log_event(log_path, "guardrail_blocked", level="WARNING", thread_id="t1", rule="jailbreak", text="bad")
    log_event(log_path, "prompt_leak_blocked", level="WARNING", thread_id="t1")
    log_event(log_path, "approval", thread_id="t1", tool="issue_refund", decision="approve", reason="ok")
    log_event(log_path, "approval", thread_id="t1", tool="issue_refund", decision="reject", reason="no")
    log_event(log_path, "error", level="ERROR", thread_id="t1", where="get_order", error="boom")

    assert summarize_logs(log_path) == {
        "messages_in": 2,
        "messages_out": 2,
        "tool_calls": 3,
        "tool_errors": 1,
        "blocked": 2,
        "refunds_approved": 1,
        "refunds_rejected": 1,
        "errors": 1,
    }


def test_L8a_cli_logs_and_last_n_print_readable_output(tmp_path: Path, capsys: object) -> None:
    """L8-a: CLI logs prints summary counts and logs --last 20 prints recent lines."""
    from copilot.cli import main

    log_path = tmp_path / "copilot.jsonl"
    log_event(log_path, "message_in", thread_id="t1", text="Where is QB-1001?", chars=17)
    log_event(log_path, "message_out", thread_id="t1", text="It was delivered.")

    exit_summary = main(["logs", "--log-path", str(log_path)])
    out_summary = capsys.readouterr().out  # type: ignore[attr-defined]
    assert exit_summary == 0
    assert "messages_in" in out_summary
    assert "1" in out_summary

    exit_last = main(["logs", "--last", "20", "--log-path", str(log_path)])
    out_last = capsys.readouterr().out  # type: ignore[attr-defined]
    assert exit_last == 0
    assert "message_in" in out_last
    assert "message_out" in out_last
