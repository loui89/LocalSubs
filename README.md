# Rótulo

Generador local de subtítulos para video: entra un video, sale el video con
subtítulos quemados y los archivos `.srt`, `.vtt` y `.ass`. Todo corre en tu
Mac, sin subir nada a internet y sin crear cuentas.

Estado actual: **Fase 2 — estilos y presets** (sin interfaz todavía).
Estilos disponibles: **Cine** (frases completas, como en una película) y
**Social** (1 a 3 palabras, con la palabra que suena resaltada en color).

La especificación completa del proyecto está en [`docs/SPEC.md`](docs/SPEC.md).

## Requisitos

- macOS con chip Apple (M1/M2/M3...).
- [uv](https://docs.astral.sh/uv/) para manejar Python (no usa el Python del
  sistema ni pip global).
- FFmpeg con soporte de libass (para quemar subtítulos). Verificalo con:

  ```bash
  ffmpeg -filters | grep ass
  ```

  Debe aparecer una línea con el filtro `ass`. Si no tienes FFmpeg, instálalo
  con Homebrew (`brew install ffmpeg`) o descarga un binario estático que
  incluya libass.

## Instalación

Dentro de la carpeta del proyecto:

```bash
uv sync
```

Esto crea un entorno virtual en `.venv/` y descarga las dependencias de
Python (no instala nada fuera de esta carpeta).

## Uso

```bash
uv run rotulo mivideo.mp4 --lang es --model small --burn
```

La primera vez que uses un modelo de Whisper, se descarga una sola vez y
queda en caché (`~/.cache/huggingface`). El tamaño aproximado según el
modelo:

| Modelo | Peso aproximado |
| --- | --- |
| tiny | 75 MB |
| base | 145 MB |
| small (por defecto) | 490 MB |
| medium | 1.5 GB |
| large-v3-turbo | 1.6 GB |
| large-v3 | 3.1 GB |

### Opciones

| Opción | Qué hace | Por defecto |
| --- | --- | --- |
| `--style` | `cine` o `social` | `cine` |
| `--lang` | Idioma del audio | `es` |
| `--model` | Modelo de Whisper | `small` |
| `--min-chars` | Mínimo de caracteres por subtítulo | el del preset |
| `--max-chars` | Máximo de caracteres por subtítulo | el del preset |
| `--line-chars` | Máximo de caracteres por línea | el del preset |
| `--burn` | También genera el MP4 con subtítulos quemados | apagado |
| `--retranscribe` | Fuerza una nueva transcripción aunque ya exista `transcript.json` | apagado |

Si `--max-chars` termina pasando de líneas × `--line-chars`, Rótulo lo ajusta
automáticamente y avisa en la Terminal.

Cambiar de estilo nunca vuelve a transcribir: Rótulo reutiliza el mismo
`transcript.json` y solo rehace la segmentación y los archivos de subtítulos.

### Qué genera

Para `mivideo.mp4` con el estilo Cine (por defecto), todo queda en
`salida/mivideo/`:

```text
salida/mivideo/
├── transcript.json           # la transcripcion, con tiempos por palabra
├── mivideo.srt
├── mivideo.vtt
├── mivideo.ass
└── mivideo_subtitulado.mp4   # solo si usaste --burn
```

Con `--style social`, los archivos llevan el sufijo `_social`
(`mivideo_social.srt`, etc.) para no pisar los de Cine, así puedes generar y
comparar ambos estilos del mismo video.

`transcript.json` es la fuente de verdad: si ya existe, Rótulo lo reutiliza
en la siguiente corrida en lugar de volver a transcribir (usa
`--retranscribe` para forzarlo). Tus videos originales nunca se tocan ni se
modifican; `salida/` no se sube a git.

## Pruebas

```bash
uv run pytest
```

## Próximos pasos

- Evaluar el motor MLX para transcribir más rápido en Apple Silicon.
- Interfaz local con vista previa (fase 3).

## Licencia

MIT. La fuente Inter incluida en `fonts/` usa licencia SIL Open Font License
(ver `LICENSE-INTER.txt`).
