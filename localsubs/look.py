"""How subtitles look: font, size, position, alignment, colors, outline and shadow.

Sizes are relative so a look keeps its proportions on any video: the font
size is a share of the video's short side, and outline and shadow are a share
of the font size.
"""

from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from localsubs.project import OUTPUT_ROOT, PROJECT_ROOT

BUILTIN_PRESETS_PATH = PROJECT_ROOT / "presets" / "estilos.json"
USER_PRESETS_DIR = OUTPUT_ROOT / "_estilos"
MODES = ("cine", "social")
ALIGNS = ("left", "center", "right")
_COLOR = re.compile(r"^#[0-9A-Fa-f]{6}$")

# (min, max) for every numeric field; the interface reads these for its sliders.
RANGES: dict[str, tuple[float, float]] = {
    "size": (2.5, 12.0),
    "x": (0.0, 100.0),
    "y": (0.0, 100.0),
    "outline": (0.0, 0.2),
    "shadow_x": (-0.3, 0.3),
    "shadow_y": (-0.3, 0.3),
    "shadow_opacity": (0.0, 100.0),
}


@dataclass
class Look:
    font: str = "Inter"
    weight: int = 500
    uppercase: bool = False
    size: float = 5.2
    color: str = "#FFFFFF"
    highlight: str = "#FFD60A"
    align: str = "center"
    x: float = 50.0
    y: float = 92.0
    outline: float = 0.0
    outline_color: str = "#000000"
    shadow_x: float = 0.035
    shadow_y: float = 0.035
    shadow_opacity: float = 62.0
    shadow_color: str = "#000000"

    @classmethod
    def from_dict(cls, data: dict | None, base: "Look | None" = None) -> "Look":
        """Unknown keys are ignored and out-of-range values clamped, so a hand-edited file can't break the render."""
        look = cls(**asdict(base)) if base else cls()
        for f in fields(cls):
            if not data or f.name not in data or data[f.name] is None:
                continue
            value = data[f.name]
            try:
                if f.name in RANGES:
                    lo, hi = RANGES[f.name]
                    value = min(hi, max(lo, float(value)))
                elif f.name == "weight":
                    value = int(value)
                elif f.name == "uppercase":
                    value = bool(value)
                elif f.name == "align":
                    if value not in ALIGNS:
                        continue
                elif f.name.endswith("color") or f.name == "highlight":
                    if not isinstance(value, str) or not _COLOR.match(value):
                        continue
                    value = value.upper()
                else:
                    value = str(value)
            except (TypeError, ValueError):
                continue
            setattr(look, f.name, value)
        return look

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class Preset:
    id: str
    name: str
    mode: str
    look: Look
    own: bool = False

    def to_dict(self) -> dict:
        return {"id": self.id, "name": self.name, "mode": self.mode, "look": self.look.to_dict(), "own": self.own}


def _parse_preset(data: dict, own: bool) -> Preset | None:
    mode = data.get("mode")
    if mode not in MODES or not data.get("id") or not data.get("name"):
        return None
    return Preset(id=str(data["id"]), name=str(data["name"]), mode=mode, look=Look.from_dict(data.get("look")), own=own)


def builtin_presets() -> list[Preset]:
    items = json.loads(BUILTIN_PRESETS_PATH.read_text(encoding="utf-8"))
    return [p for p in (_parse_preset(d, own=False) for d in items) if p]


def user_presets() -> list[Preset]:
    if not USER_PRESETS_DIR.is_dir():
        return []
    found = []
    for path in sorted(USER_PRESETS_DIR.glob("*.json")):
        if path.name.startswith("._"):
            continue
        try:
            preset = _parse_preset(json.loads(path.read_text(encoding="utf-8")), own=True)
        except (OSError, ValueError):
            continue
        if preset:
            found.append(preset)
    return found


def all_presets() -> list[Preset]:
    return builtin_presets() + user_presets()


def find_preset(preset_id: str | None) -> Preset | None:
    return next((p for p in all_presets() if p.id == preset_id), None)


def default_preset(mode: str) -> Preset:
    """The built-in preset with the same id as the mode (Cine or Social)."""
    presets = builtin_presets()
    return next((p for p in presets if p.id == mode), presets[0])


def save_user_preset(name: str, mode: str, look: Look) -> Preset:
    name = " ".join(str(name).split())[:40]
    if not name:
        raise ValueError("Ponle un nombre al estilo.")
    if mode not in MODES:
        raise ValueError("Modo desconocido.")
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "estilo"
    taken = {p.id for p in all_presets()}
    preset_id, n = f"mio-{slug}", 2
    while preset_id in taken:
        preset_id, n = f"mio-{slug}-{n}", n + 1
    preset = Preset(id=preset_id, name=name, mode=mode, look=look, own=True)
    USER_PRESETS_DIR.mkdir(parents=True, exist_ok=True)
    _user_preset_path(preset_id).write_text(
        json.dumps({k: v for k, v in preset.to_dict().items() if k != "own"}, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    return preset


def delete_user_preset(preset_id: str) -> bool:
    if not preset_id.startswith("mio-") or "/" in preset_id:
        return False
    path = _user_preset_path(preset_id)
    if not path.exists():
        return False
    path.unlink()
    return True


def _user_preset_path(preset_id: str) -> Path:
    return USER_PRESETS_DIR / f"{preset_id}.json"
