from __future__ import annotations

import json
import math
import os
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = PROJECT_ROOT / "processed_videos"


class VideoToolError(Exception):
    """Raised when a video processing request cannot be completed safely."""


@dataclass
class VideoMetadata:
    width: int
    height: int
    duration: float
    bitrate: int | None
    fps: float | None
    video_codec: str
    audio_codec: str
    file_size: int
    format_name: str

    def to_dict(self) -> dict[str, Any]:
        return {
            "success": True,
            "width": self.width,
            "height": self.height,
            "duration": round(self.duration, 3),
            "bitrate": self.bitrate,
            "fps": round(self.fps, 3) if self.fps is not None else None,
            "video_codec": self.video_codec,
            "audio_codec": self.audio_codec,
            "file_size": self.file_size,
            "format_name": self.format_name,
        }


class VideoToolService:
    def __init__(self, output_dir: str | Path | None = None) -> None:
        self.output_dir = Path(output_dir) if output_dir else DEFAULT_OUTPUT_DIR

    def get_video_metadata(self, input_path: str) -> dict[str, Any]:
        source_path = self._resolve_input_path(input_path)
        self._ensure_ffmpeg_installed()
        metadata = self._probe_metadata(source_path)
        payload = metadata.to_dict()
        payload["input_path"] = str(source_path)
        return payload

    def clip_video(
        self,
        input_path: str,
        output_path: str,
        start_time: str | int | float,
        end_time: str | int | float | None = None,
        duration: str | int | float | None = None,
    ) -> dict[str, Any]:
        source_path = self._resolve_input_path(input_path)
        self._ensure_ffmpeg_installed()
        metadata = self._probe_metadata(source_path)

        start_seconds = self._parse_time_value(start_time, "start_time")
        if start_seconds < 0:
            raise VideoToolError("start_time must be greater than or equal to 0.")
        if start_seconds >= metadata.duration:
            raise VideoToolError("start_time must be smaller than the source video duration.")

        has_end_time = end_time not in (None, "")
        has_duration = duration not in (None, "")
        if has_end_time == has_duration:
            raise VideoToolError("Provide either end_time or duration, but not both.")

        if has_end_time:
            end_seconds = self._parse_time_value(end_time, "end_time")
            if end_seconds <= start_seconds:
                raise VideoToolError("end_time must be greater than start_time.")
            clip_duration = end_seconds - start_seconds
        else:
            clip_duration = self._parse_time_value(duration, "duration")
            if clip_duration <= 0:
                raise VideoToolError("duration must be greater than 0.")
            end_seconds = start_seconds + clip_duration

        if end_seconds > metadata.duration:
            raise VideoToolError("The requested clip range exceeds the source video duration.")

        target_path = self._build_output_path(source_path, output_path, suffix="_clip")
        command = [
            self._ffmpeg_path(),
            "-y",
            "-i",
            str(source_path),
            "-ss",
            self._format_ffmpeg_time(start_seconds),
            "-t",
            self._format_ffmpeg_time(clip_duration),
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "aac",
            "-movflags",
            "+faststart",
            str(target_path),
        ]
        self._run_command(command, "clip the video")

        return {
            "success": True,
            "output_path": str(target_path),
            "clip_duration": round(clip_duration, 3),
            "message": "Video clip created successfully.",
        }

    def blur_video_region(
        self,
        input_path: str,
        output_path: str,
        x: int,
        y: int,
        width: int,
        height: int,
        start_time: str | int | float | None = None,
        end_time: str | int | float | None = None,
        blur_strength: int | float | None = None,
    ) -> dict[str, Any]:
        source_path = self._resolve_input_path(input_path)
        self._ensure_ffmpeg_installed()
        metadata = self._probe_metadata(source_path)

        region = self._validate_region(x, y, width, height, metadata.width, metadata.height)
        time_range = self._normalize_optional_time_range(start_time, end_time, metadata.duration)
        blur_radius = self._normalize_blur_strength(blur_strength)
        target_path = self._build_output_path(source_path, output_path, suffix="_blur")

        overlay_filter = f"overlay={region['x']}:{region['y']}"
        if time_range:
            overlay_filter += f":enable='between(t,{time_range['start']},{time_range['end']})'"

        filter_complex = (
            f"[0:v]split=2[main][blur_src];"
            f"[blur_src]crop={region['width']}:{region['height']}:{region['x']}:{region['y']},"
            f"boxblur=luma_radius={blur_radius}:luma_power=1[blurred];"
            f"[main][blurred]{overlay_filter}[v]"
        )

        command = [
            self._ffmpeg_path(),
            "-y",
            "-i",
            str(source_path),
            "-filter_complex",
            filter_complex,
            "-map",
            "[v]",
            "-map",
            "0:a?",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-crf",
            "23",
            "-c:a",
            "copy",
            "-movflags",
            "+faststart",
            str(target_path),
        ]
        self._run_command(command, "blur the selected region")

        return {
            "success": True,
            "output_path": str(target_path),
            "region": region,
            "time_range": time_range or {"start": 0.0, "end": round(metadata.duration, 3)},
            "message": "Blurred video created successfully.",
        }

    def detect_ffmpeg(self) -> dict[str, Any]:
        ffmpeg = shutil.which("ffmpeg")
        ffprobe = shutil.which("ffprobe")
        return {
            "success": bool(ffmpeg and ffprobe),
            "ffmpeg_path": ffmpeg or "",
            "ffprobe_path": ffprobe or "",
            "message": "ffmpeg is available." if ffmpeg and ffprobe else "ffmpeg or ffprobe was not found in PATH.",
        }

    def _resolve_input_path(self, input_path: str) -> Path:
        normalized = (input_path or "").strip().strip('"')
        if not normalized:
            raise VideoToolError("input_path is required.")

        source_path = Path(normalized).expanduser()
        if not source_path.is_absolute():
            source_path = (PROJECT_ROOT / source_path).resolve()
        else:
            source_path = source_path.resolve()

        if not source_path.exists():
            raise VideoToolError(f"Input file does not exist: {source_path}")
        if not source_path.is_file():
            raise VideoToolError(f"Input path is not a file: {source_path}")
        return source_path

    def _ensure_ffmpeg_installed(self) -> None:
        if not shutil.which("ffmpeg") or not shutil.which("ffprobe"):
            raise VideoToolError(
                "ffmpeg and ffprobe are required but were not found in PATH. "
                "Please install ffmpeg and ensure both commands are available."
            )

    def _probe_metadata(self, source_path: Path) -> VideoMetadata:
        command = [
            self._ffprobe_path(),
            "-v",
            "error",
            "-print_format",
            "json",
            "-show_format",
            "-show_streams",
            str(source_path),
        ]
        completed = self._run_command(command, "probe video metadata", capture_output=True)
        try:
            payload = json.loads(completed.stdout)
        except json.JSONDecodeError as exc:
            raise VideoToolError("ffprobe returned invalid JSON metadata.") from exc

        streams = payload.get("streams", [])
        format_info = payload.get("format", {})
        video_stream = next((stream for stream in streams if stream.get("codec_type") == "video"), None)
        audio_stream = next((stream for stream in streams if stream.get("codec_type") == "audio"), None)
        if not video_stream:
            raise VideoToolError("No video stream was found in the input file.")

        width = int(video_stream.get("width") or 0)
        height = int(video_stream.get("height") or 0)
        duration = float(format_info.get("duration") or video_stream.get("duration") or 0.0)
        bitrate = self._safe_int(format_info.get("bit_rate"))
        fps = self._parse_fps(video_stream.get("avg_frame_rate") or video_stream.get("r_frame_rate"))
        file_size = self._safe_int(format_info.get("size")) or source_path.stat().st_size
        video_codec = video_stream.get("codec_name") or "unknown"
        audio_codec = audio_stream.get("codec_name") if audio_stream else ""
        format_name = format_info.get("format_name") or source_path.suffix.lstrip(".")

        return VideoMetadata(
            width=width,
            height=height,
            duration=duration,
            bitrate=bitrate,
            fps=fps,
            video_codec=video_codec,
            audio_codec=audio_codec,
            file_size=file_size,
            format_name=format_name,
        )

    def _build_output_path(self, source_path: Path, output_path: str, suffix: str) -> Path:
        self.output_dir.mkdir(parents=True, exist_ok=True)
        provided = Path((output_path or "").strip()) if (output_path or "").strip() else Path(source_path.name)
        base_name = provided.name or source_path.name
        stem = Path(base_name).stem or source_path.stem
        extension = Path(base_name).suffix or source_path.suffix or ".mp4"
        candidate = self.output_dir / f"{stem}{suffix}{extension}"

        counter = 1
        while candidate.exists():
            candidate = self.output_dir / f"{stem}{suffix}_{counter}{extension}"
            counter += 1
        return candidate

    def _validate_region(
        self,
        x: int,
        y: int,
        width: int,
        height: int,
        video_width: int,
        video_height: int,
    ) -> dict[str, int]:
        try:
            region = {
                "x": int(x),
                "y": int(y),
                "width": int(width),
                "height": int(height),
            }
        except (TypeError, ValueError) as exc:
            raise VideoToolError("x, y, width and height must be integers.") from exc

        if region["x"] < 0 or region["y"] < 0:
            raise VideoToolError("x and y must be greater than or equal to 0.")
        if region["width"] <= 0 or region["height"] <= 0:
            raise VideoToolError("width and height must be greater than 0.")
        if region["x"] + region["width"] > video_width or region["y"] + region["height"] > video_height:
            raise VideoToolError("The selected blur region exceeds the video frame bounds.")
        return region

    def _normalize_optional_time_range(
        self,
        start_time: str | int | float | None,
        end_time: str | int | float | None,
        max_duration: float,
    ) -> dict[str, float] | None:
        if start_time in (None, "") and end_time in (None, ""):
            return None
        if start_time in (None, "") or end_time in (None, ""):
            raise VideoToolError("start_time and end_time must be provided together for partial blur.")

        start_seconds = self._parse_time_value(start_time, "start_time")
        end_seconds = self._parse_time_value(end_time, "end_time")
        if start_seconds < 0 or end_seconds <= start_seconds:
            raise VideoToolError("Invalid time range for blur. Ensure end_time is greater than start_time.")
        if end_seconds > max_duration:
            raise VideoToolError("The blur time range exceeds the source video duration.")
        return {
            "start": round(start_seconds, 3),
            "end": round(end_seconds, 3),
        }

    def _normalize_blur_strength(self, blur_strength: int | float | None) -> int:
        if blur_strength in (None, ""):
            return 18
        try:
            value = int(float(blur_strength))
        except (TypeError, ValueError) as exc:
            raise VideoToolError("blur_strength must be a number.") from exc
        if value < 1 or value > 64:
            raise VideoToolError("blur_strength must be between 1 and 64.")
        return value

    def _parse_time_value(self, value: str | int | float | None, field_name: str) -> float:
        if value in (None, ""):
            raise VideoToolError(f"{field_name} is required.")
        if isinstance(value, (int, float)):
            seconds = float(value)
        else:
            text = str(value).strip()
            if not text:
                raise VideoToolError(f"{field_name} is required.")
            if ":" not in text:
                try:
                    seconds = float(text)
                except ValueError as exc:
                    raise VideoToolError(
                        f"{field_name} must be seconds or HH:MM:SS(.ms) format."
                    ) from exc
            else:
                parts = text.split(":")
                if len(parts) > 3:
                    raise VideoToolError(f"{field_name} has an invalid HH:MM:SS format.")
                try:
                    numbers = [float(part) for part in parts]
                except ValueError as exc:
                    raise VideoToolError(f"{field_name} has an invalid HH:MM:SS format.") from exc

                while len(numbers) < 3:
                    numbers.insert(0, 0.0)
                hours, minutes, seconds_value = numbers
                seconds = (hours * 3600) + (minutes * 60) + seconds_value

        if math.isnan(seconds) or math.isinf(seconds):
            raise VideoToolError(f"{field_name} is invalid.")
        return float(seconds)

    def _format_ffmpeg_time(self, seconds: float) -> str:
        return f"{seconds:.3f}"

    def _run_command(
        self,
        command: list[str],
        action: str,
        *,
        capture_output: bool = True,
    ) -> subprocess.CompletedProcess[str]:
        try:
            completed = subprocess.run(
                command,
                capture_output=capture_output,
                text=True,
                check=False,
                encoding="utf-8",
                errors="replace",
            )
        except FileNotFoundError as exc:
            raise VideoToolError(
                "ffmpeg or ffprobe command was not found. Please verify the installation."
            ) from exc

        if completed.returncode != 0:
            stderr = (completed.stderr or "").strip()
            if not stderr:
                stderr = f"Unknown error while trying to {action}."
            raise VideoToolError(f"Failed to {action}: {stderr}")
        return completed

    def _ffmpeg_path(self) -> str:
        return shutil.which("ffmpeg") or "ffmpeg"

    def _ffprobe_path(self) -> str:
        return shutil.which("ffprobe") or "ffprobe"

    def _parse_fps(self, value: str | None) -> float | None:
        if not value or value in {"0/0", "N/A"}:
            return None
        if "/" in value:
            numerator, denominator = value.split("/", 1)
            try:
                denominator_value = float(denominator)
                if denominator_value == 0:
                    return None
                return float(numerator) / denominator_value
            except ValueError:
                return None
        try:
            return float(value)
        except ValueError:
            return None

    def _safe_int(self, value: Any) -> int | None:
        if value in (None, "", "N/A"):
            return None
        try:
            return int(value)
        except (TypeError, ValueError):
            return None
