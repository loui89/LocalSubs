"""Cine style subtitle segmentation.

Groups the words of a transcript into subtitle cues following the rules
of docs/SPEC.md ("Estilos de subtitulos", estilo Cine):

- Up to 2 lines, up to `line_chars` characters per line.
- Between `min_chars` and `max_chars` characters per subtitle.
- Between `min_duration` and `max_duration` seconds per subtitle.
- Reading speed capped at `max_cps` characters per second.
- Cut at punctuation when available, otherwise at pauses longer than
  `pause_split_ms`.
- Never leave a lone article/preposition/conjunction at the end of a line.
- Subtitles over `max_chars` get split; subtitles under `min_chars` get
  merged with their nearest neighbour when the gap is small enough.
- A word longer than `line_chars` is never split; it gets its own line.
- Gaps shorter than `close_gap_ms` between subtitles are closed.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, replace
from pathlib import Path

from rotulo.transcribe import WordInfo
from rotulo.transcript import Transcript

STRONG_PUNCT = ".!?…"  # sentence-ending punctuation: . ! ? …
SOFT_PUNCT = ",;:"  # preferred split points inside a forced split

# Articulos, preposiciones y conjunciones que nunca deben quedar solos al
# final de una linea en el estilo Cine.
STICKY_WORDS = frozenset(
    {
        # articulos
        "el", "la", "los", "las", "un", "una", "unos", "unas", "lo",
        # preposiciones
        "a", "ante", "bajo", "cabe", "con", "contra", "de", "desde",
        "durante", "en", "entre", "hacia", "hasta", "mediante", "para",
        "por", "segun", "según", "sin", "so", "sobre", "tras", "versus",
        "via", "vía",
        # conjunciones
        "y", "e", "o", "u", "ni", "que", "si", "pero", "mas", "más",
        "sino", "aunque", "porque", "pues", "como",
    }
)

_STRIP_RE = re.compile(r"^[^\w]+|[^\w]+$", re.UNICODE)


@dataclass
class CinePreset:
    name: str
    max_lines: int
    line_chars: int
    min_chars: int
    max_chars: int
    min_duration: float
    max_duration: float
    max_cps: float
    pause_split_ms: float
    merge_gap_s: float
    close_gap_ms: float
    fade_ms: float
    font: str
    font_weight: int
    font_size_pct: float
    color: str
    shadow: str
    position: str
    safe_margin_pct: float

    @classmethod
    def from_dict(cls, data: dict) -> "CinePreset":
        return cls(**data)

    @classmethod
    def load(cls, path: Path) -> "CinePreset":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


@dataclass
class SocialPreset:
    name: str
    max_lines: int
    line_chars: int
    min_chars: int
    max_chars: int
    max_duration: float
    max_gap_s: float
    close_gap_ms: float
    pop_ms: float
    font: str
    font_weight: int
    font_size_pct: float
    color: str
    highlight_color: str
    outline_pct: float
    position: str
    safe_margin_pct: float

    @classmethod
    def from_dict(cls, data: dict) -> "SocialPreset":
        return cls(**data)

    @classmethod
    def load(cls, path: Path) -> "SocialPreset":
        return cls.from_dict(json.loads(path.read_text(encoding="utf-8")))


def apply_overrides(
    preset: CinePreset | SocialPreset,
    min_chars: int | None = None,
    max_chars: int | None = None,
    line_chars: int | None = None,
) -> tuple[CinePreset | SocialPreset, list[str]]:
    """Apply CLI overrides, enforcing max_chars <= max_lines * line_chars.

    Returns the adjusted preset and a list of Spanish warning messages.
    """
    warnings: list[str] = []
    new_preset = replace(preset)
    if min_chars is not None:
        new_preset.min_chars = min_chars
    if max_chars is not None:
        new_preset.max_chars = max_chars
    if line_chars is not None:
        new_preset.line_chars = line_chars

    limit = new_preset.max_lines * new_preset.line_chars
    if new_preset.max_chars > limit:
        warnings.append(
            f"El máximo por subtítulo ({new_preset.max_chars}) supera "
            f"{new_preset.max_lines} x {new_preset.line_chars} = {limit} "
            f"caracteres; se ajusta a {limit}."
        )
        new_preset.max_chars = limit
    return new_preset, warnings


@dataclass
class Cue:
    words: list[WordInfo]
    text: str
    lines: list[str]
    start: float
    end: float


@dataclass
class SegmentStats:
    total: int = 0
    merged: int = 0
    split: int = 0


def segment_cine(transcript: Transcript, preset: CinePreset) -> tuple[list[Cue], SegmentStats]:
    """Turn a transcript's words into Cine-style subtitle cues."""
    words = [w for seg in transcript.segments for w in seg.words]
    if not words:
        return [], SegmentStats()

    stats = SegmentStats()

    raw_groups = _group_words_into_cues(words, preset, stats)

    sized_groups: list[list[WordInfo]] = []
    for group in raw_groups:
        pieces = _split_until_fits(group, preset)
        if len(pieces) > 1:
            stats.split += len(pieces) - 1
        sized_groups.extend(pieces)

    merged_groups = sized_groups
    for _ in range(5):  # converge: fixing sticky ends can re-expose a short cue
        next_groups = _merge_short_cues(merged_groups, preset, stats)
        next_groups = _fix_sticky_cue_ends(next_groups, preset)
        if next_groups == merged_groups:
            merged_groups = next_groups
            break
        merged_groups = next_groups

    timed = _compute_timing(merged_groups, preset)
    _close_small_gaps(timed, preset)

    cues: list[Cue] = []
    for group, (start, end) in zip(merged_groups, timed):
        word_texts = [w.text for w in group]
        text = _join_words(word_texts)
        lines = _wrap_lines(word_texts, preset.line_chars, preset.max_lines)
        if lines is None:
            # Should not happen: groups are pre-sized to fit by _split_until_fits.
            lines = [text]
        cues.append(Cue(words=group, text=text, lines=lines, start=start, end=end))

    stats.total = len(cues)
    return cues, stats


