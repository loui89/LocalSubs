"""Tests for subtitle looks, the font catalog and how both reach the .ass."""

from __future__ import annotations

import re
from pathlib import Path

from localsubs import fonts
from localsubs.export.ass import build_ass
from localsubs.look import RANGES, Look, builtin_presets, default_preset
from localsubs.segment import CinePreset, Cue, SocialPreset
from localsubs.transcribe import WordInfo

ROOT = Path(__file__).resolve().parent.parent
CINE = CinePreset.load(ROOT / "presets" / "cine.json")
SOCIAL = SocialPreset.load(ROOT / "presets" / "social.json")


def make_cue(texts: list[str]) -> Cue:
    words = [WordInfo(text=t, start=i * 0.4, end=i * 0.4 + 0.4, confidence=0.9) for i, t in enumerate(texts)]
    return Cue(words=words, text=" ".join(texts), lines=[" ".join(texts)], start=0.0, end=words[-1].end)


def style_fields(ass: str) -> list[str]:
    line = next(l for l in ass.splitlines() if l.startswith("Style:"))
    return line.removeprefix("Style: ").split(",")


def test_look_clamps_values_and_ignores_garbage():
    look = Look.from_dict({"size": 999, "x": -5, "outline": "abc", "align": "justify", "color": "red", "nope": 1})
    assert look.size == RANGES["size"][1]
    assert look.x == 0
    assert look.outline == Look().outline
    assert look.align == "center"
    assert look.color == "#FFFFFF"


def test_there_are_at_least_five_presets_and_their_fonts_exist():
    presets = builtin_presets()
    assert len(presets) >= 5
    for preset in presets:
        assert preset.look.font in fonts.catalog(), preset.look.font


def test_bundled_fonts_read_their_libass_names():
    family = fonts.catalog()["Montserrat"]
    assert family.origin == "incluida"
    assert family.face(400).ass_name == "Montserrat" and not family.face(400).bold
    assert family.face(500).ass_name == "Montserrat Medium"
    assert family.face(700).ass_name == "Montserrat" and family.face(700).bold


def test_missing_weight_falls_back_to_the_nearest():
    assert fonts.catalog()["Anton"].face(700).weight == 400


def test_font_size_follows_the_short_side_so_vertical_video_keeps_proportion():
    look = Look(size=5.0)
    landscape = style_fields(build_ass([make_cue(["hola"])], CINE, look, 1920, 1080))
    vertical = style_fields(build_ass([make_cue(["hola"])], CINE, look, 1080, 1920))
    assert landscape[2] == vertical[2] == "54"


def test_position_alignment_and_uppercase_reach_the_events():
    look = Look(align="left", x=10, y=80, uppercase=True)
    ass = build_ass([make_cue(["hola", "mundo"])], CINE, look, 1000, 500)
    assert style_fields(ass)[18] == "1"
    assert "\\pos(100,400)" in ass
    assert "HOLA MUNDO" in ass


def test_outline_and_shadow_scale_with_the_font():
    look = Look(size=10, outline=0.1, shadow_x=-0.2, shadow_y=0.1, shadow_opacity=50)
    ass = build_ass([make_cue(["hola"])], CINE, look, 1000, 1000)
    assert float(style_fields(ass)[16]) == 10.0
    assert "\\xshad-20.0\\yshad10.0" in ass
    assert style_fields(ass)[6].startswith("&H80")


def test_no_shadow_tags_when_shadow_is_off():
    look = Look(shadow_opacity=0)
    ass = build_ass([make_cue(["hola"])], CINE, look, 1000, 1000)
    assert "shad" not in ass.split("[Events]")[1]


def test_social_highlight_uses_the_look_color():
    look = default_preset("social").look
    look.highlight = "#30D158"
    ass = build_ass([make_cue(["uno", "dos"])], SOCIAL, look, 1080, 1920)
    assert "\\c&H0058D130&" in ass
    assert len(re.findall(r"^Dialogue:", ass, re.M)) == 2
