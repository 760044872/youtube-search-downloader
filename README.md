# LangGraph MCP Workflow Agent

A resume-ready Python Agent project that combines **LangChain**, **LangGraph**, and an existing **MCP tool system**. The repository keeps the original desktop YouTube downloader intact, and adds a new `agent_app/` layer that can discover MCP tools, bind them to an LLM, maintain multi-turn memory, and run a clean single-agent workflow.

## Project Introduction

This repository now has two independent tracks:

- Existing desktop APP: `app.py` for YouTube search, preview, and download.
- New Agent project: `agent_app/`, which uses LangChain + LangGraph on top of the existing MCP tools.

The Agent project does **not** rewrite the existing tool provider. Instead, it reuses the current `agent_tooling/server.py` MCP server and adds an Agent-side adapter, registry, memory, and graph layer.

## Project Highlights

- Built a **single-agent workflow system** with LangGraph, using explicit graph nodes for context loading, LLM decision-making, tool execution, and final response synthesis.
- Added a **LangChain MCP adapter layer** that converts existing MCP tools into LangChain-callable tools without rewriting the bottom tool provider.
- Implemented a **tool registry + loader** so the Agent flow does not hardcode tool names and new tools can be added with minimal code changes.
- Added **persistent multi-turn conversation memory** with clear boundaries, making the project easy to expand into RAG or longer-running agents later.
- Kept the architecture modular, so the system can evolve from a single-agent tool caller into **RAG**, **workflow orchestration**, or **multi-agent collaboration**.

## Resume-Style Project Description

Designed and implemented a modular Python Agent system on top of an existing MCP tool platform, using **LangChain** for LLM/tool adaptation and **LangGraph** for stateful workflow orchestration. The project supports multi-turn memory, dynamic tool discovery, MCP tool reuse, and low-cost tool extensibility, and demonstrates how to evolve an existing desktop product into an Agent-ready architecture without rewriting underlying business services.

## Architecture Overview

### Layered Architecture

1. Desktop / Tool Provider Layer
- Existing `app.py` GUI remains unchanged.
- Existing business services such as `search_service.py` and `downloader.py` remain unchanged.
- Existing MCP provider remains in `agent_tooling/`.

2. MCP Tool Layer
- `agent_tooling/server.py` exposes tools via MCP.
- Tools are registered with `@mcp_tool(...)` and auto-discovered from `agent_tooling/tools/`.

3. Agent Adapter Layer
- `agent_app/tools/adapters.py` connects to the MCP server through `langchain-mcp-adapters`.
- `agent_app/tools/registry.py` turns remote MCP tools and optional local built-in tools into a unified registry.

4. LLM + Workflow Layer
- `agent_app/llm/llm_client.py` wraps the Alibaba Bailian-compatible model endpoint.
- `agent_app/agent/graph.py` defines a LangGraph state machine.
- `agent_app/agent/nodes.py` implements the actual graph node logic.

5. Memory Layer
- `agent_app/memory/memory_manager.py` stores and reloads conversation history per session.

### Graph Flow (Textual)

```mermaid
graph TD
    A[Load session memory and build prompt context] --> B[Call LLM with bound tools]
    B -->|tool_calls present| C[Execute tools through ToolRegistry]
    C --> B
    B -->|no tool call or loop limit reached| D[Finalize response]
    D --> E[Persist memory]
```

## Directory Structure

Because the repository root already contains `app.py`, the new Agent package uses `agent_app/` instead of `app/` to avoid Python import conflicts.

```text
agent_app/
  main.py
  agent/
    graph.py
    nodes.py
    prompts.py
    state.py
  llm/
    llm_client.py
  tools/
    adapters.py
    base.py
    registry.py
    builtins/
      runtime_info.py
  memory/
    memory_manager.py
  config/
    settings.py
  utils/
    logger.py

agent_tooling/
  server.py
  decorators.py
  registry.py
  loader.py
  tools/
    youtube_tools.py
    workflow_tools.py
```

## Current MCP Tools Reused By The Agent

