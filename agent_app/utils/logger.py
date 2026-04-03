from __future__ import annotations

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path


NOISY_LOGGERS = (
    'httpx',
    'httpcore',
    'openai',
    'openai._base_client',
    'asyncio',
)


def setup_logging(level: str = 'INFO', log_dir: Path | str | None = None, console_level: str = 'ERROR') -> None:
    root_logger = logging.getLogger()
    normalized_level = _resolve_level(level)
    normalized_console_level = _resolve_level(console_level)
    root_level = min(normalized_level, normalized_console_level)

    if getattr(root_logger, '_agent_app_configured', False):
        root_logger.setLevel(root_level)
        for handler in root_logger.handlers:
            if isinstance(handler, RotatingFileHandler):
                handler.setLevel(normalized_level)
            else:
                handler.setLevel(normalized_console_level)
        _quiet_noisy_loggers()
        return

    log_path = Path(log_dir or 'logs')
    log_path.mkdir(parents=True, exist_ok=True)

    formatter = logging.Formatter('%(asctime)s | %(levelname)s | %(name)s | %(message)s')

    console_handler = logging.StreamHandler()
    console_handler.setLevel(normalized_console_level)
    console_handler.setFormatter(formatter)

    file_handler = RotatingFileHandler(log_path / 'agent_app.log', maxBytes=1_000_000, backupCount=3, encoding='utf-8')
    file_handler.setLevel(normalized_level)
    file_handler.setFormatter(formatter)

    root_logger.setLevel(root_level)
    root_logger.handlers.clear()
    root_logger.addHandler(console_handler)
    root_logger.addHandler(file_handler)
    root_logger._agent_app_configured = True  # type: ignore[attr-defined]

    _quiet_noisy_loggers()


def get_logger(name: str) -> logging.Logger:
    return logging.getLogger(name)


def _resolve_level(level: str | int) -> int:
    if isinstance(level, int):
        return level
    return logging._nameToLevel.get(str(level).upper(), logging.INFO)


def _quiet_noisy_loggers() -> None:
    for logger_name in NOISY_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.CRITICAL)