def segment_social(
    transcript: Transcript, preset: SocialPreset
) -> tuple[list[Cue], SegmentStats]:
    """Turn a transcript's words into Social style cues: 1 to 3 words per
    subtitle, no sentence/pause logic, duration matches the words' own
    timing (docs/SPEC.md, "Estilos de subtitulos", fila Social).
    """
    words = [w for seg in transcript.segments for w in seg.words]
    if not words:
        return [], SegmentStats()

    stats = SegmentStats()
    groups = _group_words_social(words, preset)
    timed = _compute_timing_social(groups, preset)
    _close_small_gaps(timed, preset)

    cues: list[Cue] = []
    for group, (start, end) in zip(groups, timed):
        text = _join_words([w.text for w in group])
        cues.append(Cue(words=group, text=text, lines=[text], start=start, end=end))

    stats.total = len(cues)
    return cues, stats


def _group_words_social(
    words: list[WordInfo], preset: SocialPreset
) -> list[list[WordInfo]]:
    groups: list[list[WordInfo]] = []
    i, n = 0, len(words)
    while i < n:
        group = [words[i]]
        i += 1
        while i < n and len(group) < 3:
            gap = words[i].start - group[-1].end
            if gap >= preset.max_gap_s:
                break  # una pausa larga siempre corta, aunque quepan mas palabras
            tentative_len = len(_join_words([w.text for w in group] + [words[i].text]))
            if tentative_len > preset.max_chars:
                break
            group.append(words[i])
            i += 1
        groups.append(group)
    return groups


def _compute_timing_social(
    groups: list[list[WordInfo]], preset: SocialPreset
) -> list[list[float]]:
    timed: list[list[float]] = []
    for words in groups:
        start = words[0].start
        end = min(words[-1].end, start + preset.max_duration)
        timed.append([start, end])
    return timed


# ---------------------------------------------------------------------------
# Word grouping: decide which words belong to which subtitle cue.
# ---------------------------------------------------------------------------


def _group_words_into_cues(
    words: list[WordInfo], preset: CinePreset, stats: SegmentStats | None = None
) -> list[list[WordInfo]]:
    groups: list[list[WordInfo]] = []
    i, n = 0, len(words)
    pause_s = preset.pause_split_ms / 1000

    while i < n:
        group = [words[i]]
        i += 1
        while i < n:
            word = words[i]
            prev = group[-1]
            gap = word.start - prev.end
            tentative_len = len(_join_words([w.text for w in group] + [word.text]))
            tentative_duration = word.end - group[0].start

            if tentative_len > preset.max_chars:
                if stats is not None:
                    stats.split += 1
                break
            if tentative_duration > preset.max_duration:
                break
            if _ends_with(prev.text, STRONG_PUNCT):
                break
            if gap >= pause_s:
                break

            group.append(word)
            i += 1
        groups.append(group)
    return groups


def _ends_with(word_text: str, chars: str) -> bool:
    return bool(word_text) and word_text[-1] in chars


