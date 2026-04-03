from __future__ import annotations

import asyncio
from typing import Any

from agent_tooling.decorators import mcp_tool
from langgraph_agent.config import WorkflowSettings


def _run_async(coro):
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(coro)
    raise RuntimeError("run_video_workflow cannot be executed from an active event loop.")


@mcp_tool(
    name="run_video_workflow",
    description=(
        "Run the full YouTube workflow: search videos, select the best candidates, "
        "start downloads, poll progress, and return a structured final report."
    ),
    category="workflow",
    tags=["workflow", "youtube", "langgraph"],
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search keyword such as 'Toyota yaris Malaysia'."},
            "save_dir": {"type": "string", "description": "Directory used by youtube_download."},
            "entry_url": {"type": "string", "default": "https://www.youtube.com/results"},
            "max_results": {"type": "integer", "default": 10, "minimum": 1, "maximum": 100},
            "sort_mode": {"type": "string", "enum": ["new_to_old", "old_to_new"], "default": "new_to_old"},
            "proxy_url": {"type": "string", "default": ""},
            "cookies_browser": {
                "type": "string",
                "enum": ["", "chrome", "edge", "firefox", "brave"],
                "default": "",
            },
            "format_choice": {"type": "string"},
            "selection_count": {"type": "integer", "default": 1, "minimum": 1, "maximum": 20},
            "selection_mode": {"type": "string", "enum": ["llm", "first_n"], "default": "llm"},
            "poll_interval_seconds": {"type": "number", "default": 3.0, "minimum": 0.5, "maximum": 30.0},
            "poll_timeout_seconds": {"type": "number", "default": 300.0, "minimum": 10.0, "maximum": 3600.0},
            "llm_model": {"type": "string", "default": "gpt-4.1-mini"},
        },
        "required": ["query", "save_dir"],
        "additionalProperties": False,
    },
)
def run_video_workflow(
    query: str,
    save_dir: str,
    entry_url: str = "https://www.youtube.com/results",
    max_results: int = 10,
    sort_mode: str = "new_to_old",
    proxy_url: str = "",
    cookies_browser: str = "",
    format_choice: str | None = None,
    selection_count: int = 1,
    selection_mode: str = "llm",
    poll_interval_seconds: float = 3.0,
    poll_timeout_seconds: float = 300.0,
    llm_model: str = "gpt-4.1-mini",
) -> dict[str, Any]:
    from langgraph_agent.graph import run_workflow

    settings = WorkflowSettings(
        query=query,
        save_dir=save_dir,
        entry_url=entry_url,
        max_results=max_results,
        sort_mode=sort_mode,
        proxy_url=proxy_url,
        cookies_browser=cookies_browser,
        format_choice=format_choice,
        selection_count=selection_count,
        selection_mode=selection_mode,
        poll_interval_seconds=poll_interval_seconds,
        poll_timeout_seconds=poll_timeout_seconds,
        llm_model=llm_model,
    )
    return _run_async(run_workflow(settings))
