"""Local server for the LocalSubs interface.

Runs only on this computer (127.0.0.1). The browser page talks to it to
open a video, watch the live transcription, edit subtitles and export.
"""

from __future__ import annotations

import asyncio
import json
import os
import shutil
import subprocess
import sys
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import Body, FastAPI, File, HTTPException, UploadFile
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles

from localsubs.editing import (
    EditError,
    cue_from_dict,
    cue_to_dict,
    edit_cue_text,
    merge_cues,
    new_cue_id,
    split_cue,
)
from localsubs.export.ass import build_ass
from localsubs import fonts
from localsubs.look import (
    RANGES,
    Look,
    all_presets,
    default_preset,
    delete_user_preset,
    find_preset,
    save_user_preset,
)
from localsubs.project import (
    FONTS_DIR,
    OUTPUT_ROOT,
    STYLES,
    VIDEO_EXTENSIONS,
    Project,
    limits_of,
    list_projects,
    preset_with_limits,
    probe_video,
    project_id_for,
)
from localsubs.server import jobs
from localsubs.server.events import EventHub

STATIC_DIR = Path(__file__).resolve().parent / "static"
UPLOADS_DIR = OUTPUT_ROOT / "_videos"

hub = EventHub()


@asynccontextmanager
async def lifespan(_app: FastAPI):
    hub.bind(asyncio.get_running_loop())
    yield


app = FastAPI(title="LocalSubs", lifespan=lifespan, docs_url=None, redoc_url=None)


def _project(project_id: str) -> Project:
    try:
        project = Project(project_id)
    except ValueError:
        raise HTTPException(404, "Proyecto no válido.")
    if not project.dir.exists():
        raise HTTPException(404, "No existe ese proyecto.")
    return project


def _source(project: Project) -> Path:
    source = project.source()
    if source is None:
        raise HTTPException(
            409,
            "No encuentro el video original de este proyecto. Vuelve a arrastrarlo para abrirlo.",
        )
    return source


def _style(value: str | None) -> str:
    if value not in STYLES:
        raise HTTPException(400, "Estilo desconocido.")
    return value


def _preset(payload: dict):
    style = _style(payload.get("style"))
    preset, warnings = preset_with_limits(style, payload.get("limits"))
    return style, preset, warnings


def _look(payload: dict, style: str) -> Look:
    return Look.from_dict(payload.get("look"), base=default_preset(style).look)


def _saved_look(meta: dict, style: str) -> tuple[str, Look]:
    """The project's look; projects made before looks existed get the style's preset."""
    preset = find_preset(meta.get("preset_id"))
    if preset is None or preset.mode != style:
        preset = default_preset(style)
    if meta.get("look") and meta.get("preset_id") == preset.id:
        return preset.id, Look.from_dict(meta["look"], base=preset.look)
    return preset.id, preset.look


def open_video(path: Path) -> Project:
    """Create (or reuse) the project folder for a video on disk."""
    path = path.resolve()
    if not path.exists() or path.suffix.lower() not in VIDEO_EXTENSIONS:
        raise HTTPException(400, f"No es un video que pueda abrir: {path.name}")

    base = project_id_for(path)
    project_id, n = base, 1
    while True:
        project = Project(project_id)
        current = project.source() if project.dir.exists() else None
        if current is None or _same_file(current, path):
            break
        n += 1
        project_id = f"{base}-{n}"

    info = probe_video(path)
    project.write_meta(source=str(path), video=info)
    return project


def _same_file(a: Path, b: Path) -> bool:
    try:
        return a.resolve() == b.resolve() or (a.name == b.name and a.stat().st_size == b.stat().st_size)
    except OSError:
        return False


def _project_payload(project: Project) -> dict:
    source = project.source()
    meta = project.read_meta()
    info = meta.get("video")
    if source is not None and not info:
        info = probe_video(source)
        meta = project.write_meta(video=info)
    style = meta.get("style", "cine")
    data = {
        "id": project.id,
        "name": source.name if source else project.id,
        "source_found": source is not None,
        "video": info,
        "style": style,
        "language": meta.get("language", "es"),
        "quality": meta.get("quality", "equilibrada"),
        "transcribed": project.has_transcript(),
        "transcribing": jobs.is_running(project.id, "transcripcion"),
        "folder": str(project.dir),
        "media": {
            "video": project.preview_path.exists(),
            "onda": project.waveform_path.exists(),
            "miniaturas": project.thumbs(),
        },
    }
    data["preset_id"], look = _saved_look(meta, style)
    data["look"] = look.to_dict()
    if project.has_transcript() and not data["transcribing"]:
        data.update(project.cues_for(style))
        data["model"] = project.transcript().model
    else:
        preset, _ = preset_with_limits(style, meta.get("limits", {}).get(style))
        data["limits"] = limits_of(preset)
        data["cues"] = []
    return data


@app.get("/api/estilos")
def styles_catalog():
    return {
        "presets": [p.to_dict() for p in all_presets()],
        "fuentes": fonts.catalog_payload(),
        "rangos": RANGES,
    }


