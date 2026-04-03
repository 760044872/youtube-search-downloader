# LangGraph Agent

This package adds a workflow-oriented agent layer on top of the existing MCP tools without modifying the desktop APP.

## What It Does

- Connects to the local MCP server exposed by `agent_tooling.server`
- Uses LangChain MCP adapters to load the existing tools
- Uses LangGraph to orchestrate:
  - search
  - selection
  - download
  - polling
  - final reporting

## Entry Point

```powershell
python -m langgraph_agent.runner --query "Toyota yaris Malaysia" --save-dir "E:\Youtube_spider2\downloads"
```

## Workflow

1. `youtube_search`
2. result selection
3. `youtube_download`
4. `youtube_get_task` polling
5. structured final report

## Notes

- The workflow intentionally sits above MCP so the desktop app remains unchanged.
- If `OPENAI_API_KEY` is unavailable, the selection step falls back to deterministic `first_n` behavior.

## MCP Wrapper

The workflow can also be exposed as a single higher-level MCP tool:

- `run_video_workflow`

That tool is defined in [workflow_tools.py](E:\Youtube_spider2\agent_tooling\tools\workflow_tools.py) and internally executes the LangGraph workflow.
