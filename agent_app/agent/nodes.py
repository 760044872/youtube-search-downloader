from __future__ import annotations

import json
import logging
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage

from agent_app.agent.prompts import build_system_prompt
from agent_app.agent.state import AgentState
from agent_app.config.settings import Settings
from agent_app.llm.llm_client import BailianLLMClient
from agent_app.middleware import MiddlewareManager, ModelCallContext
from agent_app.memory.memory_manager import MemoryManager
from agent_app.tools.registry import ToolRegistry


class AgentNodes:
    def __init__(
        self,
        *,
        settings: Settings,
        tool_registry: ToolRegistry,
        memory_manager: MemoryManager,
        llm_client: BailianLLMClient,
        middleware_manager: MiddlewareManager | None = None,
        logger: logging.Logger | None = None,
    ) -> None:
        self.settings = settings
        self.tool_registry = tool_registry
        self.memory_manager = memory_manager
        self.llm_client = llm_client
        self.middleware_manager = middleware_manager or MiddlewareManager()
        self.logger = logger or logging.getLogger(__name__)

    async def prepare_context(self, state: AgentState) -> dict[str, Any]:
        session_id = state['session_id']
        history_messages = self.memory_manager.load_messages(session_id)
        tool_summaries = self.tool_registry.describe_tools()
        system_message = SystemMessage(
            content=build_system_prompt(tool_summaries, self.settings.system_prompt_file)
        )
        human_message = HumanMessage(content=state['user_input'])
        self.logger.info('Loaded %s history messages for session=%s', len(history_messages), session_id)
        return {
            'messages': [system_message, *history_messages, human_message],
            'tool_summaries': tool_summaries,
            'step_count': 0,
            'error': '',
        }

    async def call_model(self, state: AgentState) -> dict[str, Any]:
        model_context = ModelCallContext(
            session_id=str(state.get('session_id', '')),
            step_count=int(state.get('step_count', 0)),
            messages=list(state.get('messages', [])),
            metadata={
                'tool_names': [tool.name for tool in self.tool_registry.list_tools()],
            },
        )
        await self.middleware_manager.run_before_model(model_context)

        try:
            async def _invoke_model() -> AIMessage:
                model = self.llm_client.get_chat_model().bind_tools(self.tool_registry.get_langchain_tools())
                response = await model.ainvoke(model_context.messages)
                model_context.response = response
                return response

            response = await self.middleware_manager.wrap_model_call(model_context, _invoke_model)
            model_context.response = response
            await self.middleware_manager.run_after_model(model_context)
            self.logger.info('Model responded with %s tool call(s).', len(getattr(model_context.response, 'tool_calls', []) or []))
            return {
                'messages': [model_context.response],
                'step_count': int(state.get('step_count', 0)) + 1,
                'error': '',
            }
        except Exception as exc:
            self.logger.error('Model invocation failed: %s', exc)
            user_message = self._build_llm_error_message(exc)
            fallback_message = AIMessage(content=user_message)
            model_context.error = exc
            model_context.response = fallback_message
            await self.middleware_manager.run_after_model(model_context)
            return {
                'messages': [model_context.response],
                'error': user_message,
                'step_count': int(state.get('step_count', 0)) + 1,
            }

    async def execute_tools(self, state: AgentState) -> dict[str, Any]:
        last_message = self._get_last_ai_message(state)
        if last_message is None:
            return {}

        tool_messages: list[ToolMessage] = []
        for tool_call in getattr(last_message, 'tool_calls', []) or []:
            tool_name = tool_call.get('name', '')
            tool_args = tool_call.get('args') or {}
            self.logger.info('Executing tool=%s with args=%s', tool_name, tool_args)
            try:
                result = await self.tool_registry.invoke_tool_call(
                    tool_call,
                    session_id=str(state.get('session_id', '')),
                    step_count=int(state.get('step_count', 0)),
                )
            except Exception as exc:
                self.logger.warning('Tool execution failed for %s: %s', tool_name, exc)
                result = {
                    'success': False,
                    'tool': tool_name,
                    'error_type': type(exc).__name__,
                    'error': str(exc),
                }
            tool_messages.append(
                ToolMessage(
                    content=json.dumps(result, ensure_ascii=False, indent=2),
                    tool_call_id=tool_call.get('id', tool_name),
                    name=tool_name,
                )
            )

        return {'messages': tool_messages}

    async def finalize(self, state: AgentState) -> dict[str, Any]:
        final_response = self._extract_final_response(state)
        memory_path = self.memory_manager.save_messages(state['session_id'], state['messages'])
        self.logger.info('Saved memory to %s', memory_path)
        return {
            'final_response': final_response,
            'memory_path': str(memory_path),
        }

    def should_continue(self, state: AgentState) -> str:
        if state.get('error'):
            return 'finalize'
        if int(state.get('step_count', 0)) >= self.settings.max_agent_loops:
            self.logger.warning('Reached max_agent_loops=%s, forcing finalize.', self.settings.max_agent_loops)
            return 'finalize'
        last_message = self._get_last_ai_message(state)
        if last_message and getattr(last_message, 'tool_calls', None):
            return 'execute_tools'
        return 'finalize'

    def _get_last_ai_message(self, state: AgentState) -> AIMessage | None:
        for message in reversed(state.get('messages', [])):
            if isinstance(message, AIMessage):
                return message
        return None

    def _extract_final_response(self, state: AgentState) -> str:
        for message in reversed(state.get('messages', [])):
            if isinstance(message, AIMessage) and message.content:
                if isinstance(message.content, str):
                    return message.content
                return str(message.content)
        if state.get('error'):
            return f"Agent execution failed: {state['error']}"
        return 'No final response was generated.'

    def _build_llm_error_message(self, exc: Exception) -> str:
        error_text = str(exc).strip()
        if 'BAILIAN_API_KEY' in error_text:
            return 'LLM 配置不可用：未检测到 BAILIAN_API_KEY，请先在本地 .env 中完成配置。'
        return (
            'LLM 网络不可用：当前无法连接到大模型服务。'
            ' 请检查 LLM_TRUST_ENV / LLM_PROXY_URL 配置，或确认当前网络可以访问模型接口。'
            f' 原始错误：{error_text or type(exc).__name__}'
        )
