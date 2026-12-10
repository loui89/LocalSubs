"""Font catalog: bundled fonts, fonts that ship with macOS or Windows, and the user's own.

libass picks a face by family name (name ID 1) plus the bold flag, so every
weight we offer records exactly those two values; preview and export then
request the same face.
"""

from __future__ import annotations

import os
import re
import shutil
import struct
import sys
import tempfile
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from localsubs.project import FONTS_DIR, OUTPUT_ROOT

USER_FONTS_DIR = OUTPUT_ROOT / "_fuentes"
FONT_EXTENSIONS = {".ttf", ".otf", ".ttc"}
WEIGHTS = (400, 500, 700)
DEFAULT_FAMILY = "Inter"



def _system_fonts() -> dict[str, list[Path]]:
    """Not redistributable, so LocalSubs reads them from the system instead of bundling them."""
    if sys.platform == "win32":
        d = Path(os.environ.get("WINDIR", r"C:\Windows")) / "Fonts"
        return {
            "Arial": [d / "arial.ttf", d / "arialbd.ttf"],
            "Segoe UI": [d / "segoeui.ttf", d / "segoeuib.ttf"],
            "Calibri": [d / "calibri.ttf", d / "calibrib.ttf"],
            "Verdana": [d / "verdana.ttf", d / "verdanab.ttf"],
            "Tahoma": [d / "tahoma.ttf", d / "tahomabd.ttf"],
            "Georgia": [d / "georgia.ttf", d / "georgiab.ttf"],
            "Trebuchet MS": [d / "trebuc.ttf", d / "trebucbd.ttf"],
            "Impact": [d / "impact.ttf"],
        }
    if sys.platform == "darwin":
        d = Path("/System/Library/Fonts")
        s = d / "Supplemental"
        return {
            "Helvetica": [d / "Helvetica.ttc"],
            "Helvetica Neue": [d / "HelveticaNeue.ttc"],
            "Avenir Next": [d / "Avenir Next.ttc"],
            "Futura": [s / "Futura.ttc"],
            "Arial": [s / "Arial.ttf", s / "Arial Bold.ttf"],
            "Verdana": [s / "Verdana.ttf", s / "Verdana Bold.ttf"],
            "Georgia": [s / "Georgia.ttf", s / "Georgia Bold.ttf"],
            "Trebuchet MS": [s / "Trebuchet MS.ttf", s / "Trebuchet MS Bold.ttf"],
            "Impact": [s / "Impact.ttf"],
        }
    return {}


SYSTEM_FONTS = _system_fonts()


class FontError(Exception):
    pass


@dataclass
class Face:
    path: Path
    family: str  # name ID 16 if present, else ID 1
    ass_name: str  # name ID 1: what libass matches
    weight: int
    bold: bool
    italic: bool


@dataclass
class Family:
    name: str
    origin: str  # "incluida", "sistema" or "tuya"
    faces: dict[int, Face] = field(default_factory=dict)

    @property
    def files(self) -> list[Path]:
        return sorted({f.path for f in self.faces.values()})

    def face(self, weight: int) -> Face:
        best = min(self.faces, key=lambda w: (abs(w - weight), w))
        return self.faces[best]


def read_faces(path: Path) -> list[Face]:
    """Faces in a .ttf, .otf or .ttc file, read from its name, OS/2 and head tables."""
    data = path.read_bytes()
    if data[:4] == b"ttcf":
        (count,) = struct.unpack_from(">I", data, 8)
        offsets = struct.unpack_from(f">{count}I", data, 12)
    else:
        offsets = (0,)
    faces = []
    for offset in offsets:
        try:
            faces.append(_read_face(path, data, offset))
        except (struct.error, KeyError, UnicodeDecodeError) as exc:
            raise FontError(f"No se pudo leer la fuente {path.name}.") from exc
    return faces


def _read_face(path: Path, data: bytes, offset: int) -> Face:
    version = data[offset : offset + 4]
    if version not in (b"\x00\x01\x00\x00", b"OTTO", b"true"):
        raise KeyError("sfnt")
    (num_tables,) = struct.unpack_from(">H", data, offset + 4)
    tables = {}
    for i in range(num_tables):
        tag, _checksum, start, length = struct.unpack_from(">4sIII", data, offset + 12 + 16 * i)
        tables[tag] = (start, length)

    names = _names(data, *tables[b"name"])
    os2_start, _ = tables[b"OS/2"]
    weight, = struct.unpack_from(">H", data, os2_start + 4)
    fs_selection, = struct.unpack_from(">H", data, os2_start + 62)
    head_start, _ = tables[b"head"]
    mac_style, = struct.unpack_from(">H", data, head_start + 44)

    ass_name = names.get(1, "")
    if not ass_name:
        raise KeyError("name")
    return Face(
        path=path,
        family=names.get(16) or ass_name,
        ass_name=ass_name,
        weight=weight,
        bold=bool(fs_selection & 0x20 or mac_style & 0x01),
        italic=bool(fs_selection & 0x01 or mac_style & 0x02),
    )


def _names(data: bytes, start: int, _length: int) -> dict[int, str]:
    _fmt, count, string_offset = struct.unpack_from(">HHH", data, start)
    found: dict[int, tuple[int, str]] = {}
    for i in range(count):
        platform, encoding, language, name_id, length, offset = struct.unpack_from(
            ">6H", data, start + 6 + 12 * i
        )
        if name_id not in (1, 16):
            continue
        raw = data[start + string_offset + offset : start + string_offset + offset + length]
        if platform == 3 and encoding in (0, 1, 10):
            rank, text = (0 if language == 0x409 else 1), raw.decode("utf-16-be")
        elif platform == 1 and encoding == 0:
            rank, text = 2, raw.decode("mac_roman")
        else:
            continue
        if name_id not in found or rank < found[name_id][0]:
            found[name_id] = (rank, text.strip())
    return {k: v for k, (_r, v) in found.items()}


