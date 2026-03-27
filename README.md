# YouTube Search Downloader + Video Tools

一个基于 Python 的本地 Windows 桌面项目，当前包含两个独立入口：

- `APP`：YouTube 搜索、预览、下载
- `APP2`：本地视频后处理工具

此外，项目还提供了一层可供 Agent 调用的 `MCP tools`，用于把现有搜索、下载和视频处理能力标准化暴露出去。

## 项目组成

### APP：YouTube 搜索与下载

入口文件：

```text
app.py
```

主要功能：

- 根据关键词抓取 YouTube 搜索结果
- 展示标题、链接、频道、发布时间、时长、缩略图等信息
- 支持预览、打开原视频、通过 `yt-dlp` 下载
- 下载任务支持队列、状态、进度和错误信息展示

### APP2：本地视频处理工具

入口文件：

```text
app2_video_tools.py
```

主要功能：

- 视频裁剪
- 指定矩形区域模糊
- 视频元信息查看

APP2 不影响 APP 的现有界面和交互，二者是独立桌面入口。

### Agent Tooling / MCP

入口模块：

```text
agent_tooling/server.py
```

当前 MCP 层已经重构为：

- 装饰器注册：`@mcp_tool(...)`
- 工具注册中心：`ToolRegistry`
- 自动发现：自动加载 `agent_tooling/tools/` 下的模块
- 通用 MCP Server：不需要为每个新 tool 手写 `if/elif` 暴露逻辑

## 当前目录结构

```text
app.py
app2_video_tools.py
search_service.py
downloader.py
preview_player.py
requirements.txt
start_windows.bat

adapters/
  __init__.py
  base.py
  registry.py
  youtube.py

video_tools/
  __init__.py
  service.py

agent_tooling/
  __init__.py
  base.py
  decorators.py
  loader.py
  mcp_server.py
  README.md
  registry.py
  runtime.py
  schemas.py
  server.py
  task_store.py
  tool_service.py
  tools/
    __init__.py
    youtube_tools.py
    video_processing_tools.py

skills/
  youtube-agent-skill/
    SKILL.md
```

## 当前支持的能力

### 搜索与下载

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`

### 本地视频处理

- `clip_video`
- `blur_video_region`
- `get_video_metadata`

## 环境要求

- Python 3.10+
- Windows 本地运行
- `ffmpeg` / `ffprobe`

### Python 依赖安装

```powershell
pip install -r requirements.txt
```

当前依赖：

- `requests`
- `yt-dlp`
- `Pillow`
- `pywebview`

### ffmpeg 检查

如果要使用 APP2 的视频处理能力，系统需要能找到：

- `ffmpeg`
- `ffprobe`

你可以在终端中检查：

```powershell
ffmpeg -version
ffprobe -version
```

如果命令无法识别，请先安装 ffmpeg 并加入系统 `PATH`。

## 运行方式

### 运行 APP

```powershell
python app.py
```

### 运行 APP2

```powershell
python app2_video_tools.py
```

### 运行 MCP Server

推荐入口：

```powershell
python -m agent_tooling.server
```

兼容旧入口：

```powershell
python -m agent_tooling.mcp_server
```

## APP 的设计说明

- 通过 `search_service.py` 统一处理搜索入口
- 通过 `adapters/youtube.py` 负责 YouTube 搜索解析
- 通过 `downloader.py` 封装 `yt-dlp`
- 通过 `preview_player.py` 处理预览窗口和降级逻辑

当前自动识别的站点仅支持：

- `YouTube`

例如：

- `https://www.youtube.com/results`
- `https://www.youtube.com/`
- `https://youtu.be/...`

## APP2 的设计说明

APP2 复用底层：

```text
video_tools/service.py
```

底层方法包括：

- `clip_video(...)`
- `blur_video_region(...)`
- `get_video_metadata(...)`

APP2 只负责 GUI 输入、状态展示和结果反馈，不重写 ffmpeg 处理逻辑。

默认输出目录：

```text
processed_videos/
```

输出文件会自动避免覆盖原文件。

## MCP / Agent 架构说明

当前 `agent_tooling` 的工作方式是：

1. `tools/*.py` 中定义工具函数
2. 每个函数使用 `@mcp_tool(...)` 声明元信息
3. `decorators.py` 自动把函数注册到 `registry.py`
4. `loader.py` 在 server 启动时自动导入 `tools/` 下的模块
5. `server.py` 从注册中心读取所有工具并统一暴露给 MCP 客户端

这意味着以后新增一个工具时，通常只需要：

1. 在 `agent_tooling/tools/` 下新增函数
2. 给函数加上 `@mcp_tool(...)`
3. 复用现有 service 层

不需要再改 Server 主体分发逻辑。

## MCP 客户端配置示例

```json
{
  "mcpServers": {
    "youtube_search_downloader": {
      "command": "E:\\Youtube_spider2\\.venv\\Scripts\\python.exe",
      "args": [
        "-m",
        "agent_tooling.server"
      ],
      "cwd": "E:\\Youtube_spider2"
    }
  }
}
```

## Skill

Skill 文件位置：

```text
skills/youtube-agent-skill/SKILL.md
```

它负责描述 Agent 如何使用这些工具，例如：

- 先搜索再下载
- 查询任务状态
- 失败时如何提示用户

## 说明

- 本项目不实现去水印功能
- 模糊功能仅用于用户指定区域的遮挡处理
- 视频处理功能仅应用于用户自己拥有或有权处理的本地视频
- 下载 MP3 时，请确保系统已安装 `ffmpeg`

## Git 建议

项目已经适合上传到 GitHub，建议忽略以下内容：

- `.venv/`
- `__pycache__/`
- `processed_videos/`
- 本地测试产生的视频文件

对应忽略规则已写入：

```text
.gitignore
```
