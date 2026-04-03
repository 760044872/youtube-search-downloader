# YouTube MCP Agent

一个基于 MCP、LangChain 和 LangGraph 的 YouTube Agent 项目，支持搜索、下载、工具调用、多轮对话，以及工作流编排。

## Features

- YouTube 搜索、预览、下载
- MCP 工具服务封装
- 命令行 Agent
- Streamlit Web 界面
- LangGraph 工作流示例
- 多轮会话记忆

## Project Structure

```text
.
├─ app.py                   # 桌面应用入口
├─ streamlit_agent_app.py   # Streamlit 页面入口
├─ agent_app/               # 对话式 Agent
├─ agent_tooling/           # MCP 工具服务
├─ langgraph_agent/         # LangGraph 工作流示例
├─ adapters/                # 站点适配层
├─ search_service.py        # 搜索逻辑
├─ downloader.py            # 下载逻辑
└─ preview_player.py        # 预览逻辑
```

## Quick Start

### 1. 安装依赖

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果需要下载 MP3，请确保系统已安装并可直接访问 `ffmpeg`。

### 2. 配置环境变量

```powershell
Copy-Item .env.example .env
```

至少需要检查这些配置项：

- `BAILIAN_API_KEY`
- `BAILIAN_BASE_URL`
- `BAILIAN_MODEL`
- `MCP_SERVER_MODULE`
- `YOUTUBE_PROXY_URL`

## Run

### 桌面应用

```powershell
python app.py
```

### MCP 服务

```powershell
python -m agent_tooling.server
```

### 命令行 Agent

单轮执行：

```powershell
python -m agent_app.main --session-id demo --message "帮我搜索特朗普的视频，先返回最相关的 5 条结果，不要下载。"
```

交互模式：

```powershell
python -m agent_app.main --session-id demo
```

查看工具列表：

```powershell
python -m agent_app.main --list-tools
```

### Streamlit 页面

```powershell
streamlit run streamlit_agent_app.py
```

不要使用：

```powershell
python streamlit_agent_app.py
```

### LangGraph 工作流示例

```powershell
python -m langgraph_agent.runner --query "Taylor Swift live" --save-dir ".\downloads"
```

## Architecture

- `app.py` 提供桌面 GUI
- `agent_tooling/` 将搜索和下载能力封装成 MCP 工具
- `agent_app/` 负责对话式 Agent 运行
- `streamlit_agent_app.py` 提供 Web 聊天界面
- `langgraph_agent/` 演示固定流程的 LangGraph 工作流

## Current MCP Tools

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`
- `run_video_workflow`

## Development

新增 MCP 工具时，优先在 `agent_tooling/tools/` 下扩展。  
新增 Agent 本地工具时，可在 `agent_app/tools/builtins/` 下扩展。

## Notes

- 如果网络无法直接访问 YouTube，请配置代理
- 可在 `.env` 中使用 `YOUTUBE_PROXY_URL` 和 `LLM_PROXY_URL`
- Agent 会话记忆默认保存在 `.agent_memory/`

## Disclaimer

- 仅用于学习、研究和本地演示
- 请遵守目标平台服务条款和当地法律法规
- 不建议对受版权保护内容进行未授权下载、传播或商用
