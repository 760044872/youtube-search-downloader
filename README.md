# Site Search Downloader

一个本地 Windows 桌面软件，支持输入搜索入口 URL 和关键词，由程序自动识别已支持的站点并抓取公开内容，再使用 `yt-dlp` 下载对应资源。

## 当前特性

- 图形化桌面界面
- 可选择站点类型
- 可填写站点首页或搜索入口 URL
- 搜索结果区与下载任务区左右分栏、独立滚动
- 下载任务支持紧凑列表、进度条、详情展开
- 使用适配器机制解耦站点逻辑

## 当前自动识别支持

- `YouTube`

当前界面不再要求手动选择站点类型，而是通过输入的 URL 自动识别站点。
现阶段自动识别仅支持 YouTube 相关 URL，例如：

- `https://www.youtube.com/results`
- `https://www.youtube.com/`
- `https://youtu.be/...`

## 项目结构

```text
app.py
search_service.py
downloader.py
adapters/
  base.py
  registry.py
  youtube.py
```

## 自动识别说明

- 程序会根据输入 URL 的域名自动选择对应站点解析逻辑
- 若输入的是当前未支持的网站，会提示该站点暂未支持
- 若后续需要扩展更多站点，仍可在内部继续增加识别规则和解析器

## 安装依赖

```powershell
pip install -r requirements.txt
```

## 运行

```powershell
python app.py
```

## 说明

- 下载由 `yt-dlp` 负责，已添加更抗网络波动的重试和续传参数
- 若下载 MP3，请确保系统已安装 `ffmpeg`
- 若站点需要代理访问，可在界面中填写代理地址

## Agent Tooling / MCP

在不改动现有 GUI 和核心搜索、下载逻辑的前提下，项目新增了 `agent_tooling/`，可以把当前 YouTube 搜索与下载能力封装成 MCP tools 供 agent 调用。

可用工具：

- `youtube_search`
- `youtube_download`
- `youtube_get_task`
- `youtube_list_tasks`

启动本地 MCP server：

```powershell
python -m agent_tooling.mcp_server
```

Skill 文档位于：

```text
skills/youtube-agent-skill/SKILL.md
```
