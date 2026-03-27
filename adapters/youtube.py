from __future__ import annotations

import json
import re
from datetime import datetime
from typing import Any
from urllib.parse import urlencode, urlparse

import requests
from requests.exceptions import ConnectionError, ProxyError, RequestException, SSLError, Timeout

from .base import SearchResult, SiteAdapter, SiteAdapterError


YOUTUBE_SEARCH_URL = "https://www.youtube.com/results"
YOUTUBEI_SEARCH_URL = "https://www.youtube.com/youtubei/v1/search"
USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36"
)


class YouTubeAdapter(SiteAdapter):
    key = "youtube"
    display_name = "YouTube"
    default_entry_url = "https://www.youtube.com/results"
    description = "通过 YouTube 搜索结果页和 continuation 接口抓取公开视频信息。"

    def search(
        self,
        query: str,
        entry_url: str | None = None,
        proxy_url: str | None = None,
        max_results: int = 100,
        timeout: int = 15,
    ) -> list[SearchResult]:
        query = query.strip()
        if not query:
            raise SiteAdapterError("请输入搜索关键词。")

        search_url = self._build_search_url(entry_url or self.default_entry_url, query)
        session = requests.Session()
        session.trust_env = False
        proxies = {"http": proxy_url, "https": proxy_url} if proxy_url else None

        try:
            response = session.get(
                search_url,
                headers={"User-Agent": USER_AGENT, "Accept-Language": "en-US,en;q=0.9"},
                proxies=proxies,
                timeout=timeout,
            )
            response.raise_for_status()
        except ProxyError as exc:
            raise SiteAdapterError("代理连接失败。请检查代理地址是否正确，或先留空代理后重试。") from exc
        except SSLError as exc:
            raise SiteAdapterError("SSL 握手失败。通常是代理配置错误、代理不支持 HTTPS，或当前网络拦截了 YouTube。") from exc
        except Timeout as exc:
            raise SiteAdapterError("请求超时。请检查网络连通性，或确认代理可正常访问 YouTube。") from exc
        except ConnectionError as exc:
            raise SiteAdapterError("无法连接到 YouTube。请确认当前网络或代理可以访问 YouTube。") from exc
        except RequestException as exc:
            raise SiteAdapterError(f"请求 YouTube 失败: {exc}") from exc

        html = response.text
        data = self._extract_initial_data(html)
        api_key = self._extract_api_key(html)
        client_version = self._extract_client_version(html)

        results = self._parse_search_results(data)
        continuation_token = self._find_continuation_token(data)

        if api_key and client_version and continuation_token and len(results) < max_results:
            self._fetch_more_results(
                session=session,
                results=results,
                api_key=api_key,
                client_version=client_version,
                continuation_token=continuation_token,
                proxies=proxies,
                timeout=timeout,
                max_results=max_results,
            )

        deduped = self._dedupe(results)
        if not deduped:
            raise SiteAdapterError("未解析到公开视频结果，可能是页面结构变化，或搜索结果被限制。")
        return deduped[:max_results]

    def _build_search_url(self, entry_url: str, query: str) -> str:
        normalized = (entry_url or "").strip()
        if "://" not in normalized:
            normalized = f"https://{normalized}"

        parsed = urlparse(normalized)
        base = f"{parsed.scheme or 'https'}://{parsed.netloc or 'www.youtube.com'}"

        # Force all searches onto the canonical YouTube search endpoint so an
        # accidental homepage/watch/channel URL cannot return recommended feeds.
        return f"{base}/results?{urlencode({'search_query': query})}"

    def _fetch_more_results(
        self,
        session: requests.Session,
        results: list[SearchResult],
        api_key: str,
        client_version: str,
        continuation_token: str,
        proxies: dict[str, str] | None,
        timeout: int,
        max_results: int,
    ) -> None:
        token = continuation_token
        headers = {
            "User-Agent": USER_AGENT,
            "Accept-Language": "en-US,en;q=0.9",
            "Content-Type": "application/json",
            "Origin": "https://www.youtube.com",
            "Referer": "https://www.youtube.com/",
            "X-YouTube-Client-Name": "1",
            "X-YouTube-Client-Version": client_version,
        }

        while token and len(self._dedupe(results)) < max_results:
            payload = {
                "context": {
                    "client": {
                        "clientName": "WEB",
                        "clientVersion": client_version,
                        "hl": "en",
                        "gl": "US",
                    }
                },
                "continuation": token,
            }
            try:
                response = session.post(
                    YOUTUBEI_SEARCH_URL,
                    params={"key": api_key},
                    headers=headers,
                    proxies=proxies,
                    timeout=timeout,
                    json=payload,
                )
                response.raise_for_status()
            except RequestException:
                break

            data = response.json()
            items = self._extract_continuation_items(data)
            if not items:
                break

            token = self._find_continuation_token(items)
            for renderer in self._collect_video_renderers(items):
                parsed = self._parse_video_renderer(renderer)
                if parsed:
                    results.append(parsed)

    def _extract_initial_data(self, html: str) -> dict[str, Any]:
        patterns = [
            r"var ytInitialData = (\{.*?\});",
            r"window\[['\"]ytInitialData['\"]\] = (\{.*?\});",
        ]
        for pattern in patterns:
            match = re.search(pattern, html, re.DOTALL)
            if match:
                return json.loads(match.group(1))
        raise SiteAdapterError("未找到 YouTube 页面中的初始数据，可能返回的不是正常搜索页。")

    def _extract_api_key(self, html: str) -> str:
        match = re.search(r'"INNERTUBE_API_KEY":"([^"]+)"', html)
        return match.group(1) if match else ""

    def _extract_client_version(self, html: str) -> str:
        match = re.search(r'"INNERTUBE_CLIENT_VERSION":"([^"]+)"', html)
        return match.group(1) if match else ""

    def _parse_search_results(self, data: dict[str, Any]) -> list[SearchResult]:
        results: list[SearchResult] = []
        search_root = self._extract_search_contents(data)
        for renderer in self._collect_video_renderers(search_root):
            parsed = self._parse_video_renderer(renderer)
            if parsed:
                results.append(parsed)
        return results

    def _extract_search_contents(self, data: dict[str, Any]) -> Any:
        primary_contents = (
            data.get("contents", {})
            .get("twoColumnSearchResultsRenderer", {})
            .get("primaryContents", {})
            .get("sectionListRenderer", {})
            .get("contents", [])
        )
        if primary_contents:
            return primary_contents
        return data

    def _extract_continuation_items(self, data: dict[str, Any]) -> list[dict[str, Any]]:
        commands = data.get("onResponseReceivedCommands", [])
        for command in commands:
            items = command.get("appendContinuationItemsAction", {}).get("continuationItems", [])
            if items:
                return items
            items = command.get("reloadContinuationItemsCommand", {}).get("continuationItems", [])
            if items:
                return items

        actions = data.get("onResponseReceivedActions", [])
        for action in actions:
            items = action.get("appendContinuationItemsAction", {}).get("continuationItems", [])
            if items:
                return items
            items = action.get("reloadContinuationItemsCommand", {}).get("continuationItems", [])
            if items:
                return items
        return []

    def _collect_video_renderers(self, node: Any) -> list[dict[str, Any]]:
        renderers: list[dict[str, Any]] = []
        if isinstance(node, dict):
            video_renderer = node.get("videoRenderer")
            if isinstance(video_renderer, dict):
                renderers.append(video_renderer)
            for value in node.values():
                renderers.extend(self._collect_video_renderers(value))
        elif isinstance(node, list):
            for item in node:
                renderers.extend(self._collect_video_renderers(item))
        return renderers

    def _find_continuation_token(self, node: Any) -> str:
        if isinstance(node, dict):
            continuation = node.get("continuationItemRenderer", {})
            if isinstance(continuation, dict):
                endpoint = continuation.get("continuationEndpoint", {})
                command = endpoint.get("continuationCommand", {})
                token = command.get("token")
                if token:
                    return token

            continuation_endpoint = node.get("continuationEndpoint", {})
            if isinstance(continuation_endpoint, dict):
                command = continuation_endpoint.get("continuationCommand", {})
                token = command.get("token")
                if token:
                    return token

            for value in node.values():
                token = self._find_continuation_token(value)
                if token:
                    return token
        elif isinstance(node, list):
            for item in node:
                token = self._find_continuation_token(item)
                if token:
                    return token
        return ""

    def _dedupe(self, results: list[SearchResult]) -> list[SearchResult]:
        unique: list[SearchResult] = []
        seen: set[str] = set()
        for item in results:
            if item.item_id in seen:
                continue
            seen.add(item.item_id)
            unique.append(item)
        return unique

    def _parse_video_renderer(self, renderer: dict[str, Any]) -> SearchResult | None:
        video_id = renderer.get("videoId")
        if not video_id:
            return None

        title = self._extract_text(renderer.get("title"))
        author = self._extract_text(renderer.get("ownerText"))
        published_time = self._extract_text(renderer.get("publishedTimeText"))
        duration = self._extract_text(renderer.get("lengthText"))
        summary = self._extract_summary(renderer.get("detailedMetadataSnippets", []))
        if not summary:
            summary = self._extract_text(renderer.get("descriptionSnippet"))

        thumbnails = renderer.get("thumbnail", {}).get("thumbnails", [])
        thumbnail_url = thumbnails[-1]["url"] if thumbnails else ""

        return SearchResult(
            item_id=video_id,
            title=title or "(无标题)",
            url=f"https://www.youtube.com/watch?v={video_id}",
            author=author or "未知频道",
            published_time=published_time or "未知时间",
            duration=duration or "未知时长",
            summary=summary or "",
            thumbnail_url=thumbnail_url,
            sort_timestamp=self._published_time_to_timestamp(published_time),
        )

    def _extract_summary(self, items: list[dict[str, Any]]) -> str:
        for item in items:
            text = self._extract_text(item.get("snippetText"))
            if text:
                return text
        return ""

    def _extract_text(self, node: Any) -> str:
        if not node:
            return ""
        if isinstance(node, str):
            return node.strip()
        if "simpleText" in node:
            return str(node["simpleText"]).strip()
        runs = node.get("runs", [])
        return "".join(str(run.get("text", "")) for run in runs).strip()

    def _published_time_to_timestamp(self, text: str) -> float:
        if not text:
            return 0.0

        text = text.lower().strip()
        now = datetime.utcnow()
        patterns = [
            (r"(\d+)\s+second", 1 / 86400),
            (r"(\d+)\s+minute", 1 / 1440),
            (r"(\d+)\s+hour", 1 / 24),
            (r"(\d+)\s+day", 1),
            (r"(\d+)\s+week", 7),
            (r"(\d+)\s+month", 30),
            (r"(\d+)\s+year", 365),
        ]
        for pattern, days_factor in patterns:
            match = re.search(pattern, text)
            if match:
                delta_days = int(match.group(1)) * days_factor
                return now.timestamp() - (delta_days * 86400)

        if "today" in text:
            return now.timestamp()
        if "yesterday" in text:
            return now.timestamp() - 86400
        return 0.0

