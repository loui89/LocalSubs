"""Burn an .ass subtitle file onto a video using FFmpeg + libass.

Keeps the original video's resolution and orientation (vertical or
horizontal) and never re-encodes the audio.
"""

from __future__ import annotations

import json
import os
import subprocess
from pathlib import Path
from typing import Callable

from localsubs.audio import check_ffmpeg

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
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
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


def probe_duration(video_path: Path) -> float:
    cmd = [
        FFPROBE_BIN, "-v", "error",
        "-show_entries", "format=duration",
        "-of", "default=noprint_wrappers=1:nokey=1",
        str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    try:
        return float(result.stdout.strip())
    except ValueError:
        return 0.0


def burn_subtitles(
    video_path: Path,
    ass_path: Path,
    output_path: Path,
    fonts_dir: Path,
    on_progress: Callable[[float], None] | None = None,
) -> Path:
    """Burn ass_path onto video_path, writing an MP4 to output_path.

    The original video file is never modified. Audio is copied as-is.
    `on_progress`, if given, receives a fraction from 0 to 1 while FFmpeg works.
    """
    check_ffmpeg()
    output_path.parent.mkdir(parents=True, exist_ok=True)

    work_dir = ass_path.parent
    # FFmpeg filter arguments treat backslashes as escapes, so Windows paths go as forward slashes.
    fonts_dir_rel = Path(os.path.relpath(fonts_dir.resolve(), start=work_dir.resolve())).as_posix()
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
    if on_progress is None:
        result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace", cwd=work_dir)
        returncode, stderr = result.returncode, result.stderr
    else:
        returncode, stderr = _run_with_progress(cmd, work_dir, probe_duration(video_path), on_progress)
    if returncode != 0:
        raise BurnError(
            f"FFmpeg no pudo quemar los subtitulos sobre '{video_path.name}'.\n"
            f"Detalle:\n{stderr[-2000:]}"
        )
    return output_path


def _run_with_progress(
    cmd: list[str], cwd: Path, duration: float, on_progress: Callable[[float], None]
) -> tuple[int, str]:
    """Run FFmpeg reading its machine-readable progress from stdout."""
    import tempfile

    cmd = cmd[:1] + ["-progress", "pipe:1", "-nostats"] + cmd[1:]
    with tempfile.TemporaryFile(mode="w+", encoding="utf-8", errors="replace") as err:
        proc = subprocess.Popen(cmd, cwd=cwd, stdout=subprocess.PIPE, stderr=err, text=True, encoding="utf-8", errors="replace")
        assert proc.stdout is not None
        for line in proc.stdout:
            key, _, value = line.strip().partition("=")
            if key == "out_time_us" and duration > 0:
                try:
                    on_progress(min(1.0, int(value) / 1_000_000 / duration))
                except ValueError:
                    pass
        proc.wait()
        err.seek(0)
        return proc.returncode, err.read()
