"""Fake chat model for tests. It never uses the network."""

from __future__ import annotations

from typing import Any

from langchain_core.language_models import BaseChatModel
from langchain_core.messages import AIMessage, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatResult
from langchain_core.runnables import RunnableLambda
from pydantic import Field


def tool_call_message(name: str, args: dict[str, Any], call_id: str = "call_1") -> AIMessage:
    """Make a scripted AI reply that calls one tool."""
    return AIMessage(
        content="",
        tool_calls=[{"name": name, "args": args, "id": call_id, "type": "tool_call"}],
    )


class FakeChatModel(BaseChatModel):
    """Return scripted replies and record every list of messages received."""

    replies: list[Any] = Field(default_factory=list)
    received: list[list[BaseMessage]] = Field(default_factory=list)
    bound_tools: list[Any] = Field(default_factory=list)

    @property
    def _llm_type(self) -> str:
        return "fake-chat-model"

    def _next_reply(self) -> Any:
        if not self.replies:
            raise RuntimeError("FakeChatModel has no scripted reply left.")
        return self.replies.pop(0)

    def _generate(
        self,
        messages: list[BaseMessage],
        stop: list[str] | None = None,
        run_manager: Any = None,
        **kwargs: Any,
    ) -> ChatResult:
        self.received.append(list(messages))
        reply = self._next_reply()
        if isinstance(reply, str):
            reply = AIMessage(content=reply)
        return ChatResult(generations=[ChatGeneration(message=reply)])

    def bind_tools(self, tools: Any, **kwargs: Any) -> "FakeChatModel":
        """Accept tools from create_agent and remember them for tests."""
        self.bound_tools = list(tools)
        return self

    def with_structured_output(self, schema: Any, **kwargs: Any) -> RunnableLambda:
        """Return scripted structured replies for triage tests."""

        def _call(input: Any, config: Any = None, **kw: Any) -> Any:
            messages = input if isinstance(input, list) else [input]
            self.received.append(list(messages))
            reply = self._next_reply()
            if isinstance(reply, dict):
                return schema(**reply)
            return reply

        return RunnableLambda(_call)
