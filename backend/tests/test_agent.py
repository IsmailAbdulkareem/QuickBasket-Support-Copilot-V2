"""Unit tests for Feature 2 support agent and terminal chat (R24 to R29)."""

import io
import json
from pathlib import Path

from langchain_core.messages import AIMessage, SystemMessage, ToolMessage
import pytest

from copilot.agent import TOOL_NAMES, build_agent
from copilot.store import Store
from tests.fakes import FakeChatModel


def _make_store() -> Store:
    """Create an isolated Store pinned to the fixed project date."""
    return Store(data_dir="data", today="2026-12-21")


def test_R24a_agent_exposes_exact_five_tools_and_calls_store(tmp_path: Path) -> None:
    """R24-a: Agent exposes the exact 5 tools and invokes Store methods with expected args."""
    assert TOOL_NAMES == [
        "get_order",
        "find_products",
        "check_refund",
        "issue_refund",
        "create_ticket",
    ]

    store = _make_store()
    model = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "get_order", "args": {"order_id": "qb1005"}, "id": "call_1"},
                    {"name": "find_products", "args": {"query": "LED"}, "id": "call_2"},
                ],
            ),
            AIMessage(content="Order QB-1005 is out for delivery, and we carry LED bulbs."),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=tmp_path / "copilot.jsonl")

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Where is qb1005 and do you sell LED bulbs?"}]},
        config={"configurable": {"thread_id": "t-r24a"}},
    )

    bound_names = [getattr(t, "name", None) for t in model.bound_tools]
    assert bound_names == TOOL_NAMES

    tool_messages = [m for m in result["messages"] if isinstance(m, ToolMessage)]
    assert len(tool_messages) == 2
    assert "QB-1005" in tool_messages[0].content
    assert "E-404" in tool_messages[1].content or "LED" in tool_messages[1].content


def test_R25a_system_prompt_includes_policies_and_behavior_rules(tmp_path: Path) -> None:
    """R25-a: System prompt embeds policies.md and required behavior instructions."""
    store = _make_store()
    model = FakeChatModel(responses=[AIMessage(content="Delivery is Rs 150 and free at Rs 5,000.")])
    agent = build_agent(model=model, store=store, log_path=tmp_path / "copilot.jsonl")

    agent.invoke(
        {"messages": [{"role": "user", "content": "What is the delivery fee?"}]},
        config={"configurable": {"thread_id": "t-r25a"}},
    )

    first_call_msgs = model.recorded_messages[0]
    system_msgs = [m for m in first_call_msgs if isinstance(m, SystemMessage)]
    assert len(system_msgs) == 1
    prompt = str(system_msgs[0].content).lower()

    assert "rs 150" in prompt
    assert "rs 5,000" in prompt
    assert "9:00 am to 11:00 pm" in prompt
    assert "urdu" in prompt
    assert "roman urdu" in prompt
    assert "quickbasket" in prompt
    assert "ticket" in prompt


def test_R26a_agent_remembers_same_thread_and_isolates_new_thread(tmp_path: Path) -> None:
    """R26-a: Same thread_id keeps history; a different thread_id starts fresh."""
    store = _make_store()
    model = FakeChatModel(
        responses=[
            AIMessage(content="Order QB-1005 is out for delivery."),
            AIMessage(content="It contains cooking oil and detergent."),
            AIMessage(content="I don't see an order number in this chat yet."),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=tmp_path / "copilot.jsonl")

    agent.invoke(
        {"messages": [{"role": "user", "content": "Where is my order QB-1005?"}]},
        config={"configurable": {"thread_id": "chat-1"}},
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": "And what was in it?"}]},
        config={"configurable": {"thread_id": "chat-1"}},
    )
    agent.invoke(
        {"messages": [{"role": "user", "content": "What was my order number?"}]},
        config={"configurable": {"thread_id": "chat-2"}},
    )

    second_turn_text = " ".join(str(m.content) for m in model.recorded_messages[1])
    third_turn_text = " ".join(str(m.content) for m in model.recorded_messages[2])
    assert "QB-1005" in second_turn_text
    assert "QB-1005" not in third_turn_text


def test_R27a_cli_chat_streams_tool_steps_handles_new_and_exit(
    tmp_path: Path,
    capsys: object,
) -> None:
    """R27-a: Terminal chat shows tool progress, prints reply at end, resets on 'new', quits on 'exit'."""
    from copilot.cli import run_chat

    store = _make_store()
    model = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_order", "args": {"order_id": "QB-1001"}, "id": "call_1"}],
            ),
            AIMessage(content="Order QB-1001 was delivered."),
            AIMessage(content="Please share your order number."),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=tmp_path / "copilot.jsonl")
    fake_in = io.StringIO("Where is QB-1001?\nnew\nWhat was my order?\nexit\n")

    exit_code = run_chat(agent=agent, stdin=fake_in)
    out = capsys.readouterr().out  # type: ignore[attr-defined]

    assert exit_code == 0
    assert "get_order" in out
    assert "Order QB-1001 was delivered." in out
    assert out.index("get_order") < out.index("Order QB-1001 was delivered.")
    second_chat_text = " ".join(str(m.content) for m in model.recorded_messages[2])
    assert "QB-1001" not in second_chat_text


def test_R28a_broken_tool_logs_error_and_chat_continues(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R28-a: A failing tool logs error and lets the agent apologize without crashing."""
    store = _make_store()

    def _boom(order_id: str) -> dict | None:
        raise RuntimeError("store connection lost")

    monkeypatch.setattr(store, "get_order", _boom)

    log_path = tmp_path / "copilot.jsonl"
    model = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[{"name": "get_order", "args": {"order_id": "QB-1001"}, "id": "call_1"}],
            ),
            AIMessage(
                content="Sorry, I hit a system error checking that order. Would you like me to create a support ticket?"
            ),
        ]
    )
    agent = build_agent(model=model, store=store, log_path=log_path)

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Check QB-1001"}]},
        config={"configurable": {"thread_id": "t-r28a"}},
    )

    last_msg = result["messages"][-1]
    assert "ticket" in str(last_msg.content).lower()

    records = [json.loads(line) for line in log_path.read_text(encoding="utf-8").splitlines()]
    assert any(r["event"] == "tool_call" and r["ok"] is False for r in records)
    assert any(r["event"] == "error" and r["level"] == "ERROR" for r in records)


def test_R29a_build_agent_uses_passed_model_only(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """R29-a: build_agent uses the passed model and never reads API keys or builds a model itself."""
    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("MODEL", raising=False)

    store = _make_store()
    model = FakeChatModel(responses=[AIMessage(content="Hello from the fake model.")])
    agent = build_agent(model=model, store=store, log_path=tmp_path / "copilot.jsonl")

    result = agent.invoke(
        {"messages": [{"role": "user", "content": "Hi"}]},
        config={"configurable": {"thread_id": "t-r29a"}},
    )

    assert len(model.recorded_messages) == 1
    assert "Hello from the fake model." in str(result["messages"][-1].content)
