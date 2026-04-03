from __future__ import annotations

import logging

import httpx
from langchain_openai import ChatOpenAI

from agent_app.config.settings import Settings


class BailianLLMClient:
    """
    Wrap an OpenAI-compatible chat model configuration for Alibaba Bailian.

    If your Bailian account uses a different compatibility endpoint or auth style,
    replace only this file and keep the rest of the agent stack unchanged.
    """

    def __init__(self, settings: Settings, logger: logging.Logger | None = None) -> None:
        self.settings = settings
        self.logger = logger or logging.getLogger(__name__)
        self._chat_model: ChatOpenAI | None = None
        self._http_client: httpx.Client | None = None
        self._http_async_client: httpx.AsyncClient | None = None

    def get_chat_model(self) -> ChatOpenAI:
        if self._chat_model is None:
            if not self.settings.bailian_api_key:
                raise ValueError(
                    'BAILIAN_API_KEY is not configured. Create a local .env file based on .env.example.'
                )
            self.logger.info(
                'Creating chat model provider=%s model=%s base_url=%s trust_env=%s proxy=%s',
                self.settings.llm_provider,
                self.settings.bailian_model,
                self.settings.bailian_base_url,
                self.settings.llm_trust_env,
                bool(self.settings.llm_proxy_url),
            )
            self._chat_model = ChatOpenAI(
                api_key=self.settings.bailian_api_key,
                base_url=self.settings.bailian_base_url,
                model=self.settings.bailian_model,
                temperature=self.settings.llm_temperature,
                http_client=self._get_http_client(),
                http_async_client=self._get_http_async_client(),
            )
        return self._chat_model

    async def aclose(self) -> None:
        if self._http_async_client is not None:
            await self._http_async_client.aclose()
            self._http_async_client = None
        if self._http_client is not None:
            self._http_client.close()
            self._http_client = None
        self._chat_model = None

    def _get_http_client(self) -> httpx.Client:
        if self._http_client is None:
            self._http_client = httpx.Client(
                trust_env=self.settings.llm_trust_env,
                proxy=self.settings.llm_proxy_url or None,
                timeout=30.0,
            )
        return self._http_client

    def _get_http_async_client(self) -> httpx.AsyncClient:
        if self._http_async_client is None:
            self._http_async_client = httpx.AsyncClient(
                trust_env=self.settings.llm_trust_env,
                proxy=self.settings.llm_proxy_url or None,
                timeout=30.0,
            )
        return self._http_async_client
