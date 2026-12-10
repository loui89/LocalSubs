# LocalSubs

Generador local de subtítulos para video: entra un video, sale el video con
subtítulos quemados y los archivos `.srt`, `.vtt` y `.ass`. Todo corre en tu
Mac, sin subir nada a internet y sin crear cuentas.

Dos modos: **frase completa**, como en una película, y **palabra por palabra**
(1 a 3 palabras, con la que suena resaltada en color). Trae 6 estilos listos
(Cine, Social, Impacto, Documental, Podcast y Clásico) y en la pestaña
**Estilo** puedes cambiar fuente, tamaño, posición, alineación, colores,
contorno y sombra, y guardar los tuyos.

## Instalar

Funciona en Mac con chip Apple (M1, M2, M3 o más nuevo) y en Windows 10 u 11
de 64 bits.

### En Mac

Abre la app Terminal, pega esta línea y presiona Enter:

```bash
curl -fsSL https://raw.githubusercontent.com/loui89/LocalSubs/main/install.sh | bash
```

Tarda unos minutos la primera vez. No pide contraseña ni Homebrew. El
instalador:

- instala [uv](https://docs.astral.sh/uv/), que maneja Python sin tocar el del
  sistema;
- baja LocalSubs y sus librerías a `~/.localsubs`;
- descarga FFmpeg con soporte de subtítulos si tu Mac no lo tiene (unos 60 MB);
- crea el comando `localsubs`.

Al terminar, cierra la ventana de Terminal, abre una nueva y escribe
`localsubs`. Para actualizar, vuelve a correr la misma línea.

### En Windows

Abre **PowerShell** (búscalo en el menú Inicio), pega esta línea y presiona
Enter:

```powershell
powershell -ExecutionPolicy ByPass -c "irm https://raw.githubusercontent.com/loui89/LocalSubs/main/install.ps1 | iex"
```

No pide permisos de administrador. Hace lo mismo que en Mac: instala uv,
baja LocalSubs a tu carpeta de usuario (`.localsubs`), descarga FFmpeg con
soporte de subtítulos (unos 120 MB) y crea el comando `localsubs`. Al
terminar, cierra PowerShell, abre uno nuevo y escribe `localsubs`. Todavía no
funciona en computadoras con procesador ARM (como las Snapdragon).

### Instalar con un agente de IA

Si prefieres no usar la Terminal, abre un agente que tenga acceso a ella
(Claude Code, Codex o Cursor) y pégale:

```text
Instala LocalSubs desde github.com/loui89/LocalSubs siguiendo su AGENTS.md y ábrelo.
```

Los pasos que sigue el agente están en [`AGENTS.md`](AGENTS.md). El chat web
de un asistente no sirve, porque no puede usar tu Terminal.

### Desinstalar

En Mac:

```bash
rm -rf ~/.localsubs ~/.local/bin/localsubs
```

En Windows (en PowerShell):

```powershell
Remove-Item -Recurse -Force "$HOME\.localsubs", "$HOME\.local\bin\localsubs.cmd"
```

Tus videos exportados se quedan en el Escritorio, en la carpeta `LocalSubs`.

## Uso con la interfaz

```bash
localsubs
```

Se abre el navegador en una dirección local (`http://127.0.0.1:8760`). Ahí:

1. Elige idioma y calidad (Rápida, Equilibrada o Máxima) y arrastra tu video.
2. Mira la transcripción en vivo: las palabras aparecen una por una y cada
   frase entra en la vista previa al terminar.
3. Edita: clic en una frase para ir a ella, otro clic (o doble clic) para
   corregir el texto. En el timeline arrastra un bloque para moverlo o sus
   orillas para cambiar inicio y fin.
4. En la pestaña **Estilo** elige un estilo o ajusta cada detalle con los
   sliders; la vista previa cambia al momento. Ajusta los límites de
   caracteres si quieres frases más cortas o más largas: se rehacen los
   subtítulos sin volver a transcribir.
5. Exporta: sale el MP4 con subtítulos y los `.srt`, `.vtt` y `.ass` en
   `Escritorio/LocalSubs/<nombre del video>/`.

La vista previa dibuja exactamente el mismo `.ass` que se quema en el MP4, con
el mismo motor (libass) y las mismas fuentes, así que lo que ves es lo que sale.

Para abrir un video directo en la interfaz (sin copiarlo): `localsubs mivideo.mp4 --ui`.
Para cerrar LocalSubs, vuelve a la Terminal y presiona Control + C.

Los cambios se guardan solos. Las correcciones de texto también se guardan en
`transcript.json` (la versión original de Whisper queda en
`transcript.original.json`), así sobreviven a un cambio de estilo.

### Fuentes

LocalSubs trae 38 fuentes libres (Montserrat, Poppins, Roboto, Bebas Neue,
Anton, Lato, Libre Baskerville y más) y también puede usar algunas de tu Mac
(Helvetica, Arial, Verdana, Futura, Avenir Next, Georgia). Para usar una fuente
tuya (por ejemplo una que compraste), en la pestaña **Estilo** abre el
selector de fuente y haz clic en **Agregar una fuente tuya**. Se guarda en
`Escritorio/LocalSubs/_fuentes/` y queda disponible para todos tus videos.

Los estilos que guardes quedan en `Escritorio/LocalSubs/_estilos/`.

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
localsubs mivideo.mp4 --lang es --model small --burn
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
| `--style` | `cine`, `social`, `impacto`, `documental`, `podcast` o `clasico` | `cine` |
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
`Escritorio/LocalSubs/mivideo/`:

```text
LocalSubs/mivideo/
├── transcript.json           # la transcripcion, con tiempos por palabra
├── mivideo.srt
├── mivideo.vtt
├── mivideo.ass
└── mivideo_subtitulado.mp4   # solo si usaste --burn
```

Con otro estilo, los archivos llevan su nombre como sufijo
(`mivideo_social.srt`, `mivideo_impacto.srt`, etc.) para no pisar los de Cine,
así puedes generar y comparar varios estilos del mismo video.

`transcript.json` es la fuente de verdad: si ya existe, LocalSubs lo reutiliza
en la siguiente corrida en lugar de volver a transcribir (usa
`--retranscribe` para forzarlo). Tus videos originales nunca se tocan ni se
modifican.

## Trabajar en el código

Con una copia del repo y [uv](https://docs.astral.sh/uv/) instalado:

```bash
uv sync
uv run localsubs
uv run pytest
```

Desde una copia del repo los resultados van a `salida/` dentro del proyecto,
que no se sube a git. Para mandarlos a otra carpeta, define la variable
`LOCALSUBS_OUTPUT`. FFmpeg tiene que estar en tu PATH con soporte de libass
(`ffmpeg -filters | grep ass` debe mostrar el filtro `ass`).

La especificación completa está en [`docs/SPEC.md`](docs/SPEC.md).

### Modificar la interfaz

El código de la interfaz está en `web/` (React + Vite + Tailwind + Motion) y
sus reglas de diseño en [`DESIGN.md`](DESIGN.md). Necesita Node.js solo para
compilarla:

```bash
cd web
npm install
npm run build
```

La compilación queda en `localsubs/server/static/`, que es lo que sirve
`localsubs`. Esa carpeta sí se guarda en git, así quien descarga LocalSubs
no necesita Node.js. Si cambias algo en `web/`, vuelve a compilar y guarda
también la carpeta `localsubs/server/static/` en el mismo commit.

## Próximos pasos

- Evaluar el motor MLX para transcribir más rápido en Apple Silicon.
- Capa transparente para Premiere y app `.dmg`.

## Licencia

MIT. Las fuentes incluidas en `fonts/` son libres: cada carpeta trae su
licencia (`LICENSE.txt`, SIL Open Font License o Apache 2.0).
