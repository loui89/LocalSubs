import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { api, LANGUAGES, type Quality, type Recent } from './api.ts'
import { Logo, IconUpload, IconFilm } from './icons.tsx'

export interface StartChoice {
  language: string
  quality: string
}

const spring = { type: 'spring', stiffness: 400, damping: 30 } as const

export default function StartScreen({ onOpen }: { onOpen: (id: string, choice: StartChoice | null) => void }) {
  const [qualities, setQualities] = useState<Quality[]>([])
  const [recents, setRecents] = useState<Recent[]>([])
  const [language, setLanguage] = useState('es')
  const [quality, setQuality] = useState('equilibrada')
  const [dragging, setDragging] = useState(false)
  const [upload, setUpload] = useState<{ name: string; fraction: number } | null>(null)
  const [error, setError] = useState<string | null>(null)
  const inputRef = useRef<HTMLInputElement>(null)
  const dragDepth = useRef(0)

  useEffect(() => {
    api
      .start()
      .then((data) => {
        setQualities(data.calidades)
        setRecents(data.recientes)
      })
      .catch(() => setError('No hay conexión con el servidor local de Rótulo. ¿Sigue abierta la Terminal?'))
  }, [])

  const selected = qualities.find((q) => q.key === quality)

  async function handleFile(file: File) {
    setError(null)
    if (!/\.(mp4|mov|m4v|mkv|avi)$/i.test(file.name)) {
      setError('Ese archivo no parece un video. Usa un MP4 o MOV.')
      return
    }
    const choice = { language, quality }
    try {
      const known = await api.find(file.name, file.size)
      if (known.id) {
        onOpen(known.id, choice)
        return
      }
      setUpload({ name: file.name, fraction: 0 })
      const { id } = await api.upload(file, (fraction) => setUpload({ name: file.name, fraction }))
      onOpen(id, choice)
    } catch (e) {
      setUpload(null)
      setError(e instanceof Error ? e.message : 'No se pudo abrir el video.')
    }
  }

  return (
    <div
      className="flex min-h-full flex-col"
      onDragEnter={(e) => {
        e.preventDefault()
        dragDepth.current += 1
        setDragging(true)
      }}
      onDragOver={(e) => e.preventDefault()}
      onDragLeave={() => {
        dragDepth.current = Math.max(0, dragDepth.current - 1)
        if (dragDepth.current === 0) setDragging(false)
      }}
      onDrop={(e) => {
        e.preventDefault()
        dragDepth.current = 0
        setDragging(false)
        const file = e.dataTransfer.files?.[0]
        if (file) handleFile(file)
      }}
    >
      <header className="flex items-center gap-3 border-b border-borde px-6 py-3">
        <Logo />
        <span className="text-[15px] font-bold">Rótulo</span>
        <span className="min-w-0 truncate text-texto-2">Subtítulos locales, sin nube y sin cuentas</span>
      </header>

      <main className="mx-auto flex w-full max-w-3xl flex-1 flex-col gap-6 px-4 py-10 sm:px-6">
        <motion.button
          type="button"
          onClick={() => inputRef.current?.click()}
          disabled={!!upload}
          animate={{ scale: dragging ? 1.01 : 1, borderColor: dragging ? '#FFD60A' : 'rgba(255,255,255,0.14)' }}
          transition={spring}
          className="flex min-h-[280px] w-full flex-col items-center justify-center gap-4 rounded-panel border-2 border-dashed bg-superficie px-6 text-center"
        >
          <AnimatePresence mode="wait" initial={false}>
            {upload ? (
              <motion.div key="up" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex w-full max-w-sm flex-col items-center gap-3">
                <span className="w-full truncate font-semibold" title={upload.name}>{upload.name}</span>
                <span className="h-1.5 w-full overflow-hidden rounded-full bg-white/10">
                  <span className="block h-full bg-acento transition-[width] duration-200" style={{ width: `${Math.round(upload.fraction * 100)}%` }} />
                </span>
                <span className="text-texto-2">Copiando el video a Rótulo… {Math.round(upload.fraction * 100)}%</span>
              </motion.div>
            ) : (
              <motion.div key="idle" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }} className="flex flex-col items-center gap-3">
                <span className="grid size-14 place-items-center rounded-2xl bg-elevada text-acento">
                  <IconUpload size={26} />
                </span>
                <span className="text-lg font-semibold">{dragging ? 'Suelta el video aquí' : 'Arrastra tu video aquí'}</span>
                <span className="text-texto-2">o haz clic para elegirlo · MP4 o MOV</span>
              </motion.div>
            )}
          </AnimatePresence>
        </motion.button>
        <input
          ref={inputRef}
          type="file"
          accept="video/mp4,video/quicktime,.mp4,.mov,.m4v,.mkv"
          className="hidden"
          onChange={(e) => {
            const file = e.target.files?.[0]
            if (file) handleFile(file)
            e.target.value = ''
          }}
        />

        {error && (
          <p role="alert" className="rounded-control border border-largo/40 bg-largo/10 px-4 py-3 text-largo">
            {error}
          </p>
        )}

        <section className="flex flex-col gap-4 rounded-panel border border-borde bg-superficie p-4">
          <div className="flex flex-wrap items-center gap-3">
            <label htmlFor="idioma" className="w-20 shrink-0 text-texto-2">Idioma</label>
            <select
              id="idioma"
              value={language}
              onChange={(e) => setLanguage(e.target.value)}
              className="h-9 min-w-0 rounded-control border border-borde bg-elevada px-3 text-texto"
            >
              {LANGUAGES.map((l) => (
                <option key={l.code} value={l.code}>{l.label}</option>
              ))}
            </select>
          </div>
          <div className="flex flex-wrap items-center gap-3">
            <span id="calidad" className="w-20 shrink-0 text-texto-2">Calidad</span>
            <div role="radiogroup" aria-labelledby="calidad" className="flex flex-wrap gap-1.5">
              {qualities.map((q) => (
                <button
                  key={q.key}
                  type="button"
                  role="radio"
                  aria-checked={q.key === quality}
                  onClick={() => setQuality(q.key)}
                  className={`h-9 rounded-full border px-4 font-semibold transition-colors ${
                    q.key === quality ? 'border-acento bg-acento text-fondo' : 'border-white/10 bg-elevada text-texto hover:bg-elevada-2'
                  }`}
                >
                  {q.label}
                </button>
              ))}
            </div>
          </div>
          {selected && (
            <p className="text-[12px] leading-relaxed text-texto-2">
              Usa el modelo Whisper <span className="text-texto">{selected.model}</span>.{' '}
              {selected.cached ? (
                'Ya está descargado en esta Mac.'
              ) : (
                <span className="text-corto">
                  La primera vez se descarga (~{formatSize(selected.size_mb)}) y queda guardado para las siguientes.
                </span>
              )}
            </p>
          )}
        </section>

        {recents.length > 0 && (
          <section className="flex flex-col gap-2">
            <h2 className="text-[12px] font-semibold uppercase tracking-wide text-texto-2">Recientes</h2>
            <ul className="flex flex-col gap-1.5">
              {recents.map((r) => (
                <li key={r.id}>
                  <button
                    type="button"
                    onClick={() => onOpen(r.id, null)}
                    disabled={!r.source_found}
                    title={r.source_found ? r.name : 'No encuentro el video original. Arrástralo de nuevo para abrirlo.'}
                    className="flex w-full items-center gap-3 rounded-control border border-borde bg-superficie px-3 py-2.5 text-left hover:bg-elevada disabled:opacity-50"
                  >
                    <IconFilm size={16} className="shrink-0 text-texto-2" />
                    <span className="min-w-0 flex-1 truncate">{r.name}</span>
                    <span className="shrink-0 text-[12px] text-texto-2">
                      {!r.source_found ? 'Video no encontrado' : r.transcribed ? 'Transcrito' : 'Sin transcribir'}
                    </span>
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </main>
    </div>
  )
}

export function formatSize(mb: number | null | undefined): string {
  if (!mb) return 'tamaño desconocido'
  return mb >= 1000 ? `${(mb / 1000).toFixed(1)} GB` : `${mb} MB`
}
