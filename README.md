# YouTube Search Downloader + Agent 项目

这是一个围绕 YouTube 搜索、预览、下载能力构建的综合项目。仓库里既保留了原本的桌面工具，也新增了基于 MCP、LangChain、LangGraph 的 Agent 能力，适合用来做本地工具、MCP 服务、命令行 Agent 和 Web Agent 演示。

## 项目简介

这个仓库目前包含 4 条主要使用路径：

1. 桌面应用
   使用 `app.py` 提供图形界面，可搜索、预览、下载 YouTube 内容。
2. MCP 工具服务
   使用 `agent_tooling/` 将现有搜索和下载能力暴露为本地 MCP 工具。
3. 主 Agent
   使用 `agent_app/` 构建一个可多轮对话、可自动调用工具的 LangGraph Agent。
4. 工作流示例
   使用 `langgraph_agent/` 演示一个固定的搜索 -> 选择 -> 下载 -> 轮询 -> 汇总工作流。

如果你只是想直接下载视频，优先用桌面应用。  
如果你想把能力接入大模型 Agent，优先看 MCP 服务和 `agent_app/`。  
如果你想展示工作流编排，而不是通用聊天 Agent，优先看 `langgraph_agent/`。

## 功能概览

- YouTube 搜索
- 搜索结果展示
- 视频预览
- 音视频下载
- 下载任务状态查询
- MCP 工具暴露
- LangGraph Agent 多轮对话
- Streamlit Web 聊天界面
- LangGraph 工作流编排示例

## 项目结构

```text
.
├─ app.py                         # 桌面 GUI 入口
├─ streamlit_agent_app.py         # Streamlit Agent 页面入口
├─ downloader.py                  # 下载逻辑
├─ search_service.py              # 搜索逻辑
├─ preview_player.py              # 预览相关逻辑
├─ start_windows.bat              # Windows 下快速启动桌面应用
├─ requirements.txt               # 依赖列表
├─ .env.example                   # 环境变量示例
├─ adapters/                      # 站点适配层
├─ agent_tooling/                 # MCP 工具服务
├─ agent_app/                     # 主 Agent
├─ langgraph_agent/               # LangGraph 工作流示例
├─ skills/                        # 项目技能文件
├─ logs/                          # 运行日志
└─ .agent_memory/                 # Agent 会话记忆
```

## 架构说明

### 1. 桌面应用层

- `app.py` 是原始桌面入口。
- `search_service.py` 负责搜索。
- `downloader.py` 负责下载。
- `preview_player.py` 负责预览能力。

### 2. MCP 工具层

- `agent_tooling/server.py` 对外暴露 MCP Server。
- `agent_tooling/tools/` 中定义了实际工具。
- 现有业务能力没有被重写，而是通过 MCP 包装后复用。

### 3. Agent 层

- `agent_app/` 是主 Agent 实现。
- 它会动态发现 MCP 工具，把工具绑定给模型，然后在 LangGraph 状态图中完成：
  上下文准备 -> 模型决策 -> 工具调用 -> 最终回复 -> 记忆保存。

### 4. Streamlit 页面层

- `streamlit_agent_app.py` 复用了 `agent_app` 的运行链路。
- 它提供一个浏览器聊天界面，方便演示 Agent 的调用过程和工具轨迹。

### 5. 工作流层

- `langgraph_agent/` 不是主聊天 Agent。
- 它更像一个固定流程的工作流示例，适合展示 LangGraph 编排能力。

## 当前可复用的 MCP 工具

当前 Agent 会动态发现并注册以下工具：

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`
- `run_video_workflow`

## 依赖安装

建议先创建并激活虚拟环境，再安装依赖。

```powershell
python -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

如果你需要下载 MP3，请确保系统已经安装并可直接访问 `ffmpeg`。

## 环境变量配置

先从示例文件复制一份本地配置：

```powershell
Copy-Item .env.example .env
```

常用配置项说明：

- `SYSTEM_PROMPT_FILE`
  Agent 使用的系统提示词文件路径。
- `BAILIAN_API_KEY`
  百炼兼容接口的 API Key。
- `BAILIAN_BASE_URL`
  百炼 OpenAI 兼容接口地址。
- `BAILIAN_MODEL`
  使用的模型名称，例如 `qwen-plus`。
- `LLM_TEMPERATURE`
  模型温度。
- `LLM_TRUST_ENV`
  是否信任系统代理环境变量。
- `LLM_PROXY_URL`
  LLM 请求使用的代理地址。
- `MCP_SERVER_NAME`
  MCP 服务名。
- `MCP_SERVER_PYTHON`
  启动 MCP 服务所用的 Python。
