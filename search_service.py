from urllib.parse import urlparse

from adapters import SearchResult, SiteAdapterError
from adapters.youtube import YouTubeAdapter


def search_by_url(
    entry_url: str,
    query: str,
    proxy_url: str | None,
    max_results: int,
    timeout: int = 15,
) -> list[SearchResult]:
    adapter = _resolve_adapter_from_url(entry_url)
    return adapter.search(
        query=query,
        entry_url=entry_url,
        proxy_url=proxy_url,
        max_results=max_results,
        timeout=timeout,
    )


def _resolve_adapter_from_url(entry_url: str):
    normalized = (entry_url or "").strip()
    if not normalized:
        raise SiteAdapterError("请输入站点入口 URL。")

    if "://" not in normalized:
        normalized = f"https://{normalized}"

    host = urlparse(normalized).netloc.lower()
    if "youtube.com" in host or "youtu.be" in host:
        return YouTubeAdapter()

    raise SiteAdapterError(
        "当前自动识别只支持 YouTube 网址。请填写 YouTube 首页或搜索结果入口，例如 https://www.youtube.com/results 。"
    )
