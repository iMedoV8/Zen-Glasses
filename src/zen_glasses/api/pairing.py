"""Keep pairing codes and tokens in memory for this brain process."""

import hmac
import secrets
from collections.abc import Callable
from time import monotonic

MAX_WRONG_TRIES = 5
# A new code alone does not stop guessing: every guess still has a 1 in 1,000,000 chance.
# Waiting does. 5 guesses a minute need about 139 days on average to hit the code.
WAIT_SECONDS = 60


class Pairing:
    def __init__(self, announce: Callable[[str], None] | None = None) -> None:
        self._announce = announce
        self._code = ""
        # A browser left open across a restart needs a new QR picture too.
        self._code_number = secrets.randbits(48)
        self._wrong_tries = 0
        self._locked_until = float("-inf")
        self._tokens: set[str] = set()
        self._replace_code()

    @property
    def code(self) -> str:
        return self._code

    @property
    def code_number(self) -> int:
        return self._code_number

    def _replace_code(self) -> None:
        code = f"{secrets.randbelow(1_000_000):06d}"
        while code == self._code:
            code = f"{secrets.randbelow(1_000_000):06d}"
        self._code = code
        self._code_number += 1
        self._wrong_tries = 0
        if self._announce is not None:
            self._announce(code)

    def is_locked(self) -> bool:
        """True while every code is refused, after too many wrong ones."""
        return monotonic() < self._locked_until

    def pair(self, code: str) -> str | None:
        if self.is_locked():
            return None
        if not hmac.compare_digest(code.encode("utf-8"), self._code.encode("ascii")):
            self._wrong_tries += 1
            if self._wrong_tries == MAX_WRONG_TRIES:
                self._locked_until = monotonic() + WAIT_SECONDS
                self._replace_code()
            return None
        self._wrong_tries = 0
        token = secrets.token_urlsafe(32)
        self._tokens.add(token)
        return token

    def has_token(self, token: str | None) -> bool:
        return token in self._tokens
