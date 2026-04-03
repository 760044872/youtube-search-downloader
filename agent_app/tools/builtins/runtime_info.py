from __future__ import annotations

from typing import Any

from langchain_core.tools import StructuredTool

from agent_app.config.settings import Settings


def get_tools(settings: Settings):
    def get_agent_runtime_info() -> dict[str, Any]:
        return {
            'success': True,
            'llm_provider': settings.llm_provider,
            'llm_model': settings.bailian_model,
            'mcp_server_module': settings.mcp_server_module,
            'mcp_server_cwd': str(settings.mcp_server_cwd),
            'memory_dir': str(settings.memory_dir),
        }

    tool = StructuredTool.from_function(
        func=get_agent_runtime_info,
        name='get_agent_runtime_info',
        description='Return local runtime configuration for the agent process.',
    )
    return [tool]
