# LocalSubs: especificación del generador de subtítulos

Versión del 9 de diciembre de 2026 · Autor: loui89

## Resumen

LocalSubs es una herramienta gratuita y de código abierto que genera subtítulos para videos, con estilos editables, sin salir de la computadora del usuario. Hace una sola cosa y la hace muy bien: video entra, video con subtítulos bonitos sale.

- **Para quién:** creadores de contenido y editores que hoy pagan CapCut Pro, Submagic o similares, empezando por quienes hablan español.
- **Promesa:** local (el video nunca se sube a internet), gratis, sin cuentas, en español primero y con un modo de subtítulos cinemáticos de frase completa, además del clásico palabra por palabra.
- **Plataformas:** macOS con chip Apple y Windows 10 u 11 de 64 bits (Intel o AMD). Linux queda para después.
- **Repo:** github.com/loui89/LocalSubs.

## Qué hace (versión 1)

1. Recibe un video (MP4, MOV) arrastrándolo a la interfaz o por línea de comandos.
2. Transcribe el audio localmente con Whisper, con el tiempo exacto de cada palabra.
3. Muestra la transcripción en vivo mientras se genera: las palabras aparecen una por una y, al cerrar cada frase, se acomodan como subtítulo completo.
4. Agrupa las palabras en subtítulos según el estilo elegido: **Cine** (frases completas) o **Social** (1 a 3 palabras con resaltado), respetando los límites de caracteres configurados.
5. Permite editar: corregir texto, mover y estirar tiempos, partir y unir frases, cambiar estilo, fuente, color, tamaño, posición y límites de caracteres.
6. Exporta: MP4 con subtítulos quemados, y los archivos .SRT, .VTT y .ASS.
7. Guarda estilos como presets reutilizables (archivo .json).

## Qué NO hace

Estos límites son a propósito. Cualquier propuesta que los cruce se rechaza o se deja para después de la versión 1.

- No edita video: nada de cortes, música, color, transiciones ni efectos.
- No sube nada a la nube ni pide cuentas, correo o API keys para funcionar.
- No necesita un LLM. La IA opcional para corregir ortografía llega después y siempre es opcional.
- No traduce subtítulos a otros idiomas.
- No publica en redes sociales.
- No identifica quién habla (sin separación por hablantes).
- No es plugin de Premiere ni de otro editor en la versión 1.
- No tiene versión móvil ni web pública.

## Experiencia del usuario

El flujo completo ocurre en una sola pantalla, sin menús escondidos.

1. **Abrir:** el usuario corre `localsubs` en la Terminal (o se lo pide a su agente de IA) y se abre el navegador en una dirección local.
2. **Arrastrar:** suelta su video en la zona central. Elige idioma (español por defecto) y calidad (Rápida, Equilibrada, Máxima).
3. **Transcripción en vivo:** en el panel de transcripción aparecen las palabras una por una conforme Whisper las reconoce. Cuando una frase termina, la frase completa entra en la vista previa del video con un fundido suave, como en una película. En el timeline los bloques de subtítulos van naciendo de izquierda a derecha.
4. **Editar:** clic en un bloque del timeline o en una línea de la lista para corregir el texto. Las manijas del bloque ajustan inicio y fin. Atajos: dividir frase, unir con la siguiente, deshacer. Cada frase muestra su número de caracteres y se marca en naranja si queda debajo del mínimo o en rojo si pasa del máximo.
5. **Estilo:** el panel inferior cambia entre Cine, Social y presets propios, y ajusta los límites de caracteres. Cada cambio se ve al instante en la vista previa.
6. **Exportar:** el botón se convierte en barra de progreso y luego en un check. Al terminar, ofrece abrir la carpeta con el MP4 y los archivos de subtítulos.

Regla clave: lo que se ve en la vista previa es exactamente lo que sale en el video exportado.

Referencia visual en `design/`.

## Instalación

Hay dos caminos y los dos terminan en la misma app.

