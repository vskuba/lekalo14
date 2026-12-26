"""The contract a validator subject answers, and the limits both sides share."""
from __future__ import annotations

from abc import ABC, abstractmethod

MAX_LINE = 4_000_000
MAX_TEXT = 1_000_000
MAX_PATH = 4096
MAX_READS = 1000
MEMORY_LIMIT = 1024 ** 3


class _Timeout(Exception):
    """The parent's answer write passed its time limit."""


class _RemoteError(Exception):
    """One error the parent answers for a refused file.open."""

    def __init__(self, payload: dict):
        super().__init__(str(payload))
        self.payload = payload


class _BadChild(Exception):
    """A message from a child that does not have the shape the protocol allows."""


class ValidatorSubject(ABC):
    """One validator, asked for many files at once: the contract of the proxy."""

    @abstractmethod
    def ask_many(self, items: list[dict], files: list[str]) -> list[dict]:
        """Ask about many files in one round trip and read one checked answer per file."""
        raise NotImplementedError

    def ask(self, rel: str, text: str, files: list[str],
            sample: list[list[str]] | None = None, settings: dict | None = None) -> dict:
        """Ask about one file or one BAD sample and read one checked answer."""
        return self.ask_many([{"file": rel, "text": text, "sample": sample,
                               "settings": settings}], files)[0]
