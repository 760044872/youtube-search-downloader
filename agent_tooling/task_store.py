from __future__ import annotations

from dataclasses import asdict, dataclass
from threading import Lock
from typing import Any


@dataclass
class TaskRecord:
    task_id: str
    title: str
    url: str
    save_dir: str
    format_choice: str
    state: str
    progress: str = "0%"
    detail: str = ""
    proxy_url: str = ""
    cookies_browser: str = ""

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


class TaskStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._tasks: dict[str, TaskRecord] = {}
        self._order: list[str] = []

    def create_task(
        self,
        task_id: str,
        title: str,
        url: str,
        save_dir: str,
        format_choice: str,
        proxy_url: str = "",
        cookies_browser: str = "",
    ) -> TaskRecord:
        record = TaskRecord(
            task_id=task_id,
            title=title,
            url=url,
            save_dir=save_dir,
            format_choice=format_choice,
            state="queued",
            progress="0%",
            detail="Task queued",
            proxy_url=proxy_url,
            cookies_browser=cookies_browser,
        )
        with self._lock:
            self._tasks[task_id] = record
            self._order.append(task_id)
        return record

    def update_task(
        self,
        task_id: str,
        *,
        title: str | None = None,
        state: str | None = None,
        progress: str | None = None,
        save_dir: str | None = None,
        detail: str | None = None,
    ) -> TaskRecord | None:
        with self._lock:
            record = self._tasks.get(task_id)
            if not record:
                return None
            if title is not None:
                record.title = title
            if state is not None:
                record.state = state
            if progress is not None:
                record.progress = progress
            if save_dir is not None:
                record.save_dir = save_dir
            if detail is not None:
                record.detail = detail
            return TaskRecord(**record.to_dict())

    def get_task(self, task_id: str) -> TaskRecord | None:
        with self._lock:
            record = self._tasks.get(task_id)
            if not record:
                return None
            return TaskRecord(**record.to_dict())

    def list_tasks(self, include_completed: bool = True) -> list[TaskRecord]:
        with self._lock:
            records = [TaskRecord(**self._tasks[task_id].to_dict()) for task_id in self._order if task_id in self._tasks]
        if include_completed:
            return records
        return [record for record in records if record.state != "completed"]
