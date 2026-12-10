"""WebVTT subtitle exporter."""

from __future__ import annotations

from pathlib import Path

from localsubs.segment import Cue


def _format_time(seconds: float) -> str:
    total_ms = round(seconds * 1000)
    hours, rem = divmod(total_ms, 3_600_000)
    minutes, rem = divmod(rem, 60_000)
    secs, ms = divmod(rem, 1000)
    return f"{hours:02d}:{minutes:02d}:{secs:02d}.{ms:03d}"


def write_vtt(cues: list[Cue], output_path: Path) -> None:
    lines: list[str] = ["WEBVTT", ""]
    for idx, cue in enumerate(cues, start=1):
        lines.append(str(idx))
        lines.append(f"{_format_time(cue.start)} --> {_format_time(cue.end)}")
        lines.extend(cue.lines)
        lines.append("")
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines), encoding="utf-8")
