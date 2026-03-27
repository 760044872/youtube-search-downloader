from __future__ import annotations

import sys
import uuid
from dataclasses import asdict
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))


from downloader import DownloadRequest, DownloadWorker  # noqa: E402
from search_service import search_by_url  # noqa: E402
from video_tools.service import VideoToolService  # noqa: E402

from .task_store import TaskStore  # noqa: E402


DEFAULT_ENTRY_URL = "https://www.youtube.com/results"
DEFAULT_MAX_RESULTS = 5
DEFAULT_TIMEOUT = 15
SUPPORTED_COOKIES_BROWSERS = {"chrome", "edge", "firefox", "brave"}
SUPPORTED_SORT_MODES = {"new_to_old", "old_to_new"}


class ToolService:
    def __init__(self, task_store: TaskStore | None = None) -> None:
        self.task_store = task_store or TaskStore()
        self.download_worker = DownloadWorker()
        self.video_tool_service = VideoToolService()

    def youtube_search(
        self,
        *,
        query: str,
        entry_url: str = DEFAULT_ENTRY_URL,
        max_results: int = DEFAULT_MAX_RESULTS,
        sort_mode: str = "new_to_old",
        proxy_url: str = "",
        timeout: int = DEFAULT_TIMEOUT,
    ) -> dict[str, Any]:
        normalized_query = (query or "").strip()
        if not normalized_query:
            raise ValueError("query is required")

        normalized_max_results = max(1, min(int(max_results or DEFAULT_MAX_RESULTS), 100))
        normalized_timeout = max(5, min(int(timeout or DEFAULT_TIMEOUT), 60))
        normalized_sort_mode = sort_mode if sort_mode in SUPPORTED_SORT_MODES else "new_to_old"

        results = search_by_url(
            entry_url=entry_url or DEFAULT_ENTRY_URL,
            query=normalized_query,
            proxy_url=(proxy_url or "").strip() or None,
            max_results=normalized_max_results,
            timeout=normalized_timeout,
        )

        reverse = normalized_sort_mode == "new_to_old"
        sorted_results = sorted(results, key=lambda item: item.sort_timestamp, reverse=reverse)
        serialized_results = [self._serialize_search_result(item, index) for index, item in enumerate(sorted_results, start=1)]

        return {
            "query": normalized_query,
            "entry_url": entry_url or DEFAULT_ENTRY_URL,
            "sort_mode": normalized_sort_mode,
            "count": len(serialized_results),
            "results": serialized_results,
        }

    def youtube_download(
        self,
        *,
        url: str,
        save_dir: str,
        format_choice: str = "视频 MP4",
        proxy_url: str = "",
        cookies_browser: str = "",
        title: str = "",
    ) -> dict[str, Any]:
        normalized_url = (url or "").strip()
        normalized_save_dir = (save_dir or "").strip()
        if not normalized_url:
            raise ValueError("url is required")
        if not normalized_save_dir:
            raise ValueError("save_dir is required")

        normalized_format = format_choice if format_choice in {"视频 MP4", "仅音频 MP3"} else "视频 MP4"
        normalized_cookies_browser = self._normalize_cookies_browser(cookies_browser)
        normalized_title = (title or "").strip() or normalized_url
        task_id = uuid.uuid4().hex

        record = self.task_store.create_task(
            task_id=task_id,
            title=normalized_title,
            url=normalized_url,
            save_dir=normalized_save_dir,
            format_choice=normalized_format,
            proxy_url=(proxy_url or "").strip(),
            cookies_browser=normalized_cookies_browser,
        )

        request = DownloadRequest(
            task_id=task_id,
            title=normalized_title,
            url=normalized_url,
            save_dir=normalized_save_dir,
            format_choice=normalized_format,
            proxy_url=(proxy_url or "").strip(),
            cookies_browser=normalized_cookies_browser,
        )
        self.download_worker.start_download(request, self._download_callback)

        payload = record.to_dict()
        payload["message"] = "Download task started"
        return payload

    def youtube_get_task(self, *, task_id: str) -> dict[str, Any]:
        normalized_task_id = (task_id or "").strip()
        if not normalized_task_id:
            raise ValueError("task_id is required")

        record = self.task_store.get_task(normalized_task_id)
        if not record:
            raise ValueError(f"task_id not found: {normalized_task_id}")
        return record.to_dict()

    def youtube_list_tasks(self, *, include_completed: bool = False) -> dict[str, Any]:
        tasks = self.task_store.list_tasks(include_completed=bool(include_completed))
        return {
            "count": len(tasks),
            "tasks": [record.to_dict() for record in tasks],
        }

    def clip_video(
        self,
        *,
        input_path: str,
        output_path: str,
        start_time: str | int | float,
        end_time: str | int | float | None = None,
        duration: str | int | float | None = None,
    ) -> dict[str, Any]:
        return self.video_tool_service.clip_video(
            input_path=input_path,
            output_path=output_path,
            start_time=start_time,
            end_time=end_time,
            duration=duration,
        )

    def blur_video_region(
        self,
        *,
        input_path: str,
        output_path: str,
        x: int,
        y: int,
        width: int,
        height: int,
        start_time: str | int | float | None = None,
        end_time: str | int | float | None = None,
        blur_strength: int | float | None = None,
    ) -> dict[str, Any]:
        return self.video_tool_service.blur_video_region(
            input_path=input_path,
            output_path=output_path,
            x=x,
            y=y,
            width=width,
            height=height,
            start_time=start_time,
            end_time=end_time,
            blur_strength=blur_strength,
        )

    def get_video_metadata(self, *, input_path: str) -> dict[str, Any]:
        return self.video_tool_service.get_video_metadata(input_path=input_path)

    def _download_callback(
        self,
        task_id: str,
        title: str,
        state: str,
        progress: str,
        save_dir: str,
        detail: str,
    ) -> None:
        normalized_state = self._normalize_task_state(state, progress, detail)
        self.task_store.update_task(
            task_id,
            title=title,
            state=normalized_state,
            progress=progress or "0%",
            save_dir=save_dir,
            detail=detail or "",
        )

    def _normalize_task_state(self, raw_state: str, progress: str, detail: str) -> str:
        state_text = (raw_state or "").lower()
        detail_text = (detail or "").lower()

        if "fail" in state_text or "error" in state_text or "失败" in raw_state or "error" in detail_text:
            return "failed"
        if progress == "100%" and not detail:
            return "completed"
        if "完成" in raw_state:
            return "completed"
        if "处理" in raw_state:
            return "processing"
        if "下载" in raw_state or progress:
            return "downloading"
        if "准备" in raw_state:
            return "preparing"
        return state_text or "running"

    def _normalize_cookies_browser(self, value: str) -> str:
        normalized = (value or "").strip().lower()
        if normalized in {"", "none", "不使用"}:
            return ""
        if normalized not in SUPPORTED_COOKIES_BROWSERS:
            raise ValueError(f"Unsupported cookies_browser: {value}")
        return normalized

    def _serialize_search_result(self, item: Any, index: int) -> dict[str, Any]:
        payload = asdict(item)
        payload["rank"] = index
        return payload
