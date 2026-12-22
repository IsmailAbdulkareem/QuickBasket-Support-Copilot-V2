"""Fake chat model for offline unit tests (S6)."""

from collections.abc import Sequence
from typing import Any

from langchain_core.callbacks import CallbackManagerForLLMRun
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
