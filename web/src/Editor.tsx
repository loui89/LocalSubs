import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, formatTime, LANGUAGES, type Limits, type StyleCatalog } from './api.ts'
import { useEditor } from './useEditor.ts'
import Preview, { type PreviewHandle } from './Preview.tsx'
import Timeline from './Timeline.tsx'
import TranscriptPanel from './TranscriptPanel.tsx'
import StylePanel from './StylePanel.tsx'
import type { StartChoice } from './StartScreen.tsx'
import {
  IconBack,
  IconCheck,
  IconDownload,
  IconFolder,
  IconMerge,
  IconMinus,
  IconPause,
  IconPlay,
  IconPlus,
  IconRedo,
  IconSplit,
  IconUndo,
  Logo,
} from './icons.tsx'

const spring = { type: 'spring', stiffness: 400, damping: 30 } as const

// Seek just past the fade-in so the selected subtitle shows at full opacity.
export function cueShowTime(cue: { start: number; end: number }) {
  return cue.start + Math.min(0.25, (cue.end - cue.start) / 2)
}
const isMac = navigator.platform.toLowerCase().includes('mac')
const MOD = isMac ? '⌘' : 'Ctrl+'

export default function Editor({
  projectId,
  startChoice,
  onClose,
}: {
  projectId: string
  startChoice: StartChoice | null
  onClose: () => void
}) {
  const ed = useEditor(projectId)
  const { project, limits, cues, style, look, selectedId, transcription } = ed
  const previewRef = useRef<PreviewHandle>(null)
  const [time, setTime] = useState(0)
  const [playing, setPlaying] = useState(false)
  const [editingId, setEditingId] = useState<string | null>(null)
  const [ass, setAss] = useState('')
  const [flashKey, setFlashKey] = useState(0)
  const [waveform, setWaveform] = useState<{ peaks: number[]; rate: number } | null>(null)
  const [tab, setTab] = useState<'frases' | 'estilo'>('frases')
  const [catalog, setCatalog] = useState<StyleCatalog | null>(null)

  useEffect(() => {
    api.styles().then(setCatalog).catch(() => ed.flash('No se pudieron cargar los estilos.'))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const fontUrls = useMemo(() => {
    const family = catalog?.fuentes.find((f) => f.name === look?.font)
    if (!family) return []
    return Array.from({ length: family.files }, (_, i) => api.fontUrl(family.name, i))
  }, [catalog, look?.font])

  const live = transcription.fase === 'preparando' || transcription.fase === 'transcribiendo'
  const editable = !!project?.transcribed && !live
  const duration = project?.video?.duration || 1

  // A video dropped on the start screen transcribes with the options chosen there.
  const autoStarted = useRef(false)
  useEffect(() => {
    if (!project || autoStarted.current) return
    autoStarted.current = true
    if (!project.transcribed && !project.transcribing && startChoice && project.source_found) {
      ed.startTranscription(startChoice.language, startChoice.quality)
    }
  }, [project, startChoice, ed])

  useEffect(() => {
    if (!playing) return
    let raf = 0
    const loop = () => {
      const v = previewRef.current?.video
      if (v) setTime(v.currentTime)
      raf = requestAnimationFrame(loop)
    }
    raf = requestAnimationFrame(loop)
    return () => cancelAnimationFrame(raf)
  }, [playing])

  const seek = useCallback((t: number) => {
    const clamped = Math.max(0, Math.min(t, duration))
    setTime(clamped)
    const v = previewRef.current?.video
    if (v && Number.isFinite(clamped)) v.currentTime = clamped
  }, [duration])

  const togglePlay = useCallback(() => {
    const v = previewRef.current?.video
    if (!v) return
    if (v.paused) v.play().catch(() => {})
    else v.pause()
  }, [])

  const lastCueCount = useRef(0)
  useEffect(() => {
    if (!live) {
      lastCueCount.current = cues.length
      return
    }
    if (cues.length > lastCueCount.current && cues.length > 0) {
      const last = cues[cues.length - 1]
      seek(Math.min(last.start + 0.4, (last.start + last.end) / 2))
      setFlashKey((k) => k + 1)
    }
    lastCueCount.current = cues.length
  }, [cues, live, seek])

  // Slider drags send many requests; only the newest answer may reach the preview.
  const assSeq = useRef(0)
  useEffect(() => {
    if (!limits || !look) return
    const id = window.setTimeout(() => {
      const seq = ++assSeq.current
      api
        .ass(projectId, { style, limits, cues, look })
        .then((text) => seq === assSeq.current && setAss(text))
        .catch(() => {})
    }, 40)
    return () => window.clearTimeout(id)
  }, [projectId, style, limits, cues, look])

  useEffect(() => {
    if (!ed.media.onda) return
    fetch(api.waveformUrl(projectId))
      .then((r) => (r.ok ? r.json() : null))
      .then((d) => d && setWaveform({ peaks: d.peaks, rate: d.buckets_per_second }))
      .catch(() => {})
  }, [projectId, ed.media.onda])

  const selectedCue = cues.find((c) => c.id === selectedId) ?? null
  const cueAtTime = cues.find((c) => time >= c.start && time < c.end) ?? null

  // Style changes are only visible over a subtitle, so jump to one if none is on screen.
  const openTab = useCallback(
    (next: 'frases' | 'estilo') => {
      setTab(next)
      if (next !== 'estilo' || !cues.length) return
      const fading = cueAtTime && (time < cueAtTime.start + 0.2 || time > cueAtTime.end - 0.2)
      if (cueAtTime && !fading) return
      const target = cueAtTime ?? selectedCue ?? cues.find((c) => c.start >= time) ?? cues[0]
      seek(cueShowTime(target))
    },
    [cueAtTime, cues, selectedCue, time, seek],
  )
  const target = selectedCue ?? cueAtTime

  const doSplit = useCallback(() => {
    if (!editable || !target) return
    const at = time > target.start && time < target.end ? time : null
    ed.split(target.id, at)
  }, [editable, target, time, ed])

  const doMerge = useCallback(() => {
    if (!editable || !target) return
    ed.mergeWithNext(target.id)
  }, [editable, target, ed])

  const selectCue = useCallback(
    (id: string, jump = true) => {
      ed.setSelectedId(id)
      const cue = cues.find((c) => c.id === id)
      if (cue && jump) seek(cueShowTime(cue))
    },
    [ed, cues, seek],
  )

  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const el = e.target as HTMLElement
      if (el.closest('input, textarea, select, [contenteditable="true"]')) return
      const mod = e.metaKey || e.ctrlKey
      const key = e.key.toLowerCase()
      if (mod && key === 'z') {
        e.preventDefault()
        if (!editable) return
        if (e.shiftKey) ed.redo()
        else ed.undo()
        return
      }
      if (mod && key === 'y') {
        e.preventDefault()
        if (editable) ed.redo()
        return
      }
      if (mod || e.altKey) return
      if (e.key === ' ' && !el.closest('button')) {
        e.preventDefault()
        togglePlay()
      } else if (key === 'd') {
        e.preventDefault()
        doSplit()
      } else if (key === 'u') {
        e.preventDefault()
        doMerge()
      } else if (e.key === 'Enter' && selectedId && editable && !el.closest('button')) {
        e.preventDefault()
        setEditingId(selectedId)
      } else if (e.key === 'ArrowDown' || e.key === 'ArrowUp') {
        if (!cues.length) return
        e.preventDefault()
        const idx = selectedId ? cues.findIndex((c) => c.id === selectedId) : -1
        const next = e.key === 'ArrowDown' ? Math.min(cues.length - 1, idx + 1) : Math.max(0, idx - 1)
        selectCue(cues[next].id)
      } else if (e.key === 'Escape') {
        ed.setSelectedId(null)
      }
    }
    window.addEventListener('keydown', onKey)
    return () => window.removeEventListener('keydown', onKey)
  }, [ed, editable, togglePlay, doSplit, doMerge, selectedId, cues, selectCue])

  if (ed.loadError) {
    return (
      <div className="flex min-h-full flex-col items-center justify-center gap-4 p-6 text-center">
        <p className="text-largo">{ed.loadError}</p>
        <button type="button" onClick={onClose} className="h-10 rounded-control bg-elevada px-4 hover:bg-elevada-2">
          Volver al inicio
        </button>
      </div>
    )
  }

  if (!project || !limits) {
    return <div className="flex min-h-full items-center justify-center text-texto-2">Abriendo el proyecto…</div>
  }

  const languageLabel = LANGUAGES.find((l) => l.code === project.language)?.label.toLowerCase() ?? project.language
  const videoUrl = ed.media.video ? `${api.videoUrl(projectId)}?v=${ed.media.version}` : null

  return (
    <div className="flex min-h-full flex-col">
      <Header
        name={project.name}
        onBack={onClose}
        transcription={transcription}
        saveState={ed.saveState}
        exportState={ed.exportState}
        canExport={editable && cues.length > 0}
        onExport={ed.startExport}
        onOpenFolder={() => api.openFolder(projectId)}
        onResetExport={ed.resetExport}
      />

      {!project.source_found && (
        <p role="alert" className="mx-6 mt-4 rounded-control border border-corto/40 bg-corto/10 px-4 py-3 text-corto">
          No encuentro el video original de este proyecto. Puedes revisar los subtítulos, pero para la vista previa y
          exportar vuelve a arrastrar el video en la pantalla de inicio.
        </p>
      )}

      <main className="flex flex-1 flex-col gap-4 px-4 pb-6 pt-5 sm:px-6">
        <div className="flex flex-wrap items-stretch gap-4">
          <section className="flex min-w-0 flex-[999_1_560px] flex-col gap-2.5">
            <Preview
              ref={previewRef}
              videoUrl={videoUrl}
              info={project.video}
              ass={ass}
              fontUrls={fontUrls}
              time={time}
              flashKey={flashKey}
              onTime={(t) => !playing && setTime(t)}
              onPlayingChange={setPlaying}
            />
            <div className="flex min-w-0 items-center gap-3">
              <button
                type="button"
                aria-label={playing ? 'Pausar' : 'Reproducir'}
                title="Reproducir o pausar (barra espaciadora)"
                onClick={togglePlay}
                disabled={!videoUrl}
                className="grid size-9 shrink-0 place-items-center rounded-control bg-elevada text-texto hover:bg-elevada-2 disabled:opacity-40"
              >
                {playing ? <IconPause size={14} /> : <IconPlay size={14} />}
              </button>
              <span className="whitespace-nowrap tabular-nums">
                {formatTime(time)} <span className="text-texto-2">/ {formatTime(duration)}</span>
              </span>
              <span className="flex-1" />
              <span className="min-w-0 truncate text-texto-2">La vista previa es idéntica al video exportado</span>
            </div>
          </section>

          <div className="flex min-w-0 flex-[1_1_340px] flex-col" style={{ maxHeight: 'calc(62vh + 48px)' }}>
            {tab === 'estilo' && look ? (
              <StylePanel
                tabs={<PanelTabs tab={tab} onChange={openTab} />}
                catalog={catalog}
                look={look}
                style={style}
                presetId={ed.presetId}
                shortSide={Math.min(project.video?.width || 1920, project.video?.height || 1080)}
                disabled={live || ed.busy}
                onChange={ed.changeLook}
                onApplyPreset={ed.applyPreset}
                onPresetSaved={(preset) => {
                  ed.setPresetId(preset.id)
                  ed.changeLook(preset.look)
                }}
                onCatalogChange={setCatalog}
                onError={ed.flash}
              />
            ) : (
            <TranscriptPanel
              tabs={<PanelTabs tab={tab} onChange={openTab} />}
              cues={cues}
              limits={limits}
              style={style}
              selectedId={selectedId}
              editingId={editingId}
              editable={editable}
              transcribed={project.transcribed}
              transcription={transcription}
              defaultLanguage={startChoice?.language ?? project.language}
              defaultQuality={startChoice?.quality ?? project.quality}
              modelLabel={project.transcribed && project.model ? `Whisper ${project.model} · ${languageLabel}` : `Whisper · ${languageLabel}`}
              onSelect={(cue) => selectCue(cue.id)}
              onStartEdit={(id) => {
                selectCue(id, false)
                setEditingId(id)
              }}
              onFinishEdit={(id, text) => {
                setEditingId(null)
                if (text !== null) ed.editText(id, text)
              }}
              onTranscribe={ed.startTranscription}
            />
            )}
          </div>
        </div>

        <section className="flex flex-col gap-3 rounded-panel border border-borde bg-superficie px-4 pb-4 pt-3">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex flex-wrap gap-1.5">
              <ToolButton icon={<IconSplit size={15} />} label="Dividir" hint="D" onClick={doSplit} disabled={!editable || !target || target.words.length < 2} />
              <ToolButton icon={<IconMerge size={15} />} label="Unir con la siguiente" hint="U" onClick={doMerge} disabled={!editable || !target} />
              <ToolButton icon={<IconUndo size={15} />} label="Deshacer" hint={`${MOD}Z`} onClick={ed.undo} disabled={!editable || !ed.canUndo} />
              <ToolButton icon={<IconRedo size={15} />} label="Rehacer" hint={`⇧${MOD}Z`} onClick={ed.redo} disabled={!editable || !ed.canRedo} />
            </div>
            <button
              type="button"
              onClick={() => openTab('estilo')}
              aria-controls="panel-estilo"
              className="flex h-9 min-w-0 items-center gap-2 whitespace-nowrap rounded-control bg-elevada px-3 hover:bg-elevada-2"
            >
              <span className="text-texto-2">Estilo</span>
              <span className="min-w-0 truncate font-semibold">
                {catalog?.presets.find((p) => p.id === ed.presetId)?.name ?? (style === 'cine' ? 'Cine' : 'Social')}
              </span>
            </button>
          </div>

          <LimitsBar limits={limits} disabled={!editable || ed.busy} onChange={ed.changeLimits} />

          <Timeline
            duration={duration}
            cues={cues}
            limits={limits}
            selectedId={selectedId}
            time={time}
            playing={playing}
            editable={editable}
            thumbs={ed.media.miniaturas}
            thumbUrl={(name) => api.thumbUrl(projectId, name)}
            waveform={waveform?.peaks ?? null}
            waveformRate={waveform?.rate ?? 25}
            onSeek={seek}
            onSelect={(id) => ed.setSelectedId(id)}
            onEdit={(id) => editable && setEditingId(id)}
            onDragStart={ed.beginDrag}
            onDrag={ed.dragUpdate}
            onDragEnd={ed.endDrag}
          />
        </section>
      </main>

      <AnimatePresence>
        {ed.notice && (
          <motion.div
            role="status"
            initial={{ opacity: 0, y: 12 }}
            animate={{ opacity: 1, y: 0 }}
            exit={{ opacity: 0, y: 12 }}
            transition={spring}
            className="fixed bottom-5 left-1/2 z-50 flex max-w-[min(560px,calc(100vw-32px))] -translate-x-1/2 items-center gap-3 rounded-control border border-borde bg-elevada px-4 py-3 shadow-2xl"
          >
            <span className="min-w-0 flex-1">{ed.notice}</span>
            <button type="button" onClick={ed.dismissNotice} className="shrink-0 text-texto-2 hover:text-texto">
              Cerrar
            </button>
          </motion.div>
        )}
      </AnimatePresence>
    </div>
  )
}

