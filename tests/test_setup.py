"""Setup tests for S1-S7."""

import json
from pathlib import Path

import pytest
from langchain.agents import create_agent
from langchain_core.messages import AIMessage
from langchain_core.tools import tool
from pydantic import BaseModel

from copilot.config import get_model, store_today
from tests.fakes import FakeChatModel


def test_S7_data_files_load() -> None:
    """Data files load with 25 orders and 20 products."""
    data_dir = Path("data")
    orders = json.loads((data_dir / "orders.json").read_text(encoding="utf-8"))
    products = json.loads((data_dir / "products.json").read_text(encoding="utf-8"))
    policies = (data_dir / "policies.md").read_text(encoding="utf-8")

    assert len(orders) == 25
    assert len(products) == 20
    assert len(policies.strip()) > 0


def test_S7_fake_model_works_in_agent_with_tool() -> None:
    """FakeChatModel works inside create_agent, executes one tool, and records calls."""

    @tool
    def echo_sku(sku: str) -> str:
        """Echo a SKU back for setup verification."""
        return f"SKU:{sku}"

    fake = FakeChatModel(
        responses=[
            AIMessage(
                content="",
                tool_calls=[
                    {"name": "echo_sku", "args": {"sku": "F-101"}, "id": "call_1"}
                ],
            ),
            AIMessage(content="Checked SKU F-101."),
        ]
    )

    agent = create_agent(
        model=fake,
        tools=[echo_sku],
        system_prompt="You are a test assistant.",
    )
    result = agent.invoke({"messages": [{"role": "user", "content": "Check F-101"}]})

    assert result["messages"][-1].content == "Checked SKU F-101."
    assert len(fake.recorded_messages) == 2
    assert any("SKU:F-101" in str(msg.content) for msg in fake.recorded_messages[1])


def test_S7_fake_model_structured_output() -> None:
    """FakeChatModel supports with_structured_output for triage bonus."""

    class SampleOut(BaseModel):
        label: str
        urgent: bool

    expected = SampleOut(label="delivery", urgent=True)
    fake = FakeChatModel(structured_responses=[expected])
    structured = fake.with_structured_output(SampleOut)
    actual = structured.invoke("Where is my order?")

    assert actual == expected
    assert len(fake.recorded_messages) == 1


def test_S7_settings_read_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    """Settings are read from environment variables and missing values fail clearly."""
    monkeypatch.setenv("STORE_TODAY", "2026-12-21")
    monkeypatch.setenv("MODEL", "groq:openai/gpt-oss-20b")
    monkeypatch.setenv("GROQ_API_KEY", "fake-test-key-do-not-use")
    monkeypatch.setenv("REQUESTS_PER_MINUTE", "6")

    assert store_today() == "2026-12-21"
    model = get_model()
    assert model is not None

    monkeypatch.delenv("GROQ_API_KEY", raising=False)
    monkeypatch.delenv("Groq_API_KEY", raising=False)
    with pytest.raises(RuntimeError, match="API key"):
        get_model(load_env=False)

    monkeypatch.setenv("GROQ_API_KEY", "fake-test-key-do-not-use")
    monkeypatch.delenv("MODEL", raising=False)
    with pytest.raises(RuntimeError, match="MODEL"):
        get_model(load_env=False)
