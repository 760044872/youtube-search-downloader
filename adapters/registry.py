from .base import SiteAdapter
from .youtube import YouTubeAdapter


_ADAPTERS: dict[str, SiteAdapter] = {
    YouTubeAdapter.key: YouTubeAdapter(),
}


def get_adapter(key: str) -> SiteAdapter:
    if key not in _ADAPTERS:
        raise KeyError(f"Unknown adapter: {key}")
    return _ADAPTERS[key]


def get_adapter_choices() -> list[str]:
    return [adapter.display_name for adapter in _ADAPTERS.values()]


def get_adapter_by_display_name(display_name: str) -> SiteAdapter:
    for adapter in _ADAPTERS.values():
        if adapter.display_name == display_name:
            return adapter
    raise KeyError(f"Unknown adapter display name: {display_name}")

