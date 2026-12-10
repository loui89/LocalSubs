"""Manual cue editing used by the local interface (fase 3).

Pure functions: they take cues and a preset and return new cues, without
touching disk. The server (rotulo/server) calls them and the interface keeps
the undo history.

A cue always keeps the transcript words it covers, so the same edits can be
exported in any format and text corrections can flow back into
transcript.json (see rotulo/project.py).
"""

from __future__ import annotations

import uuid
from dataclasses import replace

from rotulo.segment import (
    CinePreset,
    Cue,
    SocialPreset,
    _greedy_wrap,
    _join_words,
    _wrap_lines,
)
from rotulo.transcribe import WordInfo


class EditError(ValueError):
    """An edit that cannot be applied; the message is shown to the user."""


# ---------------------------------------------------------------------------
# Serialization (the interface talks JSON)
# ---------------------------------------------------------------------------


def new_cue_id() -> str:
    return uuid.uuid4().hex[:10]


def word_to_dict(w: WordInfo) -> dict:
    return {
        "text": w.text,
        "start": round(w.start, 3),
        "end": round(w.end, 3),
        "confidence": round(w.confidence, 4),
    }


def word_from_dict(d: dict) -> WordInfo:
    return WordInfo(
        text=str(d["text"]),
        start=float(d["start"]),
        end=float(d["end"]),
        confidence=float(d.get("confidence", 1.0)),
    )


def cue_to_dict(cue: Cue, cue_id: str | None = None) -> dict:
    # Cues fresh from the segmenter get an id from their start time, so the
    # interface keeps the same blocks while the transcription grows.
    return {
        "id": cue_id or f"c{round(cue.start * 1000):08d}",
        "start": round(cue.start, 3),
        "end": round(cue.end, 3),
        "text": cue.text,
        "lines": list(cue.lines),
        "words": [word_to_dict(w) for w in cue.words],
    }


def cue_from_dict(d: dict) -> tuple[Cue, str]:
    words = [word_from_dict(w) for w in d.get("words", [])]
    text = str(d.get("text") or _join_words([w.text for w in words]))
    lines = [str(x) for x in d.get("lines") or [text]]
    cue = Cue(
        words=words,
        text=text,
        lines=lines,
        start=float(d["start"]),
        end=float(d["end"]),
    )
    return cue, str(d.get("id") or new_cue_id())


# ---------------------------------------------------------------------------
# Line layout
# ---------------------------------------------------------------------------


def layout_lines(word_texts: list[str], preset: CinePreset | SocialPreset) -> list[str]:
    """Lay out words in lines with the same rules as the segmenter.

    If the words do not fit in the preset's lines (a manual edit can make a
    cue longer than the maximum), wrap greedily instead of failing: the
    interface marks that cue in red so the user knows it is too long.
    """
    if not word_texts:
        return [""]
    if isinstance(preset, SocialPreset):
        text = _join_words(word_texts)
        if len(text) <= preset.line_chars or len(word_texts) == 1:
            return [text]
    lines = _wrap_lines(word_texts, preset.line_chars, preset.max_lines)
    if lines is not None:
        return lines
    return [_join_words(line) for line in _greedy_wrap(word_texts, preset.line_chars)]


def rebuild_cue(cue: Cue, preset: CinePreset | SocialPreset) -> Cue:
    texts = [w.text for w in cue.words]
    return replace(cue, text=_join_words(texts), lines=layout_lines(texts, preset))


# ---------------------------------------------------------------------------
# Edits
# ---------------------------------------------------------------------------


def edit_cue_text(cue: Cue, new_text: str, preset: CinePreset | SocialPreset) -> Cue:
    """Replace a cue's text, keeping word timings as much as possible.

    Same number of words: each word keeps its own timing (typical typo fix).
    Different number: the new words share the original time span in
    proportion to their length.
    """
    tokens = new_text.split()
    if not tokens:
        raise EditError("El subtítulo no puede quedar vacío.")

    old = cue.words
    if old and len(tokens) == len(old):
        words = [
            WordInfo(text=t, start=w.start, end=w.end, confidence=w.confidence if t == w.text else 1.0)
            for t, w in zip(tokens, old)
        ]
    else:
        span_start = old[0].start if old else cue.start
        span_end = old[-1].end if old else cue.end
        if span_end <= span_start:
            span_end = span_start + 0.01 * len(tokens)
        weights = [len(t) + 1 for t in tokens]
        total = sum(weights)
        words = []
        t0 = span_start
        for token, weight in zip(tokens, weights):
            t1 = t0 + (span_end - span_start) * weight / total
            words.append(WordInfo(text=token, start=round(t0, 3), end=round(t1, 3), confidence=1.0))
            t0 = t1

    return rebuild_cue(replace(cue, words=words), preset)


def split_cue(
    cue: Cue, preset: CinePreset | SocialPreset, at: float | None = None
) -> tuple[Cue, Cue]:
    """Split a cue in two at a word boundary.

    With `at` (the playhead time) inside the cue, cut at the word boundary
    closest to it, like a video editor. Otherwise cut where both halves
    have the most similar length.
    """
    words = cue.words
    if len(words) < 2:
        raise EditError("Este subtítulo tiene una sola palabra, no se puede dividir.")

    candidates = range(1, len(words))
    if at is not None and cue.start < at < cue.end:
        k = min(candidates, key=lambda i: abs((words[i - 1].end + words[i].start) / 2 - at))
    else:
        total = len(_join_words([w.text for w in words]))
        k = min(
            candidates,
            key=lambda i: abs(len(_join_words([w.text for w in words[:i]])) - total / 2),
        )

    left, right = words[:k], words[k:]
    gap = right[0].start - left[-1].end
    if gap * 1000 < preset.close_gap_ms:
        boundary = round((left[-1].end + right[0].start) / 2, 3)
        left_end, right_start = boundary, boundary
    else:
        left_end, right_start = left[-1].end, right[0].start
    left_end = max(left_end, cue.start + 0.05)
    right_start = min(max(right_start, left_end), cue.end - 0.05)

    a = rebuild_cue(Cue(words=left, text="", lines=[], start=cue.start, end=left_end), preset)
    b = rebuild_cue(Cue(words=right, text="", lines=[], start=right_start, end=cue.end), preset)
    return a, b


def merge_cues(a: Cue, b: Cue, preset: CinePreset | SocialPreset) -> Cue:
    """Join two neighbouring cues into one."""
    first, second = (a, b) if a.start <= b.start else (b, a)
    merged = Cue(
        words=list(first.words) + list(second.words),
        text="",
        lines=[],
        start=min(first.start, second.start),
        end=max(first.end, second.end),
    )
    return rebuild_cue(merged, preset)


def words_from_cues(cues: list[Cue]) -> list[WordInfo]:
    """All words of the edited cues, in time order: the corrected transcript."""
    return sorted((w for c in cues for w in c.words), key=lambda w: w.start)