function Header(props: {
  name: string
  onBack: () => void
  transcription: ReturnType<typeof useEditor>['transcription']
  saveState: ReturnType<typeof useEditor>['saveState']
  exportState: ReturnType<typeof useEditor>['exportState']
  canExport: boolean
  onExport: () => void
  onOpenFolder: () => void
  onResetExport: () => void
}) {
  const { transcription: t, exportState: x } = props
  const live = t.fase === 'preparando' || t.fase === 'transcribiendo'
  const pct = Math.round(t.progreso * 100)
  const status = live
    ? t.fase === 'preparando'
      ? t.texto
      : `Transcribiendo ${pct}%`
    : t.fase === 'error'
      ? 'Error al transcribir'
      : t.fase === 'listo'
        ? saveLabel(props.saveState)
        : 'Sin transcribir'

  return (
    <header className="flex items-center gap-3 border-b border-borde px-4 py-3 sm:gap-4 sm:px-6">
      <button
        type="button"
        onClick={props.onBack}
        aria-label="Volver al inicio"
        className="grid size-8 shrink-0 place-items-center rounded-control text-texto-2 hover:bg-elevada hover:text-texto"
      >
        <IconBack size={16} />
      </button>
      <div className="flex shrink-0 items-center gap-2.5">
        <Logo />
        <span className="hidden text-[15px] font-bold sm:inline">LocalSubs</span>
      </div>
      <span className="h-5 w-px shrink-0 bg-white/10" />
      <h1 title={props.name} className="min-w-0 flex-1 truncate text-texto-2">
        {props.name}
      </h1>
      <div className="hidden shrink-0 items-center gap-2.5 rounded-full border border-borde bg-superficie px-3 py-[7px] md:flex">
        {live && <span className="pulse-dot size-2 rounded-full bg-acento" />}
        <span className="whitespace-nowrap tabular-nums">{status}</span>
        {live && (
          <span className="h-1 w-[72px] overflow-hidden rounded-sm bg-white/10">
            <span className="block h-full bg-acento transition-[width] duration-300" style={{ width: `${pct}%` }} />
          </span>
        )}
      </div>
      <div className="flex shrink-0 items-center gap-2">
        <AnimatePresence mode="wait" initial={false}>
          {x.fase === 'exportando' ? (
            <motion.button
              key="run"
              type="button"
              disabled
              initial={{ opacity: 0, scale: 0.97 }}
              animate={{ opacity: 1, scale: 1 }}
              exit={{ opacity: 0 }}
              transition={spring}
              className="relative h-10 min-w-[168px] overflow-hidden whitespace-nowrap rounded-control border border-acento/40 bg-elevada px-[18px] font-semibold text-texto"
            >
              <span className="absolute inset-y-0 left-0 bg-acento/30 transition-[width] duration-300" style={{ width: `${Math.round(x.progreso * 100)}%` }} />
              <span className="relative tabular-nums">Exportando {Math.round(x.progreso * 100)}%</span>
            </motion.button>
          ) : x.fase === 'listo' ? (
            <motion.div key="done" className="flex items-center gap-2" initial={{ opacity: 0, scale: 0.97 }} animate={{ opacity: 1, scale: [0.97, 1.02, 1] }} exit={{ opacity: 0 }} transition={{ duration: 0.34 }}>
              <button
                type="button"
                onClick={props.onOpenFolder}
                className="flex h-10 items-center gap-2 whitespace-nowrap rounded-control bg-elevada px-3.5 text-texto hover:bg-elevada-2"
              >
                <IconFolder size={16} />
                <span className="hidden sm:inline">Abrir carpeta</span>
              </button>
              <button
                type="button"
                onClick={() => {
                  props.onResetExport()
                  props.onExport()
                }}
                title="Exportar otra vez con los cambios actuales"
                className="flex h-10 items-center gap-2 whitespace-nowrap rounded-control border border-acento bg-elevada px-[18px] font-semibold text-texto"
              >
                <IconCheck size={16} className="text-acento" />
                Exportado
              </button>
            </motion.div>
          ) : (
            <motion.button
              key="idle"
              type="button"
              onClick={props.onExport}
              disabled={!props.canExport}
              initial={{ opacity: 0 }}
              animate={{ opacity: 1 }}
              exit={{ opacity: 0 }}
              title="Genera el MP4 con subtítulos y los archivos .srt, .vtt y .ass"
              className="flex h-10 items-center gap-2 whitespace-nowrap rounded-control bg-acento px-[18px] font-semibold text-fondo disabled:opacity-40"
            >
              <IconDownload size={16} />
              Exportar
            </motion.button>
          )}
        </AnimatePresence>
      </div>
    </header>
  )
}

