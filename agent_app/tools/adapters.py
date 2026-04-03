from __future__ import annotations

import asyncio
import json
import logging
from typing import Any, Optional, Union

from langchain_core.tools import BaseTool, StructuredTool
from langchain_mcp_adapters.client import MultiServerMCPClient
from pydantic import Field, create_model

from agent_app.config.settings import Settings


class MCPToolAdapter:
    STDIO_LOAD_TIMEOUT_SECONDS = 10.0

    def __init__(self, settings: Settings, logger: logging.Logger | None = None) -> None:
        self.settings = settings
        self.logger = logger or logging.getLogger(__name__)
        self._client = MultiServerMCPClient(
            {
                self.settings.mcp_server_name: {
                    'transport': 'stdio',
                    'command': self.settings.mcp_server_python,
                    'args': ['-m', self.settings.mcp_server_module],
                    'cwd': str(self.settings.mcp_server_cwd),
                }
            }
        )
        self._tool_map: dict[str, BaseTool] | None = None
        self.source_label = 'mcp-stdio'

    def prepare_arguments(self, tool_name: str, arguments: dict[str, Any] | None = None) -> dict[str, Any]:
        prepared = dict(arguments or {})
        youtube_proxy = (self.settings.youtube_proxy_url or '').strip()
        youtube_cookies = (self.settings.youtube_cookies_browser or '').strip().lower()

        if tool_name in {'youtube_search', 'youtube_download', 'run_video_workflow'}:
            if youtube_proxy and not prepared.get('proxy_url'):
                prepared['proxy_url'] = youtube_proxy

        if tool_name in {'youtube_download', 'run_video_workflow'}:
            if youtube_cookies and not prepared.get('cookies_browser'):
                prepared['cookies_browser'] = youtube_cookies

        return prepared

    async def get_tool_map(self) -> dict[str, BaseTool]:
        if self._tool_map is None:
            self.logger.info('Loading MCP tools from %s', self.settings.mcp_server_module)
            try:
                tools = await asyncio.wait_for(
                    self._client.get_tools(),
                    timeout=self.STDIO_LOAD_TIMEOUT_SECONDS,
                )
                self._tool_map = {tool.name: tool for tool in tools}
                self.source_label = 'mcp-stdio'
            except Exception as exc:
                self.logger.warning(
                    'Failed to load MCP tools through stdio (%s). Falling back to local registry.',
                    exc,
                )
                self._tool_map = await self._load_local_registry_tools()
                self.source_label = 'mcp-local'
        return self._tool_map

    async def get_tools(self) -> list[BaseTool]:
        return list((await self.get_tool_map()).values())

    async def invoke(self, name: str, arguments: dict[str, Any]) -> dict[str, Any]:
        tool = (await self.get_tool_map()).get(name)
        if tool is None:
            raise KeyError(f'Unknown MCP tool: {name}')
        raw_result = await tool.ainvoke(self.prepare_arguments(name, arguments))
        return self.normalize_result(raw_result)

    def normalize_result(self, raw_result: Any) -> dict[str, Any]:
        if isinstance(raw_result, dict):
            return raw_result

        artifact = getattr(raw_result, 'artifact', None)
        if isinstance(artifact, dict):
            return artifact

        structured = getattr(raw_result, 'structured_content', None)
        if isinstance(structured, dict):
            return structured

        content = getattr(raw_result, 'content', raw_result)
        if isinstance(content, str):
            return self._parse_json_text(content)
        if isinstance(content, list):
            text_chunks: list[str] = []
            for chunk in content:
                if isinstance(chunk, dict) and chunk.get('type') == 'text':
                    text_chunks.append(str(chunk.get('text', '')))
                else:
                    text_chunks.append(str(chunk))
            return self._parse_json_text('\n'.join(text_chunks))

        return {'success': True, 'result': content}

    def _parse_json_text(self, value: str) -> dict[str, Any]:
        text = (value or '').strip()
        if not text:
            return {'success': True, 'result': ''}
        try:
            parsed = json.loads(text)
        except json.JSONDecodeError:
            return {'success': True, 'result': text}
        if isinstance(parsed, dict):
            return parsed
        return {'success': True, 'result': parsed}

    async def _load_local_registry_tools(self) -> dict[str, BaseTool]:
        from agent_tooling.loader import ensure_tool_modules_loaded
        from agent_tooling.registry import tool_registry

        ensure_tool_modules_loaded()

        tools: dict[str, BaseTool] = {}
        for tool_def in tool_registry.list_tools():
            args_schema = self._build_args_schema(tool_def.name, tool_def.input_schema)
            tools[tool_def.name] = StructuredTool.from_function(
                func=self._make_local_sync_handler(tool_def.name),
                coroutine=self._make_local_async_handler(tool_def.name),
                name=tool_def.name,
                description=(tool_def.description or '').strip() or f'Local MCP tool {tool_def.name}',
                args_schema=args_schema,
            )

        self.logger.info('Loaded %s tool(s) through the local registry fallback.', len(tools))
        return tools

    def _make_local_sync_handler(self, tool_name: str):
        from agent_tooling.registry import tool_registry

        def _handler(**kwargs: Any) -> Any:
            return tool_registry.invoke(tool_name, **self.prepare_arguments(tool_name, kwargs))

        return _handler

    def _make_local_async_handler(self, tool_name: str):
        from agent_tooling.registry import tool_registry

        async def _handler(**kwargs: Any) -> Any:
            prepared = self.prepare_arguments(tool_name, kwargs)
            return await asyncio.to_thread(lambda: tool_registry.invoke(tool_name, **prepared))

        return _handler

    def _build_args_schema(self, tool_name: str, input_schema: dict[str, Any]) -> type:
        properties = input_schema.get('properties', {})
        required = set(input_schema.get('required', []))
        field_definitions: dict[str, tuple[Any, Any]] = {}

        for field_name, field_schema in properties.items():
            annotation = self._resolve_annotation(field_schema)
            description = field_schema.get('description', '')
            if field_name in required:
                field_definitions[field_name] = (annotation, Field(..., description=description))
            elif 'default' in field_schema:
                field_definitions[field_name] = (
                    annotation,
                    Field(default=field_schema.get('default'), description=description),
                )
            else:
                field_definitions[field_name] = (
                    Optional[annotation],
                    Field(default=None, description=description),
                )

        model_name = ''.join(part.capitalize() for part in tool_name.split('_')) + 'Args'
        return create_model(model_name, **field_definitions)

    def _resolve_annotation(self, field_schema: dict[str, Any]) -> Any:
        one_of = field_schema.get('oneOf')
        if isinstance(one_of, list) and one_of:
            annotations = tuple(self._resolve_annotation(option) for option in one_of)
            unique_annotations = tuple(dict.fromkeys(annotations))
            if len(unique_annotations) == 1:
                return unique_annotations[0]
            return Union[unique_annotations]  # type: ignore[arg-type]

        schema_type = field_schema.get('type')
        if schema_type == 'string':
            return str
        if schema_type == 'integer':
            return int
        if schema_type == 'number':
            return float
        if schema_type == 'boolean':
            return bool
        if schema_type == 'array':
            return list[Any]
        if schema_type == 'object':
            return dict[str, Any]
        return Any
