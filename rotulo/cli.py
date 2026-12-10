"""Comando `rotulo`: motor de generacion de subtitulos por linea de comandos."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from rotulo.burn import BurnError, burn_subtitles, probe_video_dimensions
from rotulo.export.ass import write_ass
from rotulo.export.srt import write_srt
from rotulo.export.vtt import write_vtt
from rotulo.segment import (
    CinePreset,
    SegmentStats,
    SocialPreset,
    apply_overrides,
    segment_cine,
    segment_social,
)
from rotulo.transcript import get_or_create_transcript

PROJECT_ROOT = Path(__file__).resolve().parent.parent
PRESET_PATHS = {
    "cine": PROJECT_ROOT / "presets" / "cine.json",
    "social": PROJECT_ROOT / "presets" / "social.json",
}
FONTS_DIR = PROJECT_ROOT / "fonts"


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rotulo",
        description=(
            "Genera subtitulos para un video, local y sin cuentas. "
            "Sin video (o con --ui) abre la interfaz en el navegador."
        ),
    )
    parser.add_argument(
        "video", type=Path, nargs="?", default=None, help="Ruta al video de entrada (MP4, MOV)."
    )
    parser.add_argument(
        "--ui",
        action="store_true",
        help="Abre la interfaz en el navegador (con el video, si lo indicas).",
    )
    parser.add_argument(
        "--puerto", type=int, default=8760, help="Puerto local de la interfaz (por defecto: 8760)."
    )
    parser.add_argument(
        "--style",
        choices=["cine", "social"],
        default="cine",
        help="Estilo de subtitulo: Cine (frases completas) o Social (1 a 3 palabras resaltadas). Por defecto: cine.",
    )
    parser.add_argument("--lang", default="es", help="Idioma del audio (por defecto: es).")
    parser.add_argument(
        "--model", default="small", help="Modelo de Whisper a usar (por defecto: small)."
    )
    parser.add_argument(
        "--min-chars", type=int, default=None, help="Minimo de caracteres por subtitulo."
    )
    parser.add_argument(
        "--max-chars", type=int, default=None, help="Maximo de caracteres por subtitulo."
    )
    parser.add_argument(
        "--line-chars", type=int, default=None, help="Maximo de caracteres por linea."
    )
    parser.add_argument(
        "--burn",
        action="store_true",
        help="Ademas de los .srt/.vtt/.ass, genera el MP4 con los subtitulos quemados.",
    )
    parser.add_argument(
        "--retranscribe",
        action="store_true",
        help="Fuerza una nueva transcripcion aunque ya exista un transcript.json.",
    )
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_arg_parser()
    args = parser.parse_args(argv)

    if args.video is None or args.ui:
        from rotulo.server.run import serve

        video = args.video.resolve() if args.video is not None else None
        if video is not None and not video.exists():
            print(f"Error: no se encontro el video '{video}'.", file=sys.stderr)
            return 1
        return serve(video, port=args.puerto)

    video_path = args.video.resolve()
    if not video_path.exists():
        print(f"Error: no se encontro el video '{video_path}'.", file=sys.stderr)
        return 1

    output_dir = PROJECT_ROOT / "salida" / video_path.stem
    output_dir.mkdir(parents=True, exist_ok=True)

    if args.style == "social":
        preset: CinePreset | SocialPreset = SocialPreset.load(PRESET_PATHS["social"])
    else:
        preset = CinePreset.load(PRESET_PATHS["cine"])
    preset, warnings = apply_overrides(
        preset,
        min_chars=args.min_chars,
        max_chars=args.max_chars,
        line_chars=args.line_chars,
    )
    for warning in warnings:
        print(f"Aviso: {warning}")

    print(f"Procesando '{video_path.name}' (estilo {preset.name})...")
    transcript = get_or_create_transcript(
        video_path,
        output_dir,
        language=args.lang,
        model_size=args.model,
        retranscribe=args.retranscribe,
    )

    if args.style == "social":
        cues, stats = segment_social(transcript, preset)
    else:
        cues, stats = segment_cine(transcript, preset)
    if not cues:
        print("Aviso: no se detecto habla en el audio; no se genero ningun subtitulo.")

    # El estilo Cine (por defecto) mantiene los nombres exactos de la fase 1;
    # Social agrega un sufijo para no pisar los archivos de Cine en salida/.
    suffix = "" if args.style == "cine" else f"_{args.style}"
    srt_path = output_dir / f"{video_path.stem}{suffix}.srt"
    vtt_path = output_dir / f"{video_path.stem}{suffix}.vtt"
    ass_path = output_dir / f"{video_path.stem}{suffix}.ass"

    write_srt(cues, srt_path)
    write_vtt(cues, vtt_path)

    try:
        width, height = probe_video_dimensions(video_path)
    except BurnError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    write_ass(cues, preset, ass_path, width, height)

    mp4_path = None
    if args.burn:
        mp4_path = output_dir / f"{video_path.stem}{suffix}_subtitulado.mp4"
        print("Quemando los subtitulos sobre el video (esto puede tardar unos minutos)...")
        try:
            burn_subtitles(video_path, ass_path, mp4_path, FONTS_DIR)
        except BurnError as exc:
            print(f"Error al quemar los subtitulos: {exc}", file=sys.stderr)
            return 1

    _print_summary(output_dir, stats, srt_path, vtt_path, ass_path, mp4_path)
    return 0


def _print_summary(
    output_dir: Path,
    stats: SegmentStats,
    srt_path: Path,
    vtt_path: Path,
    ass_path: Path,
    mp4_path: Path | None,
) -> None:
    print()
    print("Listo.")
    print(f"  Subtitulos generados: {stats.total}")
    print(f"  Unidos por minimo de caracteres: {stats.merged}")
    print(f"  Partidos por limites de caracteres: {stats.split}")
    print(f"  Carpeta de salida: {output_dir}")
    print(f"    - {srt_path.name}")
    print(f"    - {vtt_path.name}")
    print(f"    - {ass_path.name}")
    if mp4_path is not None:
        print(f"    - {mp4_path.name}")


if __name__ == "__main__":
    sys.exit(main())
