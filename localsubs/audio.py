"""Audio extraction from video files using FFmpeg."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

FFMPEG_BIN = "ffmpeg"
SAMPLE_RATE_HZ = 16000


class FFmpegNotFoundError(RuntimeError):
    pass


class AudioExtractionError(RuntimeError):
    pass


def check_ffmpeg() -> None:
    """Raise a clear Spanish error if FFmpeg is missing from PATH."""
    if shutil.which(FFMPEG_BIN) is not None:
        return
    raise FFmpegNotFoundError(
        "No se encontro FFmpeg en el sistema.\n\n"
        "Opciones para instalarlo:\n"
        "  1) Con Homebrew:       brew install ffmpeg\n"
        "  2) Binario estatico (sin Homebrew): descargar un build desde\n"
        "     https://www.osxexperts.net/ y colocarlo en una carpeta de tu\n"
        "     PATH (por ejemplo ~/.local/bin).\n\n"
        "Importante: el FFmpeg debe incluir soporte de libass (subtitulos).\n"
        "Verificalo con:  ffmpeg -filters | grep ass\n"
        "Debe aparecer una linea con el filtro 'ass'."
    )


def extract_audio(video_path: Path, output_wav: Path) -> Path:
    """Extract mono 16 kHz PCM WAV audio from a video file.

    Overwrites output_wav if it already exists. Never touches video_path.
    """
    check_ffmpeg()
    if not video_path.exists():
        raise FileNotFoundError(f"No se encontro el video: {video_path}")

    output_wav.parent.mkdir(parents=True, exist_ok=True)

    cmd = [
        FFMPEG_BIN,
        "-y",
        "-i", str(video_path),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", str(SAMPLE_RATE_HZ),
        "-ac", "1",
        str(output_wav),
    ]
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise AudioExtractionError(
            f"FFmpeg no pudo extraer el audio de '{video_path.name}'.\n"
            f"Detalle de FFmpeg:\n{result.stderr[-2000:]}"
        )
    return output_wav