@app.post("/api/estilos")
def save_preset(payload: dict = Body(...)):
    style = _style(payload.get("mode"))
    try:
        preset = save_user_preset(str(payload.get("name", "")), style, _look(payload, style))
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    return preset.to_dict()


@app.delete("/api/estilos/{preset_id}")
def remove_preset(preset_id: str):
    if not delete_user_preset(preset_id):
        raise HTTPException(404, "Ese estilo no existe o no es tuyo.")
    return {"ok": True}


@app.get("/api/fuentes/{family}/{index}")
def font_file(family: str, index: int):
    path = fonts.file_for(family, index)
    if path is None:
        raise HTTPException(404, "Fuente no encontrada.")
    return FileResponse(path, headers={"Cache-Control": "max-age=86400"})


@app.post("/api/fuentes")
async def upload_font(file: UploadFile = File(...)):
    content = await file.read()
    try:
        added = fonts.add_user_font(file.filename or "fuente.ttf", content)
    except fonts.FontError as exc:
        raise HTTPException(400, str(exc))
    return {"agregadas": added, "fuentes": fonts.catalog_payload()}


@app.get("/api/inicio")
def start_screen():
    return {"calidades": jobs.quality_options(), "recientes": list_projects()}


@app.post("/api/buscar")
def find_existing(payload: dict = Body(...)):
    """Before uploading a dropped file, check if we already know it (same
    name and size), to avoid copying a big video again."""
    name, size = str(payload.get("name", "")), int(payload.get("size", -1))
    for item in list_projects():
        project = Project(item["id"])
        source = project.source()
        try:
            if source and source.name == name and source.stat().st_size == size:
                return {"id": project.id}
        except OSError:
            continue
    return {"id": None}


@app.post("/api/subir")
async def upload(file: UploadFile = File(...)):
    """A video dropped in the browser: keep a copy in salida/_videos/."""
    name = Path(file.filename or "video.mp4").name
    if Path(name).suffix.lower() not in VIDEO_EXTENSIONS:
        raise HTTPException(400, "Ese archivo no parece un video (MP4 o MOV).")
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    target = UPLOADS_DIR / name
    tmp = target.with_name(target.name + ".subiendo")
    with tmp.open("wb") as out:
        while chunk := await file.read(8 * 1024 * 1024):
            out.write(chunk)
    tmp.replace(target)
    project = open_video(target)
    return {"id": project.id}


@app.post("/api/abrir")
def open_path(payload: dict = Body(...)):
    project = open_video(Path(str(payload.get("path", ""))).expanduser())
    return {"id": project.id}


@app.get("/api/proyectos/{project_id}")
def get_project(project_id: str):
    project = _project(project_id)
    source = project.source()
    if source is not None:
        jobs.start_media(hub, project, source)
    return _project_payload(project)


@app.get("/api/proyectos/{project_id}/eventos")
async def events(project_id: str):
    _project(project_id)
    return StreamingResponse(
        hub.stream(project_id),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )


@app.post("/api/proyectos/{project_id}/transcribir")
def transcribe(project_id: str, payload: dict = Body(...)):
    project = _project(project_id)
    source = _source(project)
    style = _style(payload.get("style", "cine"))
    language = str(payload.get("language") or "es")
    quality = str(payload.get("quality") or "equilibrada")
    if quality not in jobs.QUALITIES:
        raise HTTPException(400, "Calidad desconocida.")
    project.write_meta(language=language, quality=quality, style=style)
    hub.forget(project.id, "transcripcion")
    started = jobs.start_transcription(hub, project, source, language, quality, style)
    return {"started": started}


@app.get("/api/proyectos/{project_id}/video")
def video(project_id: str):
    project = _project(project_id)
    if project.preview_path.exists():
        return FileResponse(project.preview_path, media_type="video/mp4")
    raise HTTPException(404, "La vista previa todavía se está preparando.")


@app.get("/api/proyectos/{project_id}/onda")
def waveform(project_id: str):
    project = _project(project_id)
    if not project.waveform_path.exists():
        raise HTTPException(404, "Todavía no está lista.")
    return JSONResponse(json.loads(project.waveform_path.read_text(encoding="utf-8")))


@app.get("/api/proyectos/{project_id}/miniaturas/{name}")
def thumbnail(project_id: str, name: str):
    project = _project(project_id)
    path = project.thumbs_dir / Path(name).name
    if not path.exists():
        raise HTTPException(404, "No existe.")
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "max-age=3600"})


@app.post("/api/proyectos/{project_id}/estilo")
def change_style(project_id: str, payload: dict = Body(...)):
    """Switch style or character limits. Never re-transcribes."""
    project = _project(project_id)
    style = _style(payload.get("style"))
    limits = payload.get("limits")
    resegment = bool(payload.get("resegment"))
    meta = project.read_meta()
    if limits is not None:
        preset, _ = preset_with_limits(style, limits)
        all_limits = meta.get("limits", {})
        all_limits[style] = limits_of(preset)
        project.write_meta(limits=all_limits)
    project.write_meta(style=style)
    if payload.get("look") is not None:
        preset = find_preset(payload.get("preset_id")) or default_preset(style)
        project.write_meta(preset_id=preset.id, look=_look(payload, style).to_dict())
    if resegment:
        project.discard_edit(style)
    return project.cues_for(style, limits, prefer_saved=not resegment)


