import { useEffect, useLayoutEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, charStatus, formatTime, LANGUAGES, type Cue, type Limits, type Quality, type Style } from './api.ts'
import type { TranscriptionState } from './useEditor.ts'
import { formatSize } from './StartScreen.tsx'

interface Props {
  tabs: React.ReactNode
  cues: Cue[]
  limits: Limits
  style: Style
  selectedId: string | null
  editingId: string | null
  editable: boolean
  transcribed: boolean
  transcription: TranscriptionState
  defaultLanguage: string
  defaultQuality: string
  modelLabel: string
  onSelect: (cue: Cue) => void
  onStartEdit: (id: string) => void
  onFinishEdit: (id: string, text: string | null) => void
  onTranscribe: (language: string, quality: string) => void
}

export default function TranscriptPanel(props: Props) {
  const { cues, limits, selectedId, editingId, transcription } = props
  const live = transcription.fase === 'preparando' || transcription.fase === 'transcribiendo'
  const [setupOpen, setSetupOpen] = useState(false)
  const showSetup = !live && (!props.transcribed || setupOpen)
  const listRef = useRef<HTMLDivElement>(null)

  // Keeps the selected row in view; while transcribing, the newest one.
  useEffect(() => {
    const list = listRef.current
    if (!list) return
    if (live) {
      list.scrollTop = list.scrollHeight
      return
    }
    if (!selectedId) return
    const row = list.querySelector<HTMLElement>(`[data-cue="${CSS.escape(selectedId)}"]`)
    row?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }, [selectedId, live, cues.length, transcription.liveWords])

  return (
    <aside id="panel-frases" role="tabpanel" aria-labelledby="tab-frases" className="flex min-h-0 min-w-0 flex-1 flex-col rounded-panel border border-borde bg-superficie">
      <div className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3.5">
        <div className="min-w-0 flex-1">{props.tabs}</div>
        <span className="shrink-0 whitespace-nowrap text-[11px] text-texto-2">{props.modelLabel}</span>
      </div>

      <div ref={listRef} className="scroll-thin flex min-h-[200px] flex-1 flex-col gap-1.5 overflow-y-auto p-2">
        {showSetup ? (
          <TranscribeSetup
            again={props.transcribed}
            defaultLanguage={props.defaultLanguage}
            defaultQuality={props.defaultQuality}
            error={transcription.fase === 'error' ? transcription.texto : null}
            onCancel={props.transcribed ? () => setSetupOpen(false) : undefined}
            onStart={(l, q) => {
              setSetupOpen(false)
              props.onTranscribe(l, q)
            }}
          />
        ) : (
          <>
            {cues.map((cue) => (
              <CueRow
                key={cue.id}
                cue={cue}
                limits={limits}
                selected={cue.id === selectedId}
                editing={cue.id === editingId}
                editable={props.editable}
                onSelect={() => props.onSelect(cue)}
                onStartEdit={() => props.onStartEdit(cue.id)}
                onFinishEdit={(text) => props.onFinishEdit(cue.id, text)}
              />
            ))}
            {live && (
              <div className="flex gap-3 rounded-control border border-dashed border-acento/35 px-3 py-2.5">
                <span className="shrink-0 pt-0.5 text-[12px] tabular-nums text-acento">
                  {formatTime(transcription.liveStart)}
                </span>
                <span className="min-w-0 flex-1 leading-[1.45] [overflow-wrap:anywhere]">
                  {transcription.fase === 'preparando' && (
                    <span className="text-texto-2">{transcription.texto}… </span>
                  )}
                  <AnimatePresence initial>
                    {transcription.liveWords.map((w, i) => (
                      <motion.span
                        key={w.key}
                        initial={{ opacity: 0, y: 4, filter: 'blur(2px)' }}
                        animate={{ opacity: 1, y: 0, filter: 'blur(0px)' }}
                        transition={{ delay: i * 0.07, duration: 0.34, ease: [0.2, 0.8, 0.2, 1] }}
                        className="mr-1 inline-block"
                      >
                        {w.text}
                      </motion.span>
                    ))}
                  </AnimatePresence>
                  <span className="caret inline-block h-3.5 w-0.5 bg-acento align-[-2px]" />
                </span>
              </div>
            )}
            {!live && props.transcribed && cues.length === 0 && (
              <p className="px-3 py-6 text-center text-texto-2">No se detectó habla en el audio.</p>
            )}
          </>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-x-3 gap-y-1 border-t border-white/[0.06] px-4 py-3 text-[12px] leading-snug text-texto-2">
        <span className="min-w-0 flex-1">
          {props.style === 'cine'
            ? `Modo Cine: frases completas, máx. ${limits.max_lines} líneas por subtítulo`
            : 'Modo Social: 1 a 3 palabras, la que suena se resalta'}
        </span>
        {props.transcribed && !live && !setupOpen && (
          <button type="button" onClick={() => setSetupOpen(true)} className="shrink-0 text-acento hover:underline">
            Volver a transcribir
          </button>
        )}
      </div>
    </aside>
  )
}

function CueRow({
  cue,
  limits,
  selected,
  editing,
  editable,
  onSelect,
  onStartEdit,
  onFinishEdit,
}: {
  cue: Cue
  limits: Limits
  selected: boolean
  editing: boolean
  editable: boolean
  onSelect: () => void
  onStartEdit: () => void
  onFinishEdit: (text: string | null) => void
}) {
  const status = charStatus(cue, limits)
  const n = cue.text.length
  const countTitle =
    status === 'largo'
      ? `${n} caracteres: pasa del máximo (${limits.max_chars}) o de las líneas permitidas`
      : status === 'corto'
        ? `${n} caracteres: debajo del mínimo (${limits.min_chars})`
        : `${n} caracteres`

  return (
    <motion.div
      data-cue={cue.id}
      layout="position"
      initial={{ opacity: 0, y: 4 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.25 }}
      className={`flex items-start gap-3 rounded-control border px-3 py-2.5 transition-colors ${
        selected ? 'border-acento bg-elevada' : 'border-white/[0.06] hover:bg-white/[0.03]'
      }`}
    >
      {editing ? (
        <>
          <span className="shrink-0 pt-1 text-[12px] tabular-nums text-texto-2">{formatTime(cue.start)}</span>
          <EditBox text={cue.text} limits={limits} onDone={onFinishEdit} />
        </>
      ) : (
        <>
          <button
            type="button"
            onClick={() => (selected && editable ? onStartEdit() : onSelect())}
            onDoubleClick={() => editable && onStartEdit()}
            title={editable ? (selected ? 'Clic para corregir el texto' : 'Clic para ir a esta frase; doble clic para corregir') : undefined}
            className="flex min-w-0 flex-1 gap-3 text-left"
          >
            <span className="shrink-0 pt-0.5 text-[12px] tabular-nums text-texto-2">{formatTime(cue.start)}</span>
            <span className="min-w-0 flex-1 leading-[1.45] [overflow-wrap:anywhere]">
              {cue.lines.map((line, i) => (
                <span key={i} className="block">
                  {line}
                </span>
              ))}
            </span>
          </button>
          <CharCount status={status} n={n} title={countTitle} />
        </>
      )}
    </motion.div>
  )
}

function CharCount({ status, n, title }: { status: string; n: number; title: string }) {
  return (
    <span
      title={title}
      className={`shrink-0 whitespace-nowrap pt-[3px] text-[11px] tabular-nums transition-colors ${
        status === 'largo' ? 'font-semibold text-largo' : status === 'corto' ? 'font-semibold text-corto' : 'text-texto-2'
      }`}
    >
      {n}
    </span>
  )
}

function EditBox({ text, limits, onDone }: { text: string; limits: Limits; onDone: (text: string | null) => void }) {
  const [value, setValue] = useState(text)
  const ref = useRef<HTMLTextAreaElement>(null)
  const done = useRef(false)

  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.focus()
    el.setSelectionRange(el.value.length, el.value.length)
  }, [])
  useLayoutEffect(() => {
    const el = ref.current
    if (!el) return
    el.style.height = 'auto'
    el.style.height = `${el.scrollHeight}px`
  }, [value])

  const finish = (result: string | null) => {
    if (done.current) return
    done.current = true
    onDone(result)
  }
  const n = value.trim().replace(/\s+/g, ' ').length
  const status = n > limits.max_chars ? 'largo' : n < limits.min_chars ? 'corto' : 'ok'

  return (
    <div className="flex min-w-0 flex-1 items-start gap-3">
      <textarea
        ref={ref}
        value={value}
        rows={1}
        aria-label="Texto del subtítulo"
        onChange={(e) => setValue(e.target.value.replace(/\n/g, ' '))}
        onKeyDown={(e) => {
          if (e.key === 'Enter') {
            e.preventDefault()
            finish(value)
          } else if (e.key === 'Escape') {
            e.preventDefault()
            finish(null)
          }
          e.stopPropagation()
        }}
        onBlur={() => finish(value)}
        className="min-w-0 flex-1 resize-none overflow-hidden rounded-md border border-acento/60 bg-fondo px-2 py-1 leading-[1.45] text-texto outline-none"
      />
      <CharCount status={status} n={n} title={`${n} caracteres`} />
    </div>
  )
}