- `MCP_SERVER_MODULE`
  MCP 入口模块，默认是 `agent_tooling.server`。
- `MCP_SERVER_CWD`
  MCP 服务工作目录。
- `YOUTUBE_PROXY_URL`
  YouTube 搜索/下载使用的代理地址。
- `YOUTUBE_COOKIES_BROWSER`
  cookies 来源浏览器。
- `MEMORY_DIR`
  Agent 会话记忆目录。
- `MEMORY_WINDOW`
  Agent 读取历史消息窗口大小。
- `MAX_AGENT_LOOPS`
  单轮 Agent 最大循环次数。

## 快速启动

### 1. 启动桌面应用

```powershell
python app.py
```

或直接双击：

```powershell
start_windows.bat
```

### 2. 启动 MCP 服务

```powershell
python -m agent_tooling.server
```

兼容入口：

```powershell
python -m agent_tooling.mcp_server
```

### 3. 命令行运行主 Agent

单轮执行：

```powershell
python -m agent_app.main --session-id demo --message "帮我搜索特朗普的视频，先返回最相关的 5 条结果，不要下载。"
```

交互式多轮模式：

```powershell
python -m agent_app.main --session-id demo
```

查看 Agent 当前发现的工具：

```powershell
python -m agent_app.main --list-tools
```

### 4. 启动 Streamlit Agent 页面

```powershell
streamlit run streamlit_agent_app.py
```

注意：

- 不要用 `python streamlit_agent_app.py` 启动。
- 如果直接用 `python` 跑，你会看到 `missing ScriptRunContext`、`Session state does not function when running a script without streamlit run` 这类警告。
- 这是因为 Streamlit 页面必须通过 `streamlit run` 启动，才能正确建立页面上下文和会话状态。

### 5. 运行 LangGraph 工作流示例

```powershell
python -m langgraph_agent.runner --query "Taylor Swift live" --save-dir ".\downloads"
```

这个工作流会按固定步骤执行：

1. 搜索 YouTube
2. 选择结果
3. 创建下载任务
4. 轮询任务状态
5. 输出最终报告

## 主 Agent 是怎么工作的

`agent_app/` 是这个项目的主 Agent 实现。

它的基本执行流程是：

1. 读取用户输入
2. 加载当前会话历史消息
3. 构造系统提示词
4. 动态发现并绑定 MCP 工具
5. 调用模型做决策
6. 如果模型返回工具调用，则执行工具
7. 把工具结果回填给模型继续推理
8. 得到最终回复后保存会话记忆

这个主 Agent 的核心是 LangGraph 状态图，不是传统的 `LLMChain`。

## LCEL 和 LangGraph 在这个项目里的位置

- 主 Agent 主要使用 LangGraph 管理状态和工具循环。
- 仓库里也有局部 LCEL 用法，例如 `langgraph_agent` 中用 `prompt | model` 的方式做结果选择。
- 所以这个项目不是“全项目都用 LCEL”，而是“主链路以 LangGraph 为主，局部节点使用 LCEL”。

## 网络与代理说明

如果你的网络环境无法直接访问 YouTube，搜索、预览和下载都可能失败。

可用方式包括：

- 在桌面应用界面里填写代理地址
- 在 `.env` 中配置 `YOUTUBE_PROXY_URL`
- 为 LLM 单独配置 `LLM_PROXY_URL`

常见代理示例：

- `http://127.0.0.1:7890`
- `socks5://127.0.0.1:1080`

## 二次开发说明

### 新增 MCP 工具

推荐方式是在 `agent_tooling/tools/` 下新增工具模块，并使用已有装饰器注册。

通常步骤：

1. 在 `agent_tooling/tools/` 下新增工具函数
2. 使用 `@mcp_tool(...)` 装饰
3. 确保底层业务逻辑可复用
4. 重启 MCP 服务或重新启动 Agent

这样做通常不需要修改：

- LangGraph 图结构
- Agent 主循环
- Streamlit 页面入口

### 新增 Agent 本地工具

也可以在 `agent_app/tools/builtins/` 下新增本地工具，再由工具注册层统一暴露给 Agent。

## 适合展示的项目亮点

- 在不重写原桌面业务逻辑的前提下，引入 MCP 工具层
- 在现有工具体系之上接入 LangChain 和 LangGraph
- 支持工具动态发现，而不是手写硬编码工具列表
- 支持多轮会话记忆
- 同时提供桌面应用、命令行 Agent、Web Agent、工作流示例四种入口

## 声明

- 仅用于学习、研究和本地演示。
- 请遵守目标平台的服务条款、robots 规则和当地法律法规。
- 不建议对受版权保护内容进行未授权下载、传播或商用。
- 优先使用公开、合法、授权的数据来源和接口。
