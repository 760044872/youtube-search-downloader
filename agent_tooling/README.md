# Agent Tooling

This folder exposes the existing YouTube search and download capabilities as a local MCP server without changing the desktop APP.

## Architecture

- `tool_service.py`: business-facing bridge that reuses search, download, and task store logic.
- `decorators.py`: `@mcp_tool(...)` decorator for declarative tool registration.
- `registry.py`: central `ToolRegistry` used by the MCP server.
- `loader.py`: auto-discovers and imports modules under `agent_tooling/tools/`.
- `server.py`: generic MCP server that reads tools from the registry.
- `mcp_server.py`: compatibility entrypoint that forwards to `server.py`.
- `tools/`: tool modules. Add a new tool here and decorate it to expose it automatically.

## Current Tool Module

- `tools/youtube_tools.py`
- `tools/workflow_tools.py`

## Current Tools

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`
- `run_video_workflow`

## Run The MCP Server

```powershell
python -m agent_tooling.server
```

Backward-compatible entrypoint:

```powershell
python -m agent_tooling.mcp_server
```

## Example MCP Client Configuration

```json
{
  "mcpServers": {
    "youtube_search_downloader": {
      "command": "E:\Youtube_spider2\.venv\Scripts\python.exe",
      "args": [
        "-m",
        "agent_tooling.server"
      ],
      "cwd": "E:\Youtube_spider2"
    }
  }
}
```

## Notes

- Download task state is stored in memory inside the MCP server process.
- Restarting the MCP server clears the in-memory task list.
- `langgraph_agent/` can consume this MCP server through LangChain MCP adapters and LangGraph workflows.
