"""Burn an .ass subtitle file onto a video using FFmpeg + libass.

Keeps the original video's resolution and orientation (vertical or
horizontal) and never re-encodes the audio.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path

from rotulo.audio import check_ffmpeg

FFPROBE_BIN = "ffprobe"
FFMPEG_BIN = "ffmpeg"


class BurnError(RuntimeError):
    pass


def probe_video_dimensions(video_path: Path) -> tuple[int, int]:
    """Return (width, height) as actually displayed, accounting for rotation
    metadata (common in videos recorded with a phone in portrait mode).
    """
    cmd = [
        FFPROBE_BIN,
        "-v", "error",
        "-select_streams", "v:0",
        "-show_entries", "stream=width,height:stream_tags=rotate:stream_side_data=rotation",
        "-of", "json",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise BurnError(
            f"No se pudo leer la resolucion de '{video_path.name}' con ffprobe.\n"
            f"Detalle:\n{result.stderr[-2000:]}"
        )

    data = json.loads(result.stdout)
    streams = data.get("streams") or []
    if not streams:
        raise BurnError(f"'{video_path.name}' no tiene una pista de video legible.")
    stream = streams[0]
    width = int(stream["width"])
    height = int(stream["height"])

    rotation = 0
    rotate_tag = stream.get("tags", {}).get("rotate")
    if rotate_tag is not None:
        rotation = int(rotate_tag)
    for side_data in stream.get("side_data_list", []):
        if "rotation" in side_data:
            rotation = int(side_data["rotation"])

    if abs(rotation) % 180 == 90:
        width, height = height, width

    return width, height


def burn_subtitles(
    video_path: Path,
    ass_path: Path,
    output_path: Path,
    fonts_dir: Path,
) -> Path:
    """Burn ass_path onto video_path, writing an MP4 to output_path.

    The original video file is never modified. Audio is copied as-is.
    """
    check_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    work_dir = ass_path.parent
    fonts_dir_rel = os.path.relpath(fonts_dir.resolve(), start=work_dir.resolve())
    filter_arg = f"ass={ass_path.name}:fontsdir={fonts_dir_rel}"

    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i", str(video_path.resolve()),
        "-vf", filter_arg,
        "-c:v", "libx264",
        "-preset", "medium",
        "-crf", "18",
        "-pix_fmt", "yuv420p",
        "-c:a", "copy",
        str(output_path.resolve()),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, cwd=work_dir)
    if result.returncode != 0:
        raise BurnError(
            f"FFmpeg no pudo quemar los subtitulos sobre '{video_path.name}'.\n"
            f"Detalle:\n{result.stderr[-2000:]}"
        )
    return output_path
