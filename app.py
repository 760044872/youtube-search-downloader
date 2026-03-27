import queue
import subprocess
import threading
import tkinter as tk
import tkinter.font as tkfont
import webbrowser
from collections import deque
from io import BytesIO
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

import requests

from adapters import SearchResult, SiteAdapterError
from downloader import DownloadRequest, DownloadWorker
from search_service import search_by_url
from preview_player import PreviewUnavailableError, launch_preview_process, stop_preview_process

try:
    from PIL import Image, ImageOps, ImageTk
except ImportError:  # pragma: no cover - optional dependency
    Image = None
    ImageOps = None
    ImageTk = None


class ScrollablePanel(ttk.Frame):
    def __init__(self, parent: tk.Widget, bg: str) -> None:
        super().__init__(parent, style="Panel.TFrame")
        self.canvas = tk.Canvas(self, bg=bg, highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas, style="Panel.TFrame")
        self.window_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")

        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.inner.bind("<Configure>", self._on_inner_configure)
        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

    def _on_inner_configure(self, _: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _on_canvas_configure(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.window_id, width=event.width)

    def _bind_mousewheel(self, _: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")


class VirtualizedResultPanel(ttk.Frame):
    def __init__(
        self,
        parent: tk.Widget,
        *,
        palette: dict[str, str],
        on_preview,
        on_open,
        on_download,
        bind_thumbnail,
    ) -> None:
        super().__init__(parent, style="Panel.TFrame")
        self.palette = palette
        self.on_preview = on_preview
        self.on_open = on_open
        self.on_download = on_download
        self.bind_thumbnail = bind_thumbnail

        self.items: list[SearchResult] = []
        self.empty_message = "还没有搜索结果，输入关键词后开始抓取。"
        self.active_preview_item_id: str | None = None

        self.thumb_width = 144
        self.thumb_height = 81
        self.action_width = 212
        self.row_height = 102
        self.row_gap = 6
        self.buffer_rows = 4
        self._title_font = tkfont.Font(family="Segoe UI Semibold", size=10)
        self._meta_font = tkfont.Font(family="Segoe UI", size=8)

        self.canvas = tk.Canvas(self, bg=self.palette["panel"], highlightthickness=0)
        self.scrollbar = ttk.Scrollbar(self, orient="vertical", command=self._on_scrollbar)
        self.canvas.configure(yscrollcommand=self.scrollbar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        self.scrollbar.pack(side="right", fill="y")

        self.canvas.bind("<Configure>", self._on_canvas_configure)
        self.canvas.bind("<Enter>", self._bind_mousewheel)
        self.canvas.bind("<Leave>", self._unbind_mousewheel)

        self._pool: list[dict[str, object]] = []
        self._empty_window_id: int | None = None
        self._empty_card = self._build_empty_card()

    def _build_empty_card(self) -> ttk.Frame:
        card = ttk.Frame(self.canvas, style="Card.TFrame", padding=12)
        ttk.Label(card, text="结果列表", style="CardTitle.TLabel").pack(anchor="w")
        self._empty_var = tk.StringVar(value=self.empty_message)
        ttk.Label(card, textvariable=self._empty_var, style="CardMeta.TLabel", wraplength=780, justify="left").pack(anchor="w", pady=(6, 0))
        return card

    def _on_scrollbar(self, *args) -> None:
        self.canvas.yview(*args)
        self._render_visible_rows()

    def _bind_mousewheel(self, _: tk.Event) -> None:
        self.canvas.bind_all("<MouseWheel>", self._on_mousewheel)

    def _unbind_mousewheel(self, _: tk.Event) -> None:
        self.canvas.unbind_all("<MouseWheel>")

    def _on_mousewheel(self, event: tk.Event) -> None:
        self.canvas.yview_scroll(int(-1 * (event.delta / 120)), "units")
        self._render_visible_rows()

    def _on_canvas_configure(self, event: tk.Event) -> None:
        if self._empty_window_id is not None:
            self.canvas.itemconfigure(self._empty_window_id, width=max(0, event.width - 8))
        self._ensure_pool()
        self._refresh_scrollregion()
        self._render_visible_rows()

    def set_items(self, items: list[SearchResult], active_preview_item_id: str | None, *, reset_scroll: bool = False) -> None:
        self.items = items
        self.active_preview_item_id = active_preview_item_id
        self.empty_message = "还没有搜索结果，输入关键词后开始抓取。"
        self._empty_var.set(self.empty_message)
        self._ensure_pool()
        self._refresh_scrollregion()
        if reset_scroll:
            self.canvas.yview_moveto(0)
        self._render_visible_rows(force=True)

    def show_empty(self, message: str) -> None:
        self.items = []
        self.active_preview_item_id = None
        self.empty_message = message
        self._empty_var.set(message)
        self.canvas.yview_moveto(0)
        self._refresh_scrollregion()
        self._render_visible_rows(force=True)

    def get_scroll_fraction(self) -> float:
        try:
            return self.canvas.yview()[0]
        except Exception:
            return 0.0

    def scroll_to_fraction(self, fraction: float) -> None:
        self.canvas.yview_moveto(fraction)
        self._render_visible_rows()

    def _refresh_scrollregion(self) -> None:
        width = max(1, self.canvas.winfo_width())
        if not self.items:
            height = max(self.canvas.winfo_height(), 140)
            self.canvas.configure(scrollregion=(0, 0, width, height))
            if self._empty_window_id is None:
                self._empty_window_id = self.canvas.create_window(4, 4, anchor="nw", window=self._empty_card, width=max(0, width - 8))
            else:
                self.canvas.itemconfigure(self._empty_window_id, state="normal", width=max(0, width - 8))
                self.canvas.coords(self._empty_window_id, 4, 4)
            for widget_info in self._pool:
                self.canvas.itemconfigure(widget_info["window_id"], state="hidden")
            return

        if self._empty_window_id is not None:
            self.canvas.itemconfigure(self._empty_window_id, state="hidden")

        total_height = len(self.items) * self.row_height
        self.canvas.configure(scrollregion=(0, 0, width, total_height))

    def _ensure_pool(self) -> None:
        viewport_height = max(self.canvas.winfo_height(), 1)
        needed = max(8, (viewport_height // self.row_height) + (self.buffer_rows * 2))
        while len(self._pool) < needed:
            widget_info = self._create_row_widget()
            self._pool.append(widget_info)

    def _create_row_widget(self) -> dict[str, object]:
        outer = tk.Frame(self.canvas, bg=self.palette["panel"], height=self.row_height, highlightthickness=0)
        outer.pack_propagate(False)

        card = ttk.Frame(outer, style="Card.TFrame", padding=(8, 7))
        card.pack(fill="both", expand=True, pady=(0, self.row_gap))
        card.columnconfigure(1, weight=1)
        card.columnconfigure(2, minsize=self.action_width)

        thumbnail_shell = tk.Frame(card, bg=self.palette["card_alt"], width=self.thumb_width, height=self.thumb_height, highlightthickness=0)
        thumbnail_shell.grid(row=0, column=0, sticky="w")
        thumbnail_shell.grid_propagate(False)

        thumbnail_label = tk.Label(
            thumbnail_shell,
            bg=self.palette["card_alt"],
            fg=self.palette["muted"],
            text="加载中",
            font=("Segoe UI", 8),
            justify="center",
        )
        thumbnail_label.pack(fill="both", expand=True)

        play_button = ttk.Button(thumbnail_shell, text="播放", style="Compact.TButton")
        play_button.place(relx=0.5, rely=0.5, anchor="center")

        info = ttk.Frame(card, style="Card.TFrame")
        info.grid(row=0, column=1, sticky="nsew", padx=(10, 10))

        title_var = tk.StringVar()
        meta_var = tk.StringVar()
        title_label = ttk.Label(info, textvariable=title_var, style="CardTitle.TLabel", justify="left")
        title_label.pack(anchor="w")
        meta_label = ttk.Label(info, textvariable=meta_var, style="CardMeta.TLabel", justify="left")
        meta_label.pack(anchor="w", pady=(4, 0))

        actions = ttk.Frame(card, style="Card.TFrame", width=self.action_width)
        actions.grid(row=0, column=2, sticky="e")
        actions.grid_propagate(False)

        preview_button = ttk.Button(actions, text="预览", style="Ghost.TButton", width=6)
        preview_button.pack(side="right")
        open_button = ttk.Button(actions, text="打开", style="Ghost.TButton", width=6)
        open_button.pack(side="right", padx=(0, 6))
        download_button = ttk.Button(actions, text="下载", style="Compact.TButton", width=6)
        download_button.pack(side="right", padx=(0, 6))

        window_id = self.canvas.create_window(0, 0, anchor="nw", window=outer, state="hidden")

        widget_info = {
            "window_id": window_id,
            "outer": outer,
            "thumbnail_label": thumbnail_label,
            "title_var": title_var,
            "meta_var": meta_var,
            "title_label": title_label,
            "meta_label": meta_label,
            "preview_button": preview_button,
            "open_button": open_button,
            "download_button": download_button,
            "play_button": play_button,
            "item": None,
        }
        preview_button.configure(command=lambda info=widget_info: self._invoke_action(self.on_preview, info))
        open_button.configure(command=lambda info=widget_info: self._invoke_action(self.on_open, info))
        download_button.configure(command=lambda info=widget_info: self._invoke_action(self.on_download, info))
        play_button.configure(command=lambda info=widget_info: self._invoke_action(self.on_preview, info))
        return widget_info

    def _invoke_action(self, callback, widget_info: dict[str, object]) -> None:
        item = widget_info.get("item")
        if isinstance(item, SearchResult):
            callback(item)

    def _truncate_single_line(self, text: str, font: tkfont.Font, max_width: int) -> str:
        if not text:
            return ""
        if font.measure(text) <= max_width:
            return text
        trimmed = text
        while trimmed and font.measure(trimmed + "…") > max_width:
            trimmed = trimmed[:-1]
        return (trimmed.rstrip() + "…") if trimmed else "…"

    def _truncate_two_lines(self, text: str, max_width: int) -> str:
        if not text:
            return ""
        index = 0
        lines: list[str] = []
        for line_number in range(2):
            current = ""
            while index < len(text):
                candidate = current + text[index]
                if current and self._title_font.measure(candidate) > max_width:
                    break
                current = candidate
                index += 1
            if index >= len(text):
                lines.append(current.rstrip())
                return "\n".join(lines)
            if line_number == 1:
                while current and self._title_font.measure(current + "…") > max_width:
                    current = current[:-1]
                lines.append((current.rstrip() or text[:1]) + "…")
                return "\n".join(lines)
            lines.append(current.rstrip())
        return "\n".join(lines)

    def _render_visible_rows(self, force: bool = False) -> None:
        if not self.items:
            return

        width = max(self.canvas.winfo_width(), 1)
        height = max(self.canvas.winfo_height(), 1)
        first_pixel = self.canvas.canvasy(0)
        start_index = max(0, int(first_pixel // self.row_height) - self.buffer_rows)
        end_index = min(len(self.items), start_index + len(self._pool))
        info_width = max(240, width - self.thumb_width - self.action_width - 70)
        meta_width = max(220, info_width)

        for slot, widget_info in enumerate(self._pool):
            item_index = start_index + slot
            window_id = widget_info["window_id"]
            outer = widget_info["outer"]
            if item_index >= end_index:
                self.canvas.itemconfigure(window_id, state="hidden")
                continue

            item = self.items[item_index]
            widget_info["item"] = item

            title_var = widget_info["title_var"]
            meta_var = widget_info["meta_var"]
            preview_button = widget_info["preview_button"]
            title_label = widget_info["title_label"]
            meta_label = widget_info["meta_label"]
            thumbnail_label = widget_info["thumbnail_label"]

            if isinstance(title_var, tk.StringVar):
                title_var.set(self._truncate_two_lines(item.title, info_width))
            if isinstance(meta_var, tk.StringVar):
                meta_text = " | ".join(
                    part
                    for part in [
                        f"时长 {item.duration or '-'}",
                        item.author or "",
                        item.published_time or "",
                    ]
                    if part
                )
                meta_var.set(self._truncate_single_line(meta_text, self._meta_font, meta_width))
            if isinstance(preview_button, ttk.Button):
                preview_button.configure(text="关闭" if self.active_preview_item_id == item.item_id else "预览")
            if isinstance(title_label, ttk.Label):
                title_label.configure(wraplength=info_width)
            if isinstance(meta_label, ttk.Label):
                meta_label.configure(wraplength=meta_width)
            if isinstance(thumbnail_label, tk.Label):
                self.bind_thumbnail(item, thumbnail_label)

            row_y = item_index * self.row_height
            self.canvas.itemconfigure(window_id, state="normal", width=max(0, width - 2))
            self.canvas.coords(window_id, 0, row_y)
            if isinstance(outer, tk.Frame):
                outer.configure(height=self.row_height)


class SiteSearchDownloaderApp:
    def __init__(self, root: tk.Tk) -> None:
        self.root = root
        self.root.title("网址搜索与下载")
        self.root.geometry("1440x900")
        self.root.minsize(1200, 760)
        self.root.configure(bg="#0b1220")
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)

        self.result_queue: queue.Queue = queue.Queue()
        self.status_queue: queue.Queue = queue.Queue()
        self.search_results: list[SearchResult] = []
        self.download_worker = DownloadWorker()
        self.download_tasks: dict[str, dict[str, str | bool]] = {}
        self.download_task_order: list[str] = []
        self.task_row_widgets: dict[str, dict[str, object]] = {}
        self.pending_download_task_ids: deque[str] = deque()
        self.active_download_task_id: str | None = None
        self.task_render_scheduled = False
        self.active_preview_item_id: str | None = None
        self.preview_process: subprocess.Popen | None = None
        self.thumbnail_cache: dict[str, object] = {}
        self.thumbnail_loading: set[str] = set()

        self.site_entry_url = tk.StringVar(value="https://www.youtube.com/results")
        self.save_path = tk.StringVar(value=str(Path.home() / "Downloads"))
        self.sort_mode = tk.StringVar(value="新到旧")
        self.format_choice = tk.StringVar(value="视频 MP4")
        self.max_results = tk.StringVar(value="100")
        self.batch_download_count = tk.StringVar(value="10")
        self.proxy_url = tk.StringVar(value="http://127.0.0.1:7890")
        self.cookies_browser = tk.StringVar(value="不使用")
        self.search_status_var = tk.StringVar(value="等待搜索")
        self.task_summary_var = tk.StringVar(value="无下载任务")
        self.queue_status_var = tk.StringVar(value="当前下载中: 无 | 队列剩余: 0")
        self.show_completed_var = tk.BooleanVar(value=False)
        self.queue_paused = False

        self._build_style()
        self._build_ui()
        self._poll_queues()

    def _build_style(self) -> None:
        style = ttk.Style()
        style.theme_use("clam")

        self.palette = {
            "bg": "#0b1220",
            "panel": "#111827",
            "card": "#182234",
            "card_alt": "#22304a",
            "input": "#dbe4ef",
            "muted": "#8ea0b8",
            "accent": "#f59e0b",
            "accent_hover": "#fbbf24",
            "text": "#f8fafc",
            "success": "#22c55e",
        }

        style.configure("Main.TFrame", background=self.palette["bg"])
        style.configure("Panel.TFrame", background=self.palette["panel"])
        style.configure("Card.TFrame", background=self.palette["card"])
        style.configure("Header.TLabel", background=self.palette["bg"], foreground=self.palette["text"], font=("Segoe UI Semibold", 16))
        style.configure("Sub.TLabel", background=self.palette["bg"], foreground=self.palette["muted"], font=("Segoe UI", 9))
        style.configure("Field.TLabel", background=self.palette["panel"], foreground=self.palette["muted"], font=("Segoe UI", 8))
        style.configure("CardTitle.TLabel", background=self.palette["card"], foreground=self.palette["text"], font=("Segoe UI Semibold", 10))
        style.configure("CardMeta.TLabel", background=self.palette["card"], foreground=self.palette["muted"], font=("Segoe UI", 8))
        style.configure("Section.TLabel", background=self.palette["panel"], foreground=self.palette["text"], font=("Segoe UI Semibold", 10))
        style.configure("Compact.TButton", background=self.palette["accent"], foreground="#111827", font=("Segoe UI Semibold", 9), borderwidth=0, padding=(10, 5))
        style.map("Compact.TButton", background=[("active", self.palette["accent_hover"])])
        style.configure("Ghost.TButton", background=self.palette["card_alt"], foreground=self.palette["text"], font=("Segoe UI", 9), borderwidth=0, padding=(8, 4))
        style.map("Ghost.TButton", background=[("active", "#334155")])
        style.configure("Modern.TEntry", fieldbackground=self.palette["input"], foreground="#0f172a", borderwidth=0, padding=5)
        style.configure("Modern.TCombobox", fieldbackground=self.palette["input"], foreground="#0f172a", borderwidth=0, padding=3)
        style.configure(
            "Task.Horizontal.TProgressbar",
            troughcolor=self.palette["card_alt"],
            background=self.palette["success"],
            bordercolor=self.palette["card_alt"],
            lightcolor=self.palette["success"],
            darkcolor=self.palette["success"],
            thickness=6,
        )
        style.configure("Modern.TCheckbutton", background=self.palette["panel"], foreground=self.palette["muted"], font=("Segoe UI", 9))

    def _build_ui(self) -> None:
        main = ttk.Frame(self.root, style="Main.TFrame", padding=10)
        main.pack(fill="both", expand=True)

        header = ttk.Frame(main, style="Main.TFrame")
        header.pack(fill="x", pady=(0, 6))
        ttk.Label(header, text="网址搜索与下载", style="Header.TLabel").pack(side="left")
        ttk.Label(header, textvariable=self.search_status_var, style="Sub.TLabel").pack(side="right")

        controls = ttk.Frame(main, style="Panel.TFrame", padding=10)
        controls.pack(fill="x", pady=(0, 8))

        ttk.Label(controls, text="关键词", style="Field.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(controls, text="搜索入口 URL", style="Field.TLabel").grid(row=0, column=1, sticky="w")
        ttk.Label(controls, text="排序", style="Field.TLabel").grid(row=0, column=2, sticky="w")
        ttk.Label(controls, text="下载格式", style="Field.TLabel").grid(row=0, column=3, sticky="w")
        ttk.Label(controls, text="抓取数量", style="Field.TLabel").grid(row=0, column=4, sticky="w")
        ttk.Label(controls, text="批量下载数", style="Field.TLabel").grid(row=0, column=5, sticky="w")

        self.query_entry = ttk.Entry(controls, style="Modern.TEntry", font=("Segoe UI", 10))
        self.query_entry.grid(row=1, column=0, sticky="ew", padx=(0, 8), pady=(2, 6))

        ttk.Entry(controls, textvariable=self.site_entry_url, style="Modern.TEntry", font=("Segoe UI", 9)).grid(row=1, column=1, sticky="ew", padx=(0, 8), pady=(2, 6))

        sort_box = ttk.Combobox(controls, textvariable=self.sort_mode, state="readonly", values=["新到旧", "旧到新"], style="Modern.TCombobox", font=("Segoe UI", 9))
        sort_box.grid(row=1, column=2, sticky="ew", padx=(0, 8), pady=(2, 6))
        sort_box.bind("<<ComboboxSelected>>", lambda _: self._render_results())

        format_box = ttk.Combobox(controls, textvariable=self.format_choice, state="readonly", values=["视频 MP4", "仅音频 MP3"], style="Modern.TCombobox", font=("Segoe UI", 9))
        format_box.grid(row=1, column=3, sticky="ew", padx=(0, 8), pady=(2, 6))

        max_box = ttk.Combobox(controls, textvariable=self.max_results, state="readonly", values=["20", "50", "100", "200"], style="Modern.TCombobox", font=("Segoe UI", 9))
        max_box.grid(row=1, column=4, sticky="ew", padx=(0, 8), pady=(2, 6))

        batch_box = ttk.Combobox(
            controls,
            textvariable=self.batch_download_count,
            state="readonly",
            values=[str(i) for i in range(1, 101)],
            style="Modern.TCombobox",
            font=("Segoe UI", 9),
        )
        batch_box.grid(row=1, column=5, sticky="ew", padx=(0, 8), pady=(2, 6))

        ttk.Button(controls, text="搜索", style="Compact.TButton", command=self._start_search).grid(row=1, column=6, sticky="ew", pady=(2, 6))
        ttk.Button(controls, text="批量下载", style="Ghost.TButton", command=self._start_batch_download).grid(row=3, column=6, sticky="ew", pady=(2, 6))

        ttk.Label(controls, text="保存位置", style="Field.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Entry(controls, textvariable=self.save_path, style="Modern.TEntry", font=("Segoe UI", 9)).grid(row=3, column=0, columnspan=5, sticky="ew", padx=(0, 8), pady=(2, 6))
        ttk.Button(controls, text="选择路径", style="Ghost.TButton", command=self._choose_save_path).grid(row=3, column=5, sticky="ew", pady=(2, 6))

        ttk.Label(controls, text="代理地址（可选）", style="Field.TLabel").grid(row=4, column=0, sticky="w")
        ttk.Label(controls, text="浏览器 Cookies", style="Field.TLabel").grid(row=4, column=5, sticky="w")
        ttk.Entry(controls, textvariable=self.proxy_url, style="Modern.TEntry", font=("Segoe UI", 9)).grid(row=5, column=0, columnspan=5, sticky="ew", padx=(0, 8), pady=(2, 0))
        cookies_box = ttk.Combobox(
            controls,
            textvariable=self.cookies_browser,
            state="readonly",
            values=["不使用", "Chrome", "Edge", "Firefox", "Brave"],
            style="Modern.TCombobox",
            font=("Segoe UI", 9),
        )
        cookies_box.grid(row=5, column=5, sticky="ew", padx=(0, 8), pady=(2, 0))
        ttk.Label(controls, text="预览和下载会共用该浏览器的登录 Cookies。", style="Field.TLabel").grid(row=5, column=6, sticky="w")

        for col, weight in enumerate((4, 6, 2, 2, 2, 2, 2)):
            controls.columnconfigure(col, weight=weight)

        content = ttk.Frame(main, style="Main.TFrame")
        content.pack(fill="both", expand=True)

        right_shell = ttk.Frame(content, style="Panel.TFrame", padding=8, width=360)
        right_shell.pack(side="right", fill="y")
        right_shell.pack_propagate(False)

        left_shell = ttk.Frame(content, style="Panel.TFrame", padding=8)
        left_shell.pack(side="left", fill="both", expand=True, padx=(0, 8))

        left_header = ttk.Frame(left_shell, style="Panel.TFrame")
        left_header.pack(fill="x", pady=(0, 4))
        ttk.Label(left_header, text="搜索结果", style="Section.TLabel").pack(side="left")
        ttk.Label(left_header, text="左侧主列表，独立滚动。", style="Sub.TLabel").pack(side="left", padx=(10, 0))

        self.result_panel = VirtualizedResultPanel(
            left_shell,
            palette=self.palette,
            on_preview=self._toggle_preview,
            on_open=lambda item: webbrowser.open(item.url),
            on_download=lambda item: self._start_download(item),
            bind_thumbnail=self._bind_thumbnail,
        )
        self.result_panel.pack(fill="both", expand=True)

        right_header = ttk.Frame(right_shell, style="Panel.TFrame")
        right_header.pack(fill="x", pady=(0, 4))
        ttk.Label(right_header, text="下载任务", style="Section.TLabel").pack(side="left")
        ttk.Label(right_header, textvariable=self.task_summary_var, style="Sub.TLabel").pack(side="left", padx=(10, 0))
        ttk.Checkbutton(right_header, text="显示已完成", variable=self.show_completed_var, style="Modern.TCheckbutton", command=self._render_task_list).pack(side="right")

        queue_toolbar = ttk.Frame(right_shell, style="Panel.TFrame")
        queue_toolbar.pack(fill="x", pady=(0, 6))
        ttk.Label(queue_toolbar, textvariable=self.queue_status_var, style="Sub.TLabel").pack(side="left")
        ttk.Button(queue_toolbar, text="暂停队列", style="Ghost.TButton", command=self._pause_queue).pack(side="right")
        ttk.Button(queue_toolbar, text="继续队列", style="Ghost.TButton", command=self._resume_queue).pack(side="right", padx=(0, 6))
        ttk.Button(queue_toolbar, text="清空排队", style="Ghost.TButton", command=self._clear_pending_queue).pack(side="right", padx=(0, 6))

        self.task_panel = ScrollablePanel(right_shell, self.palette["panel"])
        self.task_panel.pack(fill="both", expand=True)

        self._render_task_list()
        self._render_empty_state()

    def _choose_save_path(self) -> None:
        selected = filedialog.askdirectory(initialdir=self.save_path.get() or str(Path.home()))
        if selected:
            self.save_path.set(selected)

    def _start_search(self) -> None:
        query = self.query_entry.get().strip()
        entry_url = self.site_entry_url.get().strip()
        if not query:
            messagebox.showwarning("提示", "请输入要搜索的关键词。")
            return
        if not entry_url:
            messagebox.showwarning("提示", "请输入搜索入口 URL。")
            return

        target_count = int(self.max_results.get())
        self.search_status_var.set(f"搜索中 | URL: {entry_url} | 关键词: {query} | 目标: {target_count}")
        threading.Thread(
            target=self._search_task,
            args=(entry_url, query, self.proxy_url.get().strip(), target_count),
            daemon=True,
        ).start()

    def _start_batch_download(self) -> None:
        if not self.search_results:
            messagebox.showwarning("提示", "请先完成搜索，再执行批量下载。")
            return

        save_dir = self.save_path.get().strip()
        if not save_dir:
            messagebox.showwarning("提示", "请先选择保存路径。")
            return

        try:
            requested_count = int(self.batch_download_count.get())
        except ValueError:
            messagebox.showwarning("提示", "批量下载数量必须是 1 到 100 的整数。")
            return

        if not 1 <= requested_count <= 100:
            messagebox.showwarning("提示", "批量下载数量必须在 1 到 100 之间。")
            return

        results = self._get_sorted_results()
        selected_results = results[:requested_count]
        if not selected_results:
            messagebox.showwarning("提示", "当前没有可下载的搜索结果。")
            return

        for item in selected_results:
            self._start_download(item, silent=True, enqueue_only=True)

        self.search_status_var.set(
            f"已加入批量下载 {len(selected_results)} 个任务 | 串行执行中 | 关键词: {self.query_entry.get().strip()}"
        )
        self._maybe_start_next_download()

    def _search_task(self, entry_url: str, query: str, proxy_url: str, target_count: int) -> None:
        try:
            results = search_by_url(
                entry_url=entry_url,
                query=query,
                proxy_url=proxy_url or None,
                max_results=target_count,
            )
            self.result_queue.put(("success", results, entry_url, query, target_count))
        except SiteAdapterError as exc:
            self.result_queue.put(("error", str(exc), entry_url, query, target_count))
        except Exception as exc:
            self.result_queue.put(("error", f"搜索失败: {exc}", entry_url, query, target_count))

    def _poll_queues(self) -> None:
        try:
            while True:
                status, payload, entry_url, query, target_count = self.result_queue.get_nowait()
                if status == "success":
                    self.search_results = payload
                    self.search_status_var.set(f"已找到 {len(payload)} 条 | 目标 {target_count} | 关键词: {query}")
                    self._render_results(reset_scroll=True)
                else:
                    self.search_results = []
                    self.search_status_var.set(f"搜索失败 | URL: {entry_url} | 关键词: {query}")
                    self._render_empty_state(payload)
        except queue.Empty:
            pass

        try:
            while True:
                task_id, title, state, progress, save_dir, error = self.status_queue.get_nowait()
                self._upsert_download_task(task_id, title, state, progress, save_dir, error)
        except queue.Empty:
            pass

        if self.preview_process is not None and self.preview_process.poll() is not None:
            self.preview_process = None
            if self.active_preview_item_id is not None:
                self.search_status_var.set("预览窗口已关闭或启动失败，请重试。")
                self.active_preview_item_id = None
                self._render_results()

        self.root.after(150, self._poll_queues)

    def _render_task_list(self) -> None:
        self.task_render_scheduled = False
        if not self.download_task_order:
            self.task_summary_var.set("无下载任务")
            self.queue_status_var.set("当前下载中: 无 | 队列剩余: 0")
            for widget_info in self.task_row_widgets.values():
                frame = widget_info["frame"]
                if isinstance(frame, ttk.Frame):
                    frame.pack_forget()
            if not getattr(self, "task_empty_label", None):
                self.task_empty_label = ttk.Label(self.task_panel.inner, text="下载任务会显示在这里。", style="Sub.TLabel")
            self.task_empty_label.pack(anchor="w")
            return
        elif getattr(self, "task_empty_label", None):
            self.task_empty_label.pack_forget()

        completed_count = sum(1 for task in self.download_tasks.values() if task["state"] == "已完成")
        failed_count = sum(1 for task in self.download_tasks.values() if task["state"] == "下载失败")
        running_count = sum(1 for task in self.download_tasks.values() if task["state"] in {"等待中", "排队中", "准备中", "下载中", "处理中"})
        queued_count = sum(1 for task in self.download_tasks.values() if task["state"] == "排队中")
        self.task_summary_var.set(f"进行中 {running_count} | 排队 {queued_count} | 失败 {failed_count} | 已完成 {completed_count}")
        active_title = "无"
        if self.active_download_task_id and self.active_download_task_id in self.download_tasks:
            active_title = str(self.download_tasks[self.active_download_task_id]["title"])
        self.queue_status_var.set(f"当前下载中: {active_title} | 队列剩余: {len(self.pending_download_task_ids)}")

        ordered_task_ids: list[str] = []
        if self.active_download_task_id and self.active_download_task_id in self.download_tasks:
            active_task = self.download_tasks[self.active_download_task_id]
            if not (active_task["state"] == "已完成" and not self.show_completed_var.get()):
                ordered_task_ids.append(self.active_download_task_id)

        for task_id in reversed(self.download_task_order):
            if task_id == self.active_download_task_id:
                continue
            task = self.download_tasks[task_id]
            if task["state"] == "已完成" and not self.show_completed_var.get():
                continue
            ordered_task_ids.append(task_id)

        for widget_info in self.task_row_widgets.values():
            frame = widget_info["frame"]
            if isinstance(frame, ttk.Frame):
                frame.pack_forget()

        for task_id in ordered_task_ids:
            self._upsert_task_row(self.task_panel.inner, self.download_tasks[task_id])

        if not ordered_task_ids:
            if not getattr(self, "task_empty_label", None):
                self.task_empty_label = ttk.Label(self.task_panel.inner, text="当前只有已完成任务，勾选后可查看。", style="Sub.TLabel")
            self.task_empty_label.configure(text="当前只有已完成任务，勾选后可查看。")
            self.task_empty_label.pack(anchor="w")
        elif getattr(self, "task_empty_label", None):
            self.task_empty_label.pack_forget()

    def _upsert_task_row(self, parent: ttk.Frame, task: dict[str, str | bool]) -> None:
        task_id = str(task["task_id"])
        title = str(task["title"])
        state = str(task["state"])
        progress = str(task["progress"])
        expanded = bool(task.get("expanded", False))
        widget_info = self.task_row_widgets.get(task_id)

        if widget_info is None:
            row = ttk.Frame(parent, style="Card.TFrame", padding=6)
            top = ttk.Frame(row, style="Card.TFrame")
            top.pack(fill="x")

            title_var = tk.StringVar()
            state_var = tk.StringVar()
            progress_var = tk.StringVar()
            detail_btn_var = tk.StringVar()
            save_var = tk.StringVar()
            detail_var = tk.StringVar()

            ttk.Label(top, textvariable=title_var, style="CardTitle.TLabel", wraplength=260, justify="left").pack(side="left", fill="x", expand=True)
            ttk.Label(top, textvariable=state_var, style="CardMeta.TLabel").pack(side="left", padx=(8, 6))
            ttk.Label(top, textvariable=progress_var, style="CardMeta.TLabel").pack(side="left", padx=(0, 6))
            detail_btn = ttk.Button(top, textvariable=detail_btn_var, style="Ghost.TButton", command=lambda current_task_id=task_id: self._toggle_task_detail(current_task_id))
            detail_btn.pack(side="right")

            progressbar = ttk.Progressbar(row, style="Task.Horizontal.TProgressbar", mode="determinate", maximum=100, value=0)
            progressbar.pack(fill="x", pady=(4, 0))

            detail_box = ttk.Frame(row, style="Card.TFrame")
            save_label = ttk.Label(detail_box, textvariable=save_var, style="CardMeta.TLabel", wraplength=320, justify="left")
            save_label.pack(anchor="w", pady=(4, 0))
            detail_label = ttk.Label(detail_box, textvariable=detail_var, style="CardMeta.TLabel", wraplength=320, justify="left")
            detail_label.pack(anchor="w", pady=(2, 0))

            widget_info = {
                "frame": row,
                "title_var": title_var,
                "state_var": state_var,
                "progress_var": progress_var,
                "detail_btn_var": detail_btn_var,
                "save_var": save_var,
                "detail_var": detail_var,
                "progressbar": progressbar,
                "detail_box": detail_box,
            }
            self.task_row_widgets[task_id] = widget_info

        widget_info["title_var"].set(title)
        widget_info["state_var"].set(state)
        widget_info["progress_var"].set(progress or "-")
        widget_info["detail_btn_var"].set("收起" if expanded else "详情")
        widget_info["save_var"].set(f"保存: {task['save_dir']}")
        widget_info["detail_var"].set(f"详情: {task['detail'] or '-'}")
        widget_info["progressbar"]["value"] = self._parse_percent(progress)

        frame = widget_info["frame"]
        detail_box = widget_info["detail_box"]
        if isinstance(frame, ttk.Frame):
            frame.pack(fill="x", pady=(0, 4))
        if isinstance(detail_box, ttk.Frame):
            if expanded:
                detail_box.pack(fill="x")
            else:
                detail_box.pack_forget()

    def _toggle_task_detail(self, task_id: str) -> None:
        task = self.download_tasks.get(task_id)
        if not task:
            return
        task["expanded"] = not bool(task.get("expanded", False))
        self._schedule_task_list_render()

    def _render_empty_state(self, message: str = "还没有搜索结果，输入关键词后开始抓取。") -> None:
        self.result_panel.show_empty(message)

    def _render_results(self, reset_scroll: bool = False) -> None:
        scroll_pos = self.result_panel.get_scroll_fraction()
        if not self.search_results:
            self._render_empty_state()
            return

        results = self._get_sorted_results()
        self.result_panel.set_items(results, self.active_preview_item_id, reset_scroll=reset_scroll)
        if not reset_scroll:
            self.root.after_idle(lambda pos=scroll_pos: self.result_panel.scroll_to_fraction(pos))

    def _clear_results(self) -> None:
        self.result_panel.show_empty("还没有搜索结果，输入关键词后开始抓取。")

    def _toggle_preview(self, result: SearchResult) -> None:
        if self.active_preview_item_id == result.item_id:
            stop_preview_process(self.preview_process)
            self.preview_process = None
            self.active_preview_item_id = None
            self.search_status_var.set("已关闭预览窗口。")
        else:
            stop_preview_process(self.preview_process)
            self.search_status_var.set(f"正在打开预览: {result.title[:36]}")
            try:
                self.preview_process = launch_preview_process(
                    watch_url=result.url,
                    title=result.title,
                    proxy_url=self.proxy_url.get().strip(),
                    thumbnail_url=result.thumbnail_url,
                    cookies_browser=self._selected_cookies_browser(),
                )
            except PreviewUnavailableError as exc:
                self.preview_process = None
                self.active_preview_item_id = None
                messagebox.showinfo("预览提示", f"{exc}\n\n当前将自动改为在浏览器中打开视频。")
                webbrowser.open(result.url)
                return
            self.active_preview_item_id = result.item_id
            self.search_status_var.set(f"预览已打开: {result.title[:36]}")
        self._render_results()

    def _bind_thumbnail(self, item: SearchResult, label: tk.Label) -> None:
        label.preview_item_id = item.item_id
        cached = self.thumbnail_cache.get(item.item_id)
        if cached is not None:
            label.configure(image=cached, text="")
            label.image = cached
            return

        label.configure(text="缩略图加载中", image="")
        if not item.thumbnail_url or Image is None or ImageOps is None or ImageTk is None:
            label.configure(text="暂无缩略图")
            return

        if item.item_id in self.thumbnail_loading:
            return

        self.thumbnail_loading.add(item.item_id)
        threading.Thread(
            target=self._fetch_thumbnail_image,
            args=(item.item_id, item.thumbnail_url, label),
            daemon=True,
        ).start()

    def _fetch_thumbnail_image(self, item_id: str, thumbnail_url: str, label: tk.Label) -> None:
        try:
            response = requests.get(
                thumbnail_url,
                timeout=15,
                proxies=self._build_request_proxies(),
            )
            response.raise_for_status()
            self.root.after(
                0,
                lambda data=response.content, current_item_id=item_id, current_label=label: self._apply_thumbnail_image(
                    current_item_id,
                    data,
                    current_label,
                ),
            )
        except Exception:
            self.root.after(0, lambda current_label=label: self._mark_thumbnail_failed(current_label))
        finally:
            self.thumbnail_loading.discard(item_id)

    def _apply_thumbnail_image(self, item_id: str, data: bytes, label: tk.Label) -> None:
        if not label.winfo_exists() or Image is None or ImageOps is None or ImageTk is None:
            return
        if getattr(label, "preview_item_id", None) != item_id:
            return

        try:
            image = Image.open(BytesIO(data)).convert("RGB")
            thumb_width = getattr(self.result_panel, "thumb_width", 144)
            thumb_height = getattr(self.result_panel, "thumb_height", 81)
            resized = ImageOps.fit(image, (thumb_width, thumb_height), method=Image.Resampling.LANCZOS)
            photo = ImageTk.PhotoImage(resized)
        except Exception:
            self._mark_thumbnail_failed(label)
            return

        self.thumbnail_cache[item_id] = photo
        label.configure(image=photo, text="")
        label.image = photo

    def _mark_thumbnail_failed(self, label: tk.Label) -> None:
        if label.winfo_exists():
            label.configure(text="缩略图不可用", image="")

    def _build_request_proxies(self) -> dict[str, str] | None:
        proxy = self.proxy_url.get().strip()
        if not proxy:
            return None
        return {"http": proxy, "https": proxy}

    def _selected_cookies_browser(self) -> str:
        value = self.cookies_browser.get().strip().lower()
        if value in {"", "不使用"}:
            return ""
        return value

    def _start_download(self, result: SearchResult, silent: bool = False, enqueue_only: bool = False) -> None:
        save_dir = self.save_path.get().strip()
        if not save_dir:
            if not silent:
                messagebox.showwarning("提示", "请先选择保存路径。")
            return

        task_id = f"{result.item_id}-{len(self.download_task_order) + 1}"
        self.download_tasks[task_id] = {
            "task_id": task_id,
            "title": result.title,
            "url": result.url,
            "state": "排队中" if enqueue_only or self.active_download_task_id else "等待中",
            "progress": "0%",
            "save_dir": save_dir,
            "detail": "-",
            "expanded": False,
        }
        self.download_task_order.append(task_id)
        if enqueue_only or self.active_download_task_id:
            self.pending_download_task_ids.append(task_id)
            self._schedule_task_list_render()
            return

        self._launch_download(task_id, result)

    def _get_sorted_results(self) -> list[SearchResult]:
        return sorted(
            self.search_results,
            key=lambda item: item.sort_timestamp,
            reverse=self.sort_mode.get() == "新到旧",
        )

    def _upsert_download_task(self, task_id: str, title: str, state: str, progress: str, save_dir: str, detail: str) -> None:
        task = self.download_tasks.get(task_id, {})
        expanded = bool(task.get("expanded", False))
        task.update(
            {
                "task_id": task_id,
                "title": title,
                "state": state,
                "progress": progress or "-",
                "save_dir": save_dir,
                "detail": detail or "-",
                "expanded": expanded,
            }
        )
        self.download_tasks[task_id] = task
        if task_id not in self.download_task_order:
            self.download_task_order.append(task_id)
        self._schedule_task_list_render()

        if state in {"已完成", "下载失败"} and task_id == self.active_download_task_id:
            self.active_download_task_id = None
            self._maybe_start_next_download()

    def _queue_download_status(self, task_id: str, title: str, state: str, progress: str, save_dir: str, error: str) -> None:
        self.status_queue.put((task_id, title, state, progress, save_dir, error))

    def _launch_download(self, task_id: str, result: SearchResult | None = None) -> None:
        task = self.download_tasks.get(task_id)
        if not task:
            return

        self.active_download_task_id = task_id
        task["state"] = "等待中"
        task["detail"] = "任务已启动，等待下载器准备"
        task["progress"] = task.get("progress", "0%")
        self._schedule_task_list_render()

        request = DownloadRequest(
            task_id=task_id,
            title=str(task["title"]),
            url=result.url if result else str(task["url"]),
            save_dir=str(task["save_dir"]),
            format_choice=self.format_choice.get(),
            proxy_url=self.proxy_url.get().strip(),
            cookies_browser=self._selected_cookies_browser(),
        )
        self.download_worker.start_download(request, self._queue_download_status)

    def _maybe_start_next_download(self) -> None:
        if self.queue_paused:
            return
        if self.active_download_task_id is not None:
            return
        if not self.pending_download_task_ids:
            return

        next_task_id = self.pending_download_task_ids.popleft()
        task = self.download_tasks.get(next_task_id)
        if not task:
            self._maybe_start_next_download()
            return
        self._launch_download(next_task_id)

    def _schedule_task_list_render(self) -> None:
        if self.task_render_scheduled:
            return
        self.task_render_scheduled = True
        self.root.after(120, self._render_task_list)

    def _pause_queue(self) -> None:
        self.queue_paused = True
        self.search_status_var.set("下载队列已暂停，当前任务完成后不会自动继续下一个。")
        self._schedule_task_list_render()

    def _resume_queue(self) -> None:
        self.queue_paused = False
        self.search_status_var.set("下载队列已继续。")
        self._schedule_task_list_render()
        self._maybe_start_next_download()

    def _clear_pending_queue(self) -> None:
        if not self.pending_download_task_ids:
            self.search_status_var.set("当前没有待清空的排队任务。")
            return

        pending_ids = set(self.pending_download_task_ids)
        self.pending_download_task_ids.clear()
        for task_id in pending_ids:
            task = self.download_tasks.get(task_id)
            if task and task["state"] == "排队中":
                task["state"] = "已取消"
                task["detail"] = "任务已从排队队列中移除"
        self.search_status_var.set(f"已清空 {len(pending_ids)} 个排队任务。")
        self._schedule_task_list_render()

    def _parse_percent(self, value: str) -> float:
        if not value:
            return 0.0
        clean = value.replace("%", "").strip()
        try:
            return max(0.0, min(100.0, float(clean)))
        except ValueError:
            return 0.0

    def _on_close(self) -> None:
        stop_preview_process(self.preview_process)
        self.preview_process = None
        self.root.destroy()


def main() -> None:
    root = tk.Tk()
    SiteSearchDownloaderApp(root)
    root.mainloop()


if __name__ == "__main__":
    main()
