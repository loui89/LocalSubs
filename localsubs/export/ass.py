"""ASS (Advanced SubStation Alpha) subtitle exporter.

Produces the file that FFmpeg + libass burn onto the video (localsubs/burn.py)
and that the interface's preview renders with libass in the browser.

Cine shows whole sentences with a fade. Social shows a few words with a pop
and one ASS event per word, so only the spoken word takes the highlight
color instead of accumulating like classic karaoke.
"""

from __future__ import annotations

from pathlib import Path

from localsubs.fonts import get_family
from localsubs.look import Look
from localsubs.segment import Cue, CinePreset, SocialPreset

# Bottom-anchored so two-line subtitles grow upward from the chosen height.
_ALIGNMENT = {"left": 1, "center": 2, "right": 3}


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


def _escape_ass_text(text: str) -> str:
    return text.replace("{", "\\{").replace("}", "\\}")


def _script_info(preset, video_width: int, video_height: int) -> str:
    return f"""[Script Info]
Title: LocalSubs - {preset.name}
ScriptType: v4.00+
WrapStyle: 0
ScaledBorderAndShadow: yes
YCbCr Matrix: None
PlayResX: {video_width}
PlayResY: {video_height}
"""


_STYLE_FORMAT = (
    "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, "
    "OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, "
    "ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, "
    "Alignment, MarginL, MarginR, MarginV, Encoding"
)
_EVENTS_FORMAT = (
    "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"
)


def build_ass(
    cues: list[Cue],
    preset: CinePreset | SocialPreset,
    look: Look,
    video_width: int,
    video_height: int,
) -> str:
    """The .ass text. The interface's preview renders this exact text with
    libass in the browser, so preview and exported video match."""
    social = isinstance(preset, SocialPreset)
    style, position = _style_line(preset, look, video_width, video_height)
    lines = [
        _script_info(preset, video_width, video_height),
        "[V4+ Styles]", _STYLE_FORMAT, style, "",
        "[Events]", _EVENTS_FORMAT,
    ]
    for cue in cues:
        if social:
            lines.extend(_social_events(cue, preset, look, position))
        else:
            lines.append(_cine_event(cue, preset, look, position))
    return "\n".join(lines) + "\n"


def write_ass(
    cues: list[Cue],
    preset: CinePreset | SocialPreset,
    look: Look,
    output_path: Path,
    video_width: int,
    video_height: int,
) -> None:
    content = build_ass(cues, preset, look, video_width, video_height)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")


def font_px(look: Look, video_width: int, video_height: int) -> float:
    return look.size / 100 * min(video_width, video_height)


def _style_line(preset, look: Look, video_width: int, video_height: int) -> tuple[str, str]:
    face = get_family(look.font).face(look.weight)
    size = font_px(look, video_width, video_height)
    outline = round(look.outline * size, 2)
    shadow_alpha = round(255 * (1 - look.shadow_opacity / 100))
    style = (
        f"Style: {preset.name},{face.ass_name},{round(size)},{_hex_to_ass_color(look.color)},"
        f"&H000000FF&,{_hex_to_ass_color(look.outline_color)},"
        f"{_hex_to_ass_color(look.shadow_color, alpha=shadow_alpha)},{-1 if face.bold else 0},0,0,0,"
        f"100,100,0,0,1,{outline},0,{_ALIGNMENT[look.align]},0,0,0,1"
    )
    tags = f"\\pos({round(look.x / 100 * video_width)},{round(look.y / 100 * video_height)})"
    if look.shadow_opacity > 0 and (look.shadow_x or look.shadow_y):
        # No \\blur: libass blurs in pixels, so it would differ between preview and export.
        tags += f"\\xshad{round(look.shadow_x * size, 2)}\\yshad{round(look.shadow_y * size, 2)}"
    return style, tags


def _text(text: str, look: Look) -> str:
    return _escape_ass_text(text.upper() if look.uppercase else text)


def _cine_event(cue: Cue, preset: CinePreset, look: Look, position: str) -> str:
    text = "\\N".join(_text(line, look) for line in cue.lines)
    fade = round(preset.fade_ms)
    return (
        f"Dialogue: 0,{_format_time(cue.start)},{_format_time(cue.end)},"
        f"{preset.name},,0,0,0,,{{{position}\\fad({fade},{fade})}}{text}"
    )


def _social_events(cue: Cue, preset: SocialPreset, look: Look, position: str) -> list[str]:
    """One ASS event per word, so only the currently spoken word is
    highlighted while the others stay in the base colour (not cumulative
    like classic ASS karaoke).
    """
    events: list[str] = []
    n = len(cue.words)
    pop_ms = round(preset.pop_ms)
    pop_tag = f"\\fscx60\\fscy60\\t(0,{pop_ms},\\fscx105\\fscy105)\\t({pop_ms},{pop_ms + 80},\\fscx100\\fscy100)"
    highlight = _hex_to_ass_color(look.highlight)

    for i, active_word in enumerate(cue.words):
        # A manual timing edit can leave a word partly outside its cue.
        seg_start = min(max(active_word.start, cue.start), cue.end)
        seg_end = cue.words[i + 1].start if i + 1 < n else cue.end
        seg_end = min(max(seg_end, seg_start), cue.end)
        if i == 0:
            seg_start = cue.start
        if seg_end - seg_start < 0.01:
            continue

        tokens = []
        for j, w in enumerate(cue.words):
            token = _text(w.text, look)
            if j == i:
                token = f"{{\\c{highlight}}}{token}{{\\c}}"
            tokens.append(token)
        text = " ".join(tokens)

        override = position + (pop_tag if i == 0 else "")
        events.append(
            f"Dialogue: 0,{_format_time(seg_start)},{_format_time(seg_end)},"
            f"{preset.name},,0,0,0,,{{{override}}}{text}"
        )
    return events
