"""Pagination helpers."""

from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


def paginate(items: Sequence[T], page: int, page_size: int) -> list[T]:
    """Return one one-based page of items."""
    start = (page - 1) * page_size
    end = start + page_size - 1
    return list(items[start:end])
