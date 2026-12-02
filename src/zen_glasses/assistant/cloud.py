"""The cloud interface and its local stand-ins."""

import os
from pathlib import Path
from time import sleep
from typing import Protocol, TypeVar

Result = TypeVar("Result")


class CloudUnavailable(Exception):
    """No usable cloud client is available."""


class CloudClient(Protocol):
    has_key: bool

    def transcribe(self, audio: Path, timeout: float) -> str: ...

    def pick_command(self, text: str, tools: list[dict], timeout: float) -> object: ...

    def answer_memory(self, question: str, records: list[dict], timeout: float) -> str: ...


class NoCloud:
    has_key = False

    def transcribe(self, audio: Path, timeout: float) -> str:
        raise CloudUnavailable

    def pick_command(self, text: str, tools: list[dict], timeout: float) -> object:
        raise CloudUnavailable

    def answer_memory(self, question: str, records: list[dict], timeout: float) -> str:
        raise CloudUnavailable


class FakeCloud:
    has_key = True

    def __init__(
        self,
        command: object = None,
        answer: str = "",
        text: str = "",
        delay: float = 0.0,
        error: Exception | None = None,
    ):
        self.command = command
        self.answer = answer
        self.text = text
        self.delay = delay
        self.error = error
        self.calls: list[tuple] = []

    def _call(self, method: str, result: Result, *args: object) -> Result:
        self.calls.append((method, *args))
        if self.delay:
            sleep(self.delay)
        if self.error is not None:
            raise self.error
        return result

    def transcribe(self, audio: Path, timeout: float) -> str:
        return self._call("transcribe", self.text, audio, timeout)

    def pick_command(self, text: str, tools: list[dict], timeout: float) -> object:
        return self._call("pick_command", self.command, text, tools, timeout)

    def answer_memory(self, question: str, records: list[dict], timeout: float) -> str:
        return self._call("answer_memory", self.answer, question, records, timeout)


def load_api_key(env_file: Path = Path(".env")) -> str | None:
    variable = "ZEN_CLOUD_API_KEY"
    key = os.environ.get(variable)
    if key is None and env_file.is_file():
        try:
            from dotenv import dotenv_values

            key = dotenv_values(env_file, interpolate=False).get(variable)
        except (ImportError, OSError, UnicodeError):
            return None
    return (key or "").strip() or None


def make_cloud(api_key: str | None) -> CloudClient:
    # The real provider adapter comes in step 7.
    return NoCloud()
