"""Fake chat model for offline unit tests (S6)."""

from collections.abc import Sequence
import math
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.embeddings import DeterministicFakeEmbedding
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage, HumanMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import Runnable, RunnableLambda
from pydantic import Field, PrivateAttr


class FakeChatModel(BaseChatModel):
    """Scripted chat model that records messages and never uses the network."""

    responses: list[AIMessage | str] = Field(default_factory=list)
    structured_responses: list[Any] = Field(default_factory=list)
    recorded_messages: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)
    _index: int = PrivateAttr(default=0)
    _structured_index: int = PrivateAttr(default=0)

    @property
    def _llm_type(self) -> str:
        """Return identifier for this fake chat model."""
        return "fake-chat-model"

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: CallbackManagerForLLMRun | None = None,
        **kwargs: Any,
    ) -> ChatResult:
        """Record incoming messages and return the next scripted response."""
        self.recorded_messages.append(list(messages))
        if self._index >= len(self.responses):
            raise IndexError(
                f"FakeChatModel has no more scripted responses (requested index {self._index})."
            )
        reply = self.responses[self._index]
        self._index += 1
        message = AIMessage(content=reply) if isinstance(reply, str) else reply
        return ChatResult(generations=[ChatGeneration(message=message)])

    def bind_tools(
        self,
        tools: Sequence[Any],
        *,
        tool_choice: str | None = None,
        **kwargs: Any,
    ) -> "FakeChatModel":
        """Accept tool bindings for create_agent while sharing recorded state."""
        self.bound_tools = list(tools)
        return self

    def with_structured_output(
        self,
        schema: Any,
        **kwargs: Any,
    ) -> Runnable[Any, Any]:
        """Return a runnable that records input and yields scripted structured objects."""

        def _invoke(model_input: Any) -> Any:
            if isinstance(model_input, str):
                msgs: list[BaseMessage] = [HumanMessage(content=model_input)]
            elif isinstance(model_input, list):
                msgs = list(model_input)
            elif isinstance(model_input, dict) and "messages" in model_input:
                msgs = list(model_input["messages"])
            else:
                msgs = [HumanMessage(content=str(model_input))]
            self.recorded_messages.append(msgs)
            if self._structured_index >= len(self.structured_responses):
                raise IndexError(
                    "FakeChatModel has no more scripted structured_responses "
                    f"(requested index {self._structured_index})."
                )
            obj = self.structured_responses[self._structured_index]
            self._structured_index += 1
            return obj

        return RunnableLambda(_invoke)


ScriptedChatModel = FakeChatModel


def fake_embeddings(size: int = 64) -> DeterministicFakeEmbedding:
    """Return a deterministic offline embedding model for tests (P4)."""
    return DeterministicFakeEmbedding(size=size)


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    """Compute cosine similarity between two equal-length vectors."""
    dot = sum(x * y for x, y in zip(a, b, strict=False))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0.0 or norm_b == 0.0:
        return 0.0
    return dot / (norm_a * norm_b)


class _FakeIndexInfo:
    """Minimal index metadata matching Pinecone's list_indexes items."""

    def __init__(self, name: str, dimension: int, metric: str) -> None:
        self.name = name
        self.dimension = dimension
        self.metric = metric


class _FakeIndexList(list):
    """List of index info objects that also supports .names()."""

    def names(self) -> list[str]:
        return [item.name for item in self]


class FakePineconeIndex:
    """In-memory fake Pinecone index supporting upsert, query, and stats."""

    def __init__(self, name: str, dimension: int, metric: str = "cosine") -> None:
        self.name = name
        self.dimension = dimension
        self.metric = metric
        self._vectors: dict[str, dict[str, Any]] = {}

    def upsert(self, vectors: list[dict[str, Any]] | list[tuple[Any, ...]], **kwargs: Any) -> dict[str, int]:
        """Store or overwrite vector records in memory."""
        count = 0
        for item in vectors:
            if isinstance(item, dict):
                vid = str(item["id"])
                values = [float(v) for v in item["values"]]
                metadata = dict(item.get("metadata") or {})
            else:
                vid = str(item[0])
                values = [float(v) for v in item[1]]
                metadata = dict(item[2]) if len(item) > 2 and item[2] else {}
            self._vectors[vid] = {"id": vid, "values": values, "metadata": metadata}
            count += 1
        return {"upserted_count": count}

    def query(
        self,
        vector: list[float],
        top_k: int = 3,
        include_metadata: bool = True,
        **kwargs: Any,
    ) -> dict[str, list[dict[str, Any]]]:
        """Return the top_k closest vectors ranked by cosine similarity."""
        scored: list[tuple[float, dict[str, Any]]] = []
        query_vec = [float(v) for v in vector]
        for rec in self._vectors.values():
            score = _cosine_similarity(query_vec, rec["values"])
            match: dict[str, Any] = {"id": rec["id"], "score": score}
            if include_metadata:
                match["metadata"] = dict(rec["metadata"])
            scored.append((score, match))
        scored.sort(key=lambda pair: pair[0], reverse=True)
        return {"matches": [match for _, match in scored[:top_k]]}

    def describe_index_stats(self) -> dict[str, Any]:
        """Return total vector count for this in-memory index."""
        return {"total_vector_count": len(self._vectors), "dimension": self.dimension}


class FakePineconeClient:
    """In-memory fake Pinecone client for offline RAG tests (P4)."""

    def __init__(self) -> None:
        self._indexes: dict[str, FakePineconeIndex] = {}

    def list_indexes(self) -> _FakeIndexList:
        """Return index info objects supporting .names()."""
        return _FakeIndexList(
            _FakeIndexInfo(idx.name, idx.dimension, idx.metric)
            for idx in self._indexes.values()
        )

    def has_index(self, name: str) -> bool:
        """Return True if the named index exists."""
        return name in self._indexes

    def create_index(
        self,
        name: str,
        dimension: int,
        metric: str = "cosine",
        spec: Any = None,
    ) -> None:
        """Create a new in-memory index."""
        _ = spec
        self._indexes[name] = FakePineconeIndex(name=name, dimension=dimension, metric=metric)

    def delete_index(self, name: str) -> None:
        """Delete an in-memory index if it exists."""
        self._indexes.pop(name, None)

    def Index(self, name: str) -> FakePineconeIndex:
        """Return the named in-memory index."""
        if name not in self._indexes:
            raise KeyError(f"Index '{name}' does not exist.")
        return self._indexes[name]


def fake_pinecone() -> FakePineconeClient:
    """Return an in-memory fake Pinecone client for offline tests (P4)."""
    return FakePineconeClient()