function TranscribeSetup({
  again,
  defaultLanguage,
  defaultQuality,
  error,
  onStart,
  onCancel,
}: {
  again: boolean
  defaultLanguage: string
  defaultQuality: string
  error: string | null
  onStart: (language: string, quality: string) => void
  onCancel?: () => void
}) {
  const [qualities, setQualities] = useState<Quality[]>([])
  const [language, setLanguage] = useState(defaultLanguage)
  const [quality, setQuality] = useState(defaultQuality)
  useEffect(() => {
    api.start().then((d) => setQualities(d.calidades)).catch(() => {})
  }, [])
  const selected = qualities.find((q) => q.key === quality)

  return (
    <div className="flex flex-col gap-3 p-2">
      <p className="leading-relaxed text-texto-2">
        {again
          ? 'Se vuelve a transcribir todo el video. Las correcciones y ediciones que hiciste se reemplazan.'
          : 'Este video todavía no está transcrito. Elige idioma y calidad para empezar.'}
      </p>
      {error && <p role="alert" className="rounded-control border border-largo/40 bg-largo/10 px-3 py-2 text-largo">{error}</p>}
      <label className="flex flex-col gap-1.5">
        <span className="text-[12px] text-texto-2">Idioma</span>
        <select
          value={language}
          onChange={(e) => setLanguage(e.target.value)}
          className="h-9 rounded-control border border-borde bg-elevada px-3 text-texto"
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>{l.label}</option>
          ))}
        </select>
      </label>
      <div className="flex flex-col gap-1.5">
        <span className="text-[12px] text-texto-2">Calidad</span>
        <div role="radiogroup" aria-label="Calidad" className="flex flex-wrap gap-1.5">
          {qualities.map((q) => (
            <button
              key={q.key}
              type="button"
              role="radio"
              aria-checked={q.key === quality}
              onClick={() => setQuality(q.key)}
              className={`h-9 rounded-full border px-3.5 font-semibold transition-colors ${
                q.key === quality ? 'border-acento bg-acento text-fondo' : 'border-white/10 bg-elevada text-texto hover:bg-elevada-2'
              }`}
            >
              {q.label}
            </button>
          ))}
        </div>
        {selected && !selected.cached && (
          <p className="text-[12px] text-corto">
            La primera vez se descarga el modelo {selected.model} (~{formatSize(selected.size_mb)}).
          </p>
        )}
      </div>
      <div className="flex flex-wrap gap-2">
        <button
          type="button"
          onClick={() => onStart(language, quality)}
          className="h-10 rounded-control bg-acento px-4 font-semibold text-fondo"
        >
          {again ? 'Volver a transcribir' : 'Transcribir'}
        </button>
        {onCancel && (
          <button type="button" onClick={onCancel} className="h-10 rounded-control bg-elevada px-4 text-texto hover:bg-elevada-2">
            Cancelar
          </button>
        )}
      </div>
    </div>
  )
}
