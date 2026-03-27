import os
import threading
from dataclasses import dataclass
from typing import Callable


StatusCallback = Callable[[str, str, str, str, str, str], None]


@dataclass
class DownloadRequest:
    task_id: str
    title: str
    url: str
    save_dir: str
    format_choice: str
    proxy_url: str = ""
    cookies_browser: str = ""


class DownloadWorker:
    def start_download(self, request: DownloadRequest, callback: StatusCallback) -> threading.Thread:
        thread = threading.Thread(
            target=self._run_download,
            args=(request, callback),
            daemon=True,
        )
        thread.start()
        return thread

    def _run_download(self, request: DownloadRequest, callback: StatusCallback) -> None:
        try:
            callback(request.task_id, request.title, "准备中", "0%", request.save_dir, "已启用重试和断点续传")
            self._download(request, callback)
            callback(request.task_id, request.title, "已完成", "100%", request.save_dir, "")
        except Exception as exc:
            callback(request.task_id, request.title, "下载失败", "", request.save_dir, str(exc))

    def _download(self, request: DownloadRequest, callback: StatusCallback) -> None:
        try:
            from yt_dlp import YoutubeDL
        except ImportError as exc:
            raise RuntimeError("缺少 yt-dlp，请先安装依赖: pip install -r requirements.txt") from exc

        os.makedirs(request.save_dir, exist_ok=True)

        ydl_opts = {
            "outtmpl": os.path.join(request.save_dir, "%(title)s.%(ext)s"),
            "progress_hooks": [self._build_hook(request, callback)],
            "noplaylist": True,
            "quiet": True,
            "proxy": request.proxy_url or "",
            "continuedl": True,
            "retries": 20,
            "fragment_retries": 20,
            "file_access_retries": 10,
            "extractor_retries": 5,
            "retry_sleep_functions": {
                "http": lambda n: min(2 * n, 10),
                "fragment": lambda n: min(2 * n, 10),
                "file_access": lambda n: min(n, 5),
                "extractor": lambda n: min(2 * n, 8),
            },
            "socket_timeout": 30,
            "concurrent_fragment_downloads": 1,
            "http_chunk_size": 10485760,
            "overwrites": False,
            "nopart": False,
            "no_warnings": True,
        }

        if request.cookies_browser:
            ydl_opts["cookiesfrombrowser"] = (request.cookies_browser.lower(),)

        if request.format_choice == "仅音频 MP3":
            ydl_opts.update(
                {
                    "format": "bestaudio/best",
                    "postprocessors": [
                        {
                            "key": "FFmpegExtractAudio",
                            "preferredcodec": "mp3",
                            "preferredquality": "192",
                        }
                    ],
                }
            )
        else:
            ydl_opts.update(
                {
                    "format": "bestvideo*+bestaudio/best",
                    "merge_output_format": "mp4",
                }
            )

        with YoutubeDL(ydl_opts) as ydl:
            ydl.download([request.url])

    def _build_hook(self, request: DownloadRequest, callback: StatusCallback):
        def hook(data: dict) -> None:
            status = data.get("status", "")
            if status == "downloading":
                percent = data.get("_percent_str", "").strip()
                speed = data.get("_speed_str", "").strip()
                eta = data.get("_eta_str", "").strip()
                downloaded = data.get("_downloaded_bytes_str", "").strip()
                total = data.get("_total_bytes_str", "").strip() or data.get("_total_bytes_estimate_str", "").strip()
                detail_parts = [part for part in [downloaded, f"/ {total}" if total else "", speed, f"ETA {eta}" if eta else ""] if part]
                callback(request.task_id, request.title, "下载中", percent, request.save_dir, " ".join(detail_parts))
            elif status == "finished":
                callback(request.task_id, request.title, "处理中", "100%", request.save_dir, "正在合并或转换文件")
            elif status == "error":
                callback(request.task_id, request.title, "重试中", "", request.save_dir, "网络中断，yt-dlp 正在自动重试")

        return hook
