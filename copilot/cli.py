"""Terminal CLI for QuickBasket Support Copilot chat and log inspection."""

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, TextIO
import uuid

from langchain_core.messages import AIMessage
from langgraph.types import Command

from copilot.agent import build_agent
from copilot.config import get_embeddings, get_model, get_vector_client
from copilot.knowledge import build_index
from copilot.logs import log_event, summarize_logs
from copilot.store import Store
from copilot.triage import triage_message


def _extract_reply_from_state(agent: Any, config: dict[str, Any], fallback: str) -> str:
    """Read the final assistant message from agent state if available."""
    try:
        snapshot = agent.get_state(config)
        messages = snapshot.values.get("messages", [])
        for msg in reversed(messages):
            if isinstance(msg, AIMessage) and msg.content:
                return str(msg.content)
    except Exception:
        pass
    return fallback


def _run_stream_turn(
    agent: Any,
    stream_input: Any,
    config: dict[str, Any],
) -> tuple[str, list[Any]]:
    """Stream one agent turn, printing tool steps and returning (reply, interrupts)."""
    final_reply = ""
    pending_interrupts: list[Any] = []
    for chunk in agent.stream(stream_input, config=config, stream_mode="updates"):
        if not isinstance(chunk, dict):
            continue
        if "__interrupt__" in chunk and chunk["__interrupt__"]:
            pending_interrupts = list(chunk["__interrupt__"])
            continue
        for update in chunk.values():
            if not isinstance(update, dict):
                continue
            for msg in update.get("messages", []):
                if isinstance(msg, AIMessage):
                    for tc in getattr(msg, "tool_calls", []) or []:
                        print(f"...using {tc.get('name', 'tool')}", flush=True)
                    if msg.content:
                        final_reply = str(msg.content)
    return final_reply, pending_interrupts


def _prompt_staff_decisions(
    interrupts: list[Any],
    input_stream: TextIO,
    interactive: bool,
    log_path: str | Path,
    thread_id: str,
) -> list[dict[str, Any]]:
    """Prompt staff to approve or reject pending tool calls and log each decision."""
    decisions: list[dict[str, Any]] = []
    for item in interrupts:
        value = getattr(item, "value", item) or {}
        action_requests = value.get("action_requests", []) if isinstance(value, dict) else []
        for req in action_requests:
            tool_name = str(req.get("name", "issue_refund"))
            tool_args = req.get("args") or req.get("arguments") or {}
            print(
                f"Approval required for {tool_name}: {json.dumps(tool_args, ensure_ascii=False)}",
                flush=True,
            )
            if interactive:
                print("Decision (approve/reject): ", end="", flush=True)
            raw_decision = input_stream.readline().strip().lower()
            decision = "approve" if raw_decision == "approve" else "reject"

            if interactive:
                print("Reason: ", end="", flush=True)
            reason = input_stream.readline().strip() or "No reason provided"

            log_event(
                log_path,
                "approval",
                thread_id=thread_id,
                tool=tool_name,
                decision=decision,
                reason=reason,
            )
            if decision == "approve":
                decisions.append({"type": "approve"})
            else:
                decisions.append({"type": "reject", "message": reason})
    return decisions


def run_chat(
    agent: Any = None,
    stdin: TextIO | None = None,
    log_path: str | Path = "logs/copilot.jsonl",
) -> int:
    """Run the interactive terminal chat loop (R27, G8)."""
    if agent is None:
        store = Store()
        model = get_model()
        agent = build_agent(model=model, store=store, log_path=log_path)

    input_stream = stdin if stdin is not None else sys.stdin
    interactive = stdin is None
    thread_id = uuid.uuid4().hex[:8]
    print("QuickBasket Support Copilot. Type 'new' for a new chat or 'exit' to quit.")

    while True:
        if interactive:
            print("You: ", end="", flush=True)
        raw = input_stream.readline()
        if raw == "":
            break

        text = raw.strip()
        if not text:
            continue
        if text.lower() == "exit":
            print("Goodbye.")
            break
        if text.lower() == "new":
            thread_id = uuid.uuid4().hex[:8]
            print("Started a new chat.")
            continue

        config = {"configurable": {"thread_id": thread_id}}
        final_reply, pending = _run_stream_turn(
            agent,
            {"messages": [{"role": "user", "content": text}]},
            config,
        )
        while pending:
            decisions = _prompt_staff_decisions(
                pending,
                input_stream=input_stream,
                interactive=interactive,
                log_path=log_path,
                thread_id=thread_id,
            )
            final_reply, pending = _run_stream_turn(
                agent,
                Command(resume={"decisions": decisions}),
                config,
            )

        final_reply = _extract_reply_from_state(agent, config, final_reply)
        print(f"Copilot: {final_reply}")

    return 0


def _format_log_line(record: dict[str, Any]) -> str:
    """Format a single JSON log record into a readable terminal line."""
    ts = record.get("time", "")
    level = record.get("level", "INFO")
    event = record.get("event", "")
    thread_id = record.get("thread_id")
    prefix = f"[{ts}] {level} {event}"
    if thread_id:
        prefix += f" (thread={thread_id})"

    extras = {
        k: v
        for k, v in record.items()
        if k not in {"time", "level", "event", "thread_id"}
    }
    if extras:
        return f"{prefix} {json.dumps(extras, ensure_ascii=False)}"
    return prefix


def run_logs(
    log_path: str | Path = "logs/copilot.jsonl",
    last: int | None = None,
) -> int:
    """Print log summary or the last N log lines in readable form (L8)."""
    target = Path(log_path)
    if last is None:
        summary = summarize_logs(target)
        for key, value in summary.items():
            print(f"{key}: {value}")
        return 0

    if not target.exists():
        print("No log entries yet.")
        return 0

    lines = [line.strip() for line in target.read_text(encoding="utf-8").splitlines() if line.strip()]
    if not lines:
        print("No log entries yet.")
        return 0

    selected = lines[-last:] if last > 0 else []
    for raw in selected:
        record = json.loads(raw)
        print(_format_log_line(record))
    return 0


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint for QuickBasket Support Copilot."""
    parser = argparse.ArgumentParser(prog="copilot.cli")
    subparsers = parser.add_subparsers(dest="command", required=True)

    chat_parser = subparsers.add_parser("chat", help="Start interactive support chat")
    chat_parser.add_argument("--log-path", default="logs/copilot.jsonl")

    logs_parser = subparsers.add_parser("logs", help="View log summary or recent lines")
    logs_parser.add_argument("--last", type=int, default=None)
    logs_parser.add_argument("--log-path", default="logs/copilot.jsonl")

    triage_parser = subparsers.add_parser("triage", help="Classify a customer message")
    triage_parser.add_argument("message", help="Customer message to triage")

    subparsers.add_parser("rebuild-index", help="Rebuild the Pinecone help-center index")

    args = parser.parse_args(argv)
    if args.command == "chat":
        return run_chat(log_path=args.log_path)
    if args.command == "logs":
        return run_logs(log_path=args.log_path, last=args.last)
    if args.command == "triage":
        result = triage_message(args.message, get_model())
        print(json.dumps(result.model_dump(), indent=2, ensure_ascii=False))
        return 0
    if args.command == "rebuild-index":
        index_name = os.getenv("PINECONE_INDEX", "quickbasket-help").strip() or "quickbasket-help"
        counts = build_index(
            client=get_vector_client(),
            embeddings=get_embeddings(),
            index_name=index_name,
        )
        print(f"Indexed {counts['pages']} pages and {counts['chunks']} chunks.")
        return 0
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
