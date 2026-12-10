"""Background jobs: transcription, preview media and export.

Each job runs in its own thread and reports through the EventHub. Only one
job of each kind runs per project at a time.
"""

from __future__ import annotations

import tempfile
import threading
import traceback
from pathlib import Path

from rotulo.audio import extract_audio
from rotulo.burn import burn_subtitles
from rotulo.editing import cue_from_dict, cue_to_dict
from rotulo.export.ass import write_ass
from rotulo.export.srt import write_srt
from rotulo.export.vtt import write_vtt
from rotulo.media import make_preview, make_thumbnails, make_waveform
from rotulo.project import (
    FONTS_DIR,
    Project,
    limits_of,
    preset_with_limits,
    probe_video,
    segment,
)
from rotulo.server.events import EventHub
from rotulo.transcribe import MODEL_SIZES_MB, is_model_cached, transcribe_audio
from rotulo.transcript import Transcript, save_transcript

# Calidad que elige el usuario -> modelo de Whisper.
QUALITIES = {
    "rapida": {"label": "Rápida", "model": "base"},
    "equilibrada": {"label": "Equilibrada", "model": "small"},
    "maxima": {"label": "Máxima", "model": "large-v3-turbo"},
}

_running: dict[tuple[str, str], threading.Thread] = {}
_lock = threading.Lock()


def is_running(project_id: str, kind: str) -> bool:
    thread = _running.get((project_id, kind))
    return thread is not None and thread.is_alive()


def _start(project_id: str, kind: str, target, *args) -> bool:
    with _lock:
        if is_running(project_id, kind):
            return False
        thread = threading.Thread(target=target, args=args, daemon=True, name=f"{kind}:{project_id}")
        _running[(project_id, kind)] = thread
        thread.start()
        return True


def quality_options() -> list[dict]:
    return [
        {
            "key": key,
            "label": q["label"],
            "model": q["model"],
            "size_mb": MODEL_SIZES_MB.get(q["model"]),
            "cached": is_model_cached(q["model"]),
        }
        for key, q in QUALITIES.items()
    ]


# ---------------------------------------------------------------------------
# Transcription (live)
# ---------------------------------------------------------------------------


def start_transcription(hub: EventHub, project: Project, source: Path, language: str, quality: str, style: str) -> bool:
    model = QUALITIES.get(quality, QUALITIES["equilibrada"])["model"]
    return _start(project.id, "transcripcion", _transcribe, hub, project, source, language, model, style)


def _transcribe(hub: EventHub, project: Project, source: Path, language: str, model: str, style: str) -> None:
    def send(**data):
        hub.publish(project.id, {"type": "transcripcion", **data})

    try:
        info = project.read_meta().get("video") or probe_video(source)
        duration = info.get("duration") or 0.0
        cached = is_model_cached(model)
        send(
            fase="preparando",
            texto="Cargando el modelo de Whisper" if cached
            else f"Descargando el modelo de Whisper ({MODEL_SIZES_MB.get(model, '?')} MB, solo la primera vez)",
            progreso=0.0,
        )
        preset, _ = preset_with_limits(style, project.read_meta().get("limits", {}).get(style))
        collected = []
        with tempfile.TemporaryDirectory(prefix="rotulo_audio_") as tmp:
            wav = Path(tmp) / "audio.wav"
            extract_audio(source, wav)
            for seg in transcribe_audio(wav, language=language, model_size=model):
                collected.append(seg)
                partial = Transcript(video=source.name, language=language, model=model, duration=seg.end, segments=collected)
                cues, _ = segment(partial, style, preset)
                send(
                    fase="transcribiendo",
                    texto="Transcribiendo",
                    progreso=min(0.999, seg.end / duration) if duration else 0.5,
                    palabras=[{"text": w.text, "start": w.start, "end": w.end} for w in seg.words],
                    frases=len(collected),
                    style=style,
                    cues=[cue_to_dict(c) for c in cues],
                )

        transcript = Transcript(
            video=source.name,
            language=language,
            model=model,
            duration=collected[-1].end if collected else 0.0,
            segments=collected,
        )
        save_transcript(transcript, project.transcript_path)
        for other in ("cine", "social"):
            project.discard_edit(other)
        result = project.cues_for(style)
        send(fase="listo", texto="Transcripción completa", progreso=1.0, frases=len(collected), model=model, **result)
    except Exception as exc:  # noqa: BLE001 - the user must see any failure
        traceback.print_exc()
        send(fase="error", texto=f"No se pudo transcribir: {exc}", progreso=0.0)