**Camino A: Terminal (oficial).** Una sola línea que el usuario copia del README:

```bash
curl -fsSL https://raw.githubusercontent.com/loui89/LocalSubs/main/install.sh | bash
```

En Windows, la línea equivalente corre `install.ps1` desde PowerShell y hace lo mismo sin pedir permisos de administrador. El script revisa la computadora, instala lo que falte (uv para Python y FFmpeg con soporte de subtítulos), instala LocalSubs en `~/.localsubs` y crea el comando `localsubs`. No pide contraseña ni Homebrew: FFmpeg se baja como binario fijo con su huella verificada. Los resultados se guardan en `Escritorio/LocalSubs`. El modelo de Whisper se descarga la primera vez que se usa, con aviso de tamaño antes de bajarlo.

**Camino B: con un agente de IA.** Para quien no usa la Terminal. El repo incluye un archivo `AGENTS.md` con los pasos exactos de instalación y verificación. El usuario abre Claude Code, Codex o Cursor y pega:

```text
Instala LocalSubs desde github.com/loui89/LocalSubs siguiendo su AGENTS.md y ábrelo.
```

Requiere un agente con acceso a la Terminal. El chat web de un LLM no sirve para esto.

**Después (fuera de la versión 1):** app de Mac descargable (.dmg) con doble clic.

## Arquitectura técnica

Todo gira alrededor de un solo archivo, `transcript.json`: la transcripción con el tiempo de cada palabra. Los estilos, la interfaz y los exportadores leen de ahí y nunca vuelven a transcribir.

| Pieza | Tecnología | Qué hace |
| --- | --- | --- |
| Extracción de audio | FFmpeg | Saca el audio del video en WAV mono 16 kHz |
| Transcripción | faster-whisper (Python) | Texto con tiempos por palabra; entrega frases conforme avanza |
| Segmentador | Python | Agrupa palabras en subtítulos según las reglas del estilo |
| Exportadores | Python | Escriben .SRT, .VTT y .ASS desde el mismo transcript |
| Quemado | FFmpeg + libass | Pega el .ASS sobre el video y produce el MP4 |
| Servidor local (fase 3) | FastAPI | Recibe el video, transmite la transcripción en vivo, guarda cambios |
| Interfaz (fase 3) | React + Vite + Tailwind + Motion | Vista previa, timeline, editor y estilos |
| Vista previa fiel (fase 3) | JASSUB (libass en el navegador) | Dibuja el mismo .ASS que se exporta, para que preview y video final sean idénticos |

Decisiones de base:

- Python administrado con **uv**, para que la instalación no dependa del Python de la Mac.
- Código y nombres internos en inglés; todo texto que ve el usuario en español, preparado para traducirse.
- El motor funciona solo por línea de comandos. La interfaz es una capa encima, nunca al revés.
- En Mac con chip Apple se evaluará mlx-whisper como motor alternativo más rápido (fase 2 o 3).

## Estilos de subtítulos

La versión 1 trae dos familias de estilo. Las dos salen del mismo transcript, así que cambiar de una a otra es instantáneo.

| Regla | Cine | Social |
| --- | --- | --- |
| Unidad | Frase completa | 1 a 3 palabras |
| Líneas máximas | 2 | 1 |
| Caracteres por línea | 42 máximo | 18 máximo |
| Caracteres por subtítulo | Mínimo 12, máximo 84 | Mínimo 3, máximo 18 |
| Duración por subtítulo | 0.8 a 7 s | La de sus palabras |
| Velocidad de lectura | 17 caracteres por segundo máximo | No aplica |
| Entrada y salida | Fundido de 150 ms | Aparición rápida con pequeño rebote |
| Resaltado | Ninguno | La palabra que suena cambia de color |
| Tipografía | Sans limpia, peso medio, sombra suave, sin contorno grueso | Sans gruesa, contorno marcado |
| Posición | Centro inferior, margen seguro del 8% | Centro, ajustable |

