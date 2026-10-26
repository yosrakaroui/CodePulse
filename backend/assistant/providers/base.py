from __future__ import annotations

from abc import ABC, abstractmethod
from collections.abc import Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class ProviderMessage:
    role: str
    content: str


@dataclass(frozen=True, slots=True)
class ProviderCompletion:
    content: str
    provider: str
    model: str


class AIProviderError(Exception):
    def __init__(self, reason: str, message: str, *, provider_status: int | None = None):
        super().__init__(message)
        self.reason = reason
        self.message = message
        self.provider_status = provider_status


class AIProvider(ABC):
    name = "base"

    @abstractmethod
    def complete(
        self,
        *,
        model: str,
        messages: Sequence[ProviderMessage],
        timeout_seconds: int,
        max_tokens: int,
    ) -> ProviderCompletion:
        raise NotImplementedError
