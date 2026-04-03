from __future__ import annotations

from dataclasses import dataclass


@dataclass
class WorkflowSettings:
    query: str
    save_dir: str
    entry_url: str = "https://www.youtube.com/results"
    max_results: int = 10
    sort_mode: str = "new_to_old"
    proxy_url: str = ""
    cookies_browser: str = ""
    format_choice: str | None = None
    selection_count: int = 1
    selection_mode: str = "llm"
    poll_interval_seconds: float = 3.0
    poll_timeout_seconds: float = 300.0
    llm_model: str = "gpt-4.1-mini"
