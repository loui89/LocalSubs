import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import JASSUB from 'jassub'
import type { VideoInfo } from './api.ts'

// La vista previa dibuja el MISMO archivo .ass que se quema al exportar, con
// libass compilado para el navegador (JASSUB) y las mismas fuentes de fonts/.
// Así lo que se ve aquí es lo que sale en el MP4.

const FONT_FILES = ['Inter-Regular.ttf', 'Inter-Medium.ttf', 'Inter-Bold.ttf']
const fontUrl = (name: string) => new URL(`/fuentes/${name}`, window.location.href).href

interface Props {
  videoUrl: string | null
  info: VideoInfo | null
  ass: string
  time: number
  flashKey: number
  onTime: (t: number) => void
  onPlayingChange: (playing: boolean) => void
}

export interface PreviewHandle {
  video: HTMLVideoElement | null
}

const Preview = forwardRef<PreviewHandle, Props>(function Preview(
  { videoUrl, info, ass, time, flashKey, onTime, onPlayingChange },
  ref,
) {
  const videoRef = useRef<HTMLVideoElement>(null)
  const canvasHost = useRef<HTMLDivElement>(null)
  const rendererRef = useRef<JASSUB | null>(null)
  const readyRef = useRef(false)
  const assRef = useRef(ass)
  assRef.current = ass
  const timeRef = useRef(time)
  timeRef.current = time

  useImperativeHandle(ref, () => ({ video: videoRef.current }), [videoUrl])

  const width = info?.width || 1920
  const height = info?.height || 1080

  // Crea el renderizador: sobre el <video> cuando la vista previa está lista;
  // antes, sobre un lienzo negro (para ver los subtítulos mientras transcribe).
  useEffect(() => {
    let cancelled = false
    let instance: JASSUB | null = null
    let canvas: HTMLCanvasElement | null = null
    const common = {
      subContent: assRef.current || emptyAss(width, height),
      fonts: FONT_FILES.map(fontUrl),
      availableFonts: { inter: fontUrl('Inter-Regular.ttf') },
      defaultFont: 'inter',
      queryFonts: false as const,
    }

    if (videoUrl) {
      const video = videoRef.current
      if (!video) return
      instance = new JASSUB({ ...common, video })
    } else {
      const host = canvasHost.current
      if (!host) return
      canvas = document.createElement('canvas')
      canvas.className = 'absolute inset-0 h-full w-full pointer-events-none'
      host.appendChild(canvas)
      instance = new JASSUB({ ...common, canvas })
    }
    readyRef.current = false
    instance.ready.then(() => {
      if (cancelled) return
      rendererRef.current = instance
      readyRef.current = true
      instance!.renderer.setTrack(assRef.current || emptyAss(width, height))
      if (!videoUrl) manual(instance!, timeRef.current, width, height)
    })
    return () => {
      cancelled = true
      readyRef.current = false
      rendererRef.current = null
      instance?.destroy().catch(() => {})
      canvas?.remove()
    }
  }, [videoUrl, width, height])

  // Nuevo .ass (edición, estilo o límites): se cambia al instante.
  useEffect(() => {
    const r = rendererRef.current
    if (!r || !readyRef.current) return
    r.renderer.setTrack(ass || emptyAss(width, height))
    if (videoUrl) {
      const video = videoRef.current
      if (video?.paused) r.resize(true).catch(() => {})
    } else {
      manual(r, time, width, height)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ass])

  // Sin video: dibuja a mano el instante elegido.
  useEffect(() => {
    if (videoUrl || !rendererRef.current || !readyRef.current) return
    manual(rendererRef.current, time, width, height)
  }, [time, videoUrl, width, height])

  // Al entrar una frase nueva durante la transcripción: fundido suave.
  useEffect(() => {
    if (!flashKey) return
    const el = rendererRef.current?._canvas
    if (!el) return
    const reduce = window.matchMedia('(prefers-reduced-motion: reduce)').matches
    el.animate(
      reduce
        ? [{ opacity: 0 }, { opacity: 1 }]
        : [
            { opacity: 0, transform: 'translateY(6px)' },
            { opacity: 1, transform: 'none' },
          ],
      { duration: reduce ? 200 : 450, easing: 'cubic-bezier(.2,.7,.2,1)' },
    )
  }, [flashKey])

  return (
    <div
      className="relative w-full overflow-hidden rounded-panel border border-borde bg-black"
      style={{ aspectRatio: `${width} / ${height}`, maxHeight: '62vh', marginInline: 'auto', maxWidth: `calc(62vh * ${width / height})` }}
    >
      {videoUrl ? (
        <div className="absolute inset-0">
          <video
            key={videoUrl}
            ref={videoRef}
            src={videoUrl}
            preload="auto"
            playsInline
            className="absolute inset-0 h-full w-full object-contain"
            onTimeUpdate={(e) => onTime(e.currentTarget.currentTime)}
            onSeeked={(e) => onTime(e.currentTarget.currentTime)}
            onPlay={() => onPlayingChange(true)}
            onPause={() => onPlayingChange(false)}
            onEnded={() => onPlayingChange(false)}
            onLoadedMetadata={(e) => {
              if (timeRef.current > 0) e.currentTarget.currentTime = timeRef.current
            }}
          />
        </div>
      ) : (
        <div ref={canvasHost} className="absolute inset-0">
          <p className="absolute left-3 top-3 rounded-md bg-black/55 px-2 py-1 text-[11px] font-medium text-[#C7C7CC]">
            Preparando la vista previa del video…
          </p>
        </div>
      )}
      {info && (
        <span className="pointer-events-none absolute right-3 top-3 rounded-md bg-black/55 px-2 py-1 text-[11px] font-medium text-[#C7C7CC]">
          {orientationLabel(info)}
        </span>
      )}
    </div>
  )
})

export default Preview

function manual(instance: JASSUB, time: number, width: number, height: number) {
  instance
    .manualRender({ mediaTime: time, width, height, expectedDisplayTime: performance.now() }, true)
    .catch(() => {})
}

function emptyAss(width: number, height: number) {
  return `[Script Info]\nScriptType: v4.00+\nPlayResX: ${width}\nPlayResY: ${height}\n\n[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n`
}

function orientationLabel(info: VideoInfo) {
  const ratio = info.width / info.height
  const known: [number, string][] = [
    [16 / 9, '16:9'],
    [9 / 16, '9:16'],
    [4 / 3, '4:3'],
    [3 / 4, '3:4'],
    [1, '1:1'],
    [4 / 5, '4:5'],
  ]
  const match = known.find(([r]) => Math.abs(r - ratio) < 0.02)
  const shortSide = Math.min(info.width, info.height)
  const res = shortSide >= 2160 ? '4K' : `${shortSide}p`
  return `${match ? match[1] : `${info.width}×${info.height}`} · ${res}`
}
