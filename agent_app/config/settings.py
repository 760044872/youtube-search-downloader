from __future__ import annotations

import os
import sys
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

try:
    from dotenv import load_dotenv
except ImportError:  # pragma: no cover - graceful fallback before dependencies are installed
    def load_dotenv(*_args, **_kwargs):
        return False


PROJECT_ROOT = Path(__file__).resolve().parents[2]
load_dotenv(PROJECT_ROOT / '.env')


@dataclass(frozen=True)
class Settings:
    project_root: Path
    system_prompt_file: Path
    llm_provider: str
    bailian_api_key: str
    bailian_base_url: str
    bailian_model: str
    llm_temperature: float
    llm_trust_env: bool
    llm_proxy_url: str
    mcp_server_name: str
    mcp_server_python: str
    mcp_server_module: str
    mcp_server_cwd: Path
    youtube_proxy_url: str
    youtube_cookies_browser: str
    memory_dir: Path
    memory_window: int
    max_agent_loops: int
    log_level: str
    console_log_level: str
    log_dir: Path
    enable_default_middlewares: bool
    middleware_factory_paths: tuple[str, ...]

    def to_safe_dict(self) -> dict[str, str | int | float | bool | list[str]]:
        return {
            'project_root': str(self.project_root),
            'system_prompt_file': str(self.system_prompt_file),
            'llm_provider': self.llm_provider,
            'bailian_base_url': self.bailian_base_url,
            'bailian_model': self.bailian_model,
            'llm_temperature': self.llm_temperature,
            'llm_trust_env': self.llm_trust_env,
            'llm_proxy_url': self.llm_proxy_url,
            'mcp_server_name': self.mcp_server_name,
            'mcp_server_python': self.mcp_server_python,
            'mcp_server_module': self.mcp_server_module,
            'mcp_server_cwd': str(self.mcp_server_cwd),
            'youtube_proxy_url': self.youtube_proxy_url,
            'youtube_cookies_browser': self.youtube_cookies_browser,
            'memory_dir': str(self.memory_dir),
            'memory_window': self.memory_window,
            'max_agent_loops': self.max_agent_loops,
            'log_level': self.log_level,
            'console_log_level': self.console_log_level,
            'log_dir': str(self.log_dir),
            'enable_default_middlewares': self.enable_default_middlewares,
            'middleware_factory_paths': list(self.middleware_factory_paths),
        }


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    project_root = PROJECT_ROOT
    memory_dir = _resolve_path(os.getenv('MEMORY_DIR', '.agent_memory'), project_root)
    log_dir = _resolve_path(os.getenv('LOG_DIR', 'logs'), project_root)
    mcp_server_cwd = _resolve_path(os.getenv('MCP_SERVER_CWD', str(project_root)), project_root)
    system_prompt_file = _resolve_path(
        os.getenv('SYSTEM_PROMPT_FILE', 'agent_app/prompt_templates/system_prompt.txt'),
        project_root,
    )

    return Settings(
        project_root=project_root,
        system_prompt_file=system_prompt_file,
        llm_provider=os.getenv('LLM_PROVIDER', 'bailian_compatible').strip() or 'bailian_compatible',
        bailian_api_key=os.getenv('BAILIAN_API_KEY', '').strip(),
        bailian_base_url=os.getenv('BAILIAN_BASE_URL', 'https://dashscope.aliyuncs.com/compatible-mode/v1').strip(),
        bailian_model=os.getenv('BAILIAN_MODEL', 'qwen-plus').strip() or 'qwen-plus',
        llm_temperature=float(os.getenv('LLM_TEMPERATURE', '0')),
        llm_trust_env=_parse_bool_env(os.getenv('LLM_TRUST_ENV'), default=False),
        llm_proxy_url=os.getenv('LLM_PROXY_URL', '').strip(),
        mcp_server_name=os.getenv('MCP_SERVER_NAME', 'youtube_search_downloader').strip() or 'youtube_search_downloader',
        mcp_server_python=os.getenv('MCP_SERVER_PYTHON', sys.executable).strip() or sys.executable,
        mcp_server_module=os.getenv('MCP_SERVER_MODULE', 'agent_tooling.server').strip() or 'agent_tooling.server',
        mcp_server_cwd=mcp_server_cwd,
        youtube_proxy_url=os.getenv('YOUTUBE_PROXY_URL', '').strip(),
        youtube_cookies_browser=os.getenv('YOUTUBE_COOKIES_BROWSER', '').strip().lower(),
        memory_dir=memory_dir,
        memory_window=max(1, int(os.getenv('MEMORY_WINDOW', '12'))),
        max_agent_loops=max(1, int(os.getenv('MAX_AGENT_LOOPS', '6'))),
        log_level=os.getenv('LOG_LEVEL', 'INFO').strip().upper() or 'INFO',
        console_log_level=os.getenv('CONSOLE_LOG_LEVEL', 'ERROR').strip().upper() or 'ERROR',
        log_dir=log_dir,
        enable_default_middlewares=_parse_bool_env(os.getenv('ENABLE_DEFAULT_MIDDLEWARES'), default=True),
        middleware_factory_paths=_parse_csv_env(os.getenv('AGENT_MIDDLEWARE_FACTORIES')),
    )



def _resolve_path(raw: str, base: Path) -> Path:
    value = (raw or '').strip()
    candidate = Path(value) if value else base
    if not candidate.is_absolute():
        candidate = (base / candidate).resolve()
    return candidate



def _parse_bool_env(raw: str | None, *, default: bool) -> bool:
    value = (raw or '').strip().lower()
    if not value:
        return default
    if value in {'1', 'true', 'yes', 'on'}:
        return True
    if value in {'0', 'false', 'no', 'off'}:
        return False
    return default



def _parse_csv_env(raw: str | None) -> tuple[str, ...]:
    if not raw:
        return ()
    return tuple(item.strip() for item in raw.split(',') if item.strip())