def _ends_with_punct(word_text: str) -> bool:
    return _ends_with(word_text, STRONG_PUNCT) or _ends_with(word_text, SOFT_PUNCT)


# ---------------------------------------------------------------------------
# Splitting a cue so its text fits within max_lines x line_chars.
# ---------------------------------------------------------------------------


def _split_until_fits(words: list[WordInfo], preset: CinePreset) -> list[list[WordInfo]]:
    word_texts = [w.text for w in words]
    if _wrap_lines(word_texts, preset.line_chars, preset.max_lines) is not None:
        return [words]
    if len(words) <= 1:
        return [words]  # a single very long word always stands on its own

    left, right = _best_split_point(words, preset)
    if not left or not right:
        return [words]

    return _split_until_fits(left, preset) + _split_until_fits(right, preset)


def _best_split_point(
    words: list[WordInfo], preset: CinePreset
) -> tuple[list[WordInfo], list[WordInfo]]:
    n = len(words)
    mid = n // 2
    pause_s = preset.pause_split_ms / 1000

    punct_idx = [i for i in range(n - 1) if _ends_with_punct(words[i].text)]
    if punct_idx:
        best = min(punct_idx, key=lambda i: abs(i - mid))
    else:
        pause_idx = [
            i for i in range(n - 1) if words[i + 1].start - words[i].end >= pause_s
        ]
        if pause_idx:
            best = min(pause_idx, key=lambda i: abs(i - mid))
        else:
            best = max(mid - 1, 0)

    split_at = best + 1
    return words[:split_at], words[split_at:]


# ---------------------------------------------------------------------------
# Merging cues that are shorter than min_chars.
# ---------------------------------------------------------------------------


def _can_merge_into_one(words: list[WordInfo], preset: CinePreset) -> bool:
    text_len = len(_join_words([w.text for w in words]))
    if text_len > preset.max_chars:
        return False
    return _wrap_lines([w.text for w in words], preset.line_chars, preset.max_lines) is not None


def _is_too_short(groups: list[list[WordInfo]], i: int, preset: CinePreset) -> bool:
    """A cue is too short if it has too few characters, or if there simply
    isn't enough room before the next cue's speech starts to reach
    min_duration without overlapping it.
    """
    text_len = len(_join_words([w.text for w in groups[i]]))
    if text_len < preset.min_chars:
        return True
    if i + 1 < len(groups):
        available = groups[i + 1][0].start - groups[i][0].start
        if available < preset.min_duration:
            return True
    return False


def _merge_short_cues(
    groups: list[list[WordInfo]], preset: CinePreset, stats: SegmentStats
) -> list[list[WordInfo]]:
    groups = [list(g) for g in groups]
    i = 0
    while i < len(groups):
        if not _is_too_short(groups, i, preset):
            i += 1
            continue

        prev_gap = groups[i][0].start - groups[i - 1][-1].end if i > 0 else None
        next_gap = (
            groups[i + 1][0].start - groups[i][-1].end if i + 1 < len(groups) else None
        )

        options = []
        if (
            prev_gap is not None
            and prev_gap < preset.merge_gap_s
            and _can_merge_into_one(groups[i - 1] + groups[i], preset)
        ):
            options.append(("prev", prev_gap))
        if (
            next_gap is not None
            and next_gap < preset.merge_gap_s
            and _can_merge_into_one(groups[i] + groups[i + 1], preset)
        ):
            options.append(("next", next_gap))

        if not options:
            i += 1
            continue

        direction = min(options, key=lambda o: o[1])[0]
        if direction == "prev":
            groups[i - 1 : i + 1] = [groups[i - 1] + groups[i]]
            stats.merged += 1
            i = max(i - 1, 0)
        else:
            groups[i : i + 2] = [groups[i] + groups[i + 1]]
            stats.merged += 1
            # stay at i: re-check the merged cue in case it is still short

    return groups


def _fix_sticky_cue_ends(
    groups: list[list[WordInfo]], preset: CinePreset
) -> list[list[WordInfo]]:
    """Move a trailing sticky word to the next cue when a forced split
    (by max_chars, max_duration or line overflow) leaves it stranded at the
    end of a subtitle. The very last cue is left untouched: ending there is
    simply how the sentence ends, not a line-break artifact.
    """
    groups = [list(g) for g in groups]
    for i in range(len(groups) - 1):
        while len(groups[i]) > 1 and _is_sticky(groups[i][-1].text):
            candidate_next = [groups[i][-1]] + groups[i + 1]
            if not _can_merge_into_one(candidate_next, preset):
                break  # no se puede mover sin romper limites; se acepta tal cual
            groups[i].pop()
            groups[i + 1] = candidate_next
    return groups