def _add_faces(families: dict[str, Family], faces: list[Face], origin: str, family_name: str | None = None) -> None:
    """Keep upright 400/500/700 faces; skip a weight libass could not tell apart from another."""
    for face in faces:
        if face.italic or face.weight not in WEIGHTS:
            continue
        name = family_name or face.family
        if origin == "sistema" and family_name not in (face.family, face.ass_name):
            continue
        family = families.setdefault(name, Family(name=name, origin=origin))
        clash = any(
            other.ass_name == face.ass_name and other.bold == face.bold and w != face.weight
            for w, other in family.faces.items()
        )
        if clash:
            # Keep the face closest to regular or bold; drop the ambiguous one.
            for w, other in list(family.faces.items()):
                if other.ass_name == face.ass_name and other.bold == face.bold:
                    if abs(face.weight - (700 if face.bold else 400)) < abs(w - (700 if face.bold else 400)):
                        del family.faces[w]
                        family.faces[face.weight] = face
            continue
        family.faces.setdefault(face.weight, face)


def _font_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(
        p for p in folder.rglob("*")
        if p.suffix.lower() in FONT_EXTENSIONS and not p.name.startswith("._") and p.is_file()
    )


@lru_cache(maxsize=1)
def _catalog() -> dict[str, Family]:
    families: dict[str, Family] = {}
    for folder in sorted(p for p in FONTS_DIR.iterdir() if p.is_dir() and not p.name.startswith((".", "_"))):
        faces = [f for path in _font_files(folder) for f in read_faces(path)]
        _add_faces(families, faces, "incluida", folder.name)
    for name, paths in SYSTEM_FONTS.items():
        if name in families:
            continue
        faces = [f for path in paths if path.exists() for f in _safe_faces(path)]
        _add_faces(families, faces, "sistema", name)
    for path in _font_files(USER_FONTS_DIR):
        faces = _safe_faces(path)
        _add_faces(families, [f for f in faces if f.family not in families or families[f.family].origin == "tuya"], "tuya")
    return {k: v for k, v in families.items() if v.faces}


def _safe_faces(path: Path) -> list[Face]:
    try:
        return read_faces(path)
    except (FontError, OSError):
        return []


def catalog() -> dict[str, Family]:
    return _catalog()


def refresh() -> None:
    _catalog.cache_clear()


def get_family(name: str) -> Family:
    families = catalog()
    return families.get(name) or families[DEFAULT_FAMILY]


def catalog_payload() -> list[dict]:
    order = {"incluida": 0, "sistema": 1, "tuya": 2}
    items = sorted(catalog().values(), key=lambda f: (order[f.origin], f.name.lower()))
    return [
        {
            "name": f.name,
            "origin": f.origin,
            "weights": sorted(f.faces),
            "files": len(f.files),
            "preview": f.files.index(f.face(400).path),
        }
        for f in items
    ]


def file_for(name: str, index: int) -> Path | None:
    family = catalog().get(name)
    if family is None or not 0 <= index < len(family.files):
        return None
    return family.files[index]


@contextmanager
def fonts_dir_for(name: str, parent: Path) -> Iterator[Path]:
    """A temporary folder with only this family's files, for FFmpeg's fontsdir."""
    with tempfile.TemporaryDirectory(prefix=".fuentes_", dir=parent) as tmp:
        for i, path in enumerate(get_family(name).files):
            shutil.copyfile(path, Path(tmp) / f"{i:02d}{path.suffix.lower()}")
        yield Path(tmp)


def add_user_font(filename: str, content: bytes) -> list[str]:
    """Save a font file the user picked; returns the family names it adds."""
    suffix = Path(filename).suffix.lower()
    if suffix not in FONT_EXTENSIONS:
        raise FontError("Ese archivo no es una fuente. Usa un archivo .ttf, .otf o .ttc.")
    if len(content) > 40 * 1024 * 1024:
        raise FontError("La fuente pesa demasiado (más de 40 MB).")
    USER_FONTS_DIR.mkdir(parents=True, exist_ok=True)
    safe = re.sub(r"[^\w.\- ]", "_", Path(filename).name).strip() or f"fuente{suffix}"
    target = USER_FONTS_DIR / safe
    tmp = target.with_name(f".{safe}.tmp")
    tmp.write_bytes(content)
    try:
        faces = read_faces(tmp)
    except FontError:
        tmp.unlink(missing_ok=True)
        raise FontError("No pude leer esa fuente; puede estar dañada.")
    usable = [f for f in faces if not f.italic and f.weight in WEIGHTS]
    taken = {n for n, f in catalog().items() if f.origin != "tuya"}
    added = sorted({f.family for f in usable} - taken)
    if not usable:
        tmp.unlink(missing_ok=True)
        raise FontError("Esa fuente solo trae cursivas o grosores que LocalSubs no usa (normal, media o negrita).")
    if not added:
        tmp.unlink(missing_ok=True)
        raise FontError("Ya hay una fuente con ese nombre en LocalSubs.")
    tmp.replace(target)
    refresh()
    return added
