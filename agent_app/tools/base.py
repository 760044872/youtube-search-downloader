from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from langchain_core.tools import BaseTool


@dataclass
class RegisteredTool:
    name: str
    description: str
    source: str
    tool: BaseTool
    metadata: dict[str, Any] = field(default_factory=dict)

    def to_metadata(self) -> dict[str, Any]:
        payload = {
            'name': self.name,
            'description': self.description,
            'source': self.source,
        }
        if self.metadata:
            payload['metadata'] = self.metadata
        return payload

    def to_summary_line(self) -> str:
        prefix = f'[{self.source}]'
        description = self.description or 'No description provided.'
        return f'{prefix} {self.name}: {description}'