function saveLabel(s: string) {
  switch (s) {
    case 'pending':
    case 'saving':
      return 'Guardando…'
    case 'saved':
      return 'Cambios guardados'
    case 'error':
      return 'No se pudo guardar'
    default:
      return 'Transcripción completa'
  }
}

function ToolButton({
  icon,
  label,
  hint,
  onClick,
  disabled,
}: {
  icon: React.ReactNode
  label: string
  hint: string
  onClick: () => void
  disabled?: boolean
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      title={`${label} (${hint})`}
      className="flex h-9 items-center gap-2 whitespace-nowrap rounded-control bg-elevada px-3 text-texto hover:bg-elevada-2 disabled:opacity-40 disabled:hover:bg-elevada"
    >
      {icon}
      {label}
    </button>
  )
}

function LimitsBar({ limits, disabled, onChange }: { limits: Limits; disabled: boolean; onChange: (p: Partial<Limits>) => void }) {
  const cap = limits.max_lines * limits.line_chars
  const items: { key: keyof Limits; label: string; min: number; max: number }[] = [
    { key: 'min_chars', label: 'Mínimo por subtítulo', min: 1, max: limits.max_chars },
    { key: 'max_chars', label: 'Máximo por subtítulo', min: Math.max(limits.min_chars, 4), max: cap },
    { key: 'line_chars', label: 'Máximo por línea', min: 8, max: 80 },
  ]
  return (
    <div className="flex flex-wrap items-center gap-2 border-t border-white/[0.06] pt-3">
      <span className="mr-1 whitespace-nowrap text-texto-2">Caracteres</span>
      {items.map((it) => {
        const value = limits[it.key]
        return (
          <div key={it.key} className="flex min-w-0 items-center gap-1.5 rounded-full border border-borde bg-elevada py-1 pl-3 pr-1">
            <span className="whitespace-nowrap text-[#C7C7CC]">{it.label}</span>
            <button
              type="button"
              aria-label={`Bajar ${it.label.toLowerCase()}`}
              disabled={disabled || value <= it.min}
              onClick={() => onChange({ [it.key]: value - 1 })}
              className="grid size-7 shrink-0 place-items-center rounded-full bg-elevada-2 text-texto hover:bg-[#34343b] disabled:opacity-40"
            >
              <IconMinus size={12} />
            </button>
            <span className="min-w-[26px] text-center font-semibold tabular-nums">{value}</span>
            <button
              type="button"
              aria-label={`Subir ${it.label.toLowerCase()}`}
              disabled={disabled || value >= it.max}
              onClick={() => onChange({ [it.key]: value + 1 })}
              className="grid size-7 shrink-0 place-items-center rounded-full bg-elevada-2 text-texto hover:bg-[#34343b] disabled:opacity-40"
            >
              <IconPlus size={12} />
            </button>
          </div>
        )
      })}
      <span className="flex-1" />
      <span className="whitespace-nowrap text-[12px] text-texto-2">
        Fuera de rango: <span className="text-corto">corto</span> · <span className="text-largo">largo</span>
      </span>
    </div>
  )
}

