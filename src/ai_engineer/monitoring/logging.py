"""Structured JSON logs with contextual run identifiers and redaction."""

from __future__ import annotations

import logging
import sys
from collections.abc import MutableMapping
from contextvars import ContextVar
from typing import Any

import structlog

from ai_engineer.security.secret_detector import SecretDetector

_run_id: ContextVar[str | None] = ContextVar("run_id", default=None)
_agent: ContextVar[str | None] = ContextVar("agent", default=None)
_detector = SecretDetector()


def _add_context(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    if run_id := _run_id.get():
        event_dict.setdefault("run_id", run_id)
    if agent := _agent.get():
        event_dict.setdefault("agent", agent)
    event_dict.setdefault("service", "autonomous-ai-software-engineer")
    return event_dict


def _redact(
    _logger: Any, _method_name: str, event_dict: MutableMapping[str, Any]
) -> MutableMapping[str, Any]:
    for key, value in tuple(event_dict.items()):
        if isinstance(value, str):
            event_dict[key] = _detector.redact(value)[0]
    return event_dict


def configure_logging(level: str = "INFO", *, json_output: bool = True) -> None:
    logging.basicConfig(format="%(message)s", stream=sys.stdout, level=level.upper())
    renderer: Any = (
        structlog.processors.JSONRenderer() if json_output else structlog.dev.ConsoleRenderer()
    )
    structlog.configure(
        processors=[
            structlog.contextvars.merge_contextvars,
            _add_context,
            structlog.processors.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            _redact,
            renderer,
        ],
        wrapper_class=structlog.make_filtering_bound_logger(logging.getLevelName(level.upper())),
        logger_factory=structlog.PrintLoggerFactory(),
        cache_logger_on_first_use=True,
    )


def bind_run(run_id: str, agent: str | None = None) -> None:
    _run_id.set(run_id)
    _agent.set(agent)


def get_logger(name: str = "ai_engineer") -> structlog.stdlib.BoundLogger:
    return structlog.get_logger(name)  # type: ignore[no-any-return]
