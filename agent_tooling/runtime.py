from __future__ import annotations

from functools import lru_cache

from .tool_service import ToolService


@lru_cache(maxsize=1)
def get_tool_service() -> ToolService:
    return ToolService()
