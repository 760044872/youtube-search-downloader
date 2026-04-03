from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from langchain_mcp_adapters.client import MultiServerMCPClient


PROJECT_ROOT = Path(__file__).resolve().parents[1]


class MCPToolbox:
    def __init__(self, project_root: Path | None = None, python_executable: str | None = None) -> None:
        self.project_root = Path(project_root) if project_root else PROJECT_ROOT
        self.python_executable = python_executable or sys.executable
        self.client = MultiServerMCPClient(
            {
                "youtube_search_downloader": {
                    "transport": "stdio",
                    "command": self.python_executable,
                    "args": ["-m", "agent_tooling.server"],
                    "cwd": str(self.project_root),
                }
            }
        )
        self._tool_map: dict[str, Any] | None = None

    async def list_tools(self) -> list[str]:
        return sorted((await self._get_tool_map()).keys())

    async def call(self, name: str, **arguments: Any) -> dict[str, Any]:
        tool = (await self._get_tool_map()).get(name)
        if tool is None:
            raise ValueError(f"Unknown MCP tool: {name}")
        raw_result = await tool.ainvoke(arguments)
        return self._normalize_result(raw_result)

    async def _get_tool_map(self) -> dict[str, Any]:
        if self._tool_map is None:
            tools = await self.client.get_tools()
            self._tool_map = {tool.name: tool for tool in tools}
        return self._tool_map

    def _normalize_result(self, raw_result: Any) -> dict[str, Any]:
        if isinstance(raw_result, dict):
            return raw_result

        artifact = getattr(raw_result, "artifact", None)
        if isinstance(artifact, dict):
            return artifact

        structured = getattr(raw_result, "structured_content", None)
        if isinstance(structured, dict):
            return structured

        content = getattr(raw_result, "content", raw_result)
        if isinstance(content, str):
            return self._parse_json_text(content)
        if isinstance(content, list):
            text_chunks: list[str] = []
            for chunk in content:
                if isinstance(chunk, dict) and chunk.get("type") == "text":
                    text_chunks.append(str(chunk.get("text", "")))
                else:
                    text_chunks.append(str(chunk))
            return self._parse_json_text("\n".join(text_chunks))

        return {"success": True, "result": content}

    def _parse_json_text(self, value: str) -> dict[str, Any]:
        text = (value or "").strip()
        if not text:
            return {"success": True, "result": ""}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {"success": True, "result": text}
        if isinstance(parsed, dict):
            return parsed
        return {"success": True, "result": parsed}

