"""CI check: burn a subtitle in a Windows system font and in a bundled one, then save frames."""

import subprocess
import sys
from pathlib import Path

from localsubs.burn import burn_subtitles, probe_video_dimensions
from localsubs.export.ass import write_ass
from localsubs.fonts import catalog, fonts_dir_for
from localsubs.look import Look
from localsubs.project import load_preset
from localsubs.segment import Cue
from localsubs.transcribe import WordInfo

video, frames = Path(sys.argv[1]), Path(sys.argv[2])
frames.mkdir(parents=True, exist_ok=True)
work = frames.parent / "check windows"
work.mkdir(exist_ok=True)

system = sorted(name for name, f in catalog().items() if f.origin == "sistema")
print("Fuentes del sistema:", ", ".join(system))
assert "Arial" in system, "Arial no aparece entre las fuentes del sistema"

text = "Año, acción y pingüino: ¿se ve bien?"
words = [WordInfo(w, 0.5 + i * 0.4, 0.9 + i * 0.4, 1.0) for i, w in enumerate(text.split())]
cue = Cue(words=words, text=text, lines=[text], start=0.5, end=6.0)
width, height = probe_video_dimensions(video)

for font, weight in (("Arial", 700), ("Montserrat", 700)):
    look = Look(font=font, weight=weight, outline=0.08, shadow_opacity=0)
    ass = work / f"{font}.ass"
    out = work / f"{font}.mp4"
    write_ass([cue], load_preset("cine"), look, ass, width, height)
    with fonts_dir_for(font, work) as fonts_dir:
        burn_subtitles(video, ass, out, fonts_dir)
    subprocess.run(
        ["ffmpeg", "-v", "error", "-y", "-ss", "2", "-i", str(out), "-frames:v", "1", str(frames / f"{font}.png")],
        check=True,
    )
    print("Quemado con", font, "->", out.name)
