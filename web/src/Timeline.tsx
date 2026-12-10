import { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { charStatus, formatTime, type Cue, type Limits } from './api.ts'
import { IconZoomIn, IconZoomOut } from './icons.tsx'

const LABEL_W = 96
const MIN_CUE = 0.2 // segundos
const DRAG_THRESHOLD = 3 // px antes de considerar que es un arrastre
const TICK_STEPS = [0.5, 1, 2, 5, 10, 15, 30, 60, 120, 300, 600]
const spring = { type: 'spring', stiffness: 400, damping: 30 } as const

interface Props {
  duration: number
  cues: Cue[]
  limits: Limits
  selectedId: string | null
  time: number
  playing: boolean
  editable: boolean
  thumbs: string[]
  thumbUrl: (name: string) => string
  waveform: number[] | null
  waveformRate: number
  onSeek: (t: number) => void
  onSelect: (id: string) => void
  onEdit: (id: string) => void
  onDragStart: () => void
  onDrag: (cues: Cue[]) => void
  onDragEnd: () => void
}

type DragMode = 'move' | 'start' | 'end'

export default function Timeline(props: Props) {
  const { duration, cues, limits, selectedId, time, playing, editable } = props
  const scrollRef = useRef<HTMLDivElement>(null)
  const [viewW, setViewW] = useState(800)
  const [zoom, setZoom] = useState(1)

  useLayoutEffect(() => {
    const el = scrollRef.current
    if (!el) return
    const ro = new ResizeObserver(() => setViewW(el.clientWidth))
    ro.observe(el)
    setViewW(el.clientWidth)
    return () => ro.disconnect()
  }, [])

  const safeDuration = Math.max(duration, 1)
  const pps = (Math.max(viewW - 16, 200) / safeDuration) * zoom // píxeles por segundo
  const totalW = safeDuration * pps

  // Con la reproducción en marcha, el timeline sigue al cursor.
  useEffect(() => {
    const el = scrollRef.current
    if (!el || !playing) return
    const x = time * pps
    if (x < el.scrollLeft + 40 || x > el.scrollLeft + el.clientWidth - 80) {
      el.scrollLeft = Math.max(0, x - el.clientWidth * 0.25)
    }
  }, [time, playing, pps])

  const step = TICK_STEPS.find((s) => s * pps >= 72) ?? 600
  const ticks = useMemo(() => {
    const out: number[] = []
    for (let t = 0; t <= safeDuration + 1e-6; t += step) out.push(Math.round(t * 1000) / 1000)
    return out
  }, [safeDuration, step])

  // --- arrastre de bloques -------------------------------------------------------
  const drag = useRef<{
    id: string
    mode: DragMode
    x0: number
    orig: Cue
    lo: number
    hi: number
    started: boolean
    pointerId: number
  } | null>(null)
  const cuesRef = useRef(cues)
  cuesRef.current = cues

  function onBlockPointerDown(e: React.PointerEvent, cue: Cue, mode: DragMode) {
    if (e.button !== 0) return
    e.stopPropagation()
    props.onSelect(cue.id)
    if (!editable) return
    const list = cuesRef.current
    const idx = list.findIndex((c) => c.id === cue.id)
    const lo = idx > 0 ? list[idx - 1].end : 0
    const hi = idx < list.length - 1 ? list[idx + 1].start : safeDuration
    drag.current = { id: cue.id, mode, x0: e.clientX, orig: cue, lo, hi, started: false, pointerId: e.pointerId }
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
  }

  function onBlockPointerMove(e: React.PointerEvent) {
    const d = drag.current
    if (!d) return
    const dx = e.clientX - d.x0
    if (!d.started) {
      if (Math.abs(dx) < DRAG_THRESHOLD) return
      d.started = true
      props.onDragStart()
    }
    const dt = dx / pps
    const o = d.orig
    let start = o.start
    let end = o.end
    if (d.mode === 'move') {
      const len = o.end - o.start
      start = clamp(o.start + dt, d.lo, d.hi - len)
      end = start + len
    } else if (d.mode === 'start') {
      start = clamp(o.start + dt, d.lo, o.end - MIN_CUE)
    } else {
      end = clamp(o.end + dt, o.start + MIN_CUE, d.hi)
    }
    start = round3(start)
    end = round3(end)
    const shift = d.mode === 'move' ? start - o.start : 0
    const updated: Cue = {
      ...o,
      start,
      end,
      words: shift ? o.words.map((w) => ({ ...w, start: round3(w.start + shift), end: round3(w.end + shift) })) : o.words,
    }
    props.onDrag(cuesRef.current.map((c) => (c.id === d.id ? updated : c)))
    if (d.mode === 'start' || d.mode === 'move') props.onSeek(start)
    else props.onSeek(Math.max(start, end - 0.05))
  }

  function onBlockPointerUp(e: React.PointerEvent, cue: Cue) {
    const d = drag.current
    drag.current = null
    try {
      ;(e.currentTarget as HTMLElement).releasePointerCapture(e.pointerId)
    } catch {
      /* ya liberado */
    }
    if (d?.started) props.onDragEnd()
    else props.onSeek(cue.start + Math.min(0.25, (cue.end - cue.start) / 2))
  }

  // --- clic o arrastre sobre la regla / pistas: mover el cursor -------------------
  const scrubbing = useRef(false)
  function timeAt(clientX: number) {
    const el = scrollRef.current
    if (!el) return 0
    const rect = el.getBoundingClientRect()
    return clamp((clientX - rect.left + el.scrollLeft) / pps, 0, safeDuration)
  }

  return (
    <div className="flex flex-col gap-2">
      <div className="flex items-center gap-2">
        <span className="text-[12px] text-texto-2">Timeline</span>
        <span className="flex-1" />
        <button
          type="button"
          aria-label="Alejar el timeline"
          onClick={() => setZoom((z) => Math.max(1, z / 1.5))}
          disabled={zoom <= 1}
          className="grid size-8 place-items-center rounded-control bg-elevada text-texto hover:bg-elevada-2 disabled:opacity-40"
        >
          <IconZoomOut size={15} />
        </button>
        <input
          type="range"
          min={1}
          max={24}
          step={0.1}
          value={zoom}
          onChange={(e) => setZoom(Number(e.target.value))}
          aria-label="Zoom del timeline"
          className="w-28 accent-[#FFD60A]"
        />
        <button
          type="button"
          aria-label="Acercar el timeline"
          onClick={() => setZoom((z) => Math.min(24, z * 1.5))}
          className="grid size-8 place-items-center rounded-control bg-elevada text-texto hover:bg-elevada-2"
        >
          <IconZoomIn size={15} />
        </button>
      </div>

      <div className="flex">
        <div className="flex shrink-0 flex-col gap-2 pt-[26px] text-[12px] text-texto-2" style={{ width: LABEL_W }}>
          <span className="flex h-11 items-center">Video</span>
          <span className="flex h-[52px] items-center">Subtítulos</span>
          <span className="flex h-10 items-center">Audio</span>
        </div>

        <div ref={scrollRef} className="scroll-thin min-w-0 flex-1 overflow-x-auto overflow-y-hidden pb-1">
          <div
            className="relative flex flex-col gap-2"
            style={{ width: totalW + 16 }}
            onPointerDown={(e) => {
              if (e.button !== 0) return
              scrubbing.current = true
              ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
              props.onSeek(timeAt(e.clientX))
            }}
            onPointerMove={(e) => scrubbing.current && props.onSeek(timeAt(e.clientX))}
            onPointerUp={() => (scrubbing.current = false)}
          >
            {/* Regla */}
            <div className="relative h-[18px] select-none">
              {ticks.map((t, i) => (
                <span
                  key={t}
                  className="absolute top-0 whitespace-nowrap text-[11px] tabular-nums text-texto-2"
                  style={{ left: t * pps, transform: i === 0 ? 'none' : 'translateX(-50%)' }}
                >
                  {formatTime(t, step < 1)}
                </span>
              ))}
            </div>

            {/* Video */}
            <div className="relative h-11 overflow-hidden rounded-lg bg-white/[0.03]">
              {props.thumbs.map((name, i) => {
                const interval = safeDuration / props.thumbs.length
                return (
                  <span
                    key={name}
                    className="absolute top-0 h-full border-r border-black/40 bg-cover bg-center"
                    style={{
                      left: i * interval * pps,
                      width: interval * pps + 1,
                      backgroundImage: `url("${props.thumbUrl(name)}")`,
                    }}
                  />
                )
              })}
            </div>

            {/* Subtítulos */}
            <div className="relative h-[52px] rounded-lg bg-white/[0.03]">
              <AnimatePresence initial={false}>
                {cues.map((cue) => {
                  const selected = cue.id === selectedId
                  const status = charStatus(cue, limits)
                  const w = Math.max(4, (cue.end - cue.start) * pps)
                  return (
                    <motion.div
                      key={cue.id}
                      initial={{ opacity: 0, y: 4 }}
                      animate={{ opacity: 1, y: 0, scale: selected ? [0.97, 1.02, 1] : 1 }}
                      exit={{ opacity: 0 }}
                      transition={{ opacity: { duration: 0.25 }, y: spring, scale: { duration: 0.34 } }}
                      className="absolute top-[5px] h-[42px]"
                      style={{ left: cue.start * pps, width: w, zIndex: selected ? 2 : 1 }}
                    >
                      <button
                        type="button"
                        title={cue.text}
                        aria-label={`Subtítulo ${formatTime(cue.start)}: ${cue.text}`}
                        aria-pressed={selected}
                        onPointerDown={(e) => onBlockPointerDown(e, cue, 'move')}
                        onPointerMove={onBlockPointerMove}
                        onPointerUp={(e) => onBlockPointerUp(e, cue)}
                        onDoubleClick={() => props.onEdit(cue.id)}
                        className={`relative h-full w-full touch-none overflow-hidden rounded-lg text-left text-[12px] font-medium text-white transition-[filter] hover:brightness-110 ${
                          selected ? 'border-2 border-acento bg-pista-sub px-3.5' : 'border border-white/15 bg-pista-sub-idle px-2.5'
                        } ${editable ? 'cursor-grab active:cursor-grabbing' : ''}`}
                      >
                        <span className="fade-end block overflow-hidden whitespace-nowrap">{cue.text}</span>
                        {status !== 'ok' && (
                          <span
                            aria-hidden="true"
                            className={`absolute inset-x-0 bottom-0 h-[3px] ${status === 'corto' ? 'bg-corto' : 'bg-largo'}`}
                          />
                        )}
                      </button>
                      {editable &&
                        (['start', 'end'] as const).map((side) => (
                          <span
                            key={side}
                            aria-hidden="true"
                            onPointerDown={(e) => onBlockPointerDown(e, cue, side)}
                            onPointerMove={onBlockPointerMove}
                            onPointerUp={(e) => onBlockPointerUp(e, cue)}
                            className={`absolute top-0 z-10 h-full w-2 cursor-ew-resize touch-none ${side === 'start' ? 'left-0' : 'right-0'}`}
                          >
                            <AnimatePresence>
                              {selected && (
                                <motion.span
                                  initial={{ opacity: 0, x: side === 'start' ? 6 : -6 }}
                                  animate={{ opacity: 1, x: 0 }}
                                  exit={{ opacity: 0 }}
                                  transition={spring}
                                  className={`absolute top-0 block h-full w-[7px] bg-acento ${
                                    side === 'start' ? 'left-0 rounded-l-lg' : 'right-0 rounded-r-lg'
                                  }`}
                                />
                              )}
                            </AnimatePresence>
                          </span>
                        ))}
                    </motion.div>
                  )
                })}
              </AnimatePresence>
            </div>

            {/* Audio */}
            <Waveform peaks={props.waveform} rate={props.waveformRate} width={totalW} />

            {/* Cursor de reproducción */}
            <div
              aria-hidden="true"
              className="pointer-events-none absolute bottom-0 top-0 z-20 w-0.5 bg-white"
              style={{ left: time * pps }}
            >
              <span className="absolute -left-[5px] -top-0.5 size-3 rounded-[3px] bg-white" />
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

function Waveform({ peaks, rate, width }: { peaks: number[] | null; rate: number; width: number }) {
  const ref = useRef<HTMLCanvasElement>(null)
  useEffect(() => {
    const canvas = ref.current
    if (!canvas) return
    const dpr = window.devicePixelRatio || 1
    const cssW = Math.max(1, Math.round(width))
    const pxW = Math.min(16000, Math.round(cssW * dpr))
    const pxH = Math.round(40 * dpr)
    canvas.width = pxW
    canvas.height = pxH
    const ctx = canvas.getContext('2d')
    if (!ctx) return
    ctx.clearRect(0, 0, pxW, pxH)
    if (!peaks || !peaks.length) return
    ctx.fillStyle = 'rgba(50,173,230,0.85)'
    const bar = Math.max(2, Math.round(3 * dpr))
    const gap = Math.max(1, Math.round(dpr))
    const totalSeconds = peaks.length / rate
    for (let x = 0; x < pxW; x += bar + gap) {
      const t0 = (x / pxW) * totalSeconds
      const t1 = ((x + bar) / pxW) * totalSeconds
      let v = 0
      for (let i = Math.floor(t0 * rate); i <= Math.min(peaks.length - 1, Math.ceil(t1 * rate)); i++) v = Math.max(v, peaks[i])
      const h = Math.max(2 * dpr, v * (pxH - 6 * dpr))
      ctx.fillRect(x, (pxH - h) / 2, bar, h)
    }
  }, [peaks, rate, width])
  return (
    <div className="relative h-10 overflow-hidden rounded-lg bg-pista-audio/10">
      <canvas ref={ref} className="absolute left-0 top-0 h-10" style={{ width }} />
    </div>
  )
}

function clamp(v: number, lo: number, hi: number) {
  return Math.min(Math.max(v, lo), Math.max(lo, hi))
}
function round3(v: number) {
  return Math.round(v * 1000) / 1000
}
