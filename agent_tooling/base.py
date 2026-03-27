from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Callable


ToolHandler = Callable[..., Any]


@dataclass(slots=True)
class ToolDefinition:
    name: str
    description: str
    input_schema: dict[str, Any]
    handler: ToolHandler = field(repr=False)
    output_schema: dict[str, Any] | None = None
    enabled: bool = True
    tags: tuple[str, ...] = ()
    category: str | None = None

    def to_mcp_dict(self) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "name": self.name,
            "description": self.description,
            "inputSchema": self.input_schema,
        }
        if self.output_schema:
            payload["outputSchema"] = self.output_schema
        if self.category:
            payload["category"] = self.category
        if self.tags:
            payload["tags"] = list(self.tags)
        payload["enabled"] = self.enabled
        return payload