@app.put("/api/proyectos/{project_id}/apariencia")
def save_look(project_id: str, payload: dict = Body(...)):
    """Autosave for the look sliders; never touches the subtitles themselves."""
    project = _project(project_id)
    style = _style(project.read_meta().get("style", "cine"))
    preset = find_preset(payload.get("preset_id")) or default_preset(style)
    project.write_meta(preset_id=preset.id, look=_look(payload, style).to_dict())
    return {"ok": True}


@app.post("/api/proyectos/{project_id}/ass", response_class=PlainTextResponse)
def ass_text(project_id: str, payload: dict = Body(...)):
    """The exact .ass the export will burn, for the preview."""
    project = _project(project_id)
    style, preset, _ = _preset(payload)
    info = project.read_meta().get("video") or {}
    cues = [cue_from_dict(c)[0] for c in payload.get("cues", [])]
    return build_ass(
        cues, preset, _look(payload, style), int(info.get("width") or 1920), int(info.get("height") or 1080)
    )


@app.post("/api/proyectos/{project_id}/texto")
def edit_text(project_id: str, payload: dict = Body(...)):
    _project(project_id)
    _s, preset, _ = _preset(payload)
    cue, cue_id = cue_from_dict(payload["cue"])
    try:
        return cue_to_dict(edit_cue_text(cue, str(payload.get("text", "")), preset), cue_id)
    except EditError as exc:
        raise HTTPException(400, str(exc))


@app.post("/api/proyectos/{project_id}/dividir")
def split(project_id: str, payload: dict = Body(...)):
    _project(project_id)
    _s, preset, _ = _preset(payload)
    cue, cue_id = cue_from_dict(payload["cue"])
    at = payload.get("at")
    try:
        a, b = split_cue(cue, preset, float(at) if at is not None else None)
    except EditError as exc:
        raise HTTPException(400, str(exc))
    return [cue_to_dict(a, cue_id), cue_to_dict(b, new_cue_id())]


@app.post("/api/proyectos/{project_id}/unir")
def merge(project_id: str, payload: dict = Body(...)):
    _project(project_id)
    _s, preset, _ = _preset(payload)
    a, a_id = cue_from_dict(payload["a"])
    b, _ = cue_from_dict(payload["b"])
    return cue_to_dict(merge_cues(a, b, preset), a_id)


@app.put("/api/proyectos/{project_id}/edicion")
def save_edit(project_id: str, payload: dict = Body(...)):
    """Autosave: keep manual edits and send text fixes to transcript.json."""
    project = _project(project_id)
    style, preset, _ = _preset(payload)
    cues_data = payload.get("cues", [])
    if not project.has_transcript():
        raise HTTPException(409, "Todavía no hay transcripción.")
    cues = [cue_from_dict(c)[0] for c in cues_data]
    text_changed = project.save_text_corrections(cues)
    project.save_edit(style, limits_of(preset), cues_data)
    return {"ok": True, "transcript_changed": text_changed}


@app.post("/api/proyectos/{project_id}/exportar")
def export(project_id: str, payload: dict = Body(...)):
    project = _project(project_id)
    source = _source(project)
    style, preset, _ = _preset(payload)
    hub.forget(project.id, "exportacion")
    look = _look(payload, style)
    started = jobs.start_export(
        hub, project, source, style, limits_of(preset), look, payload.get("cues", []), bool(payload.get("burn", True))
    )
    return {"started": started}


@app.post("/api/proyectos/{project_id}/abrir-carpeta")
def open_folder(project_id: str):
    project = _project(project_id)
    if sys.platform == "win32":
        os.startfile(project.dir)  # type: ignore[attr-defined]
    elif shutil.which("open"):
        subprocess.run(["open", str(project.dir)], check=False)
    elif shutil.which("xdg-open"):
        subprocess.run(["xdg-open", str(project.dir)], check=False)
    return {"ok": True}


app.mount("/fuentes", StaticFiles(directory=FONTS_DIR), name="fuentes")

if (STATIC_DIR / "index.html").exists():
    app.mount("/assets", StaticFiles(directory=STATIC_DIR / "assets"), name="assets")

    @app.get("/{path:path}", include_in_schema=False)
    def ui(path: str):
        candidate = (STATIC_DIR / path).resolve()
        if path and candidate.is_file() and STATIC_DIR in candidate.parents:
            return FileResponse(candidate)
        return FileResponse(STATIC_DIR / "index.html")
else:

    @app.get("/", include_in_schema=False)
    def ui_missing():
        return PlainTextResponse(
            "La interfaz todavía no está compilada. En la carpeta web/ corre:\n\n"
            "  npm install\n  npm run build\n"
        )
