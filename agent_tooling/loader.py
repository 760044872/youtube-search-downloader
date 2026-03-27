from __future__ import annotations

import importlib
import pkgutil
from types import ModuleType

from .registry import tool_registry


_LOADED = False


def load_tool_modules(force_reload: bool = False) -> list[ModuleType]:
    global _LOADED
    import agent_tooling.tools as tools_package

    if force_reload:
        tool_registry.clear()

    modules: list[ModuleType] = []
    for module_info in pkgutil.iter_modules(tools_package.__path__):
        if module_info.name.startswith('_'):
            continue
        module_name = f"{tools_package.__name__}.{module_info.name}"
        module = importlib.import_module(module_name)
        if force_reload:
            module = importlib.reload(module)
        modules.append(module)

    _LOADED = True
    return modules


def ensure_tool_modules_loaded() -> None:
    if not _LOADED:
        load_tool_modules()