# ---------------------------------------------------------------------------
# Preview media
# ---------------------------------------------------------------------------


def start_media(hub: EventHub, project: Project, source: Path) -> bool:
    if project.preview_path.exists() and project.waveform_path.exists() and project.thumbs():
        return False  # todo listo, nada que hacer
    return _start(project.id, "medios", _media, hub, project, source)


def _media(hub: EventHub, project: Project, source: Path) -> None:
    state = {
        "video": project.preview_path.exists(),
        "onda": project.waveform_path.exists(),
        "miniaturas": bool(project.thumbs()),
    }

    def send(texto: str | None = None):
        hub.publish(project.id, {"type": "medios", "texto": texto, **state, "lista_miniaturas": project.thumbs()})

    try:
        send()
        if not state["video"]:
            send("Preparando la vista previa")
            make_preview(source, project.preview_path)
            state["video"] = True
            send()
        if not state["onda"]:
            make_waveform(project.preview_path, project.waveform_path)
            state["onda"] = True
            send()
        if not state["miniaturas"]:
            duration = (project.read_meta().get("video") or {}).get("duration") or 0.0
            make_thumbnails(project.preview_path, project.thumbs_dir, duration)
            state["miniaturas"] = True
        send()
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        send(f"No se pudo preparar la vista previa: {exc}")


# ---------------------------------------------------------------------------
# Export
# ---------------------------------------------------------------------------


def start_export(hub: EventHub, project: Project, source: Path, style: str, limits: dict, cues: list[dict], burn: bool) -> bool:
    return _start(project.id, "exportacion", _export, hub, project, source, style, limits, cues, burn)


def _export(hub: EventHub, project: Project, source: Path, style: str, limits: dict, cues_data: list[dict], burn: bool) -> None:
    def send(**data):
        hub.publish(project.id, {"type": "exportacion", **data})

    try:
        send(fase="exportando", progreso=0.0)
        preset, _ = preset_with_limits(style, limits)
        cues = [cue_from_dict(c)[0] for c in cues_data]
        info = project.read_meta().get("video") or probe_video(source)

        suffix = "" if style == "cine" else f"_{style}"
        stem = source.stem
        srt_path = project.dir / f"{stem}{suffix}.srt"
        vtt_path = project.dir / f"{stem}{suffix}.vtt"
        ass_path = project.dir / f"{stem}{suffix}.ass"
        write_srt(cues, srt_path)
        write_vtt(cues, vtt_path)
        write_ass(cues, preset, ass_path, info["width"], info["height"])
        files = [srt_path.name, vtt_path.name, ass_path.name]

        if burn:
            mp4_path = project.dir / f"{stem}{suffix}_subtitulado.mp4"
            burn_subtitles(
                source, ass_path, mp4_path, FONTS_DIR,
                on_progress=lambda f: send(fase="exportando", progreso=round(0.02 + 0.98 * f, 3)),
            )
            files.append(mp4_path.name)

        send(fase="listo", progreso=1.0, carpeta=str(project.dir), archivos=files, limits=limits_of(preset))
    except Exception as exc:  # noqa: BLE001
        traceback.print_exc()
        send(fase="error", progreso=0.0, texto=f"No se pudo exportar: {exc}")
