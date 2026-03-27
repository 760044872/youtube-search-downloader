# Agent Tooling

This folder exposes the existing YouTube search, download, and local video-processing capabilities as a local MCP server without changing APP or APP2.

## Architecture

- `tool_service.py`: existing business-facing bridge that reuses search, download, task store, and video tools.
- `decorators.py`: `@mcp_tool(...)` decorator for declarative tool registration.
- `registry.py`: central `ToolRegistry` used by the MCP server.
- `loader.py`: auto-discovers and imports modules under `agent_tooling/tools/`.
- `server.py`: generic MCP server that reads tools from the registry.
- `mcp_server.py`: compatibility entrypoint that forwards to `server.py`.
- `tools/`: individual tool modules. Add a new tool here and decorate it to expose it automatically.

## Current Tool Modules

- `tools/youtube_tools.py`
- `tools/video_processing_tools.py`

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
- APP and APP2 continue to work independently.
