"""Small tracing seam; deployments can replace it with OpenTelemetry."""

from __future__ import annotations

from contextlib import AbstractContextManager, nullcontext
from typing import Any


def span(_name: str, **_attributes: Any) -> AbstractContextManager[None]:
    return nullcontext()
