from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

import streamlit as st

from agent_app.config.settings import get_settings
from agent_app.main import create_runtime, run_turn
from agent_app.utils.logger import setup_logging


st.set_page_config(
    page_title='YouTube Agent',
    page_icon='YT',
    layout='wide',
)



def ensure_state() -> None:
    if 'session_id' not in st.session_state:
        st.session_state.session_id = f"web-{uuid.uuid4().hex[:8]}"
    if 'chat_messages' not in st.session_state:
        st.session_state.chat_messages = [
            {
                'role': 'assistant',
                'content': '可以直接输入需求，例如“帮我搜索特朗普的视频，先返回最相关的 5 条结果，不要下载。”',
            }
        ]


async def run_agent_turn(session_id: str, prompt: str) -> dict[str, Any]:
    settings = get_settings()
    setup_logging(settings.log_level, settings.log_dir, settings.console_log_level)
    _tool_registry, _memory_manager, llm_client, middleware_manager, graph = await create_runtime(settings)
    try:
        return await run_turn(graph, session_id, prompt, middleware_manager)
    finally:
        await llm_client.aclose()


def process_prompt(prompt: str) -> tuple[str, list[dict[str, Any]]]:
    cleaned_prompt = (prompt or '').strip()
    if not cleaned_prompt:
        return '', []

    with st.spinner('Agent 正在处理...'):
        try:
            result = asyncio.run(run_agent_turn(st.session_state.session_id, cleaned_prompt))
            response_text = result.get('final_response', '').strip() or 'Agent 没有返回内容。'
            trace = result.get('trace', [])
        except Exception as exc:
            response_text = f'Agent 运行失败：{exc}'
            trace = []

    return response_text, trace


def reset_chat() -> None:
    st.session_state.session_id = f"web-{uuid.uuid4().hex[:8]}"
    st.session_state.chat_messages = [
        {
            'role': 'assistant',
            'content': '会话已重置。你可以继续输入新的搜索或下载需求。',
        }
    ]


def render_trace(trace: list[dict[str, Any]]) -> None:
    with st.expander('查看工具调用与执行过程'):
        st.caption('这里展示的是工具调用轨迹与高层决策摘要，不包含模型隐藏思维链。')
        for step in trace:
            st.markdown(f"**{step.get('title', '步骤')}**")
            st.write(step.get('summary', ''))

            for tool_call in step.get('tool_calls') or []:
                st.code(
                    json.dumps(
                        {
                            'tool': tool_call.get('name', ''),
                            'args': tool_call.get('args') or {},
                        },
                        ensure_ascii=False,
                        indent=2,
                        default=str,
                    ),
                    language='json',
                )

            if step.get('kind') == 'tool' and step.get('payload'):
                st.code(json.dumps(step['payload'], ensure_ascii=False, indent=2, default=str), language='json')


ensure_state()

with st.sidebar:
    st.title('Agent 控制台')
    st.caption('当前页面复用项目里的 LangGraph Agent 运行链路。')
    st.text_input('Session ID', key='session_id')
    st.button('重置会话', on_click=reset_chat, use_container_width=True)
    st.markdown('**示例**')
    st.code('帮我搜索特朗普的视频，先返回最相关的 5 条结果，不要下载。', language='text')
    st.markdown('**运行方式**')
    st.code('streamlit run streamlit_agent_app.py', language='bash')

st.title('YouTube Agent')
st.caption('输入需求后，页面会显示用户输入与系统输出。')

for message in st.session_state.chat_messages:
    with st.chat_message(message['role']):
        st.write(message['content'])
        trace = message.get('trace')
        if trace:
            render_trace(trace)

if prompt := st.chat_input('请输入你的问题或任务'):
    cleaned_prompt = prompt.strip()
    if cleaned_prompt:
        st.session_state.chat_messages.append({'role': 'user', 'content': cleaned_prompt})

        with st.chat_message('user'):
            st.write(cleaned_prompt)

        with st.chat_message('assistant'):
            placeholder = st.empty()
            placeholder.write('Agent 正在处理...')
            response_text, trace = process_prompt(cleaned_prompt)
            placeholder.write(response_text)
            if trace:
                render_trace(trace)

        st.session_state.chat_messages.append({'role': 'assistant', 'content': response_text, 'trace': trace})
