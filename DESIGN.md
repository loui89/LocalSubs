# DESIGN.md: reglas de diseño de la interfaz de Rótulo

Fuente: `docs/SPEC.md`, sección "Diseño y movimiento". La referencia visual
es `design/referencia-ui.jpg` (editor móvil oscuro, un solo acento amarillo,
pistas de colores en el timeline). Estas reglas aplican a todo lo que está en
`web/`.

## Tokens

Definidos una sola vez en `web/src/index.css` (bloque `@theme` de Tailwind).
Usa siempre el token, nunca el valor suelto.

| Token (Tailwind) | Valor | Uso |
| --- | --- | --- |
| `fondo` | #0B0B0D | Fondo de la app |
| `superficie` | #161618 | Paneles |
| `elevada` | #1F1F23 | Controles, fila seleccionada |
| `elevada-2` | #2A2A30 | Hover de controles, botones dentro de controles |
| `borde` | blanco al 8% | Bordes de paneles y controles |
| `texto` | #F5F5F7 | Texto principal |
| `texto-2` | #8E8E93 | Texto secundario |
| `acento` | #FFD60A | Selección, activo, progreso. Es el único acento |
| `pista-sub` / `pista-sub-idle` | #5E5CE6 / #4B49C8 | Bloques de subtítulos (seleccionado / normal) |
| `pista-audio` | #32ADE6 | Onda de audio |
| `corto` | #FF9F0A | Aviso: subtítulo debajo del mínimo de caracteres |
| `largo` | #FF6B5E | Aviso: subtítulo arriba del máximo o con líneas de más |
| `rounded-control` | 10 px | Botones, campos, filas |
| `rounded-panel` | 14 px | Paneles y vista previa |

Tipografía: Inter (incluida en `fonts/`, servida por el servidor local en
`/fuentes/`; nada se descarga de internet), 13 px base. Números que cambian
(tiempos, conteos, porcentajes) con `tabular-nums`.

## Texto que nunca se sale ni se corta mal

- En filas flexibles, cada contenedor de texto lleva `min-w-0`.
- Etiquetas de una línea (nombre del archivo, botones): `truncate` y el texto
  completo en `title`.
- Bloques del timeline: el texto se desvanece al final (`.fade-end`), nunca se
  monta sobre el bloque vecino.
- Lista de frases: el texto se envuelve y la fila crece (`[overflow-wrap:anywhere]`
  para palabras largas como "electroencefalografista").
- Los botones crecen con su texto (`whitespace-nowrap`, sin ancho fijo); los
  botones de solo ícono llevan `aria-label`.
- Probar con frases de 2 líneas completas y la interfaz al 200% de zoom.

## Movimiento

Librería: `motion` (`motion/react`).

- Resortes para selección y paneles: `{ type: 'spring', stiffness: 400, damping: 30 }`.
- Fundidos de 150 a 250 ms.
- Seleccionar un bloque: borde amarillo con rebote leve (`scale: [0.97, 1.02, 1]`)
  y las manijas se deslizan hacia afuera.
- Transcripción en vivo: cada palabra entra con fundido, subida de 4 px y un
  poco de desenfoque; al cerrar la frase, el subtítulo entra en la vista previa
  con un fundido de 450 ms.
- Exportar: el botón se vuelve barra de progreso y luego check.
- `MotionConfig reducedMotion="user"` en `main.tsx`: con "reducir movimiento"
  activado en la Mac, todo se vuelve fundidos simples. Las animaciones CSS
  propias también se apagan en `@media (prefers-reduced-motion: reduce)`.

## Regla clave: la vista previa es el video final

La vista previa no dibuja los subtítulos con HTML. El servidor genera el mismo
`.ass` que se quema al exportar (`rotulo/export/ass.py`, `build_ass`) y el
navegador lo dibuja con libass (JASSUB) usando las mismas fuentes de `fonts/`.
Cualquier cambio de estilo se hace en `ass.py`, nunca solo en la interfaz.

Ojo con efectos de libass que no escalan con la resolución (como `\blur`): se
verían distinto en la vista previa (que dibuja al tamaño de la pantalla) y en
el video final. Por eso el estilo Cine usa una sombra desplazada proporcional
al alto del video en lugar de desenfoque.