Reglas de corte para el modo Cine (las que lo hacen ver de película):

- Cortar en puntuación cuando exista; si no, en pausas del audio de más de 300 ms.
- Nunca dejar solo al final de línea un artículo, preposición o conjunción (el, la, de, y, que, en).
- Si un subtítulo pasa del máximo de caracteres (84 por defecto), se parte en dos subtítulos seguidos en el mejor punto disponible: puntuación, pausa o mitad de la frase. Nunca se encoge la letra.
- Si un subtítulo queda por debajo del mínimo (12 por defecto), se une con el vecino más cercano cuando la pausa entre ambos es menor a 1 s y el resultado no pasa del máximo. Si no se puede, se queda solo y dura al menos 0.8 s.
- Una palabra más larga que el límite de línea va sola en su línea; nunca se corta a la mitad.
- Líneas lo más parejas posible; la de abajo puede ser un poco más larga.
- Un hueco menor a 250 ms entre subtítulos se cierra para evitar parpadeo.
- En videos verticales (9:16) la posición sube por encima de la zona de botones de Reels y TikTok.

Las cifras son el punto de partida habitual de la industria y quedan como valores ajustables dentro de cada preset. Los tres límites de caracteres (mínimo por subtítulo, máximo por subtítulo y máximo por línea) también se cambian desde la interfaz y por línea de comandos, y el máximo por subtítulo nunca puede pasar de líneas × caracteres por línea.

Ejemplo de `presets/cine.json`:

```json
{
  "name": "Cine",
  "max_lines": 2,
  "line_chars": 42,
  "min_chars": 12,
  "max_chars": 84,
  "min_duration": 0.8,
  "max_duration": 7.0,
  "max_cps": 17,
  "pause_split_ms": 300,
  "merge_gap_s": 1.0,
  "close_gap_ms": 250,
  "fade_ms": 150,
  "font": "Inter",
  "font_weight": 500,
  "font_size_pct": 5.2,
  "color": "#FFFFFF",
  "shadow": "soft",
  "position": "bottom-center",
  "safe_margin_pct": 8
}
```

## Diseño y movimiento

La interfaz sigue la referencia de editores móviles oscuros (`design/referencia-ui.jpg`): fondo casi negro, un solo acento amarillo para lo seleccionado y pistas de colores en el timeline. Estas reglas van al archivo `DESIGN.md` del repo y se siguen en cada fase.

| Token | Valor |
| --- | --- |
| Fondo | #0B0B0D |
| Superficie | #161618 |
| Superficie elevada | #1F1F23 |
| Borde | blanco al 8% |
| Texto principal | #F5F5F7 |
| Texto secundario | #8E8E93 |
| Acento (selección, activo) | #FFD60A |
| Pista de subtítulos | #5E5CE6 |
| Pista de audio | #32ADE6 |
| Aviso "corto" | #FF9F0A |
| Aviso "largo" | #FF6B5E |
| Esquinas | 10 px controles, 14 px paneles |
| Tipografía | Inter (incluida en la app), 13 px base |

**Texto que nunca se sale ni se corta mal:**

- Ningún texto tiene ancho fijo sin control de desborde. En filas flexibles, cada contenedor de texto lleva `min-width: 0`.
- Etiquetas de una línea (nombres, botones): se recortan con puntos suspensivos y muestran el texto completo al pasar el cursor.
- Bloques de subtítulo en el timeline: el texto se recorta con un desvanecido al final del bloque, nunca se monta sobre el bloque vecino.
- Lista de frases: el texto se envuelve en varias líneas y la fila crece; nunca se corta.
- Los botones crecen con su texto; los íconos sin texto llevan etiqueta accesible.
- Prueba obligatoria: palabras largas en español ("electroencefalografista"), frases de 2 líneas completas y la interfaz al 200% de zoom.

**Movimiento:**

