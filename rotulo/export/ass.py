"""ASS (Advanced SubStation Alpha) subtitle exporter.

Produces the file that FFmpeg + libass burn onto the video (rotulo/burn.py).

- Estilo Cine: fuente Inter, centro inferior, sombra suave y fundido.
- Estilo Social: fuente Inter en negrita, contorno marcado, rebote de
  entrada y resaltado de la palabra que suena (un evento ASS por palabra,
  sin usar karaoke nativo: asi solo la palabra activa cambia de color y las
  demas vuelven al color base, en vez de acumularse como en karaoke clasico).
"""

from __future__ import annotations

from pathlib import Path

from rotulo.segment import Cue, CinePreset, SocialPreset

# Nombres de familia (y si hace falta el flag Bold) que libass debe pedir,
# segun el peso del preset. Deben coincidir con los nombres internos de los
# TTF estaticos en fonts/ (ver tabla de name-records de cada archivo).
_FONT_BY_WEIGHT = {
    400: ("Inter", 0),
    500: ("Inter Medium", 0),
    700: ("Inter", -1),  # Inter-Bold.ttf esta registrado como "Inter" + Bold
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


def _resolve_font(font_weight: int) -> tuple[str, int]:
    return _FONT_BY_WEIGHT.get(font_weight, ("Inter", 0))


def _escape_ass_text(text: str) -> str:
    return text.replace("{", "\\{").replace("}", "\\}")


def _script_info(preset, video_width: int, video_height: int) -> str:
    return f"""[Script Info]
Title: Rotulo - {preset.name}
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
    video_width: int,
    video_height: int,
) -> str:
    """The .ass text. The interface's preview renders this exact text with
    libass in the browser, so preview and exported video match."""
    if isinstance(preset, SocialPreset):
        return _build_social_ass(cues, preset, video_width, video_height)
    return _build_cine_ass(cues, preset, video_width, video_height)


def write_ass(
    cues: list[Cue],
    preset: CinePreset | SocialPreset,
    output_path: Path,
    video_width: int,
    video_height: int,
) -> None:
    content = build_ass(cues, preset, video_width, video_height)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(content, encoding="utf-8")


def _build_cine_ass(
    cues: list[Cue], preset: CinePreset, video_width: int, video_height: int
) -> str:
    fontname, bold = _resolve_font(preset.font_weight)
    fontsize = round(preset.font_size_pct / 100 * video_height)
    margin_v = round(preset.safe_margin_pct / 100 * video_height)
    alignment = _ALIGNMENT_BY_POSITION.get(preset.position, 2)
    primary_color = _hex_to_ass_color(preset.color, alpha=0)
    # Sombra suave: desplazada y semitransparente, proporcional al alto del
    # video. Sin \\blur: libass no lo escala con la resolucion, asi que en un
    # 1080p (o en la vista previa) dejaba el texto borroso.
    back_color = _hex_to_ass_color("#000000", alpha=0x60)
    shadow = max(1, round(video_height * 0.0018))

    style = (
        f"Style: {preset.name},{fontname},{fontsize},{primary_color},"
        f"&H000000FF&,&H00000000&,{back_color},{bold},0,0,0,100,100,0,0,"
        f"1,0,{shadow},{alignment},10,10,{margin_v},1"
    )

    fade = round(preset.fade_ms)
    lines = [_script_info(preset, video_width, video_height), "[V4+ Styles]", _STYLE_FORMAT, style, "", "[Events]", _EVENTS_FORMAT]
    for cue in cues:
        text = "\\N".join(_escape_ass_text(line) for line in cue.lines)
        override = f"{{\\fad({fade},{fade})}}"
        lines.append(
            f"Dialogue: 0,{_format_time(cue.start)},{_format_time(cue.end)},"
            f"{preset.name},,0,0,0,,{override}{text}"
        )
    return "\n".join(lines) + "\n"


def _build_social_ass(
    cues: list[Cue], preset: SocialPreset, video_width: int, video_height: int
) -> str:
    fontname, bold = _resolve_font(preset.font_weight)
    fontsize = round(preset.font_size_pct / 100 * video_height)
    margin_v = round(preset.safe_margin_pct / 100 * video_height)
    outline = round(preset.outline_pct / 100 * video_height)
    alignment = _ALIGNMENT_BY_POSITION.get(preset.position, 5)
    primary_color = _hex_to_ass_color(preset.color, alpha=0)
    highlight_color = _hex_to_ass_color(preset.highlight_color, alpha=0)
    outline_color = _hex_to_ass_color("#000000", alpha=0)

    style = (
        f"Style: {preset.name},{fontname},{fontsize},{primary_color},"
        f"&H000000FF&,{outline_color},&H00000000&,{bold},0,0,0,100,100,0,0,"
        f"1,{outline},0,{alignment},10,10,{margin_v},1"
    )

    lines = [_script_info(preset, video_width, video_height), "[V4+ Styles]", _STYLE_FORMAT, style, "", "[Events]", _EVENTS_FORMAT]
    pop = round(preset.pop_ms)
    for cue in cues:
        lines.extend(_social_events(cue, preset, highlight_color, pop))
    return "\n".join(lines) + "\n"


def _social_events(cue: Cue, preset: SocialPreset, highlight_color: str, pop_ms: int) -> list[str]:
    """One ASS event per word, so only the currently spoken word is
    highlighted while the others stay in the base colour (not cumulative
    like classic ASS karaoke).
    """
    events: list[str] = []
    n = len(cue.words)
    pop_tag = f"\\fscx60\\fscy60\\t(0,{pop_ms},\\fscx105\\fscy105)\\t({pop_ms},{pop_ms + 80},\\fscx100\\fscy100)"

    for i, active_word in enumerate(cue.words):
        # Clamp to the cue: after a manual timing edit a word can fall
        # partly outside its cue.
        seg_start = min(max(active_word.start, cue.start), cue.end)
        seg_end = cue.words[i + 1].start if i + 1 < n else cue.end
        seg_end = min(max(seg_end, seg_start), cue.end)
        if i == 0:
            seg_start = cue.start
        if seg_end - seg_start < 0.01:
            continue

        tokens = []
        for j, w in enumerate(cue.words):
            token = _escape_ass_text(w.text)
            if j == i:
                token = f"{{\\c{highlight_color}}}{token}{{\\c}}"
            tokens.append(token)
        text = " ".join(tokens)

        override = f"{{{pop_tag}}}" if i == 0 else ""
        events.append(
            f"Dialogue: 0,{_format_time(seg_start)},{_format_time(seg_end)},"
            f"{preset.name},,0,0,0,,{override}{text}"
        )
    return events
