"""The ConversationStore port: where a conversation's turns are kept so a session can resume (section 14).

Owned by the assistant, like ModelProvider. In memory for now; a durable adapter is wired in at configuration
time when the operational store exists.
"""
from __future__ import annotations

from typing import Protocol

from .provider import Message


class ConversationStore(Protocol):
    def load(self, conversation_id: str) -> list[Message]: ...
    def append(self, conversation_id: str, message: Message) -> None: ...


class InMemoryConversationStore:
    def __init__(self) -> None:
        self._turns: dict[str, list[Message]] = {}

    def load(self, conversation_id: str) -> list[Message]:
        return list(self._turns.get(conversation_id, []))

    def append(self, conversation_id: str, message: Message) -> None:
        self._turns.setdefault(conversation_id, []).append(message)
