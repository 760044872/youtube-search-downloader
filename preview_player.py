from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import sys
import tempfile
import webbrowser
from pathlib import Path
from urllib.parse import parse_qs, urlparse

import yt_dlp

try:
    import webview
except ImportError:  # pragma: no cover - optional dependency
    webview = None


class PreviewUnavailableError(RuntimeError):
    pass


def _project_venv_python() -> Path | None:
    candidate = Path(__file__).resolve().parent / ".venv" / "Scripts" / "python.exe"
    if candidate.exists():
        return candidate
    return None


def _resolve_preview_python() -> str:
    venv_python = _project_venv_python()
    if venv_python is not None:
        return str(venv_python)
    return sys.executable


def _runtime_has_preview_deps(python_executable: str) -> bool:
    probe = subprocess.run(
        [
            python_executable,
            "-c",
            "import importlib.util; raise SystemExit(0 if importlib.util.find_spec('webview') and importlib.util.find_spec('yt_dlp') else 1)",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    return probe.returncode == 0


def launch_preview_process(
    *,
    watch_url: str,
    title: str,
    proxy_url: str = "",
    thumbnail_url: str = "",
    cookies_browser: str = "",
) -> subprocess.Popen:
    python_executable = _resolve_preview_python()
    if not _runtime_has_preview_deps(python_executable):
        raise PreviewUnavailableError("当前环境缺少 pywebview 或 yt-dlp，无法弹出小窗预览。")

    creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    return subprocess.Popen(
        [
            python_executable,
            str(Path(__file__).resolve()),
            "--watch-url",
            watch_url,
            "--title",
            title,
            "--proxy-url",
            proxy_url,
            "--thumbnail-url",
            thumbnail_url,
            "--cookies-browser",
            cookies_browser,
        ],
        creationflags=creationflags,
    )


def stop_preview_process(process: subprocess.Popen | None) -> None:
    if process is None or process.poll() is not None:
        return
    process.terminate()
    try:
        process.wait(timeout=2)
    except subprocess.TimeoutExpired:
        process.kill()


def _extract_video_id(watch_url: str) -> str:
    parsed = urlparse(watch_url)
    if "youtu.be" in parsed.netloc:
        return parsed.path.strip("/")
    if parsed.path == "/watch":
        return parse_qs(parsed.query).get("v", [""])[0]
    return hashlib.md5(watch_url.encode("utf-8")).hexdigest()


def _cache_dir() -> Path:
    cache_dir = Path(tempfile.gettempdir()) / "youtube_search_preview_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    return cache_dir


def _normalized_cookies_browser(cookies_browser: str) -> str:
    value = (cookies_browser or "").strip().lower()
    if value in {"", "none", "不使用"}:
        return ""
    return value


def _prepare_preview_file(watch_url: str, proxy_url: str, cookies_browser: str) -> tuple[Path | None, str, str | None]:
    video_id = _extract_video_id(watch_url)
    page_url = watch_url

    existing = sorted(_cache_dir().glob(f"{video_id}.*"))
    for candidate in existing:
        if candidate.is_file() and candidate.stat().st_size > 1024 * 200:
            return candidate, page_url, None

    ydl_opts = {
        "quiet": True,
        "no_warnings": True,
        "noplaylist": True,
        "socket_timeout": 20,
        "continuedl": True,
        "retries": 10,
        "fragment_retries": 10,
        "outtmpl": str(_cache_dir() / f"{video_id}.%(ext)s"),
        "format": "18/22/best[ext=mp4][acodec!=none][vcodec!=none]/best[acodec!=none][vcodec!=none]",
    }
    if proxy_url:
        ydl_opts["proxy"] = proxy_url
    if cookies_browser:
        ydl_opts["cookiesfrombrowser"] = (cookies_browser,)

    try:
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(watch_url, download=True)
            if "entries" in info and info["entries"]:
                info = next((entry for entry in info["entries"] if entry), info["entries"][0])
            page_url = info.get("webpage_url") or watch_url
            local_path = Path(ydl.prepare_filename(info))
    except Exception as exc:  # pragma: no cover - network/runtime dependent
        return None, page_url, str(exc)

    if not local_path.exists():
        matches = sorted(_cache_dir().glob(f"{video_id}.*"))
        if matches:
            local_path = matches[0]

    if not local_path.exists():
        return None, page_url, "预览缓存文件未生成。"

    return local_path, page_url, None


def _build_loading_html(title: str, thumbnail_url: str) -> str:
    payload = {
        "title": json.dumps(title),
        "thumbnail_url": json.dumps(thumbnail_url or ""),
    }
    return """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    html, body {
      margin: 0;
      width: 100%%;
      height: 100%%;
      overflow: hidden;
      font-family: "Segoe UI", sans-serif;
      background: #020617;
      color: #f8fafc;
    }
    .shell {
      position: relative;
      width: 100%%;
      height: 100%%;
      background: linear-gradient(180deg, rgba(2, 6, 23, 0.35), rgba(2, 6, 23, 0.88)), center / cover no-repeat;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 24px;
      box-sizing: border-box;
    }
    .panel {
      max-width: 480px;
    }
    .spinner {
      width: 56px;
      height: 56px;
      margin: 0 auto 16px;
      border-radius: 50%%;
      border: 5px solid rgba(148, 163, 184, 0.25);
      border-top-color: #f59e0b;
      animation: spin 1s linear infinite;
    }
    .title {
      font-size: 18px;
      font-weight: 700;
      margin-bottom: 10px;
      line-height: 1.45;
    }
    .desc {
      color: #cbd5e1;
      font-size: 13px;
      line-height: 1.6;
    }
    @keyframes spin {
      from { transform: rotate(0deg); }
      to { transform: rotate(360deg); }
    }
  </style>
</head>
<body>
  <div class="shell" id="shell">
    <div class="panel">
      <div class="spinner"></div>
      <div class="title">正在准备预览</div>
      <div class="desc">正在缓存一个更稳定的低清预览文件，这比直接播放 YouTube 在线流更不容易卡在首帧。</div>
    </div>
  </div>
  <script>
    const title = %(title)s;
    const thumbnailUrl = %(thumbnail_url)s;
    document.title = title;
    if (thumbnailUrl) {
      document.getElementById("shell").style.backgroundImage =
        `linear-gradient(180deg, rgba(2, 6, 23, 0.35), rgba(2, 6, 23, 0.88)), url("${thumbnailUrl}")`;
    }
  </script>
</body>
</html>
""" % payload


def _build_video_html(file_uri: str, page_url: str, title: str, thumbnail_url: str) -> str:
    payload = {
        "file_uri": json.dumps(file_uri),
        "page_url": json.dumps(page_url),
        "title": json.dumps(title),
        "thumbnail_url": json.dumps(thumbnail_url or ""),
    }
    return """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    html, body {
      margin: 0;
      width: 100%%;
      height: 100%%;
      overflow: hidden;
      font-family: "Segoe UI", sans-serif;
      background: #020617;
      color: #f8fafc;
    }
    .shell {
      position: relative;
      width: 100%%;
      height: 100%%;
      background: #020617 center / cover no-repeat;
    }
    video {
      width: 100%%;
      height: 100%%;
      background: #000;
      outline: none;
    }
    .overlay {
      position: absolute;
      inset: 0;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 24px;
      box-sizing: border-box;
      background: linear-gradient(180deg, rgba(2, 6, 23, 0.22), rgba(2, 6, 23, 0.72));
    }
    .panel {
      max-width: 520px;
    }
    .title {
      font-size: 18px;
      font-weight: 700;
      margin-bottom: 10px;
      line-height: 1.45;
    }
    .desc {
      color: #cbd5e1;
      font-size: 13px;
      line-height: 1.6;
      margin-bottom: 14px;
    }
    .play-badge {
      width: 92px;
      height: 92px;
      border-radius: 50%%;
      margin: 0 auto 18px;
      background: rgba(245, 158, 11, 0.94);
      color: #111827;
      display: flex;
      align-items: center;
      justify-content: center;
      font-size: 32px;
      font-weight: 700;
      cursor: pointer;
      box-shadow: 0 14px 30px rgba(15, 23, 42, 0.35);
    }
    .button {
      display: inline-block;
      padding: 10px 16px;
      border-radius: 999px;
      background: #f59e0b;
      color: #111827;
      text-decoration: none;
      font-weight: 700;
      font-size: 13px;
      border: 0;
      cursor: pointer;
    }
  </style>
</head>
<body>
  <div class="shell" id="shell">
    <video id="player" controls playsinline preload="auto"></video>
    <div class="overlay" id="playOverlay">
      <div class="panel">
        <div class="play-badge" id="playBadge">▶</div>
        <div class="title">点击开始播放预览</div>
        <div class="desc">当前视频已缓存为本地预览文件。若自动播放被系统拦截，点一次就会开始播放。</div>
      </div>
    </div>
    <div class="overlay" id="fallback" style="display:none;">
      <div class="panel">
        <div class="title">当前预览无法播放</div>
        <div class="desc" id="message">已为你准备好在 YouTube 中打开。</div>
        <a class="button" id="openYoutube" href="#" target="_self">在 YouTube 打开</a>
      </div>
    </div>
  </div>
  <script>
    const fileUri = %(file_uri)s;
    const pageUrl = %(page_url)s;
    const title = %(title)s;
    const thumbnailUrl = %(thumbnail_url)s;
    const shell = document.getElementById("shell");
    const player = document.getElementById("player");
    const playOverlay = document.getElementById("playOverlay");
    const fallback = document.getElementById("fallback");
    const openYoutube = document.getElementById("openYoutube");
    const message = document.getElementById("message");
    const playBadge = document.getElementById("playBadge");
    document.title = title;
    openYoutube.href = pageUrl;

    if (thumbnailUrl) {
      shell.style.backgroundImage =
        `linear-gradient(180deg, rgba(2, 6, 23, 0.22), rgba(2, 6, 23, 0.72)), url("${thumbnailUrl}")`;
    }

    function showFallback(text) {
      playOverlay.style.display = "none";
      player.style.display = "none";
      fallback.style.display = "flex";
      message.textContent = text;
    }

    async function tryPlay(unmute) {
      if (unmute) {
        player.muted = false;
      }
      try {
        await player.play();
        playOverlay.style.display = "none";
      } catch (error) {
        playOverlay.style.display = "flex";
      }
    }

    player.src = fileUri;
    player.muted = true;
    player.addEventListener("canplay", () => {
      tryPlay(false);
    }, { once: true });
    player.addEventListener("playing", () => {
      playOverlay.style.display = "none";
    });
    player.addEventListener("error", () => {
      showFallback("本地预览文件无法在当前内核中解码，建议改为在 YouTube 中打开。");
    }, { once: true });

    playBadge.addEventListener("click", () => {
      tryPlay(true);
    });

    if (!fileUri) {
      showFallback("未找到可播放的本地预览文件。");
    }
  </script>
</body>
</html>
""" % payload


def _build_redirect_html(page_url: str, title: str, thumbnail_url: str, reason: str) -> str:
    payload = {
        "page_url": json.dumps(page_url),
        "title": json.dumps(title),
        "thumbnail_url": json.dumps(thumbnail_url or ""),
        "reason": json.dumps(reason),
    }
    return """
<!doctype html>
<html lang="zh-CN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <style>
    html, body {
      margin: 0;
      width: 100%%;
      height: 100%%;
      overflow: hidden;
      font-family: "Segoe UI", sans-serif;
      background: #020617;
      color: #f8fafc;
    }
    .shell {
      width: 100%%;
      height: 100%%;
      display: flex;
      align-items: center;
      justify-content: center;
      text-align: center;
      padding: 24px;
      box-sizing: border-box;
      background: linear-gradient(180deg, rgba(2, 6, 23, 0.4), rgba(2, 6, 23, 0.88)), center / cover no-repeat;
    }
    .panel {
      max-width: 520px;
    }
    .title {
      font-size: 18px;
      font-weight: 700;
      margin-bottom: 10px;
    }
    .desc {
      color: #cbd5e1;
      font-size: 13px;
      line-height: 1.65;
      margin-bottom: 14px;
      white-space: pre-wrap;
    }
    .button {
      display: inline-block;
      padding: 10px 16px;
      border-radius: 999px;
      background: #f59e0b;
      color: #111827;
      text-decoration: none;
      font-weight: 700;
      font-size: 13px;
    }
  </style>
</head>
<body>
  <div class="shell" id="shell">
    <div class="panel">
      <div class="title">已自动降级为浏览器打开</div>
      <div class="desc" id="reasonBox"></div>
      <a class="button" id="openYoutube" href="#" target="_self">在 YouTube 打开</a>
    </div>
  </div>
  <script>
    const pageUrl = %(page_url)s;
    const title = %(title)s;
    const thumbnailUrl = %(thumbnail_url)s;
    const reasonText = %(reason)s;
    document.title = title;
    document.getElementById("openYoutube").href = pageUrl;
    document.getElementById("reasonBox").textContent = reasonText;
    if (thumbnailUrl) {
      document.getElementById("shell").style.backgroundImage =
        `linear-gradient(180deg, rgba(2, 6, 23, 0.4), rgba(2, 6, 23, 0.88)), url("${thumbnailUrl}")`;
    }
  </script>
</body>
</html>
""" % payload


def _load_preview(
    window: webview.Window,
    watch_url: str,
    title: str,
    proxy_url: str,
    thumbnail_url: str,
    cookies_browser: str,
) -> None:
    preview_file, page_url, error = _prepare_preview_file(watch_url, proxy_url, cookies_browser)
    if preview_file is None:
        webbrowser.open(page_url)
        window.load_html(
            _build_redirect_html(
                page_url,
                title,
                thumbnail_url,
                error or "预览缓存失败，已自动在浏览器中打开该视频。",
            )
        )
        return
    window.load_html(_build_video_html(preview_file.as_uri(), page_url, title, thumbnail_url))


def _open_preview_window(
    watch_url: str,
    title: str,
    proxy_url: str,
    thumbnail_url: str,
    cookies_browser: str,
) -> None:
    if webview is None:
        raise PreviewUnavailableError("当前环境未安装 pywebview，无法弹出小窗预览。")

    window = webview.create_window(
        f"视频预览 - {title[:50]}",
        html=_build_loading_html(title, thumbnail_url),
        width=900,
        height=540,
        resizable=True,
    )
    webview.start(
        _load_preview,
        (window, watch_url, title, proxy_url, thumbnail_url, _normalized_cookies_browser(cookies_browser)),
        debug=False,
    )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--watch-url", required=True)
    parser.add_argument("--title", default="视频预览")
    parser.add_argument("--proxy-url", default="")
    parser.add_argument("--thumbnail-url", default="")
    parser.add_argument("--cookies-browser", default="")
    return parser.parse_args()


def main() -> int:
    args = _parse_args()
    _open_preview_window(
        args.watch_url,
        args.title,
        args.proxy_url,
        args.thumbnail_url,
        args.cookies_browser,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
