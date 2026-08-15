"""Bounded repair-loop policy."""

from dataclasses import dataclass


@dataclass
class RetryPolicy:
    maximum_attempts: int = 3
    attempts: int = 0

    @property
    def can_retry(self) -> bool:
        return self.attempts < self.maximum_attempts

    def consume(self) -> int:
        if not self.can_retry:
            raise RuntimeError("Repair retry budget exhausted")
        self.attempts += 1
        return self.attempts
