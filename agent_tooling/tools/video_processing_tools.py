from __future__ import annotations

from agent_tooling.decorators import mcp_tool
from agent_tooling.runtime import get_tool_service


@mcp_tool(
    name="clip_video",
    description="Create a new clipped video file from a user-owned local video.",
    category="video_processing",
    tags=["video", "clip", "ffmpeg"],
    input_schema={
        "type": "object",
        "properties": {
            "input_path": {"type": "string"},
            "output_path": {"type": "string"},
            "start_time": {"oneOf": [{"type": "string"}, {"type": "number"}]},
            "end_time": {"oneOf": [{"type": "string"}, {"type": "number"}]},
            "duration": {"oneOf": [{"type": "string"}, {"type": "number"}]},
        },
        "required": ["input_path", "output_path", "start_time"],
        "additionalProperties": False,
    },
)
def clip_video(input_path: str, output_path: str, start_time, end_time=None, duration=None):
    return get_tool_service().clip_video(
        input_path=input_path,
        output_path=output_path,
        start_time=start_time,
        end_time=end_time,
        duration=duration,
    )


@mcp_tool(
    name="blur_video_region",
    description="Blur a user-selected region of a local video and save the result as a new file.",
    category="video_processing",
    tags=["video", "blur", "ffmpeg"],
    input_schema={
        "type": "object",
        "properties": {
            "input_path": {"type": "string"},
            "output_path": {"type": "string"},
            "x": {"type": "integer"},
            "y": {"type": "integer"},
            "width": {"type": "integer"},
            "height": {"type": "integer"},
            "start_time": {"oneOf": [{"type": "string"}, {"type": "number"}]},
            "end_time": {"oneOf": [{"type": "string"}, {"type": "number"}]},
            "blur_strength": {"oneOf": [{"type": "integer"}, {"type": "number"}], "default": 18},
        },
        "required": ["input_path", "output_path", "x", "y", "width", "height"],
        "additionalProperties": False,
    },
)
def blur_video_region(
    input_path: str,
    output_path: str,
    x: int,
    y: int,
    width: int,
    height: int,
    start_time=None,
    end_time=None,
    blur_strength=None,
):
    return get_tool_service().blur_video_region(
        input_path=input_path,
        output_path=output_path,
        x=x,
        y=y,
        width=width,
        height=height,
        start_time=start_time,
        end_time=end_time,
        blur_strength=blur_strength,
    )


@mcp_tool(
    name="get_video_metadata",
    description="Return structured metadata for a local video file using ffprobe.",
    category="video_processing",
    tags=["video", "metadata", "ffprobe"],
    input_schema={
        "type": "object",
        "properties": {"input_path": {"type": "string"}},
        "required": ["input_path"],
        "additionalProperties": False,
    },
)
def get_video_metadata(input_path: str):
    return get_tool_service().get_video_metadata(input_path=input_path)
