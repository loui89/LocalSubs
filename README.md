# LocalSubs

Generador local de subtítulos para video: entra un video, sale el video con
subtítulos quemados y los archivos `.srt`, `.vtt` y `.ass`. Todo corre en tu
Mac, sin subir nada a internet y sin crear cuentas.

Estado actual: **Fase 3: interfaz local**. Se usa desde el navegador o
por línea de comandos.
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

## Uso con la interfaz

```bash
uv run localsubs
```

Se abre el navegador en una dirección local (`http://127.0.0.1:8760`). Ahí:

1. Elige idioma y calidad (Rápida, Equilibrada o Máxima) y arrastra tu video.
2. Mira la transcripción en vivo: las palabras aparecen una por una y cada
   frase entra en la vista previa al terminar.
3. Edita: clic en una frase para ir a ella, otro clic (o doble clic) para
   corregir el texto. En el timeline arrastra un bloque para moverlo o sus
   orillas para cambiar inicio y fin.
4. Cambia entre Cine y Social o ajusta los límites de caracteres: se rehacen
   los subtítulos al instante, sin volver a transcribir.
5. Exporta: sale el MP4 con subtítulos y los `.srt`, `.vtt` y `.ass` en
   `salida/<nombre del video>/`.

La vista previa dibuja exactamente el mismo `.ass` que se quema en el MP4, con
el mismo motor (libass) y las mismas fuentes, así que lo que ves es lo que sale.

Para abrir un video directo en la interfaz (sin copiarlo): `uv run localsubs mivideo.mp4 --ui`.
Para cerrar LocalSubs, vuelve a la Terminal y presiona Control + C.

Los cambios se guardan solos. Las correcciones de texto también se guardan en
`transcript.json` (la versión original de Whisper queda en
`transcript.original.json`), así sobreviven a un cambio de estilo.

### Atajos

| Tecla | Acción |
| --- | --- |
| Barra espaciadora | Reproducir o pausar |
| D | Dividir la frase en el cursor de reproducción (o a la mitad) |
| U | Unir la frase con la siguiente |
| ⌘Z / ⇧⌘Z | Deshacer / rehacer |
| ↑ / ↓ | Frase anterior / siguiente |
| Enter | Corregir el texto de la frase elegida |

## Uso por línea de comandos

```bash
uv run localsubs mivideo.mp4 --lang es --model small --burn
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

Si `--max-chars` termina pasando de líneas × `--line-chars`, LocalSubs lo ajusta
automáticamente y avisa en la Terminal.

Cambiar de estilo nunca vuelve a transcribir: LocalSubs reutiliza el mismo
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

`transcript.json` es la fuente de verdad: si ya existe, LocalSubs lo reutiliza
en la siguiente corrida en lugar de volver a transcribir (usa
`--retranscribe` para forzarlo). Tus videos originales nunca se tocan ni se
modifican; `salida/` no se sube a git.

## Pruebas

```bash
uv run pytest
```

## Modificar la interfaz

El código de la interfaz está en `web/` (React + Vite + Tailwind + Motion) y
sus reglas de diseño en [`DESIGN.md`](DESIGN.md). Necesita Node.js solo para
compilarla:

```bash
cd web
npm install
npm run build
```

La compilación queda en `localsubs/server/static/`, que es lo que sirve
`uv run localsubs`. Esa carpeta sí se guarda en git, así quien descarga LocalSubs
no necesita Node.js. Si cambias algo en `web/`, vuelve a compilar y guarda
también la carpeta `localsubs/server/static/` en el mismo commit.

## Próximos pasos

- Evaluar el motor MLX para transcribir más rápido en Apple Silicon.
- Publicar en GitHub con instalador de una línea (fase 4).

## Licencia

MIT. La fuente Inter incluida en `fonts/` usa licencia SIL Open Font License
(ver `LICENSE-INTER.txt`).