# ---------------------------------------------------------------------------
# Timing: compute display start/end for each cue.
# ---------------------------------------------------------------------------


def _compute_timing(groups: list[list[WordInfo]], preset: CinePreset) -> list[list[float]]:
    timed: list[list[float]] = []
    for idx, words in enumerate(groups):
        text = _join_words([w.text for w in words])
        speech_start = words[0].start
        speech_end = words[-1].end
        speech_duration = speech_end - speech_start

        cps_floor = len(text) / preset.max_cps if preset.max_cps else 0.0
        needed = max(speech_duration, preset.min_duration, cps_floor)
        needed = min(needed, preset.max_duration)

        display_start = speech_start
        display_end = display_start + needed

        if idx + 1 < len(groups):
            next_start = groups[idx + 1][0].start
            display_end = min(display_end, next_start)
            display_end = max(display_end, speech_end)

        timed.append([display_start, display_end])
    return timed


def _close_small_gaps(timed: list[list[float]], preset: CinePreset) -> None:
    threshold = preset.close_gap_ms / 1000
    for i in range(len(timed) - 1):
        gap = timed[i + 1][0] - timed[i][1]
        if 0 <= gap < threshold:
            timed[i][1] = timed[i + 1][0]


# ---------------------------------------------------------------------------
# Line wrapping: turn a cue's words into up to max_lines display lines.
# ---------------------------------------------------------------------------


def _join_words(word_texts: list[str]) -> str:
    return " ".join(word_texts)


def _text_len(word_texts: list[str]) -> int:
    return len(_join_words(word_texts))


def _is_sticky(word_text: str) -> bool:
    clean = _STRIP_RE.sub("", word_text).lower()
    return clean in STICKY_WORDS


def _line_ok(line: list[str], line_chars: int) -> bool:
    if len(line) == 1:
        return True  # a lone long word is always allowed on its own line
    return _text_len(line) <= line_chars


def _wrap_lines(
    word_texts: list[str], line_chars: int, max_lines: int
) -> list[str] | None:
    if len(word_texts) == 1 or _text_len(word_texts) <= line_chars:
        return [_join_words(word_texts)]

    if max_lines >= 2:
        split = _balanced_two_line_split(word_texts, line_chars)
        if split is not None:
            return _finalize_lines(split, line_chars)

    lines = _greedy_wrap(word_texts, line_chars)
    lines = _avoid_sticky_line_ends(lines, line_chars)
    lines = [line for line in lines if line]
    if len(lines) > max_lines:
        return None
    return [_join_words(line) for line in lines]


def _balanced_two_line_split(
    word_texts: list[str], line_chars: int
) -> list[list[str]] | None:
    n = len(word_texts)
    if n < 2:
        return None

    target = _text_len(word_texts) / 2
    best_split = None
    best_diff = None
    for split in range(1, n):
        line1, line2 = word_texts[:split], word_texts[split:]
        if not (_line_ok(line1, line_chars) and _line_ok(line2, line_chars)):
            continue
        diff = abs(_text_len(line1) - target)
        if best_diff is None or diff < best_diff:
            best_diff = diff
            best_split = split

    if best_split is None:
        return None
    return [word_texts[:best_split], word_texts[best_split:]]


def _greedy_wrap(word_texts: list[str], line_chars: int) -> list[list[str]]:
    lines: list[list[str]] = []
    current: list[str] = []
    for word in word_texts:
        if not current:
            current = [word]
            continue
        if _text_len(current + [word]) <= line_chars:
            current.append(word)
        else:
            lines.append(current)
            current = [word]
    if current:
        lines.append(current)
    return lines


def _avoid_sticky_line_ends(
    lines: list[list[str]], line_chars: int
) -> list[list[str]]:
    lines = [list(line) for line in lines]
    for i in range(len(lines) - 1):
        while len(lines[i]) > 1 and _is_sticky(lines[i][-1]):
            moved = lines[i][-1]
            candidate_next = [moved] + lines[i + 1]
            if _text_len(candidate_next) <= line_chars:
                lines[i].pop()
                lines[i + 1] = candidate_next
            else:
                break  # can't move without breaking the limit; accept as-is
    return lines


def _finalize_lines(lines_of_words: list[list[str]], line_chars: int) -> list[str]:
    lines = _avoid_sticky_line_ends(lines_of_words, line_chars)
    lines = [line for line in lines if line]
    return [_join_words(line) for line in lines]
