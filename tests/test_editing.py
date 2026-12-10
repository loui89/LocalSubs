"""Tests for manual cue editing (localsubs/editing.py) used by the interface."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from localsubs.editing import (
    EditError,
    cue_from_dict,
    cue_to_dict,
    edit_cue_text,
    merge_cues,
    split_cue,
    words_from_cues,
)
from localsubs.export.ass import build_ass
from localsubs.look import default_preset
from localsubs.segment import CinePreset, Cue, SocialPreset
from localsubs.transcribe import WordInfo

ROOT = Path(__file__).resolve().parent.parent
CINE = CinePreset.load(ROOT / "presets" / "cine.json")
SOCIAL = SocialPreset.load(ROOT / "presets" / "social.json")


def make_cue(texts: list[str], start: float = 0.0, step: float = 0.4, gap: float = 0.0) -> Cue:
    words, t = [], start
    for text in texts:
        words.append(WordInfo(text=text, start=round(t, 3), end=round(t + step, 3), confidence=0.9))
        t += step + gap
    return Cue(words=words, text=" ".join(texts), lines=[" ".join(texts)], start=start, end=words[-1].end)


def test_edit_text_same_word_count_keeps_timings():
    cue = make_cue(["Hola", "Monctn", "querido."])
    edited = edit_cue_text(cue, "Hola Moncton querido.", CINE)
    assert [w.text for w in edited.words] == ["Hola", "Moncton", "querido."]
    assert [(w.start, w.end) for w in edited.words] == [(w.start, w.end) for w in cue.words]
    assert edited.text == "Hola Moncton querido."
    assert edited.start == cue.start and edited.end == cue.end


def test_edit_text_more_words_spreads_over_same_span():
    cue = make_cue(["Hola", "mundo."])
    edited = edit_cue_text(cue, "Hola a todo el mundo.", CINE)
    assert len(edited.words) == 5
    assert edited.words[0].start == pytest.approx(cue.words[0].start)
    assert edited.words[-1].end == pytest.approx(cue.words[-1].end, abs=1e-3)
    starts = [w.start for w in edited.words]
    assert starts == sorted(starts)


def test_edit_text_empty_is_rejected():
    with pytest.raises(EditError):
        edit_cue_text(make_cue(["Hola"]), "   ", CINE)


def test_edit_text_rewraps_lines_within_line_limit():
    cue = make_cue(["Hola."])
    long_text = "Cuando llegué a Moncton no conocía a nadie en toda la ciudad"
    edited = edit_cue_text(cue, long_text, CINE)
    assert len(edited.lines) == 2
    assert all(len(line) <= CINE.line_chars for line in edited.lines)


def test_split_at_playhead_cuts_at_nearest_word_boundary():
    cue = make_cue(["uno", "dos", "tres", "cuatro"], step=0.5)  # boundaries at 0.5, 1.0, 1.5
    a, b = split_cue(cue, CINE, at=1.1)
    assert [w.text for w in a.words] == ["uno", "dos"]
    assert [w.text for w in b.words] == ["tres", "cuatro"]
    assert a.end <= b.start
    assert a.start == cue.start and b.end == cue.end


def test_split_without_playhead_balances_length():
    cue = make_cue(["aaaa", "bbbb", "cccc", "dddd"])
    a, b = split_cue(cue, CINE, at=None)
    assert len(a.text) == len(b.text)


def test_split_single_word_is_rejected():
    with pytest.raises(EditError):
        split_cue(make_cue(["electroencefalografista"]), CINE)


def test_merge_joins_words_and_span():
    a = make_cue(["Hola"], start=0.0)
    b = make_cue(["mundo."], start=1.0)
    merged = merge_cues(b, a, CINE)  # order of arguments does not matter
    assert merged.text == "Hola mundo."
    assert merged.start == 0.0 and merged.end == b.end


def test_merge_too_long_is_kept_and_wrapped_greedily():
    a = make_cue(["palabra"] * 8)
    b = make_cue(["palabra"] * 8, start=10)
    merged = merge_cues(a, b, CINE)
    assert len(merged.words) == 16
    assert len(merged.lines) > CINE.max_lines  # the interface marks it in red
    assert all(len(line) <= CINE.line_chars for line in merged.lines)


def test_dict_round_trip_keeps_id_and_words():
    cue = make_cue(["Hola", "mundo."], start=2.0)
    data = cue_to_dict(cue, "abc")
    back, cue_id = cue_from_dict(json.loads(json.dumps(data)))
    assert cue_id == "abc"
    assert [w.text for w in back.words] == ["Hola", "mundo."]
    assert back.start == 2.0


def test_fresh_cue_ids_are_stable_from_start_time():
    cue = make_cue(["Hola"], start=3.1)
    assert cue_to_dict(cue)["id"] == cue_to_dict(cue)["id"] == "c00003100"


def test_words_from_cues_are_time_ordered():
    a = make_cue(["dos"], start=1.0)
    b = make_cue(["uno"], start=0.0)
    assert [w.text for w in words_from_cues([a, b])] == ["uno", "dos"]


def test_social_ass_clamps_words_to_a_shortened_cue():
    cue = make_cue(["uno", "dos", "tres"], start=0.0, step=0.5)
    cue.end = 0.8  # the user shortened the cue in the timeline
    ass = build_ass([cue], SOCIAL, default_preset("social").look, 1080, 1920)
    events = [line for line in ass.splitlines() if line.startswith("Dialogue:")]
    for line in events:
        start, end = line.split(",")[1:3]
        assert start < end
        assert end <= "0:00:00.80"


def test_cine_ass_has_no_resolution_dependent_blur():
    cue = make_cue(["Hola", "mundo."])
    for height in (720, 2160):
        ass = build_ass([cue], CINE, default_preset("cine").look, height * 16 // 9, height)
        assert "\\blur" not in ass
