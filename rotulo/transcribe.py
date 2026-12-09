"""Transcription using faster-whisper with word-level timestamps."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

from faster_whisper import WhisperModel
from tqdm import tqdm

DEFAULT_MODEL = "small"
DEFAULT_LANGUAGE = "es"

# Tamanos aproximados de descarga (MB) de los modelos de faster-whisper,
# segun los repos "Systran/faster-whisper-<modelo>" en Hugging Face.
# Se descargan una sola vez y quedan en cache local (~/.cache/huggingface).
MODEL_SIZES_MB: dict[str, int] = {
    "tiny": 75,
    "base": 145,
    "small": 490,
    "medium": 1500,
    "large-v3": 3100,
    "large-v3-turbo": 1600,
}

MODEL_REPO_PREFIX = "Systran/faster-whisper-"


@dataclass
class WordInfo:
    text: str
    start: float
    end: float
    confidence: float


@dataclass
class SegmentInfo:
    text: str
    start: float
    end: float
    words: list[WordInfo]


def is_model_cached(model_size: str) -> bool:
    """Check whether a model's weights already exist in the local HF cache."""
    try:
        from huggingface_hub import scan_cache_dir
    except ImportError:
        return False

    repo_id = MODEL_REPO_PREFIX + model_size
    try:
        cache_info = scan_cache_dir()
    except Exception:
        return False
    return any(repo.repo_id == repo_id for repo in cache_info.repos)


def describe_model_download(model_size: str) -> str:
    """Return a Spanish message describing the download (or cache) status."""
    size_mb = MODEL_SIZES_MB.get(model_size)
    size_txt = f"~{size_mb} MB" if size_mb else "tamano desconocido"
    if is_model_cached(model_size):
        return f"El modelo Whisper '{model_size}' ya esta en cache local, no se vuelve a descargar."
    return f"Se va a descargar el modelo Whisper '{model_size}' ({size_txt}), solo la primera vez."


def transcribe_audio(
    wav_path: Path,
    language: str = DEFAULT_LANGUAGE,
    model_size: str = DEFAULT_MODEL,
) -> Iterator[SegmentInfo]:
    """Transcribe audio, yielding segments with word timestamps as they are ready.

    Prints each recognized sentence to the terminal with a progress bar.
    """
    print(describe_model_download(model_size))
    model = WhisperModel(model_size, device="cpu", compute_type="int8")

    segments, info = model.transcribe(
        str(wav_path),
        language=language,
        word_timestamps=True,
    )

    progress = tqdm(
        total=round(info.duration, 1),
        unit="s",
        desc="Transcribiendo",
        bar_format="{l_bar}{bar}| {n:.1f}/{total:.1f}s",
    )
    last_end = 0.0
    for segment in segments:
        words = [
            WordInfo(
                text=w.word.strip(),
                start=w.start,
                end=w.end,
                confidence=w.probability,
            )
            for w in (segment.words or [])
        ]
        tqdm.write(
            f"  [{segment.start:6.2f}s -> {segment.end:6.2f}s] {segment.text.strip()}"
        )
        progress.update(round(segment.end - last_end, 1))
        last_end = segment.end
        yield SegmentInfo(
            text=segment.text.strip(),
            start=segment.start,
            end=segment.end,
            words=words,
        )
    progress.close()
