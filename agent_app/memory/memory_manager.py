from __future__ import annotations

import json
import logging
from pathlib import Path

from langchain_core.messages import AIMessage, BaseMessage, HumanMessage, messages_from_dict, messages_to_dict


class MemoryManager:
    def __init__(self, base_dir: Path | str, window_size: int = 12, logger: logging.Logger | None = None) -> None:
        self.base_dir = Path(base_dir)
        self.window_size = max(1, int(window_size))
        self.logger = logger or logging.getLogger(__name__)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def load_messages(self, session_id: str) -> list[BaseMessage]:
        path = self._get_session_path(session_id)
        if not path.exists():
            return []
        try:
            payload = json.loads(path.read_text(encoding='utf-8'))
            messages = messages_from_dict(payload.get('messages', []))
            return [message for message in messages if isinstance(message, (HumanMessage, AIMessage))]
        except Exception:
            self.logger.exception('Failed to load memory from %s', path)
            return []

    def save_messages(self, session_id: str, messages: list[BaseMessage]) -> Path:
        filtered = [message for message in messages if isinstance(message, (HumanMessage, AIMessage))]
        trimmed = filtered[-(self.window_size * 2):]
        payload = {
            'session_id': session_id,
            'messages': messages_to_dict(trimmed),
        }
        path = self._get_session_path(session_id)
        path.write_text(json.dumps(payload, ensure_ascii=False, indent=2), encoding='utf-8')
        return path

    def list_sessions(self) -> list[str]:
        return sorted(path.stem for path in self.base_dir.glob('*.json'))

    def _get_session_path(self, session_id: str) -> Path:
        safe_name = ''.join(ch if ch.isalnum() or ch in {'-', '_'} else '_' for ch in session_id)
        return self.base_dir / f'{safe_name}.json'
