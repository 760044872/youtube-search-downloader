from __future__ import annotations

import asyncio
import os
from pathlib import Path
from typing import Any

from langchain_core.prompts import ChatPromptTemplate
from langchain_openai import ChatOpenAI
from pydantic import BaseModel, Field

from .client import MCPToolbox
from .state import WorkflowState


class SelectionDecision(BaseModel):
    selected_ranks: list[int] = Field(default_factory=list, description="1-based ranks to download.")
    rationale: str = Field(default="", description="Why these results were selected.")


class WorkflowNodes:
    def __init__(self, toolbox: MCPToolbox) -> None:
        self.toolbox = toolbox
        self._selection_prompt = ChatPromptTemplate.from_messages(
            [
                (
                    "system",
                    "You are helping choose YouTube videos for a download workflow. "
                    "Pick the most relevant results for the user's request. "
                    "Return only the selected 1-based ranks and a short rationale.",
                ),
                (
                    "human",
                    "User query: {query}\n"
                    "Need to select up to {selection_count} result(s).\n\n"
                    "Search results:\n{results_text}",
                ),
            ]
        )

    async def search(self, state: WorkflowState) -> dict[str, Any]:
        payload = await self.toolbox.call(
            "youtube_search",
            query=state["query"],
            entry_url=state["entry_url"],
            max_results=state["max_results"],
            sort_mode=state["sort_mode"],
            proxy_url=state["proxy_url"],
        )
        results = payload.get("results", []) if isinstance(payload, dict) else []
        return {
            "search_payload": payload,
            "search_results": results,
            "errors": list(state.get("errors", [])) if payload.get("success", True) else list(state.get("errors", [])) + [payload],
        }

    async def select(self, state: WorkflowState) -> dict[str, Any]:
        results = list(state.get("search_results", []))
        selection_count = max(1, int(state.get("selection_count", 1)))
        selection_mode = state.get("selection_mode", "llm")

        if not results:
            return {"selected_results": [], "pending_results": []}

        selected_results = await self._select_results(results, state["query"], selection_count, selection_mode, state)
        return {
            "selected_results": selected_results,
            "pending_results": list(selected_results),
        }

    async def submit_download(self, state: WorkflowState) -> dict[str, Any]:
        pending = list(state.get("pending_results", []))
        if not pending:
            return {"active_result": None, "active_task": None, "active_before_files": []}

        active_result = pending.pop(0)
        before_files = self._snapshot_files(state["save_dir"])

        arguments: dict[str, Any] = {
            "url": active_result["url"],
            "title": active_result.get("title", ""),
            "save_dir": state["save_dir"],
            "proxy_url": state.get("proxy_url", ""),
            "cookies_browser": state.get("cookies_browser", ""),
        }
        if state.get("format_choice"):
            arguments["format_choice"] = state["format_choice"]

        task_payload = await self.toolbox.call("youtube_download", **arguments)
        return {
            "pending_results": pending,
            "active_result": active_result,
            "active_task": task_payload,
            "active_before_files": before_files,
        }

    async def poll_download(self, state: WorkflowState) -> dict[str, Any]:
        active_task = state.get("active_task")
        active_result = state.get("active_result")
        if not active_task or not active_result:
            return {"latest_completed_item": None}

        task_id = active_task["task_id"]
        poll_interval = float(state.get("poll_interval_seconds", 3.0))
        timeout_seconds = float(state.get("poll_timeout_seconds", 300.0))
        elapsed = 0.0
        latest_record = active_task

        while elapsed <= timeout_seconds:
            latest_record = await self.toolbox.call("youtube_get_task", task_id=task_id)
            task_state = str(latest_record.get("state", "")).lower()
            if task_state in {"completed", "failed"}:
                break
            await asyncio.sleep(poll_interval)
            elapsed += poll_interval

        completed_items = list(state.get("completed_items", []))
        failed_items = list(state.get("failed_items", []))
        errors = list(state.get("errors", []))
        latest_completed_item: dict[str, Any] | None = None

        task_state = str(latest_record.get("state", "")).lower()
        if task_state == "completed":
            output_path = self._resolve_output_path(
                save_dir=state["save_dir"],
                before_files=state.get("active_before_files", []),
                title=active_result.get("title", ""),
            )
            latest_completed_item = {
                "result": active_result,
                "task": latest_record,
                "output_path": output_path,
            }
            completed_items.append(latest_completed_item)
        else:
            failed_payload = {
                "result": active_result,
                "task": latest_record,
                "reason": "Download timed out." if task_state != "failed" and elapsed > timeout_seconds else "",
            }
            failed_items.append(failed_payload)
            if failed_payload["reason"]:
                errors.append({"stage": "poll", "error": failed_payload["reason"], "task_id": task_id})

        return {
            "active_result": None,
            "active_task": None,
            "active_before_files": [],
            "completed_items": completed_items,
            "failed_items": failed_items,
            "errors": errors,
            "latest_completed_item": latest_completed_item,
        }

    async def finalize(self, state: WorkflowState) -> dict[str, Any]:
        final_report = {
            "query": state.get("query", ""),
            "searched_count": len(state.get("search_results", [])),
            "selected_count": len(state.get("selected_results", [])),
            "completed_count": len(state.get("completed_items", [])),
            "failed_count": len(state.get("failed_items", [])),
            "completed_items": state.get("completed_items", []),
            "failed_items": state.get("failed_items", []),
            "errors": state.get("errors", []),
        }
        return {"final_report": final_report}

    async def _select_results(
        self,
        results: list[dict[str, Any]],
        query: str,
        selection_count: int,
        selection_mode: str,
        state: WorkflowState,
    ) -> list[dict[str, Any]]:
        if selection_mode != "llm":
            return results[:selection_count]

        api_key = os.environ.get("OPENAI_API_KEY", "").strip()
        if not api_key:
            return results[:selection_count]

        llm = ChatOpenAI(model=state.get("llm_model", "gpt-4.1-mini"), temperature=0)
        structured_llm = llm.with_structured_output(SelectionDecision)
        results_text = "\n".join(
            f"{index}. {item.get('title', '')} | {item.get('author', '')} | {item.get('duration', '')} | {item.get('published_time', '')}"
            for index, item in enumerate(results[:10], start=1)
        )
        try:
            decision = await (self._selection_prompt | structured_llm).ainvoke(
                {"query": query, "selection_count": selection_count, "results_text": results_text}
            )
        except Exception:
            return results[:selection_count]

        selected_ranks = []
        for rank in decision.selected_ranks:
            if isinstance(rank, int) and 1 <= rank <= len(results):
                selected_ranks.append(rank)
        deduped_ranks = list(dict.fromkeys(selected_ranks))
        if not deduped_ranks:
            return results[:selection_count]
        return [results[rank - 1] for rank in deduped_ranks[:selection_count]]

    def _snapshot_files(self, save_dir: str) -> list[str]:
        path = Path(save_dir)
        if not path.exists():
            return []
        return sorted(str(item.resolve()) for item in path.iterdir() if item.is_file())

    def _resolve_output_path(self, save_dir: str, before_files: list[str], title: str) -> str | None:
        directory = Path(save_dir)
        if not directory.exists():
            return None

        before = set(before_files)
        after_files = [
            item.resolve()
            for item in directory.iterdir()
            if item.is_file() and item.suffix.lower() != ".part"
        ]
        new_files = [item for item in after_files if str(item) not in before]
        if len(new_files) == 1:
            return str(new_files[0])
        if new_files:
            newest = max(new_files, key=lambda item: item.stat().st_mtime)
            return str(newest)

        normalized_title = "".join(character.lower() for character in title if character.isalnum())
        title_matches = []
        for item in after_files:
            normalized_name = "".join(character.lower() for character in item.stem if character.isalnum())
            if normalized_title and normalized_title[:24] and normalized_title[:24] in normalized_name:
                title_matches.append(item)
        if title_matches:
            newest = max(title_matches, key=lambda item: item.stat().st_mtime)
            return str(newest)

        if after_files:
            newest = max(after_files, key=lambda item: item.stat().st_mtime)
            return str(newest)
        return None
