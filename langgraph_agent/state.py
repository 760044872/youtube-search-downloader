from __future__ import annotations

from typing import TypedDict

from .config import WorkflowSettings


class WorkflowState(TypedDict, total=False):
    query: str
    save_dir: str
    entry_url: str
    max_results: int
    sort_mode: str
    proxy_url: str
    cookies_browser: str
    format_choice: str | None
    selection_count: int
    selection_mode: str
    poll_interval_seconds: float
    poll_timeout_seconds: float
    llm_model: str
    search_payload: dict[str, object]
    search_results: list[dict[str, object]]
    selected_results: list[dict[str, object]]
    pending_results: list[dict[str, object]]
    active_result: dict[str, object] | None
    active_task: dict[str, object] | None
    active_before_files: list[str]
    latest_completed_item: dict[str, object] | None
    completed_items: list[dict[str, object]]
    failed_items: list[dict[str, object]]
    errors: list[dict[str, object]]
    final_report: dict[str, object]


def build_initial_state(settings: WorkflowSettings) -> WorkflowState:
    return {
        "query": settings.query,
        "save_dir": settings.save_dir,
        "entry_url": settings.entry_url,
        "max_results": settings.max_results,
        "sort_mode": settings.sort_mode,
        "proxy_url": settings.proxy_url,
        "cookies_browser": settings.cookies_browser,
        "format_choice": settings.format_choice,
        "selection_count": settings.selection_count,
        "selection_mode": settings.selection_mode,
        "poll_interval_seconds": settings.poll_interval_seconds,
        "poll_timeout_seconds": settings.poll_timeout_seconds,
        "llm_model": settings.llm_model,
        "search_payload": {},
        "search_results": [],
        "selected_results": [],
        "pending_results": [],
        "active_result": None,
        "active_task": None,
        "active_before_files": [],
        "latest_completed_item": None,
        "completed_items": [],
        "failed_items": [],
        "errors": [],
        "final_report": {},
    }
