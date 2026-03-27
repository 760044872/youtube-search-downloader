from __future__ import annotations

from agent_tooling.decorators import mcp_tool
from agent_tooling.runtime import get_tool_service


@mcp_tool(
    name="youtube_search",
    description="Search YouTube videos by keyword and return structured video results.",
    category="youtube",
    tags=["search", "youtube"],
    input_schema={
        "type": "object",
        "properties": {
            "query": {"type": "string", "description": "Search keyword such as 'Toyota yaris Malaysia'."},
            "entry_url": {
                "type": "string",
                "description": "Optional YouTube entry URL.",
                "default": "https://www.youtube.com/results",
            },
            "max_results": {"type": "integer", "default": 5, "minimum": 1, "maximum": 100},
            "sort_mode": {
                "type": "string",
                "enum": ["new_to_old", "old_to_new"],
                "default": "new_to_old",
            },
            "proxy_url": {"type": "string", "default": ""},
            "timeout": {"type": "integer", "default": 15, "minimum": 5, "maximum": 60},
        },
        "required": ["query"],
        "additionalProperties": False,
    },
)
def youtube_search(
    query: str,
    entry_url: str = "https://www.youtube.com/results",
    max_results: int = 5,
    sort_mode: str = "new_to_old",
    proxy_url: str = "",
    timeout: int = 15,
):
    return get_tool_service().youtube_search(
        query=query,
        entry_url=entry_url,
        max_results=max_results,
        sort_mode=sort_mode,
        proxy_url=proxy_url,
        timeout=timeout,
    )


@mcp_tool(
    name="youtube_download",
    description="Start a background YouTube download task and return its task id.",
    category="youtube",
    tags=["download", "youtube"],
    input_schema={
        "type": "object",
        "properties": {
            "url": {"type": "string"},
            "title": {"type": "string", "default": ""},
            "save_dir": {"type": "string"},
            "format_choice": {"type": "string", "enum": ["?? MP4", "??? MP3"], "default": "?? MP4"},
            "proxy_url": {"type": "string", "default": ""},
            "cookies_browser": {"type": "string", "enum": ["", "chrome", "edge", "firefox", "brave"], "default": ""},
        },
        "required": ["url", "save_dir"],
        "additionalProperties": False,
    },
)
def youtube_download(
    url: str,
    save_dir: str,
    title: str = "",
    format_choice: str = "?? MP4",
    proxy_url: str = "",
    cookies_browser: str = "",
):
    return get_tool_service().youtube_download(
        url=url,
        save_dir=save_dir,
        title=title,
        format_choice=format_choice,
        proxy_url=proxy_url,
        cookies_browser=cookies_browser,
    )


@mcp_tool(
    name="youtube_get_task",
    description="Get the latest status of a single background download task.",
    category="youtube",
    tags=["task", "youtube"],
    input_schema={
        "type": "object",
        "properties": {"task_id": {"type": "string"}},
        "required": ["task_id"],
        "additionalProperties": False,
    },
)
def youtube_get_task(task_id: str):
    return get_tool_service().youtube_get_task(task_id=task_id)


@mcp_tool(
    name="youtube_list_tasks",
    description="List known background download tasks with their current status.",
    category="youtube",
    tags=["task", "youtube"],
    input_schema={
        "type": "object",
        "properties": {"include_completed": {"type": "boolean", "default": False}},
        "additionalProperties": False,
    },
)
def youtube_list_tasks(include_completed: bool = False):
    return get_tool_service().youtube_list_tasks(include_completed=include_completed)
