import { forwardRef, useEffect, useImperativeHandle, useRef } from 'react'
import JASSUB from 'jassub'
import type { VideoInfo } from './api.ts'

// Renders the exact .ass the export burns, with libass (JASSUB) and the same fonts.

const FALLBACK_FONT = new URL('/fuentes/Inter/Inter-Regular.ttf', window.location.href).href

interface Props {
  videoUrl: string | null
  info: VideoInfo | null
  ass: string
  fontUrls: string[]
  time: number
  flashKey: number
  onTime: (t: number) => void
  onPlayingChange: (playing: boolean) => void
}

export interface PreviewHandle {
  video: HTMLVideoElement | null
}

const Preview = forwardRef<PreviewHandle, Props>(function Preview(
  { videoUrl, info, ass, fontUrls, time, flashKey, onTime, onPlayingChange },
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
  const fontsRef = useRef(fontUrls)
  fontsRef.current = fontUrls
  const loadedFonts = useRef(new Set<string>())

  useImperativeHandle(ref, () => ({ video: videoRef.current }), [videoUrl])

  const width = info?.width || 1920
  const height = info?.height || 1080

  // Until the preview video is ready, render on a blank canvas so live subtitles still show.
  useEffect(() => {
    let cancelled = false
    let instance: JASSUB | null = null
    let canvas: HTMLCanvasElement | null = null
    loadedFonts.current = new Set(fontsRef.current)
    const common = {
      subContent: assRef.current || emptyAss(width, height),
      fonts: fontsRef.current,
      availableFonts: { inter: FALLBACK_FONT },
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

  // A newly chosen font must reach libass before the track that asks for it.
  useEffect(() => {
    const r = rendererRef.current
    if (!r || !readyRef.current) return
    let cancelled = false
    const missing = fontUrls.filter((u) => !loadedFonts.current.has(u))
    const ready = missing.length ? r.renderer.addFonts(missing) : Promise.resolve(true)
    ready
      .catch(() => false)
      .then(() => {
        if (cancelled || rendererRef.current !== r) return
        missing.forEach((u) => loadedFonts.current.add(u))
        r.renderer.setTrack(ass || emptyAss(width, height))
        if (videoUrl) {
          const video = videoRef.current
          if (video?.paused) r.resize(true).catch(() => {})
        } else {
          manual(r, timeRef.current, width, height)
        }
      })
    return () => {
      cancelled = true
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [ass, fontUrls])

  // Canvas mode has no video clock, so render the chosen time by hand.
  useEffect(() => {
    if (videoUrl || !rendererRef.current || !readyRef.current) return
    manual(rendererRef.current, time, width, height)
  }, [time, videoUrl, width, height])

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
