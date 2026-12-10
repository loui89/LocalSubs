
export type Style = 'cine' | 'social'

export interface Word {
  text: string
  start: number
  end: number
  confidence: number
}

export interface Cue {
  id: string
  start: number
  end: number
  text: string
  lines: string[]
  words: Word[]
}

export interface Limits {
  min_chars: number
  max_chars: number
  line_chars: number
  max_lines: number
}

export type Align = 'left' | 'center' | 'right'

export interface Look {
  font: string
  weight: number
  uppercase: boolean
  size: number
  color: string
  highlight: string
  align: Align
  x: number
  y: number
  outline: number
  outline_color: string
  shadow_x: number
  shadow_y: number
  shadow_opacity: number
  shadow_color: string
}

export interface StylePreset {
  id: string
  name: string
  mode: Style
  look: Look
  own: boolean
}

export interface FontFamily {
  name: string
  origin: 'incluida' | 'sistema' | 'tuya'
  weights: number[]
  files: number
  preview: number
}

export type Ranges = Record<'size' | 'x' | 'y' | 'outline' | 'shadow_x' | 'shadow_y' | 'shadow_opacity', [number, number]>

export interface StyleCatalog {
  presets: StylePreset[]
  fuentes: FontFamily[]
  rangos: Ranges
}

export interface VideoInfo {
  width: number
  height: number
  duration: number
  fps: number
}

export interface Quality {
  key: string
  label: string
  model: string
  size_mb: number | null
  cached: boolean
}

export interface Recent {
  id: string
  name: string
  transcribed: boolean
  source_found: boolean
}

export interface ProjectData {
  id: string
  name: string
  source_found: boolean
  video: VideoInfo | null
  style: Style
  preset_id: string
  look: Look
  language: string
  quality: string
  transcribed: boolean
  transcribing: boolean
  folder: string
  media: { video: boolean; onda: boolean; miniaturas: string[] }
  limits: Limits
  cues: Cue[]
  edited?: boolean
  warnings?: string[]
  model?: string
}

export interface StyleResult {
  style: Style
  limits: Limits
  cues: Cue[]
  edited: boolean
  warnings: string[]
}

export type ServerEvent =
  | {
      type: 'transcripcion'
      fase: 'preparando' | 'transcribiendo' | 'listo' | 'error'
      texto: string
      progreso: number
      palabras?: { text: string; start: number; end: number }[]
      frases?: number
      style?: Style
      cues?: Cue[]
      limits?: Limits
      model?: string
    }
  | { type: 'medios'; texto: string | null; video: boolean; onda: boolean; miniaturas: boolean; lista_miniaturas?: string[] }
  | {
      type: 'exportacion'
      fase: 'exportando' | 'listo' | 'error'
      progreso: number
      texto?: string
      carpeta?: string
      archivos?: string[]
    }

export const LANGUAGES = [
  { code: 'es', label: 'Español' },
  { code: 'en', label: 'Inglés' },
  { code: 'pt', label: 'Portugués' },
  { code: 'fr', label: 'Francés' },
  { code: 'it', label: 'Italiano' },
  { code: 'de', label: 'Alemán' },
]

async function request<T>(method: string, url: string, body?: unknown): Promise<T> {
  const res = await fetch(url, {
    method,
    headers: body !== undefined ? { 'Content-Type': 'application/json' } : undefined,
    body: body !== undefined ? JSON.stringify(body) : undefined,
  })
  if (!res.ok) {
    let message = `Error ${res.status}`
    try {
      const data = await res.json()
      if (data?.detail) message = String(data.detail)
    } catch {
      /* error body is not JSON; keep the status text */
    }
    throw new Error(message)
  }
  const type = res.headers.get('content-type') || ''
  return (type.includes('application/json') ? res.json() : res.text()) as Promise<T>
}

const p = (id: string) => `/api/proyectos/${encodeURIComponent(id)}`

