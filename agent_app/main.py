from __future__ import annotations

import argparse
import asyncio
import json
import uuid
from typing import Any

from langchain_core.messages import AIMessage, HumanMessage, ToolMessage

from agent_app.agent.graph import build_agent_graph
from agent_app.agent.state import build_initial_state
from agent_app.config.settings import Settings, get_settings
from agent_app.llm.llm_client import BailianLLMClient
from agent_app.middleware import AgentRunContext, MiddlewareManager, build_middleware_manager
from agent_app.memory.memory_manager import MemoryManager
from agent_app.tools.registry import ToolRegistry
from agent_app.utils.logger import get_logger, setup_logging



def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description='Run the LangGraph MCP Agent.')
    parser.add_argument('--session-id', default='default-session', help='Persistent conversation session id.')
    parser.add_argument('--message', help='Run a single turn without entering interactive mode.')
    parser.add_argument('--list-tools', action='store_true', help='Print discovered tools and exit.')
    parser.add_argument('--show-settings', action='store_true', help='Print runtime settings and exit.')
    return parser


async def create_runtime(settings: Settings) -> tuple[ToolRegistry, MemoryManager, BailianLLMClient, MiddlewareManager, Any]:
    logger = get_logger(__name__)
    middleware_manager = build_middleware_manager(settings, get_logger('agent_app.middleware'))
    tool_registry = ToolRegistry(settings, logger=logger, middleware_manager=middleware_manager)
    await tool_registry.initialize()
    memory_manager = MemoryManager(settings.memory_dir, settings.memory_window, logger=logger)
    llm_client = BailianLLMClient(settings, logger=logger)
    graph = build_agent_graph(
        settings=settings,
        tool_registry=tool_registry,
        memory_manager=memory_manager,
        llm_client=llm_client,
        middleware_manager=middleware_manager,
        logger=logger,
    )
    return tool_registry, memory_manager, llm_client, middleware_manager, graph


async def run_turn(
    graph: Any,
    session_id: str,
    user_input: str,
    middleware_manager: MiddlewareManager | None = None,
) -> dict[str, Any]:
    manager = middleware_manager or MiddlewareManager()
    initial_state = build_initial_state(session_id=session_id, user_input=user_input)
    context = AgentRunContext(
        session_id=session_id,
        user_input=user_input,
        initial_state=dict(initial_state),
    )

    await manager.run_before_agent(context)

    state = dict(context.initial_state)
    state['session_id'] = context.session_id
    state['user_input'] = context.user_input

    try:
        result = await graph.ainvoke(state)
        result['trace'] = _extract_turn_trace(result, context.user_input)
        context.result = result
    except Exception as exc:
        context.error = exc
        await manager.run_after_agent(context)
        raise

    await manager.run_after_agent(context)
    return context.result


async def main_async(args: argparse.Namespace) -> int:
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_dir, settings.console_log_level)
    logger = get_logger(__name__)

    if args.show_settings:
        print(json.dumps(settings.to_safe_dict(), ensure_ascii=False, indent=2))
        return 0

    llm_client: BailianLLMClient | None = None
    try:
        tool_registry, _memory_manager, llm_client, middleware_manager, graph = await create_runtime(settings)

        if args.list_tools:
            print(json.dumps(tool_registry.export_metadata(), ensure_ascii=False, indent=2))
            return 0

        if args.message:
            try:
                result = await run_turn(graph, args.session_id, args.message, middleware_manager)
                print(result.get('final_response', ''))
                return 0
            except Exception as exc:
                logger.error('Agent turn failed: %s', exc)
                print(f'Agent> Error: {exc}')
                return 1

        session_id = args.session_id or f'session-{uuid.uuid4().hex[:8]}'
        print('LangGraph MCP Agent is ready.')
        print(f'Session: {session_id}')
        print("Type 'exit' or 'quit' to stop.\n")

        while True:
            try:
                user_input = input('You> ').strip()
            except (EOFError, KeyboardInterrupt):
                print('\nBye.')
                return 0

            if not user_input:
                continue
            if user_input.lower() in {'exit', 'quit'}:
                print('Bye.')
                return 0

            try:
                result = await run_turn(graph, session_id, user_input, middleware_manager)
                print(f"Agent> {result.get('final_response', '')}\n")
            except Exception as exc:
                logger.error('Agent turn failed: %s', exc)
                print(f'Agent> Error: {exc}\n')
    finally:
        if llm_client is not None:
            await llm_client.aclose()


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    try:
        return asyncio.run(main_async(args))
    except Exception as exc:
        print(f'Agent> Fatal error: {exc}')
        return 1


