"""Tests for the Cine style segmenter (rotulo/segment.py)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from rotulo.segment import CinePreset, SegmentStats, _merge_short_cues, segment_cine
from rotulo.transcribe import SegmentInfo, WordInfo
from rotulo.transcript import Transcript

DEFAULT_PRESET = CinePreset(
    name="Cine",
    max_lines=2,
    line_chars=42,
    min_chars=12,
    max_chars=84,
    min_duration=0.8,
    max_duration=7.0,
    max_cps=17,
    pause_split_ms=300,
    merge_gap_s=1.0,
    close_gap_ms=250,
    fade_ms=150,
    font="Inter",
    font_weight=500,
    font_size_pct=5.2,
    color="#FFFFFF",
    shadow="soft",
    position="bottom-center",
    safe_margin_pct=8,
)


def words_from_spec(specs: list[tuple[str, float, float]]) -> list[WordInfo]:
    """Build WordInfo list from (text, duration, gap_before) tuples."""
    words = []
    t = 0.0
    for text, duration, gap_before in specs:
        t += gap_before
        start = t
        end = t + duration
        words.append(WordInfo(text=text, start=start, end=end, confidence=0.95))
        t = end
    return words


def transcript_from_words(words: list[WordInfo]) -> Transcript:
    segment = SegmentInfo(
        text=" ".join(w.text for w in words),
        start=words[0].start,
        end=words[-1].end,
        words=words,
    )
    return Transcript(
        video="prueba.mp4", language="es", model="small", duration=words[-1].end, segments=[segment]
    )


def all_lines(cues) -> list[str]:
    return [line for cue in cues for line in cue.lines]


def test_palabra_muy_larga_nunca_se_corta():
    preset = replace(DEFAULT_PRESET, line_chars=10)
    words = words_from_spec(
        [("electroencefalografista", 0.5, 0.0), ("ok", 0.2, 0.1)]
    )
    cues, _ = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 1
    assert cues[0].lines == ["electroencefalografista", "ok"]


def test_frase_que_no_cabe_en_2_lineas_se_divide():
    preset = replace(DEFAULT_PRESET, line_chars=10, min_chars=1)
    words = words_from_spec(
        [
            ("uno", 0.2, 0.0),
            ("dos", 0.2, 0.05),
            ("tres", 0.2, 0.05),
            ("cuatro", 0.2, 0.05),
            ("cinco", 0.2, 0.05),
            ("seis", 0.2, 0.05),
        ]
    )
    cues, stats = segment_cine(transcript_from_words(words), preset)

    assert len(cues) > 1
    for cue in cues:
        assert len(cue.lines) <= preset.max_lines
        for line in cue.lines:
            assert len(line) <= preset.line_chars or " " not in line
    # Se preservan todas las palabras, en orden, sin perder ninguna.
    joined = " ".join(w.text for cue in cues for w in cue.words)
    assert joined == "uno dos tres cuatro cinco seis"
    assert stats.split >= 1


def test_subtitulos_cortos_se_unen_con_su_vecino():
    preset = DEFAULT_PRESET
    words = words_from_spec([("Si.", 0.4, 0.0), ("Vale.", 0.4, 0.2)])
    cues, stats = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 1
    assert cues[0].text == "Si. Vale."
    assert stats.merged == 1


def test_subtitulos_que_pasan_del_maximo_se_parten():
    preset = replace(DEFAULT_PRESET, max_chars=20, line_chars=42)
    words = words_from_spec(
        [
            ("palabra", 0.3, 0.0),
            ("palabra", 0.3, 0.05),
            ("palabra", 0.3, 0.05),
            ("palabra", 0.3, 0.05),
            ("palabra", 0.3, 0.05),
            ("palabra", 0.3, 0.05),
        ]
    )
    cues, stats = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 3
    for cue in cues:
        assert len(cue.text) <= preset.max_chars
    assert stats.split == 2


def test_articulos_nunca_quedan_solos_al_final_de_linea():
    preset = replace(DEFAULT_PRESET, line_chars=14, min_chars=1)
    # "Vamos a la casa" con line_chars=14: un ajuste ingenuo dejaria "a" o "la"
    # solos al final de la primera linea.
    words = words_from_spec(
        [
            ("Vamos", 0.3, 0.0),
            ("a", 0.1, 0.05),
            ("la", 0.1, 0.05),
            ("casa", 0.3, 0.05),
        ]
    )
    cues, _ = segment_cine(transcript_from_words(words), preset)

    for cue in cues:
        for line in cue.lines[:-1]:
            last_word = line.split()[-1].strip(".,;:!?").lower()
            assert last_word not in {"a", "la", "el", "de", "y", "que", "en"}


def test_articulo_no_queda_solo_al_final_de_un_subtitulo_forzado():
    # Un corte forzado por max_chars no debe dejar una preposicion colgando
    # al final de un subtitulo, aunque el corte caiga justo ahi.
    preset = replace(DEFAULT_PRESET, max_chars=17, min_chars=1)
    words = words_from_spec(
        [
            ("porque", 0.3, 0.0),
            ("despues", 0.3, 0.05),
            ("de", 0.1, 0.05),
            ("estar", 0.3, 0.05),
            ("viendo", 0.3, 0.05),
        ]
    )
    cues, _ = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 2
    last_word_cue1 = cues[0].text.split()[-1].lower()
    assert last_word_cue1 not in {"de", "a", "la", "el", "y", "que"}
    joined = " ".join(w.text for cue in cues for w in cue.words)
    assert joined == "porque despues de estar viendo"


def test_cue_con_pocos_milisegundos_de_margen_se_une_aunque_tenga_caracteres_de_sobra():
    # Dos subtitulos "cortados" por limites de caracteres en otra parte de la
    # frase pueden quedar con muy poco tiempo entre ellos (habla continua).
    # Aunque ambos tengan >= min_chars, si no hay espacio para llegar a
    # min_duration sin pisar al siguiente, se deben unir.
    preset = replace(DEFAULT_PRESET, max_chars=84, min_chars=1, min_duration=0.8, merge_gap_s=1.0)
    group_a = words_from_spec([("porque", 0.2, 0.0), ("despues", 0.2, 0.05)])
    group_b = words_from_spec([("de", 0.1, 0.0), ("estar", 0.2, 0.05), ("viendo", 0.2, 0.05)])
    shift = group_a[-1].end + 0.05
    for w in group_b:
        w.start += shift
        w.end += shift

    stats = SegmentStats()
    merged = _merge_short_cues([group_a, group_b], preset, stats)

    assert len(merged) == 1
    assert stats.merged == 1


def test_pausa_larga_no_se_une():
    preset = replace(DEFAULT_PRESET, merge_gap_s=1.0, min_chars=50)
    # Pausa de 2s, mayor que merge_gap_s: nunca deben unirse aunque ambas
    # queden por debajo del minimo de caracteres.
    words = words_from_spec([("Hola", 0.4, 0.0), ("Adios", 0.4, 2.0)])
    cues, stats = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 2
    assert stats.merged == 0
    # Cada subtitulo huerfano dura al menos min_duration.
    for cue in cues:
        assert cue.end - cue.start >= preset.min_duration


def test_hueco_corto_entre_subtitulos_se_cierra():
    preset = replace(DEFAULT_PRESET, close_gap_ms=250, merge_gap_s=0.0)
    # Duraciones largas para que el subtitulo no necesite estirarse por
    # min_duration/cps: el hueco de 100ms (< close_gap_ms) debe cerrarse por
    # la pasada dedicada a huecos cortos, no por el ajuste de solapamiento.
    words = words_from_spec([("Hola.", 1.5, 0.0), ("Adios.", 1.5, 0.1)])
    cues, _ = segment_cine(transcript_from_words(words), preset)

    assert len(cues) == 2
    gap = cues[1].start - cues[0].end
    assert gap == pytest.approx(0.0, abs=1e-6)