export const api = {
  start: () => request<{ calidades: Quality[]; recientes: Recent[] }>('GET', '/api/inicio'),
  find: (name: string, size: number) => request<{ id: string | null }>('POST', '/api/buscar', { name, size }),
  upload(file: File, onProgress: (fraction: number) => void): Promise<{ id: string }> {
    return new Promise((resolve, reject) => {
      const xhr = new XMLHttpRequest()
      const form = new FormData()
      form.append('file', file)
      xhr.open('POST', '/api/subir')
      xhr.upload.onprogress = (e) => e.lengthComputable && onProgress(e.loaded / e.total)
      xhr.onload = () => {
        try {
          const data = JSON.parse(xhr.responseText)
          if (xhr.status >= 400) reject(new Error(data?.detail || 'No se pudo abrir el video.'))
          else resolve(data)
        } catch {
          reject(new Error('No se pudo abrir el video.'))
        }
      }
      xhr.onerror = () => reject(new Error('No se pudo subir el video al servidor local.'))
      xhr.send(form)
    })
  },
  project: (id: string) => request<ProjectData>('GET', p(id)),
  transcribe: (id: string, body: { language: string; quality: string; style: Style }) =>
    request<{ started: boolean }>('POST', `${p(id)}/transcribir`, body),
  style: (
    id: string,
    body: { style: Style; limits?: Partial<Limits>; resegment?: boolean; preset_id?: string; look?: Look },
  ) => request<StyleResult>('POST', `${p(id)}/estilo`, body),
  saveLook: (id: string, body: { preset_id: string; look: Look }) =>
    request<{ ok: boolean }>('PUT', `${p(id)}/apariencia`, body),
  styles: () => request<StyleCatalog>('GET', '/api/estilos'),
  savePreset: (body: { name: string; mode: Style; look: Look }) => request<StylePreset>('POST', '/api/estilos', body),
  deletePreset: (presetId: string) => request<{ ok: boolean }>('DELETE', `/api/estilos/${encodeURIComponent(presetId)}`),
  async uploadFont(file: File): Promise<{ agregadas: string[]; fuentes: FontFamily[] }> {
    const form = new FormData()
    form.append('file', file)
    const res = await fetch('/api/fuentes', { method: 'POST', body: form })
    const data = await res.json().catch(() => null)
    if (!res.ok) throw new Error(data?.detail || 'No se pudo agregar la fuente.')
    return data
  },
  fontUrl: (family: string, index: number) =>
    new URL(`/api/fuentes/${encodeURIComponent(family)}/${index}`, window.location.href).href,
  ass: (id: string, body: { style: Style; limits: Limits; cues: Cue[]; look: Look }) =>
    request<string>('POST', `${p(id)}/ass`, body),
  editText: (id: string, body: { style: Style; limits: Limits; cue: Cue; text: string }) =>
    request<Cue>('POST', `${p(id)}/texto`, body),
  split: (id: string, body: { style: Style; limits: Limits; cue: Cue; at: number | null }) =>
    request<[Cue, Cue]>('POST', `${p(id)}/dividir`, body),
  merge: (id: string, body: { style: Style; limits: Limits; a: Cue; b: Cue }) =>
    request<Cue>('POST', `${p(id)}/unir`, body),
  save: (id: string, body: { style: Style; limits: Limits; cues: Cue[] }) =>
    request<{ ok: boolean }>('PUT', `${p(id)}/edicion`, body),
  export: (id: string, body: { style: Style; limits: Limits; cues: Cue[]; look: Look; burn: boolean }) =>
    request<{ started: boolean }>('POST', `${p(id)}/exportar`, body),
  openFolder: (id: string) => request<{ ok: boolean }>('POST', `${p(id)}/abrir-carpeta`),
  videoUrl: (id: string) => `${p(id)}/video`,
  waveformUrl: (id: string) => `${p(id)}/onda`,
  thumbUrl: (id: string, name: string) => `${p(id)}/miniaturas/${encodeURIComponent(name)}`,
  eventsUrl: (id: string) => `${p(id)}/eventos`,
}

export function formatTime(t: number, withTenths = true): string {
  const safe = Math.max(0, t)
  const m = Math.floor(safe / 60)
  const s = Math.floor(safe % 60)
  const base = `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
  return withTenths ? `${base}.${Math.floor((safe * 10) % 10)}` : base
}

export type CharStatus = 'ok' | 'corto' | 'largo'

export function charStatus(cue: Cue, limits: Limits): CharStatus {
  const n = cue.text.length
  const tooManyLines = cue.lines.length > limits.max_lines
  const lineTooLong = cue.lines.some((l) => l.length > limits.line_chars && l.includes(' '))
  if (n > limits.max_chars || tooManyLines || lineTooLong) return 'largo'
  if (n < limits.min_chars) return 'corto'
  return 'ok'
}
