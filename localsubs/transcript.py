"""transcript.json: the single source of truth for a video's transcription.

Styles, exporters and the burner all read from this file and never
re-transcribe on their own.
"""

from __future__ import annotations

import json
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

from localsubs.audio import extract_audio
from localsubs.transcribe import SegmentInfo, WordInfo, transcribe_audio

TRANSCRIPT_FILENAME = "transcript.json"


@dataclass
class Transcript:
    video: str
    language: str
    model: str
    duration: float
    segments: list[SegmentInfo] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "video": self.video,
            "language": self.language,
            "model": self.model,
            "duration": self.duration,
            "segments": [
                {
                    "text": seg.text,
                    "start": seg.start,
                    "end": seg.end,
                    "words": [
                        {
                            "text": w.text,
                            "start": w.start,
                            "end": w.end,
                            "confidence": w.confidence,
                        }
                        for w in seg.words
                    ],
                }
                for seg in self.segments
            ],
        }

    @classmethod
    def from_dict(cls, data: dict) -> "Transcript":
        segments = [
            SegmentInfo(
                text=seg["text"],
                start=seg["start"],
                end=seg["end"],
                words=[
                    WordInfo(
                        text=w["text"],
                        start=w["start"],
                        end=w["end"],
                        confidence=w["confidence"],
                    )
                    for w in seg["words"]
                ],
            )
            for seg in data["segments"]
        ]
        return cls(
            video=data["video"],
            language=data["language"],
            model=data["model"],
            duration=data["duration"],
            segments=segments,
        )


def save_transcript(transcript: Transcript, path: Path) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(transcript.to_dict(), ensure_ascii=False, indent=2),
        encoding="utf-8",
    )


def load_transcript(path: Path) -> Transcript:
    data = json.loads(path.read_text(encoding="utf-8"))
    return Transcript.from_dict(data)


def build_transcript(video_path: Path, language: str, model_size: str) -> Transcript:
    """Extract audio to a temporary file and transcribe it end to end."""
    with tempfile.TemporaryDirectory(prefix="localsubs_audio_") as tmp_dir:
        wav_path = Path(tmp_dir) / "audio.wav"
        print("Extrayendo audio del video...")
        extract_audio(video_path, wav_path)
        segments = list(
            transcribe_audio(wav_path, language=language, model_size=model_size)
        )

    duration = segments[-1].end if segments else 0.0
    return Transcript(
        video=video_path.name,
        language=language,
        model=model_size,
        duration=duration,
        segments=segments,
    )


def get_or_create_transcript(
    video_path: Path,
    output_dir: Path,
    language: str,
    model_size: str,
    retranscribe: bool = False,
) -> Transcript:
    """Reuse transcript.json in output_dir unless it's missing or retranscribe=True."""
    transcript_path = output_dir / TRANSCRIPT_FILENAME
    if transcript_path.exists() and not retranscribe:
        print(
            f"Ya existe {transcript_path}, se reutiliza en lugar de "
            "volver a transcribir (usa --retranscribe para forzarlo)."
        )
        return load_transcript(transcript_path)

    transcript = build_transcript(video_path, language, model_size)
    save_transcript(transcript, transcript_path)
    return transcript