def _extract_turn_trace(state: dict[str, Any], user_input: str) -> list[dict[str, Any]]:
    messages = list(state.get('messages', []))
    start_index = 0
    for index in range(len(messages) - 1, -1, -1):
        message = messages[index]
        if isinstance(message, HumanMessage) and getattr(message, 'content', '') == user_input:
            start_index = index
            break

    turn_messages = messages[start_index:]
    trace: list[dict[str, Any]] = []
    tool_name_by_id: dict[str, str] = {}

    for message in turn_messages:
        if isinstance(message, HumanMessage):
            trace.append(
                {
                    'kind': 'input',
                    'title': '用户输入',
                    'summary': str(message.content),
                }
            )
            continue

        if isinstance(message, AIMessage):
            tool_calls = getattr(message, 'tool_calls', []) or []
            if tool_calls:
                trace.append(
                    {
                        'kind': 'decision',
                        'title': '模型决策',
                        'summary': _summarize_tool_calls(tool_calls),
                        'tool_calls': [
                            {
                                'id': tool_call.get('id', ''),
                                'name': tool_call.get('name', ''),
                                'args': tool_call.get('args') or {},
                            }
                            for tool_call in tool_calls
                        ],
                    }
                )
                for tool_call in tool_calls:
                    tool_name_by_id[tool_call.get('id', '')] = tool_call.get('name', '')
            elif message.content:
                trace.append(
                    {
                        'kind': 'response',
                        'title': '模型输出',
                        'summary': _truncate_text(_stringify_message_content(message.content), 240),
                    }
                )
            continue

        if isinstance(message, ToolMessage):
            payload = _parse_tool_payload(message.content)
            tool_name = getattr(message, 'name', '') or tool_name_by_id.get(getattr(message, 'tool_call_id', ''), '')
            trace.append(
                {
                    'kind': 'tool',
                    'title': f'工具执行: {tool_name or "unknown"}',
                    'summary': _summarize_tool_result(tool_name, payload),
                    'tool_name': tool_name,
                    'tool_call_id': getattr(message, 'tool_call_id', ''),
                    'success': _is_tool_success(payload),
                    'payload': payload,
                }
            )

    return trace


def _summarize_tool_calls(tool_calls: list[dict[str, Any]]) -> str:
    if len(tool_calls) == 1:
        tool_call = tool_calls[0]
        return f"决定调用工具 `{tool_call.get('name', '')}`。"
    names = ', '.join(f"`{tool_call.get('name', '')}`" for tool_call in tool_calls)
    return f'决定依次调用这些工具：{names}。'


def _summarize_tool_result(tool_name: str, payload: Any) -> str:
    if isinstance(payload, dict):
        if payload.get('success') is False:
            return f"执行失败：{payload.get('error', '未知错误')}"
        if tool_name == 'youtube_search':
            count = payload.get('count')
            query = payload.get('query', '')
            if count is not None:
                return f"搜索 `{query}`，返回 {count} 条结果。"
        if tool_name == 'youtube_download':
            return f"已创建下载任务：{payload.get('task_id', '') or 'unknown'}。"
        if tool_name == 'youtube_get_task':
            return f"任务状态：{payload.get('state', 'unknown')}，进度 {payload.get('progress', '0%')}。"
        if tool_name == 'youtube_list_tasks':
            return f"当前共查询到 {payload.get('count', 0)} 个任务。"
        if tool_name == 'run_video_workflow':
            return '已返回完整工作流结果。'
    return _truncate_text(_stringify_message_content(payload), 200)


def _parse_tool_payload(content: Any) -> Any:
    if isinstance(content, str):
        text = content.strip()
        if not text:
            return {}
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            return {'raw': text}
    return content


def _is_tool_success(payload: Any) -> bool | None:
    if isinstance(payload, dict) and 'success' in payload:
        return bool(payload.get('success'))
    return None


def _stringify_message_content(content: Any) -> str:
    if isinstance(content, str):
        return content
    return json.dumps(content, ensure_ascii=False, default=str)


def _truncate_text(value: str, limit: int) -> str:
    text = (value or '').strip()
    if len(text) <= limit:
        return text
    return text[: limit - 3].rstrip() + '...'


if __name__ == '__main__':
    raise SystemExit(main())
