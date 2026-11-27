"""Shared pagination for list endpoints.

Clients pass ?limit=&offset=; the total number of matching rows is returned in the
`X-Total-Count` response header, so list responses stay plain arrays (backward compatible).
"""
from collections.abc import Sequence
from typing import TypeVar

from fastapi import Query, Response

T = TypeVar("T")
TOTAL_HEADER = "X-Total-Count"


class Page:
    def __init__(self, limit: int | None = Query(None, ge=1, le=500, description="Page size (omit for all)"),
                 offset: int = Query(0, ge=0, description="Rows to skip")):
        self.limit, self.offset = limit, offset

    def apply(self, items: Sequence[T], response: Response) -> list[T]:
        response.headers[TOTAL_HEADER] = str(len(items))
        end = None if self.limit is None else self.offset + self.limit
        return list(items[self.offset:end])
