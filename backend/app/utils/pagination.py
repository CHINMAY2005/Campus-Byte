"""Pagination helpers and standardized paginated response builder."""

from collections.abc import Sequence
import math
from typing import TypeVar

T = TypeVar("T")


def paginate_sequence(items: Sequence[T], *, page: int = 1, limit: int = 20) -> dict:
    """Slice an in-memory or loaded ORM sequence and return standardized pagination metadata."""
    safe_page = max(1, page)
    safe_limit = max(1, min(limit, 500))
    total = len(items)
    pages = max(1, math.ceil(total / safe_limit)) if total > 0 else 1
    start = (safe_page - 1) * safe_limit
    end = start + safe_limit
    return {
        "items": list(items[start:end]),
        "page": safe_page,
        "limit": safe_limit,
        "total": total,
        "pages": pages,
    }
