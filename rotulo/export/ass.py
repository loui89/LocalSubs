"""ASS (Advanced SubStation Alpha) subtitle exporter.

Produces the file that FFmpeg + libass burn onto the video (rotulo/burn.py).
Uses the Inter font bundled in fonts/, centered at the bottom, with a soft
shadow and a 150ms fade in/out, as described in docs/SPEC.md.
"""

from __future__ import annotations

from pathlib import Path

from rotulo.segment import Cue, CinePreset

# Legacy family names baked into the static TTFs in fonts/. libass matches
# fonts by this name when given `fontsdir`, so it must be exact.
_FONT_NAME_BY_WEIGHT = {
    400: "Inter",
    500: "Inter Medium",
}

_ALIGNMENT_BY_POSITION = {
    "bottom-center": 2,
    "middle-center": 5,
    "top-center": 8,
}


def _format_time(seconds: float) -> str:
    total_cs = round(seconds * 100)
    hours, rem = divmod(total_cs, 360_000)
    minutes, rem = divmod(rem, 6_000)
    secs, cs = divmod(rem, 100)
    return f"{hours}:{minutes:02d}:{secs:02d}.{cs:02d}"


def _hex_to_ass_color(hex_color: str, alpha: int = 0) -> str:
    hex_color = hex_color.lstrip("#")
    r, g, b = hex_color[0:2], hex_color[2:4], hex_color[4:6]
    return f"&H{alpha:02X}{b.upper()}{g.upper()}{r.upper()}&"


def _resolve_fontname(preset: CinePreset) -> str:
    return _FONT_NAME_BY_WEIGHT.get(preset.font_weight, "Inter")


def write_ass(
    cues: list[Cue],
    preset: CinePreset,
    output_path: Path,
    video_width: int,
    video_height: int,
) -> None:
    fontname = _resolve_fontname(preset)
    fontsize = round(preset.font_size_pct / 100 * video_height)
    margin_v = round(preset.safe_margin_pct / 100 * video_height)
    alignment = _ALIGNMENT_BY_POSITION.get(preset.position, 2)
    primary_color = _hex_to_ass_color(preset.color, alpha=0)
    back_color = _hex_to_ass_color("#000000", alpha=0x64)  # sombra suave semitransparente

    header = f"""[Script Info]
Title: Rotulo - {preset.name}
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: None
PlayResX: {video_width}
PlayResY: {video_height}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: {preset.name},{fontname},{fontsize},{primary_color},&H000000FF&,&H00000000&,{back_color},0,0,0,0,100,100,0,0,1,0,2,{alignment},10,10,{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"""

    fade = round(preset.fade_ms)
    lines = [header]
    for cue in cues:
        text = "\\N".join(_escape_ass_text(line) for line in cue.lines)
        override = f"{{\\blur3\\fad({fade},{fade})}}"
        lines.append(
            f"Dialogue: 0,{_format_time(cue.start)},{_format_time(cue.end)},"
            f"{preset.name},,0,0,0,,{override}{text}"
        )

    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _escape_ass_text(text: str) -> str:
    return text.replace("{", "\\{").replace("}", "\\}")
