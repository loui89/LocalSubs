import React, { useCallback, useEffect, useRef, useState } from 'react'
import { api, type Cue, type Limits, type Look, type ProjectData, type ServerEvent, type Style, type StylePreset } from './api.ts'

interface Snapshot {
  cues: Cue[]
  limits: Limits
}

export interface TranscriptionState {
  fase: 'inactiva' | 'preparando' | 'transcribiendo' | 'listo' | 'error'
  texto: string
  progreso: number
  frases: number
  liveWords: { key: string; text: string }[]
  liveStart: number
}

export interface ExportState {
  fase: 'inactiva' | 'exportando' | 'listo' | 'error'
  progreso: number
  texto?: string
  archivos?: string[]
}

export type SaveState = 'idle' | 'pending' | 'saving' | 'saved' | 'error'

const HISTORY_LIMIT = 200

export function useEditor(projectId: string) {
  const [project, setProject] = useState<ProjectData | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [style, setStyleState] = useState<Style>('cine')
  const [limits, setLimits] = useState<Limits | null>(null)
  const [look, setLookState] = useState<Look | null>(null)
  const [presetId, setPresetId] = useState('cine')
  const [cues, setCues] = useState<Cue[]>([])
  const [selectedId, setSelectedId] = useState<string | null>(null)
  // History lives in refs, not state, so undo and redo never see a stale render.
  const past = useRef<Snapshot[]>([])
  const future = useRef<Snapshot[]>([])
  const [, setHistoryVersion] = useState(0)
  const bumpHistory = () => setHistoryVersion((v) => v + 1)
  const clearHistory = () => {
    past.current = []
    future.current = []
    bumpHistory()
  }
  const [saveState, setSaveState] = useState<SaveState>('idle')
  const [notice, setNotice] = useState<string | null>(null)
  const [media, setMedia] = useState({ video: false, onda: false, miniaturas: [] as string[], version: 0 })
  const [transcription, setTranscription] = useState<TranscriptionState>({
    fase: 'inactiva',
    texto: '',
    progreso: 0,
    frases: 0,
    liveWords: [],
    liveStart: 0,
  })
  const [exportState, setExportState] = useState<ExportState>({ fase: 'inactiva', progreso: 0 })
  const [busy, setBusy] = useState(false)

  // Latest values for async callbacks and autosave.
  const latest = useRef({ style, limits, cues, look, presetId })
  latest.current = { style, limits, cues, look, presetId }
  const lookTimer = useRef<number | null>(null)
  const transcribingRef = useRef(false)
  const saveTimer = useRef<number | null>(null)
  const dirty = useRef(false)
  const dragStart = useRef<Snapshot | null>(null)

  const flash = useCallback((message: string) => {
    setNotice(message)
    window.setTimeout(() => setNotice((m) => (m === message ? null : m)), 4200)
  }, [])

  const applyProject = useCallback((data: ProjectData) => {
    setProject(data)
    setStyleState(data.style)
    setLimits(data.limits)
    setLookState(data.look)
    setPresetId(data.preset_id)
    setCues(data.cues)
    setMedia((m) => ({ ...m, video: data.media.video, onda: data.media.onda, miniaturas: data.media.miniaturas }))
    transcribingRef.current = data.transcribing
    if (data.transcribing) {
      setTranscription((t) => ({ ...t, fase: 'preparando', texto: 'Transcribiendo' }))
    } else if (data.transcribed) {
      setTranscription((t) => ({ ...t, fase: 'listo', texto: 'Transcripción completa', progreso: 1 }))
    }
    data.warnings?.forEach(flash)
  }, [flash])

  const reload = useCallback(async () => {
    try {
      applyProject(await api.project(projectId))
    } catch (e) {
      setLoadError(e instanceof Error ? e.message : 'No se pudo abrir el proyecto.')
    }
  }, [projectId, applyProject])

  useEffect(() => {
    reload()
  }, [reload])

  useEffect(() => {
    const source = new EventSource(api.eventsUrl(projectId))
    source.onmessage = (msg) => {
      const event = JSON.parse(msg.data) as ServerEvent
      if (event.type === 'transcripcion') {
        if (event.fase === 'preparando' || event.fase === 'transcribiendo') {
          transcribingRef.current = true
          setTranscription((t) => {
            const isNewPhrase = event.fase === 'transcribiendo' && (event.frases ?? 0) !== t.frases
            return {
              fase: event.fase,
              texto: event.texto,
              progreso: event.progreso,
              frases: event.frases ?? t.frases,
              liveWords: isNewPhrase
                ? (event.palabras ?? []).map((w, i) => ({ key: `${event.frases}-${i}`, text: w.text }))
                : t.liveWords,
              liveStart: isNewPhrase ? event.palabras?.[0]?.start ?? t.liveStart : t.liveStart,
            }
          })
          if (event.cues && event.style === latest.current.style) setCues(event.cues)
        } else if (event.fase === 'listo') {
          // On reload the server replays its last event; it must not overwrite edits.
          if (transcribingRef.current) {
            transcribingRef.current = false
            if (event.cues) setCues(event.cues)
            if (event.limits) setLimits(event.limits)
            clearHistory()
            setProject((p) => (p ? { ...p, transcribed: true, transcribing: false, model: event.model ?? p.model } : p))
          }
          setTranscription((t) => ({ ...t, fase: 'listo', texto: event.texto, progreso: 1, liveWords: [] }))
        } else if (event.fase === 'error') {
          transcribingRef.current = false
          setTranscription((t) => ({ ...t, fase: 'error', texto: event.texto, progreso: 0 }))
        }
      } else if (event.type === 'medios') {
        setMedia((m) => {
          const changed = event.video !== m.video || event.onda !== m.onda
          return {
            video: event.video,
            onda: event.onda,
            miniaturas: event.lista_miniaturas?.length ? event.lista_miniaturas : m.miniaturas,
            version: changed ? m.version + 1 : m.version,
          }
        })
        if (event.texto && event.texto.startsWith('No se pudo')) flash(event.texto)
      } else if (event.type === 'exportacion') {
        setExportState({ fase: event.fase, progreso: event.progreso, texto: event.texto, archivos: event.archivos })
        if (event.fase === 'error' && event.texto) flash(event.texto)
      }
    }
    return () => source.close()
  }, [projectId, flash])

  const scheduleSave = useCallback(() => {
    dirty.current = true
    setSaveState('pending')
    if (saveTimer.current) window.clearTimeout(saveTimer.current)
    saveTimer.current = window.setTimeout(() => {
      saveNow()
    }, 700)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [])

  const saveNow = useCallback(async () => {
    if (saveTimer.current) {
      window.clearTimeout(saveTimer.current)
      saveTimer.current = null
    }
    const { style: s, limits: l, cues: c } = latest.current
    if (!dirty.current || !l) return
    dirty.current = false
    setSaveState('saving')
    try {
      await api.save(projectId, { style: s, limits: l, cues: c })
      setSaveState(dirty.current ? 'pending' : 'saved')
    } catch (e) {
      dirty.current = true
      setSaveState('error')
      flash(e instanceof Error ? e.message : 'No se pudo guardar.')
    }
  }, [projectId, flash])

  const saveLookNow = useCallback(async () => {
    if (lookTimer.current === null) return
    window.clearTimeout(lookTimer.current)
    lookTimer.current = null
    const { look: lk, presetId: pid } = latest.current
    if (!lk) return
    try {
      await api.saveLook(projectId, { preset_id: pid, look: lk })
    } catch (e) {
      flash(e instanceof Error ? e.message : 'No se pudo guardar el estilo.')
    }
  }, [projectId, flash])

  // Sliders fire many times a second; the look is saved once they settle.
  const changeLook = useCallback(
    (patch: Partial<Look>) => {
      const current = latest.current.look
      if (!current) return
      const next = { ...current, ...patch }
      latest.current = { ...latest.current, look: next }
      setLookState(next)
      if (lookTimer.current !== null) window.clearTimeout(lookTimer.current)
      lookTimer.current = window.setTimeout(() => {
        lookTimer.current = 0
        saveLookNow()
      }, 400)
    },
    [saveLookNow],
  )

  useEffect(() => {
    const onUnload = () => {
      if (lookTimer.current !== null && latest.current.look) {
        fetch(`/api/proyectos/${encodeURIComponent(projectId)}/apariencia`, {
          method: 'PUT',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ preset_id: latest.current.presetId, look: latest.current.look }),
          keepalive: true,
        })
      }
      if (!dirty.current) return
      const { style: s, limits: l, cues: c } = latest.current
      const body = JSON.stringify({ style: s, limits: l, cues: c })
      fetch(`/api/proyectos/${encodeURIComponent(projectId)}/edicion`, {
        method: 'PUT',
        headers: { 'Content-Type': 'application/json' },
        body,
        keepalive: body.length < 60000,
      })
    }
    window.addEventListener('beforeunload', onUnload)
    return () => window.removeEventListener('beforeunload', onUnload)
  }, [projectId])

  const commit = useCallback(
    (nextCues: Cue[], nextLimits?: Limits, before?: Snapshot) => {
      const { cues: c, limits: l } = latest.current
      if (!l) return
      past.current = [...past.current.slice(-HISTORY_LIMIT + 1), before ?? { cues: c, limits: l }]
      future.current = []
      bumpHistory()
      setCues(nextCues)
      if (nextLimits) setLimits(nextLimits)
      latest.current = { ...latest.current, cues: nextCues, limits: nextLimits ?? l }
      scheduleSave()
    },
    [scheduleSave],
  )

  const restore = useCallback(
    (from: React.MutableRefObject<Snapshot[]>, to: React.MutableRefObject<Snapshot[]>) => {
      const { cues: c, limits: l } = latest.current
      const snap = from.current[from.current.length - 1]
      if (!snap || !l) return
      from.current = from.current.slice(0, -1)
      to.current = [...to.current, { cues: c, limits: l }]
      bumpHistory()
      setCues(snap.cues)
      setLimits(snap.limits)
      latest.current = { ...latest.current, cues: snap.cues, limits: snap.limits }
      scheduleSave()
    },
    [scheduleSave],
  )
  const undo = useCallback(() => restore(past, future), [restore])
  const redo = useCallback(() => restore(future, past), [restore])

  const run = useCallback(
    async <T,>(fn: () => Promise<T>): Promise<T | undefined> => {
      setBusy(true)
      try {
        return await fn()
      } catch (e) {
        flash(e instanceof Error ? e.message : 'Algo salió mal.')
        return undefined
      } finally {
        setBusy(false)
      }
    },
    [flash],
  )

  const editText = useCallback(
    async (cueId: string, text: string) => {
      const { cues: c, limits: l, style: s } = latest.current
      const cue = c.find((x) => x.id === cueId)
      if (!cue || !l || text.trim() === cue.text) return
      const updated = await run(() => api.editText(projectId, { style: s, limits: l, cue, text }))
      if (updated) commit(latest.current.cues.map((x) => (x.id === cueId ? updated : x)))
    },
    [projectId, run, commit],
  )

  const split = useCallback(
    async (cueId: string, at: number | null) => {
      const { cues: c, limits: l, style: s } = latest.current
      const cue = c.find((x) => x.id === cueId)
      if (!cue || !l) return
      const parts = await run(() => api.split(projectId, { style: s, limits: l, cue, at }))
      if (!parts) return
      const idx = latest.current.cues.findIndex((x) => x.id === cueId)
      const next = [...latest.current.cues]
      next.splice(idx, 1, parts[0], parts[1])
      commit(next)
      setSelectedId(parts[1].id)
    },
    [projectId, run, commit],
  )

  const mergeWithNext = useCallback(
    async (cueId: string) => {
      const { cues: c, limits: l, style: s } = latest.current
      const idx = c.findIndex((x) => x.id === cueId)
      if (idx < 0 || !l) return
      if (idx >= c.length - 1) {
        flash('Es el último subtítulo: no hay uno siguiente para unir.')
        return
      }
      const merged = await run(() => api.merge(projectId, { style: s, limits: l, a: c[idx], b: c[idx + 1] }))
      if (!merged) return
      const now = latest.current.cues
      const i = now.findIndex((x) => x.id === cueId)
      const next = [...now]
      next.splice(i, 2, merged)
      commit(next)
      setSelectedId(merged.id)
    },
    [projectId, run, commit, flash],
  )

  // Timeline drags update live and add one history entry on release.
  const beginDrag = useCallback(() => {
    const { cues: c, limits: l } = latest.current
    if (l) dragStart.current = { cues: c, limits: l }
  }, [])
  const dragUpdate = useCallback((next: Cue[]) => {
    latest.current = { ...latest.current, cues: next }
    setCues(next)
  }, [])
  const endDrag = useCallback(() => {
    const before = dragStart.current
    dragStart.current = null
    if (!before || before.cues === latest.current.cues) return
    commit(latest.current.cues, undefined, before)
  }, [commit])

  // A preset of the other mode re-cuts the subtitles; one of the same mode only changes the look.
  const applyPreset = useCallback(
    async (preset: StylePreset) => {
      if (lookTimer.current !== null) window.clearTimeout(lookTimer.current)
      lookTimer.current = null
      if (preset.mode === latest.current.style) {
        latest.current = { ...latest.current, look: preset.look, presetId: preset.id }
        setLookState(preset.look)
        setPresetId(preset.id)
        await run(() => api.saveLook(projectId, { preset_id: preset.id, look: preset.look }))
        return
      }
      await saveNow()
      const result = await run(() =>
        api.style(projectId, { style: preset.mode, preset_id: preset.id, look: preset.look }),
      )
      if (!result) return
      setStyleState(preset.mode)
      setLimits(result.limits)
      setCues(result.cues)
      setLookState(preset.look)
      setPresetId(preset.id)
      latest.current = { style: preset.mode, limits: result.limits, cues: result.cues, look: preset.look, presetId: preset.id }
      clearHistory()
      setSelectedId(null)
      result.warnings.forEach(flash)
    },
    [projectId, run, saveNow, flash],
  )

  const changeLimits = useCallback(
    async (patch: Partial<Limits>) => {
      const { limits: l, style: s } = latest.current
      if (!l) return
      const wanted = { ...l, ...patch }
      const result = await run(() => api.style(projectId, { style: s, limits: wanted, resegment: true }))
      if (!result) return
      commit(result.cues, result.limits)
      setSelectedId(null)
      result.warnings.forEach(flash)
    },
    [projectId, run, commit, flash],
  )

  const startTranscription = useCallback(
    async (language: string, quality: string) => {
      transcribingRef.current = true
      setTranscription({ fase: 'preparando', texto: 'Preparando', progreso: 0, frases: 0, liveWords: [], liveStart: 0 })
      setCues([])
      clearHistory()
      setProject((p) => (p ? { ...p, transcribing: true } : p))
      const ok = await run(() => api.transcribe(projectId, { language, quality, style: latest.current.style }))
      if (!ok) {
        transcribingRef.current = false
        setTranscription((t) => ({ ...t, fase: 'error', texto: 'No se pudo empezar la transcripción.' }))
      }
    },
    [projectId, run],
  )

  const startExport = useCallback(async () => {
    await saveNow()
    await saveLookNow()
    const { style: s, limits: l, cues: c, look: lk } = latest.current
    if (!l || !c.length || !lk) return
    setExportState({ fase: 'exportando', progreso: 0 })
    const ok = await run(() => api.export(projectId, { style: s, limits: l, cues: c, look: lk, burn: true }))
    if (!ok) setExportState({ fase: 'inactiva', progreso: 0 })
  }, [projectId, run, saveNow, saveLookNow])

  return {
    project,
    loadError,
    style,
    limits,
    look,
    presetId,
    setPresetId,
    changeLook,
    applyPreset,
    flash,
    cues,
    selectedId,
    setSelectedId,
    canUndo: past.current.length > 0,
    canRedo: future.current.length > 0,
    undo,
    redo,
    editText,
    split,
    mergeWithNext,
    beginDrag,
    dragUpdate,
    endDrag,
    changeLimits,
    startTranscription,
    startExport,
    resetExport: () => setExportState({ fase: 'inactiva', progreso: 0 }),
    transcription,
    exportState,
    media,
    saveState,
    notice,
    dismissNotice: () => setNotice(null),
    busy,
  }
}

export type EditorState = ReturnType<typeof useEditor>