- Resortes suaves para selección y paneles (Motion: rigidez 400, amortiguación 30); fundidos de 150 a 250 ms.
- Seleccionar un bloque: aparece el borde amarillo con un rebote leve y las manijas se deslizan hacia afuera.
- Transcripción en vivo: cada palabra entra con fundido y subida de 4 px; al cerrar la frase, el subtítulo completo se asienta con fundido cinematográfico.
- Exportar: el botón se transforma en barra de progreso y luego en check.
- Si el sistema tiene activado "reducir movimiento", todas las animaciones se vuelven fundidos simples.

## Estructura del repo

La fase 1 crea solo lo marcado como fase 1; el resto se agrega en su fase.

```text
localsubs/
├── README.md                 # Qué es, demo, instalación (fase 1 básico)
├── AGENTS.md                 # Pasos de instalación para agentes de IA (fase 4)
├── DESIGN.md                 # Tokens, tipografía, movimiento (fase 3)
├── LICENSE                   # MIT
├── pyproject.toml            # Proyecto Python con uv (fase 1)
├── install.sh                # Instalador de una línea (fase 4)
├── docs/
│   └── SPEC.md               # Este documento (fase 1)
├── design/                   # Imágenes de referencia y mockups (fase 1)
├── localsubs/                   # Motor en Python (fase 1)
│   ├── cli.py                # Comando localsubs
│   ├── audio.py              # Extracción de audio con FFmpeg
│   ├── transcribe.py         # faster-whisper con tiempos por palabra
│   ├── transcript.py         # Modelo de datos de transcript.json
│   ├── segment.py            # Reglas de corte Cine y Social
│   ├── export/
│   │   ├── srt.py
│   │   ├── vtt.py
│   │   └── ass.py
│   ├── burn.py               # Quemado con FFmpeg + libass
│   └── server/               # FastAPI (fase 3)
├── presets/
│   ├── cine.json             # (fase 1)
│   └── social.json           # (fase 2)
├── fonts/                    # Fuentes con licencia libre (fase 1: Inter)
├── web/                      # Interfaz React (fase 3)
├── salida/                   # Resultados generados (ignorada por git)
└── tests/                    # Pruebas del segmentador y exportadores (fase 1)
```

## Fases del proyecto

Cada fase deja algo que ya funciona. Una fase solo empieza cuando la anterior cumple su criterio de cierre.

| Fase | Qué entrega | Lista cuando |
| --- | --- | --- |
| 1. Motor por línea de comandos | Video a transcript.json, SRT, VTT, ASS y MP4 en estilo Cine | Pasan las pruebas y un video real sale legible |
| 2. Estilos y presets | Estilo Social, presets .json, motor MLX para Mac | Se cambia de estilo sin volver a transcribir |
| 3. Interfaz local | Arrastrar, transcripción en vivo, timeline, editor, límites de caracteres y exportar | La vista previa es idéntica al MP4 final |
| 4. Publicar en GitHub | install.sh, AGENTS.md, README con demo, primer release | Una Mac limpia lo instala con una línea |
| 5. Diferenciadores | Capa transparente para Premiere (ProRes 4444), editor visual de estilos, app .dmg | Según lo que pida la comunidad |

## Decisiones pendientes

- [x] Nombre final: LocalSubs.
- [ ] Modelo de Whisper por defecto: probar small, medium y large-v3-turbo con 3 videos reales en la M1 Pro y elegir el mejor balance entre velocidad y precisión en español.
- [ ] Valores por defecto de los límites de caracteres: confirmar 12 / 84 / 42 con videos reales.
- [ ] Fuente por defecto del modo Cine: Inter u otra con licencia libre que se pueda incluir en el repo.
- [ ] Licencia: MIT propuesta.
- [ ] Si la app lleva firma de marca ("hecho por loui.61") en la interfaz o solo en el README.
- [ ] Cuándo abrir soporte para Linux y Windows (Docker es el camino más corto).
