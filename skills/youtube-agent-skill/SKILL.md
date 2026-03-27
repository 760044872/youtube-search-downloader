# YouTube Search And Download Skill

## Purpose

Use the local MCP tools from this repository to search YouTube videos, present clean result options, start downloads, and track download progress.

## Available Tools

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`

## When To Use This Skill

Use this skill when the user wants to:

- search YouTube videos by keyword
- compare several results before choosing one
- download a chosen YouTube video or MP3
- check background download status

## Workflow

1. For any search request, call `youtube_search` first.
2. Return a concise numbered list of the top matches before downloading.
3. Only call `youtube_download` when the user explicitly confirms which result to download, or clearly requests the top result(s).
4. If the user wants progress, call `youtube_get_task` for a known task id.
5. If the user wants a summary of all current tasks, call `youtube_list_tasks`.

## Recommended Defaults

- `entry_url`: `https://www.youtube.com/results`
- `max_results`: `5` unless the user asks for more
- `sort_mode`: `new_to_old`
- `format_choice`: `视频 MP4`
- `proxy_url`: empty unless the user provides a proxy
- `cookies_browser`: empty unless the user specifically needs browser cookies

## Output Style

- For search results, show rank, title, duration, channel, and URL.
- For downloads, report the returned `task_id` and the initial task state.
- For task status, summarize the current `state`, `progress`, and `detail`.

## Failure Handling

- If `youtube_search` returns no results, tell the user and suggest refining the keyword.
- If `youtube_download` returns an authentication-related failure, suggest trying a supported `cookies_browser` value such as `chrome` or `edge`.
- If a tool returns a network or proxy error, surface it directly instead of inventing fallback results.