The Agent does not hardcode these tools. It discovers them through MCP and registers them dynamically at startup.

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`
- `run_video_workflow`

## Environment Setup

Create a local `.env` file from `.env.example` and fill in your real values.

```powershell
Copy-Item .env.example .env
```

Important variables:

- `BAILIAN_API_KEY`: your real API key
- `BAILIAN_BASE_URL`: Alibaba Bailian OpenAI-compatible endpoint
- `BAILIAN_MODEL`: model name, for example `qwen-plus`
- `MCP_SERVER_MODULE`: defaults to `agent_tooling.server`

Security note: keep real API keys only in `.env`. Do not commit them into the repository.

## Install Dependencies

```powershell
pip install -r requirements.txt
```

## How To Inject A Prompt

The most convenient prompt injection method in this project is the **external prompt file**:

- Default file: `agent_app/prompt_templates/system_prompt.txt`
- Active path is controlled by `SYSTEM_PROMPT_FILE` in `.env`

This means you can change the Agent's system prompt without editing Python code.

### Edit the default prompt

Open the file below and change the content directly:

```text
agent_app/prompt_templates/system_prompt.txt
```

### Point to a different prompt file

In `.env`:

```env
SYSTEM_PROMPT_FILE=agent_app/prompt_templates/system_prompt.txt
```

You can replace it with any local text file path.

### Important placeholder

Keep this placeholder in the template:

```text
{tool_summaries}
```

At runtime, the Agent will automatically inject the current tool list into that location.

## Run The Agent Project

### 1. Start the MCP server manually (optional)

```powershell
python -m agent_tooling.server
```

The Agent can also launch the MCP server automatically through the MCP adapter, so this step is optional during local development.

### 2. Run a single Agent turn

```powershell
python -m agent_app.main --session-id demo --message "帮我搜索 Toyota Yaris Malaysia 并总结结果"
```

### 3. Run interactive multi-turn mode

```powershell
python -m agent_app.main --session-id demo
```

### 4. Inspect discovered tools

```powershell
python -m agent_app.main --list-tools
```

## How The Agent Works

1. The Agent reads the current user input.
2. The memory manager loads recent turns for the current session.
3. The LangChain LLM client binds all discovered tools from the tool registry.
4. The LangGraph node asks the model whether it should answer directly or call a tool.
5. If tool calls are returned, the registry executes them and converts the results into `ToolMessage`s.
6. The workflow loops back to the model until it produces a final answer or reaches the loop limit.
7. The final answer is saved into session memory for future turns.

## How To Add A New Tool

There are two low-cost extension paths.

### Option A: add a new MCP tool (recommended for business capabilities)

1. Add a new tool function in `agent_tooling/tools/` and decorate it with `@mcp_tool(...)`.
2. Ensure the underlying service already exists or reuse an existing service layer.
3. Restart the MCP server or rerun the agent.

No changes are required in:
- the LangGraph graph structure
- the Agent prompt flow
- the tool execution node

The Agent-side registry will discover the new tool automatically through MCP.

### Option B: add a new local built-in Agent tool

1. Create a new file under `agent_app/tools/builtins/`.
2. Export a `get_tools(settings)` function that returns one or more LangChain tools.
3. Restart the Agent.

Example pattern:

```python
from langchain_core.tools import StructuredTool

def get_tools(settings):
    def my_tool(input_text: str) -> dict:
        return {"success": True, "text": input_text}

    return [
        StructuredTool.from_function(
            func=my_tool,
            name="my_tool",
            description="Example local tool.",
        )
    ]
```

Again, no LangGraph graph changes are required.

## Suggested Interview Talking Points

- Why MCP was used as a stable tool provider boundary.
- Why LangChain was placed above MCP instead of replacing MCP.
- Why LangGraph is better than a simple agent loop for explicit workflow control.
- How tool registration and discovery avoid hardcoding tool names in the Agent.
- How the memory layer is isolated so the system can later evolve into persistent memory, RAG, or long-running task execution.

## Future Extension Paths

### Extend to RAG

You can add a retrieval layer without changing the current graph structure much:
- add a retriever adapter under `agent_app/tools/` or `agent_app/retrieval/`
- add retrieval as a tool or as a new graph node
- keep the LLM and memory boundaries unchanged

### Extend to Multi-Agent

You can split the current single agent into specialized roles later:
- planner agent
- tool executor agent
- reporting agent

The current MCP registry already gives you a shared tool boundary for multi-agent scenarios.

### Extend to Richer Workflows

LangGraph makes it straightforward to add:
- approval checkpoints
- retry branches
- workflow-specific nodes
- parallel branches
- task persistence and resumability

## Notes On Bailian Integration

The current LLM layer is intentionally isolated in `agent_app/llm/llm_client.py`. If Alibaba Bailian's official LangChain integration or SDK shape changes, you only need to replace this wrapper instead of rewriting the whole Agent stack.
