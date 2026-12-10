"""Tests for the Social style segmenter (rotulo/segment.py)."""

from __future__ import annotations

from dataclasses import replace

import pytest

from rotulo.segment import SocialPreset, segment_social
from rotulo.transcribe import SegmentInfo, WordInfo
from rotulo.transcript import Transcript

DEFAULT_PRESET = SocialPreset(
    name="Social",
    max_lines=1,
    line_chars=18,
    min_chars=3,
    max_chars=18,
    max_duration=4.0,
    max_gap_s=0.5,
    close_gap_ms=250,
    pop_ms=120,
    font="Inter",
    font_weight=700,
    font_size_pct=7.5,
    color="#FFFFFF",
    highlight_color="#FFD60A",
    outline_pct=1.0,
    position="middle-center",
    safe_margin_pct=8,
)


def words_from_spec(specs: list[tuple[str, float, float]]) -> list[WordInfo]:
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


def test_nunca_mas_de_3_palabras_por_subtitulo():
    preset = replace(DEFAULT_PRESET, max_chars=1000)  # sin limite de caracteres
    words = words_from_spec(
        [(w, 0.2, 0.3) for w in ["uno", "dos", "tres", "cuatro", "cinco", "seis"]]
    )
    cues, stats = segment_social(transcript_from_words(words), preset)

    assert [len(c.words) for c in cues] == [3, 3]
    assert stats.total == 2


def test_respeta_max_chars_aunque_haya_menos_de_3_palabras():
    preset = replace(DEFAULT_PRESET, max_chars=10)
    words = words_from_spec([("palabra", 0.2, 0.3), ("larga", 0.2, 0.3), ("mas", 0.2, 0.3)])
    cues, _ = segment_social(transcript_from_words(words), preset)

    for cue in cues:
        assert len(cue.text) <= preset.max_chars


def test_duracion_es_la_de_las_propias_palabras_sin_estirar():
    preset = DEFAULT_PRESET
    # Pausa larga despues del grupo para que no entre en juego el cierre de
    # huecos cortos: la duracion debe ser exactamente la de las palabras.
    words = words_from_spec([("Hola", 0.3, 0.0), ("mundo", 0.2, 0.1), ("ya", 0.1, 2.0)])
    cues, _ = segment_social(transcript_from_words(words), preset)

    assert len(cues) == 2
    assert cues[0].start == pytest.approx(0.0)
    assert cues[0].end == pytest.approx(0.6)  # fin de "mundo", sin min_duration que estirar
    assert cues[1].text == "ya"


def test_pausa_larga_corta_aunque_quepan_mas_palabras():
    preset = DEFAULT_PRESET
    words = words_from_spec([("Hola", 0.3, 0.0), ("mundo", 0.2, 0.1), ("ya", 0.1, 1.0)])
    cues, _ = segment_social(transcript_from_words(words), preset)

    assert len(cues) == 2
    assert cues[0].text == "Hola mundo"
    assert cues[1].text == "ya"


def test_hueco_corto_entre_subtitulos_se_cierra():
    preset = replace(DEFAULT_PRESET, close_gap_ms=250)
    words = words_from_spec([("Hola", 1.0, 0.0), ("mundo", 0.1, 1.0), ("mas", 1.0, 0.1)])
    # Tres grupos de 1 palabra forzados por max_chars pequeno, para aislar el
    # cierre de huecos del resto de la logica de agrupacion.
    preset = replace(preset, max_chars=4)
    cues, _ = segment_social(transcript_from_words(words), preset)

    for i in range(len(cues) - 1):
        gap = cues[i + 1].start - cues[i].end
        assert gap == pytest.approx(0.0, abs=1e-6) or gap >= preset.close_gap_ms / 1000
