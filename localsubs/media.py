"""Light media the interface needs, made once per video with FFmpeg:

- a small preview copy (720p H.264) that any browser plays smoothly,
- the audio waveform for the timeline,
- a row of thumbnails for the timeline.

The original video is only read, never modified.
"""

from __future__ import annotations

import json
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np

PREVIEW_HEIGHT = 720
WAVEFORM_RATE = 8000  # Hz, plenty for drawing bars
WAVEFORM_BUCKETS_PER_SECOND = 25
MAX_THUMBS = 60


class MediaError(RuntimeError):
    pass


def _run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    if result.returncode != 0:
        raise MediaError(result.stderr[-1500:])


def make_preview(source: Path, target: Path) -> Path:
    """720p H.264 + AAC copy. Uses the Mac's hardware encoder when available."""
    tmp = target.with_suffix(".tmp.mp4")
    scale = f"scale=-2:'min({PREVIEW_HEIGHT},ih)'"
    base = ["ffmpeg", "-y", "-v", "error", "-i", str(source), "-vf", scale]
    tail = ["-c:a", "aac", "-b:a", "128k", "-ac", "2", "-movflags", "+faststart", str(tmp)]
    software = base + ["-c:v", "libx264", "-preset", "veryfast", "-crf", "23", "-pix_fmt", "yuv420p"] + tail
    if sys.platform != "darwin":
        _run(software)
    else:
        try:
            _run(base + ["-c:v", "h264_videotoolbox", "-b:v", "4M", "-pix_fmt", "yuv420p"] + tail)
        except MediaError:
            _run(software)
    tmp.replace(target)
    return target


def make_waveform(source: Path, target: Path) -> list[float]:
    """Peak level per bucket (0..1), WAVEFORM_BUCKETS_PER_SECOND per second."""
    cmd = [
        "ffmpeg", "-v", "error", "-i", str(source),
        "-vn", "-ac", "1", "-ar", str(WAVEFORM_RATE), "-f", "s16le", "-",
    ]
    result = subprocess.run(cmd, capture_output=True)
    if result.returncode != 0:
        raise MediaError(result.stderr.decode("utf-8", "replace")[-1500:])
    samples = np.frombuffer(result.stdout, dtype=np.int16).astype(np.float32) / 32768.0
    size = WAVEFORM_RATE // WAVEFORM_BUCKETS_PER_SECOND
    n = len(samples) // size
    if n == 0:
        peaks: list[float] = []
    else:
        blocks = np.abs(samples[: n * size]).reshape(n, size)
        level = np.sqrt((blocks ** 2).mean(axis=1))  # RMS reads better than raw peaks
        top = float(np.percentile(level, 99)) or 1.0
        peaks = [round(min(1.0, float(v) / top), 3) for v in level]
    data = {"buckets_per_second": WAVEFORM_BUCKETS_PER_SECOND, "peaks": peaks}
    target.write_text(json.dumps(data), encoding="utf-8")
    return peaks


def make_thumbnails(video: Path, folder: Path, duration: float) -> list[str]:
    """Evenly spaced small frames (one every few seconds)."""
    if folder.exists():
        shutil.rmtree(folder)
    folder.mkdir(parents=True)
    interval = max(1.0, duration / MAX_THUMBS) if duration > 0 else 2.0
    _run([
        "ffmpeg", "-y", "-v", "error", "-i", str(video),
        "-vf", f"fps=1/{interval:.3f},scale=-2:96",
        "-q:v", "5", str(folder / "%03d.jpg"),
    ])
    (folder / "info.json").write_text(json.dumps({"interval": interval}), encoding="utf-8")
    return sorted(p.name for p in folder.glob("*.jpg") if not p.name.startswith("._"))