function PanelTabs({ tab, onChange }: { tab: 'frases' | 'estilo'; onChange: (t: 'frases' | 'estilo') => void }) {
  const items = [
    ['frases', 'Transcripción'],
    ['estilo', 'Estilo'],
  ] as const
  return (
    <div
      role="tablist"
      aria-label="Panel lateral"
      className="flex gap-1"
      onKeyDown={(e) => {
        if (e.key !== 'ArrowRight' && e.key !== 'ArrowLeft') return
        const next = tab === 'frases' ? 'estilo' : 'frases'
        onChange(next)
        window.requestAnimationFrame(() => document.getElementById(`tab-${next}`)?.focus())
      }}
    >
      {items.map(([id, label]) => (
        <button
          key={id}
          id={`tab-${id}`}
          type="button"
          role="tab"
          aria-selected={tab === id}
          aria-controls={`panel-${id}`}
          tabIndex={tab === id ? 0 : -1}
          onClick={() => onChange(id)}
          className={`h-8 whitespace-nowrap rounded-[8px] px-2.5 text-[14px] font-semibold ${
            tab === id ? 'bg-elevada-2 text-texto' : 'text-texto-2 hover:bg-elevada hover:text-texto'
          }`}
        >
          {label}
        </button>
      ))}
    </div>
  )
}
