from __future__ import annotations

import queue
import threading
import tkinter as tk
from pathlib import Path
from tkinter import filedialog, ttk

from video_tools.service import DEFAULT_OUTPUT_DIR, VideoToolError, VideoToolService


class VideoToolsApp:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.title("APP2 - 本地视频处理工具")
        self.root.geometry("1180x760")
        self.root.minsize(1040, 680)

        self.service = VideoToolService()
        self.event_queue: queue.Queue[tuple[str, dict]] = queue.Queue()

        self.palette = {
            "bg": "#0f172a",
            "panel": "#111b30",
            "card": "#18243c",
            "card_alt": "#243552",
            "text": "#f8fafc",
            "muted": "#94a3b8",
            "accent": "#f59e0b",
            "accent_hover": "#fbbf24",
            "border": "#243247",
            "success": "#22c55e",
            "danger": "#ef4444",
        }

        self._build_style()
        self._build_variables()
        self._build_ui()
        self._update_ffmpeg_status()
        self.root.after(120, self._poll_worker_queue)

    def run(self) -> None:
        self.root.mainloop()

    def _build_style(self) -> None:
        self.root.configure(bg=self.palette["bg"])
        style = ttk.Style()
        style.theme_use("clam")

        style.configure("App.TFrame", background=self.palette["bg"])
        style.configure("Panel.TFrame", background=self.palette["panel"])
        style.configure("Card.TFrame", background=self.palette["card"])
        style.configure(
            "Title.TLabel",
            background=self.palette["bg"],
            foreground=self.palette["text"],
            font=("Segoe UI Semibold", 22),
        )
        style.configure(
            "Subtitle.TLabel",
            background=self.palette["bg"],
            foreground=self.palette["muted"],
            font=("Segoe UI", 10),
        )
        style.configure(
            "Section.TLabel",
            background=self.palette["card"],
            foreground=self.palette["text"],
            font=("Segoe UI Semibold", 12),
        )
        style.configure(
            "Body.TLabel",
            background=self.palette["card"],
            foreground=self.palette["muted"],
            font=("Segoe UI", 10),
        )
        style.configure(
            "Status.TLabel",
            background=self.palette["panel"],
            foreground=self.palette["muted"],
            font=("Segoe UI", 10),
        )
        style.configure(
            "Accent.TButton",
            background=self.palette["accent"],
            foreground="#111827",
            font=("Segoe UI Semibold", 10),
            borderwidth=0,
            focusthickness=0,
            padding=(16, 8),
        )
        style.map(
            "Accent.TButton",
            background=[("active", self.palette["accent_hover"]), ("disabled", "#475569")],
            foreground=[("disabled", "#cbd5e1")],
        )
        style.configure(
            "Ghost.TButton",
            background=self.palette["card_alt"],
            foreground=self.palette["text"],
            font=("Segoe UI", 10),
            borderwidth=0,
            focusthickness=0,
            padding=(12, 7),
        )
        style.map("Ghost.TButton", background=[("active", "#334155")])

        style.configure(
            "Modern.TEntry",
            fieldbackground="#dbe4f0",
            foreground="#0f172a",
            bordercolor=self.palette["border"],
            lightcolor=self.palette["border"],
            darkcolor=self.palette["border"],
            padding=(8, 6),
        )
        style.configure(
            "Modern.TNotebook",
            background=self.palette["bg"],
            borderwidth=0,
            tabmargins=(0, 0, 0, 0),
        )
        style.configure(
            "Modern.TNotebook.Tab",
            background=self.palette["card_alt"],
            foreground=self.palette["text"],
            padding=(16, 10),
            font=("Segoe UI Semibold", 10),
            borderwidth=0,
        )
        style.map(
            "Modern.TNotebook.Tab",
            background=[("selected", self.palette["accent"]), ("active", "#334155")],
            foreground=[("selected", "#111827")],
        )

    def _build_variables(self) -> None:
        self.output_root_var = tk.StringVar(value=str(DEFAULT_OUTPUT_DIR))
        self.ffmpeg_status_var = tk.StringVar(value="正在检测 ffmpeg / ffprobe...")
        self.global_status_var = tk.StringVar(value="准备就绪")

        self.clip_input_var = tk.StringVar()
        self.clip_output_var = tk.StringVar()
        self.clip_start_var = tk.StringVar()
        self.clip_end_var = tk.StringVar()
        self.clip_duration_var = tk.StringVar()
        self.clip_status_var = tk.StringVar(value="等待执行")
        self.clip_result_var = tk.StringVar(value="-")

        self.blur_input_var = tk.StringVar()
        self.blur_output_var = tk.StringVar()
        self.blur_x_var = tk.StringVar()
        self.blur_y_var = tk.StringVar()
        self.blur_width_var = tk.StringVar()
        self.blur_height_var = tk.StringVar()
        self.blur_start_var = tk.StringVar()
        self.blur_end_var = tk.StringVar()
        self.blur_strength_var = tk.StringVar(value="18")
        self.blur_status_var = tk.StringVar(value="等待执行")
        self.blur_result_var = tk.StringVar(value="-")

        self.meta_input_var = tk.StringVar()
        self.meta_status_var = tk.StringVar(value="等待读取")

    def _build_ui(self) -> None:
        shell = ttk.Frame(self.root, style="App.TFrame", padding=18)
        shell.pack(fill="both", expand=True)
        shell.columnconfigure(0, weight=1)
        shell.rowconfigure(2, weight=1)

        header = ttk.Frame(shell, style="App.TFrame")
        header.grid(row=0, column=0, sticky="ew")
        header.columnconfigure(0, weight=1)

        ttk.Label(header, text="APP2 - 本地视频处理工具", style="Title.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            header,
            text="独立于 APP 的本地视频后处理工具，复用现有 video_tools 和 agent_tooling 能力。",
            style="Subtitle.TLabel",
        ).grid(row=1, column=0, sticky="w", pady=(6, 0))

        top_bar = ttk.Frame(shell, style="Panel.TFrame", padding=(14, 12))
        top_bar.grid(row=1, column=0, sticky="ew", pady=(14, 12))
        top_bar.columnconfigure(1, weight=1)
        top_bar.columnconfigure(3, weight=1)

        ttk.Label(top_bar, text="统一输出目录", style="Status.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Entry(top_bar, textvariable=self.output_root_var, style="Modern.TEntry").grid(
            row=0, column=1, sticky="ew", padx=(10, 12)
        )
        ttk.Button(top_bar, text="选择目录", style="Ghost.TButton", command=self._choose_output_root).grid(
            row=0, column=2, sticky="ew"
        )
        ttk.Label(top_bar, textvariable=self.ffmpeg_status_var, style="Status.TLabel").grid(
            row=0, column=3, sticky="e", padx=(12, 0)
        )

        notebook = ttk.Notebook(shell, style="Modern.TNotebook")
        notebook.grid(row=2, column=0, sticky="nsew")

        self.clip_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=14)
        self.blur_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=14)
        self.meta_tab = ttk.Frame(notebook, style="Panel.TFrame", padding=14)

        notebook.add(self.clip_tab, text="视频裁剪")
        notebook.add(self.blur_tab, text="画面模糊")
        notebook.add(self.meta_tab, text="元信息查看")

        self._build_clip_tab(self.clip_tab)
        self._build_blur_tab(self.blur_tab)
        self._build_metadata_tab(self.meta_tab)

        footer = ttk.Frame(shell, style="Panel.TFrame", padding=(14, 10))
        footer.grid(row=3, column=0, sticky="ew", pady=(12, 0))
        footer.columnconfigure(0, weight=1)

        ttk.Label(footer, textvariable=self.global_status_var, style="Status.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            footer,
            text="输出文件会统一写入 processed_videos，并自动避免覆盖。",
            style="Status.TLabel",
        ).grid(row=0, column=1, sticky="e")

    def _build_clip_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        form = ttk.Frame(parent, style="Card.TFrame", padding=16)
        form.grid(row=0, column=0, sticky="ew")
        for col in range(4):
            form.columnconfigure(col, weight=1 if col in {1, 3} else 0)

        ttk.Label(form, text="视频裁剪", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            form,
            text="支持开始时间 + 结束时间，或开始时间 + 时长。输出为新文件，不覆盖原文件。",
            style="Body.TLabel",
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 14))

        self._add_labeled_entry(form, 2, "输入文件", self.clip_input_var)
        ttk.Button(form, text="选择文件", style="Ghost.TButton", command=lambda: self._choose_file(self.clip_input_var)).grid(
            row=2, column=2, sticky="ew", padx=(12, 0)
        )

        self._add_labeled_entry(form, 3, "输出文件名", self.clip_output_var, hint="可留空，自动生成")
        ttk.Button(
            form,
            text="建议文件名",
            style="Ghost.TButton",
            command=lambda: self._suggest_output_name(self.clip_input_var, self.clip_output_var, "_clip"),
        ).grid(row=3, column=2, sticky="ew", padx=(12, 0))

        self._add_time_row(
            form,
            row=4,
            title="开始时间",
            variable=self.clip_start_var,
            secondary_title="结束时间",
            secondary_variable=self.clip_end_var,
        )
        self._add_single_entry(form, row=5, title="时长", variable=self.clip_duration_var, hint="与结束时间二选一")

        action_row = ttk.Frame(form, style="Card.TFrame")
        action_row.grid(row=6, column=0, columnspan=4, sticky="ew", pady=(14, 0))
        action_row.columnconfigure(1, weight=1)
        ttk.Button(action_row, text="执行裁剪", style="Accent.TButton", command=self._handle_clip).grid(row=0, column=0)
        ttk.Label(action_row, textvariable=self.clip_status_var, style="Body.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))

        result = ttk.Frame(parent, style="Card.TFrame", padding=16)
        result.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        result.columnconfigure(0, weight=1)

        ttk.Label(result, text="结果", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(result, textvariable=self.clip_result_var, style="Body.TLabel", wraplength=980, justify="left").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )

    def _build_blur_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        form = ttk.Frame(parent, style="Card.TFrame", padding=16)
        form.grid(row=0, column=0, sticky="ew")
        for col in range(4):
            form.columnconfigure(col, weight=1 if col in {1, 3} else 0)

        ttk.Label(form, text="画面模糊", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            form,
            text="仅用于对用户指定的矩形区域打码，不包含去水印或自动识别。",
            style="Body.TLabel",
        ).grid(row=1, column=0, columnspan=4, sticky="w", pady=(4, 14))

        self._add_labeled_entry(form, 2, "输入文件", self.blur_input_var)
        ttk.Button(form, text="选择文件", style="Ghost.TButton", command=lambda: self._choose_file(self.blur_input_var)).grid(
            row=2, column=2, sticky="ew", padx=(12, 0)
        )

        self._add_labeled_entry(form, 3, "输出文件名", self.blur_output_var, hint="可留空，自动生成")
        ttk.Button(
            form,
            text="建议文件名",
            style="Ghost.TButton",
            command=lambda: self._suggest_output_name(self.blur_input_var, self.blur_output_var, "_blur"),
        ).grid(row=3, column=2, sticky="ew", padx=(12, 0))

        self._add_coordinate_row(form, row=4)
        self._add_coordinate_size_row(form, row=5)
        self._add_time_row(
            form,
            row=6,
            title="开始时间",
            variable=self.blur_start_var,
            secondary_title="结束时间",
            secondary_variable=self.blur_end_var,
            optional=True,
        )
        self._add_single_entry(form, row=7, title="模糊强度", variable=self.blur_strength_var, hint="1 - 64，默认 18")

        action_row = ttk.Frame(form, style="Card.TFrame")
        action_row.grid(row=8, column=0, columnspan=4, sticky="ew", pady=(14, 0))
        action_row.columnconfigure(1, weight=1)
        ttk.Button(action_row, text="执行模糊", style="Accent.TButton", command=self._handle_blur).grid(row=0, column=0)
        ttk.Label(action_row, textvariable=self.blur_status_var, style="Body.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))

        result = ttk.Frame(parent, style="Card.TFrame", padding=16)
        result.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        result.columnconfigure(0, weight=1)

        ttk.Label(result, text="结果", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(result, textvariable=self.blur_result_var, style="Body.TLabel", wraplength=980, justify="left").grid(
            row=1, column=0, sticky="w", pady=(8, 0)
        )

    def _build_metadata_tab(self, parent: ttk.Frame) -> None:
        parent.columnconfigure(0, weight=1)
        parent.rowconfigure(1, weight=1)

        form = ttk.Frame(parent, style="Card.TFrame", padding=16)
        form.grid(row=0, column=0, sticky="ew")
        form.columnconfigure(1, weight=1)

        ttk.Label(form, text="元信息查看", style="Section.TLabel").grid(row=0, column=0, sticky="w")
        ttk.Label(
            form,
            text="读取本地视频的分辨率、时长、码率、帧率、编码格式和文件大小。",
            style="Body.TLabel",
        ).grid(row=1, column=0, columnspan=3, sticky="w", pady=(4, 14))

        ttk.Label(form, text="输入文件", style="Body.TLabel").grid(row=2, column=0, sticky="w")
        ttk.Entry(form, textvariable=self.meta_input_var, style="Modern.TEntry").grid(row=2, column=1, sticky="ew", padx=(10, 12))
        ttk.Button(form, text="选择文件", style="Ghost.TButton", command=lambda: self._choose_file(self.meta_input_var)).grid(
            row=2, column=2, sticky="ew"
        )

        action_row = ttk.Frame(form, style="Card.TFrame")
        action_row.grid(row=3, column=0, columnspan=3, sticky="ew", pady=(14, 0))
        action_row.columnconfigure(1, weight=1)
        ttk.Button(action_row, text="读取元信息", style="Accent.TButton", command=self._handle_metadata).grid(row=0, column=0)
        ttk.Label(action_row, textvariable=self.meta_status_var, style="Body.TLabel").grid(row=0, column=1, sticky="w", padx=(12, 0))

        result = ttk.Frame(parent, style="Card.TFrame", padding=16)
        result.grid(row=1, column=0, sticky="nsew", pady=(12, 0))
        result.columnconfigure(1, weight=1)

        ttk.Label(result, text="元信息", style="Section.TLabel").grid(row=0, column=0, sticky="w")

        self.metadata_value_vars = {
            "width": tk.StringVar(value="-"),
            "height": tk.StringVar(value="-"),
            "duration": tk.StringVar(value="-"),
            "bitrate": tk.StringVar(value="-"),
            "fps": tk.StringVar(value="-"),
            "video_codec": tk.StringVar(value="-"),
            "audio_codec": tk.StringVar(value="-"),
            "file_size": tk.StringVar(value="-"),
            "format_name": tk.StringVar(value="-"),
        }

        labels = [
            ("width", "宽度"),
            ("height", "高度"),
            ("duration", "时长"),
            ("bitrate", "码率"),
            ("fps", "帧率"),
            ("video_codec", "视频编码"),
            ("audio_codec", "音频编码"),
            ("file_size", "文件大小"),
            ("format_name", "封装格式"),
        ]
        for index, (key, title) in enumerate(labels, start=1):
            ttk.Label(result, text=title, style="Body.TLabel").grid(row=index, column=0, sticky="w", pady=(8, 0))
            ttk.Label(result, textvariable=self.metadata_value_vars[key], style="Section.TLabel").grid(
                row=index, column=1, sticky="w", pady=(8, 0), padx=(18, 0)
            )

    def _add_labeled_entry(self, parent: ttk.Frame, row: int, title: str, variable: tk.StringVar, hint: str = "") -> None:
        ttk.Label(parent, text=title, style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=variable, style="Modern.TEntry").grid(
            row=row, column=1, sticky="ew", padx=(10, 12), pady=(0, 10)
        )
        if hint:
            ttk.Label(parent, text=hint, style="Body.TLabel").grid(row=row, column=3, sticky="w", pady=(0, 10))

    def _add_single_entry(self, parent: ttk.Frame, row: int, title: str, variable: tk.StringVar, hint: str = "") -> None:
        ttk.Label(parent, text=title, style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=variable, style="Modern.TEntry").grid(
            row=row, column=1, sticky="ew", padx=(10, 12), pady=(0, 10)
        )
        if hint:
            ttk.Label(parent, text=hint, style="Body.TLabel").grid(row=row, column=3, sticky="w", pady=(0, 10))

    def _add_time_row(
        self,
        parent: ttk.Frame,
        *,
        row: int,
        title: str,
        variable: tk.StringVar,
        secondary_title: str,
        secondary_variable: tk.StringVar,
        optional: bool = False,
    ) -> None:
        ttk.Label(parent, text=title, style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=variable, style="Modern.TEntry").grid(
            row=row, column=1, sticky="ew", padx=(10, 12), pady=(0, 10)
        )
        label_text = f"{secondary_title}{'（可选）' if optional else ''}"
        ttk.Label(parent, text=label_text, style="Body.TLabel").grid(row=row, column=2, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=secondary_variable, style="Modern.TEntry").grid(
            row=row, column=3, sticky="ew", padx=(10, 0), pady=(0, 10)
        )

    def _add_coordinate_row(self, parent: ttk.Frame, row: int) -> None:
        ttk.Label(parent, text="x", style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=self.blur_x_var, style="Modern.TEntry").grid(
            row=row, column=1, sticky="ew", padx=(10, 12), pady=(0, 10)
        )
        ttk.Label(parent, text="y", style="Body.TLabel").grid(row=row, column=2, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=self.blur_y_var, style="Modern.TEntry").grid(
            row=row, column=3, sticky="ew", padx=(10, 0), pady=(0, 10)
        )

    def _add_coordinate_size_row(self, parent: ttk.Frame, row: int) -> None:
        ttk.Label(parent, text="width", style="Body.TLabel").grid(row=row, column=0, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=self.blur_width_var, style="Modern.TEntry").grid(
            row=row, column=1, sticky="ew", padx=(10, 12), pady=(0, 10)
        )
        ttk.Label(parent, text="height", style="Body.TLabel").grid(row=row, column=2, sticky="w", pady=(0, 10))
        ttk.Entry(parent, textvariable=self.blur_height_var, style="Modern.TEntry").grid(
            row=row, column=3, sticky="ew", padx=(10, 0), pady=(0, 10)
        )

    def _choose_file(self, target_var: tk.StringVar) -> None:
        path = filedialog.askopenfilename(
            title="选择视频文件",
            filetypes=[("Video Files", "*.mp4 *.mov *.mkv *.avi *.webm *.m4v"), ("All Files", "*.*")],
        )
        if path:
            target_var.set(path)

    def _choose_output_root(self) -> None:
        path = filedialog.askdirectory(title="选择统一输出目录")
        if path:
            self.output_root_var.set(path)
            self.service.output_dir = Path(path)
            self.global_status_var.set(f"输出目录已更新为: {path}")

    def _suggest_output_name(self, input_var: tk.StringVar, output_var: tk.StringVar, suffix: str) -> None:
        source = Path((input_var.get() or "").strip())
        if source.name:
            output_var.set(f"{source.stem}{suffix}{source.suffix or '.mp4'}")

    def _handle_clip(self) -> None:
        payload = {
            "input_path": self.clip_input_var.get().strip(),
            "output_path": self.clip_output_var.get().strip(),
            "start_time": self.clip_start_var.get().strip(),
            "end_time": self.clip_end_var.get().strip(),
            "duration": self.clip_duration_var.get().strip(),
        }
        self.clip_status_var.set("处理中...")
        self.clip_result_var.set("-")
        self.global_status_var.set("正在执行视频裁剪...")
        self._start_worker("clip", payload)

    def _handle_blur(self) -> None:
        payload = {
            "input_path": self.blur_input_var.get().strip(),
            "output_path": self.blur_output_var.get().strip(),
            "x": self.blur_x_var.get().strip(),
            "y": self.blur_y_var.get().strip(),
            "width": self.blur_width_var.get().strip(),
            "height": self.blur_height_var.get().strip(),
            "start_time": self.blur_start_var.get().strip(),
            "end_time": self.blur_end_var.get().strip(),
            "blur_strength": self.blur_strength_var.get().strip(),
        }
        self.blur_status_var.set("处理中...")
        self.blur_result_var.set("-")
        self.global_status_var.set("正在执行画面模糊...")
        self._start_worker("blur", payload)

    def _handle_metadata(self) -> None:
        payload = {"input_path": self.meta_input_var.get().strip()}
        self.meta_status_var.set("读取中...")
        self.global_status_var.set("正在读取视频元信息...")
        self._start_worker("metadata", payload)

    def _start_worker(self, task_type: str, payload: dict) -> None:
        thread = threading.Thread(target=self._run_task, args=(task_type, payload), daemon=True)
        thread.start()

    def _run_task(self, task_type: str, payload: dict) -> None:
        try:
            self.service.output_dir = Path(self.output_root_var.get().strip() or DEFAULT_OUTPUT_DIR)
            if task_type == "clip":
                result = self.service.clip_video(**payload)
            elif task_type == "blur":
                payload = self._normalize_blur_payload(payload)
                result = self.service.blur_video_region(**payload)
            elif task_type == "metadata":
                result = self.service.get_video_metadata(**payload)
            else:
                raise VideoToolError(f"Unsupported task type: {task_type}")
            self.event_queue.put((task_type, {"success": True, "result": result}))
        except Exception as exc:
            self.event_queue.put((task_type, {"success": False, "error": str(exc)}))

    def _normalize_blur_payload(self, payload: dict) -> dict:
        normalized = dict(payload)
        for key in ("x", "y", "width", "height"):
            normalized[key] = int(normalized[key])
        if normalized.get("blur_strength") not in (None, ""):
            normalized["blur_strength"] = float(normalized["blur_strength"])
        else:
            normalized["blur_strength"] = None
        if not normalized.get("start_time"):
            normalized["start_time"] = None
        if not normalized.get("end_time"):
            normalized["end_time"] = None
        return normalized

    def _poll_worker_queue(self) -> None:
        try:
            while True:
                task_type, payload = self.event_queue.get_nowait()
                self._handle_worker_result(task_type, payload)
        except queue.Empty:
            pass
        self.root.after(120, self._poll_worker_queue)

    def _handle_worker_result(self, task_type: str, payload: dict) -> None:
        if not payload["success"]:
            self.global_status_var.set(f"执行失败: {payload['error']}")
            if task_type == "clip":
                self.clip_status_var.set("执行失败")
                self.clip_result_var.set(payload["error"])
            elif task_type == "blur":
                self.blur_status_var.set("执行失败")
                self.blur_result_var.set(payload["error"])
            elif task_type == "metadata":
                self.meta_status_var.set("读取失败")
                for value_var in self.metadata_value_vars.values():
                    value_var.set("-")
            return

        result = payload["result"]
        self.global_status_var.set(result.get("message", "执行完成"))
        if task_type == "clip":
            self.clip_status_var.set("裁剪完成")
            self.clip_result_var.set(
                f"输出文件: {result['output_path']}\n裁剪时长: {result['clip_duration']} 秒\n提示: {result['message']}"
            )
        elif task_type == "blur":
            self.blur_status_var.set("模糊完成")
            self.blur_result_var.set(
                f"输出文件: {result['output_path']}\n区域: {result['region']}\n时间范围: {result['time_range']}\n提示: {result['message']}"
            )
        elif task_type == "metadata":
            self.meta_status_var.set("读取完成")
            self._apply_metadata_result(result)

    def _apply_metadata_result(self, result: dict) -> None:
        self.metadata_value_vars["width"].set(str(result.get("width", "-")))
        self.metadata_value_vars["height"].set(str(result.get("height", "-")))
        self.metadata_value_vars["duration"].set(f"{result.get('duration', '-')} s")
        self.metadata_value_vars["bitrate"].set(self._format_bitrate(result.get("bitrate")))
        self.metadata_value_vars["fps"].set(str(result.get("fps", "-")))
        self.metadata_value_vars["video_codec"].set(str(result.get("video_codec", "-")))
        self.metadata_value_vars["audio_codec"].set(str(result.get("audio_codec", "-") or "-"))
        self.metadata_value_vars["file_size"].set(self._format_file_size(result.get("file_size")))
        self.metadata_value_vars["format_name"].set(str(result.get("format_name", "-")))

    def _format_bitrate(self, bitrate: int | None) -> str:
        if not bitrate:
            return "-"
        return f"{round(bitrate / 1000, 1)} kbps"

    def _format_file_size(self, file_size: int | None) -> str:
        if not file_size:
            return "-"
        units = ["B", "KB", "MB", "GB", "TB"]
        size = float(file_size)
        for unit in units:
            if size < 1024 or unit == units[-1]:
                return f"{size:.2f} {unit}"
            size /= 1024
        return f"{file_size} B"

    def _update_ffmpeg_status(self) -> None:
        detection = self.service.detect_ffmpeg()
        if detection["success"]:
            self.ffmpeg_status_var.set("ffmpeg 已就绪")
        else:
            self.ffmpeg_status_var.set("未检测到 ffmpeg")


def main() -> None:
    app = VideoToolsApp()
    app.run()


if __name__ == "__main__":
    main()
