"""One video = one project folder in salida/<video stem>/.

What lives there:

- transcript.json          the transcription (source of truth, with text fixes)
- transcript.original.json what Whisper first heard, kept before the first fix
- proyecto.json            where the original video is, last style and limits
- edicion_<style>.json     manual edits (timings, splits, joins) of a style
- vista_previa.mp4         light copy of the video for the interface
- onda.json, miniaturas/   audio waveform and thumbnails for the timeline

The original video is never touched.
"""

from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import asdict
from pathlib import Path

from rotulo.editing import cue_from_dict, cue_to_dict, words_from_cues
from rotulo.segment import (
    CinePreset,
    Cue,
    SegmentStats,
    SocialPreset,
    apply_overrides,
    segment_cine,
    segment_social,
)
from rotulo.transcript import (
    TRANSCRIPT_FILENAME,
    Transcript,
    load_transcript,
    save_transcript,
)

PROJECT_ROOT = Path(__file__).resolve().parent.parent
OUTPUT_ROOT = PROJECT_ROOT / "salida"
FONTS_DIR = PROJECT_ROOT / "fonts"
PRESET_PATHS = {
    "cine": PROJECT_ROOT / "presets" / "cine.json",
    "social": PROJECT_ROOT / "presets" / "social.json",
}
STYLES = tuple(PRESET_PATHS)

PROJECT_FILE = "proyecto.json"
ORIGINAL_TRANSCRIPT = "transcript.original.json"
PREVIEW_FILE = "vista_previa.mp4"
WAVEFORM_FILE = "onda.json"
THUMBS_DIR = "miniaturas"
VIDEO_EXTENSIONS = {".mp4", ".mov", ".m4v", ".mkv", ".avi"}


# ---------------------------------------------------------------------------
# Presets and limits
# ---------------------------------------------------------------------------


def load_preset(style: str) -> CinePreset | SocialPreset:
    if style == "social":
        return SocialPreset.load(PRESET_PATHS["social"])
    if style == "cine":
        return CinePreset.load(PRESET_PATHS["cine"])
    raise ValueError(f"Estilo desconocido: {style}")


def preset_with_limits(
    style: str, limits: dict | None
) -> tuple[CinePreset | SocialPreset, list[str]]:
    limits = limits or {}
    return apply_overrides(
        load_preset(style),
        min_chars=_opt_int(limits.get("min_chars")),
        max_chars=_opt_int(limits.get("max_chars")),
        line_chars=_opt_int(limits.get("line_chars")),
    )


def limits_of(preset: CinePreset | SocialPreset) -> dict:
    return {
        "min_chars": preset.min_chars,
        "max_chars": preset.max_chars,
        "line_chars": preset.line_chars,
        "max_lines": preset.max_lines,
    }


def segment(transcript: Transcript, style: str, preset) -> tuple[list[Cue], SegmentStats]:
    if style == "social":
        return segment_social(transcript, preset)
    return segment_cine(transcript, preset)


def _opt_int(value) -> int | None:
    if value is None or value == "":
        return None
    return int(value)


# ---------------------------------------------------------------------------
# Project folder
# ---------------------------------------------------------------------------


class Project:
    def __init__(self, project_id: str):
        if not project_id or "/" in project_id or project_id.startswith("."):
            raise ValueError("Proyecto no válido.")
        self.id = project_id
        self.dir = OUTPUT_ROOT / project_id

    # -- metadata ----------------------------------------------------------

    @property
    def meta_path(self) -> Path:
        return self.dir / PROJECT_FILE

    def read_meta(self) -> dict:
        if self.meta_path.exists():
            return json.loads(self.meta_path.read_text(encoding="utf-8"))
        return {}

    def write_meta(self, **changes) -> dict:
        meta = self.read_meta()
        meta.update(changes)
        self.dir.mkdir(parents=True, exist_ok=True)
        self.meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
        return meta

    def source(self) -> Path | None:
        """The original video. Older projects (made with the command line)
        have no proyecto.json: look for the video by name next to the repo."""
        src = self.read_meta().get("source")
        if src and Path(src).exists():
            return Path(src)
        if self.transcript_path.exists():
            name = json.loads(self.transcript_path.read_text(encoding="utf-8")).get("video")
            for folder in (PROJECT_ROOT, Path.cwd()):
                candidate = folder / str(name)
                if name and candidate.exists():
                    self.write_meta(source=str(candidate.resolve()))
                    return candidate.resolve()
        return None

    # -- transcript ---------------------------------------------------------

    @property
    def transcript_path(self) -> Path:
        return self.dir / TRANSCRIPT_FILENAME

    def has_transcript(self) -> bool:
        return self.transcript_path.exists()

    def transcript(self) -> Transcript:
        return load_transcript(self.transcript_path)

    def save_text_corrections(self, cues: list[Cue]) -> bool:
        """Write the words of the edited cues back into transcript.json when
        their text changed, so fixes survive a change of style or limits.

        Returns True if transcript.json changed.
        """
        transcript = self.transcript()
        old_words = [w for seg in transcript.segments for w in seg.words]
        new_words = words_from_cues(cues)
        if [w.text for w in old_words] == [w.text for w in new_words]:
            return False

        backup = self.dir / ORIGINAL_TRANSCRIPT
        if not backup.exists():
            backup.write_text(self.transcript_path.read_text(encoding="utf-8"), encoding="utf-8")

        # Keep Whisper's segments; each word goes to the segment where it starts.
        segments = transcript.segments
        buckets: list[list] = [[] for _ in segments]
        for w in new_words:
            idx = 0
            for i, seg in enumerate(segments):
                if w.start >= seg.start - 1e-6:
                    idx = i
            buckets[idx].append(w)
        for seg, words in zip(segments, buckets):
            seg.words = words
            seg.text = " ".join(w.text for w in words)
        transcript.segments = [s for s in segments if s.words]
        save_transcript(transcript, self.transcript_path)
        return True

    def words_signature(self) -> str:
        transcript = self.transcript()
        texts = "␟".join(w.text for seg in transcript.segments for w in seg.words)
        return hashlib.sha1(texts.encode("utf-8")).hexdigest()[:16]

    # -- edits per style ------------------------------------------------------

    def edit_path(self, style: str) -> Path:
        return self.dir / f"edicion_{style}.json"

    def save_edit(self, style: str, limits: dict, cues: list[dict]) -> None:
        data = {
            "style": style,
            "limits": limits,
            "words_signature": self.words_signature(),
            "cues": cues,
        }
        self.edit_path(style).write_text(json.dumps(data, ensure_ascii=False, indent=1), encoding="utf-8")

    def load_edit(self, style: str) -> dict | None:
        """Saved manual edits, or None if missing or made on an older
        version of the transcript text (then the style is redone)."""
        path = self.edit_path(style)
        if not path.exists() or not self.has_transcript():
            return None
        data = json.loads(path.read_text(encoding="utf-8"))
        if data.get("words_signature") != self.words_signature():
            return None
        return data

    def discard_edit(self, style: str) -> None:
        self.edit_path(style).unlink(missing_ok=True)

    def cues_for(self, style: str, limits: dict | None = None, prefer_saved: bool = True) -> dict:
        """Cues to show: saved edits if they match, else a fresh segmentation
        with the given limits (or the last ones used for that style)."""
        saved = self.load_edit(style) if prefer_saved else None
        if limits is None:
            limits = self.read_meta().get("limits", {}).get(style)
        preset, warnings = preset_with_limits(style, limits)
        if saved is not None:
            preset, warnings = preset_with_limits(style, saved.get("limits"))
            return {
                "style": style,
                "limits": limits_of(preset),
                "cues": saved["cues"],
                "edited": True,
                "warnings": warnings,
                "stats": None,
            }
        cues, stats = segment(self.transcript(), style, preset)
        return {
            "style": style,
            "limits": limits_of(preset),
            "cues": [cue_to_dict(c) for c in cues],
            "edited": False,
            "warnings": warnings,
            "stats": asdict(stats),
        }

    # -- media for the interface ----------------------------------------------

    @property
    def preview_path(self) -> Path:
        return self.dir / PREVIEW_FILE

    @property
    def waveform_path(self) -> Path:
        return self.dir / WAVEFORM_FILE

    @property
    def thumbs_dir(self) -> Path:
        return self.dir / THUMBS_DIR

    def thumbs(self) -> list[str]:
        if not self.thumbs_dir.exists():
            return []
        return sorted(p.name for p in self.thumbs_dir.glob("*.jpg") if not p.name.startswith("._"))


def project_id_for(video_path: Path) -> str:
    return video_path.stem.strip() or "video"


def list_projects() -> list[dict]:
    if not OUTPUT_ROOT.exists():
        return []
    items = []
    for folder in OUTPUT_ROOT.iterdir():
        if not folder.is_dir() or folder.name.startswith((".", "_")):
            continue
        project = Project(folder.name)
        if not project.has_transcript() and not project.meta_path.exists():
            continue
        source = project.source()
        items.append(
            {
                "id": project.id,
                "name": source.name if source else project.id,
                "transcribed": project.has_transcript(),
                "source_found": source is not None,
                "modified": max(p.stat().st_mtime for p in folder.iterdir()) if any(folder.iterdir()) else 0,
            }
        )
    items.sort(key=lambda x: x["modified"], reverse=True)
    return items


# ---------------------------------------------------------------------------
# Video probing and light media for the interface (FFmpeg)
# ---------------------------------------------------------------------------


def probe_video(video_path: Path) -> dict:
    """Width/height as displayed, duration and frame rate."""
    from rotulo.burn import probe_video_dimensions

    width, height = probe_video_dimensions(video_path)
    cmd = [
        "ffprobe", "-v", "error",
        "-show_entries", "format=duration:stream=r_frame_rate,codec_type",
        "-of", "json", str(video_path),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    data = json.loads(result.stdout or "{}")
    duration = float(data.get("format", {}).get("duration") or 0.0)
    fps = 0.0
    for stream in data.get("streams", []):
        if stream.get("codec_type") == "video":
            num, _, den = str(stream.get("r_frame_rate", "0/1")).partition("/")
            try:
                fps = float(num) / float(den or 1)
            except (ValueError, ZeroDivisionError):
                fps = 0.0
            break
    return {"width": width, "height": height, "duration": duration, "fps": round(fps, 3)}
