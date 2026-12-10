import { useEffect, useMemo, useRef, useState } from 'react'
import { api, type Align, type FontFamily, type Look, type Ranges, type Style, type StyleCatalog, type StylePreset } from './api.ts'
import { IconAlignCenter, IconAlignLeft, IconAlignRight, IconChevronDown, IconClose, IconUpload } from './icons.tsx'

interface Props {
  tabs: React.ReactNode
  catalog: StyleCatalog | null
  look: Look
  style: Style
  presetId: string
  shortSide: number
  disabled: boolean
  onChange: (patch: Partial<Look>) => void
  onApplyPreset: (preset: StylePreset) => void
  onPresetSaved: (preset: StylePreset) => void
  onCatalogChange: (catalog: StyleCatalog) => void
  onError: (message: string) => void
}

const WEIGHT_LABELS: [number, string][] = [
  [400, 'Normal'],
  [500, 'Media'],
  [700, 'Negrita'],
]
const ALIGN_X: Record<Align, number> = { left: 8, center: 50, right: 92 }
const ORIGIN_LABELS: Record<FontFamily['origin'], string> = {
  incluida: 'Incluidas en LocalSubs',
  sistema: 'De tu computadora',
  tuya: 'Agregadas por ti',
}

const loadedPreviews = new Set<string>()

// The picker shows each family in its own face; the browser loads them only when asked.
function loadPreview(family: FontFamily) {
  if (loadedPreviews.has(family.name)) return
  loadedPreviews.add(family.name)
  const face = new FontFace(previewName(family.name), `url("${api.fontUrl(family.name, family.preview)}")`)
  face.load().then((f) => document.fonts.add(f)).catch(() => {})
}
const previewName = (name: string) => `LS ${name}`
export const fontStack = (name: string) => `"${previewName(name)}", "${name}", sans-serif`

export default function StylePanel(props: Props) {
  const { catalog, look, disabled } = props
  const families = catalog?.fuentes ?? []
  const family = families.find((f) => f.name === look.font)
  const preset = catalog?.presets.find((p) => p.id === props.presetId) ?? null
  const fontPx = (look.size / 100) * props.shortSide
  const modified = !!preset && JSON.stringify(preset.look) !== JSON.stringify(look)

  useEffect(() => {
    catalog?.presets.forEach((p) => {
      const f = families.find((x) => x.name === p.look.font)
      if (f) loadPreview(f)
    })
    if (family) loadPreview(family)
  }, [catalog, families, family])

  const reset = (keys: (keyof Look)[]) => {
    if (!preset) return
    const patch: Partial<Look> = {}
    keys.forEach((k) => Object.assign(patch, { [k]: preset.look[k] }))
    props.onChange(patch)
  }
  const differs = (keys: (keyof Look)[]) => !!preset && keys.some((k) => preset.look[k] !== look[k])

  if (!catalog) {
    return (
      <Shell tabs={props.tabs}>
        <p className="p-4 text-texto-2">Cargando estilos…</p>
      </Shell>
    )
  }

  const r = catalog.rangos
  const px = (v: number) => `${v.toFixed(Math.abs(v) < 10 ? 1 : 0).replace('.0', '')} px`

  return (
    <Shell tabs={props.tabs}>
      <fieldset disabled={disabled} className="flex min-w-0 flex-col gap-5 p-4 disabled:opacity-60">
        <Presets
          catalog={catalog}
          activeId={props.presetId}
          modified={modified}
          style={props.style}
          look={look}
          onApply={props.onApplyPreset}
          onSaved={props.onPresetSaved}
          onCatalogChange={props.onCatalogChange}
          onError={props.onError}
        />

        <Section title="Texto" onReset={differs(TEXT_KEYS) ? () => reset(TEXT_KEYS) : undefined}>
          <FontPicker
            families={families}
            value={look.font}
            onChange={(f) => props.onChange({ font: f.name, weight: nearestWeight(f, look.weight) })}
            onUploaded={(added, fuentes) => {
              props.onCatalogChange({ ...catalog, fuentes })
              const f = fuentes.find((x) => x.name === added[0])
              if (f) props.onChange({ font: f.name, weight: nearestWeight(f, look.weight) })
            }}
            onError={props.onError}
          />
          <div role="group" aria-label="Grosor" className="grid grid-cols-3 gap-1 rounded-control bg-elevada p-1">
            {WEIGHT_LABELS.map(([w, label]) => {
              const available = !!family?.weights.includes(w)
              return (
                <button
                  key={w}
                  type="button"
                  aria-pressed={look.weight === w}
                  disabled={!available}
                  title={available ? undefined : `${look.font} no tiene grosor ${label.toLowerCase()}`}
                  onClick={() => props.onChange({ weight: w })}
                  className={`h-8 rounded-[8px] font-medium disabled:opacity-35 ${
                    look.weight === w ? 'bg-elevada-2 text-texto shadow-[inset_0_0_0_1px_rgba(255,214,10,.7)]' : 'text-[#C7C7CC] hover:bg-elevada-2'
                  }`}
                >
                  {label}
                </button>
              )
            })}
          </div>
          <Slider
            id="look-size"
            label="Tamaño"
            value={look.size}
            range={r.size}
            step={0.1}
            display={px(fontPx)}
            onChange={(v) => props.onChange({ size: v })}
          />
          <label className="flex min-h-9 cursor-pointer items-center gap-2.5">
            <input
              type="checkbox"
              checked={look.uppercase}
              onChange={(e) => props.onChange({ uppercase: e.target.checked })}
              className="size-4 accent-acento"
            />
            Todo en mayúsculas
          </label>
          <div className="flex flex-col gap-2">
            <ColorField id="look-color" label="Color del texto" value={look.color} onChange={(v) => props.onChange({ color: v })} />
            {props.style === 'social' && (
              <ColorField id="look-highlight" label="Palabra que suena" value={look.highlight} onChange={(v) => props.onChange({ highlight: v })} />
            )}
          </div>
        </Section>

        <Section title="Posición" onReset={differs(POSITION_KEYS) ? () => reset(POSITION_KEYS) : undefined}>
          <div role="group" aria-label="Alineación del texto" className="grid grid-cols-3 gap-1 rounded-control bg-elevada p-1">
            {(
              [
                ['left', 'Izquierda', IconAlignLeft],
                ['center', 'Centro', IconAlignCenter],
                ['right', 'Derecha', IconAlignRight],
              ] as const
            ).map(([value, label, Icon]) => (
              <button
                key={value}
                type="button"
                aria-pressed={look.align === value}
                onClick={() => props.onChange({ align: value, x: ALIGN_X[value] })}
                className={`flex h-8 items-center justify-center gap-1.5 rounded-[8px] font-medium ${
                  look.align === value ? 'bg-elevada-2 text-texto shadow-[inset_0_0_0_1px_rgba(255,214,10,.7)]' : 'text-[#C7C7CC] hover:bg-elevada-2'
                }`}
              >
                <Icon size={14} />
                {label}
              </button>
            ))}
          </div>
          <Slider
            id="look-x"
            label="Horizontal"
            value={look.x}
            range={r.x}
            step={0.5}
            display={`${Math.round(look.x)} %`}
            ends={['Izquierda', 'Derecha']}
            onChange={(v) => props.onChange({ x: v })}
          />
          <Slider
            id="look-y"
            label="Vertical"
            value={look.y}
            range={r.y}
            step={0.5}
            display={`${Math.round(look.y)} %`}
            ends={['Arriba', 'Abajo']}
            onChange={(v) => props.onChange({ y: v })}
          />
        </Section>

        <Section title="Contorno" onReset={differs(OUTLINE_KEYS) ? () => reset(OUTLINE_KEYS) : undefined}>
          <Slider
            id="look-outline"
            label="Grosor"
            value={look.outline}
            range={r.outline}
            step={0.005}
            display={look.outline === 0 ? 'Sin contorno' : px(look.outline * fontPx)}
            onChange={(v) => props.onChange({ outline: v })}
          />
          <ColorField id="look-outline-color" label="Color del contorno" value={look.outline_color} onChange={(v) => props.onChange({ outline_color: v })} />
        </Section>

        <Section title="Sombra" onReset={differs(SHADOW_KEYS) ? () => reset(SHADOW_KEYS) : undefined}>
          <Slider
            id="look-shadow-opacity"
            label="Intensidad"
            value={look.shadow_opacity}
            range={r.shadow_opacity}
            step={1}
            display={look.shadow_opacity === 0 ? 'Sin sombra' : `${Math.round(look.shadow_opacity)} %`}
            onChange={(v) => props.onChange({ shadow_opacity: v })}
          />
          <Slider
            id="look-shadow-x"
            label="Hacia los lados"
            value={look.shadow_x}
            range={r.shadow_x}
            step={0.005}
            display={px(look.shadow_x * fontPx)}
            ends={['Izquierda', 'Derecha']}
            centered
            onChange={(v) => props.onChange({ shadow_x: v })}
          />
          <Slider
            id="look-shadow-y"
            label="Hacia arriba o abajo"
            value={look.shadow_y}
            range={r.shadow_y}
            step={0.005}
            display={px(look.shadow_y * fontPx)}
            ends={['Arriba', 'Abajo']}
            centered
            onChange={(v) => props.onChange({ shadow_y: v })}
          />
          <ColorField id="look-shadow-color" label="Color de la sombra" value={look.shadow_color} onChange={(v) => props.onChange({ shadow_color: v })} />
        </Section>
      </fieldset>
    </Shell>
  )
}

const TEXT_KEYS: (keyof Look)[] = ['font', 'weight', 'size', 'uppercase', 'color', 'highlight']
const POSITION_KEYS: (keyof Look)[] = ['align', 'x', 'y']
const OUTLINE_KEYS: (keyof Look)[] = ['outline', 'outline_color']
const SHADOW_KEYS: (keyof Look)[] = ['shadow_opacity', 'shadow_x', 'shadow_y', 'shadow_color']

function nearestWeight(family: FontFamily, wanted: number) {
  return family.weights.reduce((best, w) => (Math.abs(w - wanted) < Math.abs(best - wanted) ? w : best), family.weights[0])
}

function Shell({ tabs, children }: { tabs: React.ReactNode; children: React.ReactNode }) {
  return (
    <aside
      id="panel-estilo"
      role="tabpanel"
      aria-labelledby="tab-estilo"
      className="flex min-h-0 min-w-0 flex-1 flex-col rounded-panel border border-borde bg-superficie"
    >
      <div className="flex items-center gap-2 border-b border-white/[0.06] px-4 py-3.5">
        <div className="min-w-0 flex-1">{tabs}</div>
      </div>
      <div className="scroll-thin min-h-[200px] flex-1 overflow-y-auto">{children}</div>
    </aside>
  )
}

function Section({ title, onReset, children }: { title: string; onReset?: () => void; children: React.ReactNode }) {
  return (
    <section className="flex min-w-0 flex-col gap-3 border-t border-white/[0.06] pt-4 first:border-t-0 first:pt-0">
      <div className="flex min-h-6 items-center gap-2">
        <h3 className="min-w-0 flex-1 text-[13px] font-semibold">{title}</h3>
        {onReset && (
          <button type="button" onClick={onReset} className="whitespace-nowrap rounded-md px-1.5 py-0.5 text-[12px] text-texto-2 hover:bg-elevada hover:text-texto max-sm:min-h-11">
            Restablecer
          </button>
        )}
      </div>
      {children}
    </section>
  )
}

function Slider(props: {
  id: string
  label: string
  value: number
  range: [number, number]
  step: number
  display: string
  ends?: [string, string]
  centered?: boolean
  onChange: (v: number) => void
}) {
  const [min, max] = props.range
  const pct = ((props.value - min) / (max - min)) * 100
  const from = props.centered ? Math.min(50, pct) : 0
  const to = props.centered ? Math.max(50, pct) : pct
  return (
    <div className="flex min-w-0 flex-col gap-1">
      <div className="flex items-baseline gap-2">
        <label htmlFor={props.id} className="min-w-0 flex-1 text-[#C7C7CC]">
          {props.label}
        </label>
        <output htmlFor={props.id} className="whitespace-nowrap font-semibold tabular-nums">
          {props.display}
        </output>
      </div>
      <input
        id={props.id}
        type="range"
        min={min}
        max={max}
        step={props.step}
        value={props.value}
        onChange={(e) => props.onChange(Number(e.target.value))}
        onDoubleClick={props.centered ? () => props.onChange(0) : undefined}
        aria-valuetext={props.display}
        className="look-slider"
        style={{ '--from': `${from}%`, '--to': `${to}%` } as React.CSSProperties}
      />
      {props.ends && (
        <div className="flex justify-between text-[11px] text-texto-2" aria-hidden="true">
          <span>{props.ends[0]}</span>
          <span>{props.ends[1]}</span>
        </div>
      )}
    </div>
  )
}

function ColorField({ id, label, value, onChange }: { id: string; label: string; value: string; onChange: (v: string) => void }) {
  return (
    <div className="flex min-w-0 items-center gap-2 rounded-control bg-elevada py-1 pl-1 pr-2.5">
      <input
        id={id}
        type="color"
        value={value.toLowerCase()}
        onChange={(e) => onChange(e.target.value.toUpperCase())}
        className="size-8 shrink-0 cursor-pointer rounded-[8px] border-0 bg-transparent p-0"
      />
      <label htmlFor={id} className="min-w-0 flex-1 truncate text-[#C7C7CC]" title={label}>
        {label}
      </label>
      <span className="font-medium tabular-nums text-texto-2">{value.toUpperCase()}</span>
    </div>
  )
}

function Presets(props: {
  catalog: StyleCatalog
  activeId: string
  modified: boolean
  style: Style
  look: Look
  onApply: (p: StylePreset) => void
  onSaved: (p: StylePreset) => void
  onCatalogChange: (c: StyleCatalog) => void
  onError: (m: string) => void
}) {
  const [saving, setSaving] = useState(false)
  const [name, setName] = useState('')
  const inputRef = useRef<HTMLInputElement>(null)
  const active = props.catalog.presets.find((p) => p.id === props.activeId)

  useEffect(() => {
    if (saving) inputRef.current?.focus()
  }, [saving])

  const save = async () => {
    try {
      const preset = await api.savePreset({ name, mode: props.style, look: props.look })
      props.onCatalogChange({ ...props.catalog, presets: [...props.catalog.presets, preset] })
      props.onSaved(preset)
      setSaving(false)
      setName('')
    } catch (e) {
      props.onError(e instanceof Error ? e.message : 'No se pudo guardar el estilo.')
    }
  }

  const remove = async (preset: StylePreset) => {
    if (!window.confirm(`¿Borrar el estilo "${preset.name}"? No se puede deshacer.`)) return
    try {
      await api.deletePreset(preset.id)
      props.onCatalogChange({ ...props.catalog, presets: props.catalog.presets.filter((p) => p.id !== preset.id) })
    } catch (e) {
      props.onError(e instanceof Error ? e.message : 'No se pudo borrar el estilo.')
    }
  }

  return (
    <section className="flex min-w-0 flex-col gap-3">
      <div className="flex min-h-6 items-center gap-2">
        <h3 className="min-w-0 flex-1 text-[13px] font-semibold">
          Estilos
          {active && (
            <span className="ml-1.5 font-normal text-texto-2">
              · {active.name}
              {props.modified ? ' (modificado)' : ''}
            </span>
          )}
        </h3>
      </div>
      <div className="grid grid-cols-2 gap-1.5">
        {props.catalog.presets.map((p) => (
          <div key={p.id} className="relative min-w-0">
            <button
              type="button"
              aria-pressed={p.id === props.activeId}
              onClick={() => props.onApply(p)}
              className={`flex w-full min-w-0 flex-col items-start gap-0.5 rounded-control border px-3 py-2 text-left ${
                p.id === props.activeId ? 'border-acento bg-elevada' : 'border-transparent bg-elevada hover:bg-elevada-2'
              }`}
            >
              <span
                className="w-full truncate pr-5 text-[15px] leading-tight"
                style={{ fontFamily: fontStack(p.look.font), fontWeight: p.look.weight, textTransform: p.look.uppercase ? 'uppercase' : undefined }}
              >
                {p.name}
              </span>
              <span className="text-[11px] text-texto-2">{p.mode === 'cine' ? 'Frase completa' : 'Palabra por palabra'}</span>
            </button>
            {p.own && (
              <button
                type="button"
                aria-label={`Borrar el estilo ${p.name}`}
                onClick={() => remove(p)}
                className="absolute right-1 top-1 grid size-6 place-items-center rounded-md text-texto-2 hover:bg-elevada-2 hover:text-texto max-sm:right-0 max-sm:top-0 max-sm:size-11"
              >
                <IconClose size={12} />
              </button>
            )}
          </div>
        ))}
      </div>
      {saving ? (
        <form
          className="flex min-w-0 gap-1.5"
          onSubmit={(e) => {
            e.preventDefault()
            if (name.trim()) save()
          }}
        >
          <label htmlFor="preset-name" className="sr-only">
            Nombre del estilo
          </label>
          <input
            id="preset-name"
            ref={inputRef}
            value={name}
            maxLength={40}
            placeholder="Nombre del estilo"
            onChange={(e) => setName(e.target.value)}
            onKeyDown={(e) => e.key === 'Escape' && setSaving(false)}
            className="h-9 min-w-0 flex-1 rounded-control border border-borde bg-elevada px-3 text-texto placeholder:text-texto-2"
          />
          <button type="submit" disabled={!name.trim()} className="h-9 rounded-control bg-acento px-3 font-semibold text-fondo disabled:opacity-40">
            Guardar
          </button>
          <button type="button" onClick={() => setSaving(false)} className="h-9 rounded-control bg-elevada px-3 hover:bg-elevada-2">
            Cancelar
          </button>
        </form>
      ) : (
        <button
          type="button"
          onClick={() => setSaving(true)}
          className="h-9 self-start whitespace-nowrap rounded-control bg-elevada px-3 font-medium hover:bg-elevada-2"
        >
          Guardar como estilo nuevo
        </button>
      )}
    </section>
  )
}

function FontPicker(props: {
  families: FontFamily[]
  value: string
  onChange: (f: FontFamily) => void
  onUploaded: (added: string[], fuentes: FontFamily[]) => void
  onError: (m: string) => void
}) {
  const [open, setOpen] = useState(false)
  const [query, setQuery] = useState('')
  const [uploading, setUploading] = useState(false)
  const rootRef = useRef<HTMLDivElement>(null)
  const buttonRef = useRef<HTMLButtonElement>(null)
  const searchRef = useRef<HTMLInputElement>(null)
  const fileRef = useRef<HTMLInputElement>(null)
  const popRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!open) return
    props.families.forEach(loadPreview)
    searchRef.current?.focus({ preventScroll: true })
    popRef.current?.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
    const onDown = (e: PointerEvent) => {
      if (!rootRef.current?.contains(e.target as Node)) setOpen(false)
    }
    document.addEventListener('pointerdown', onDown)
    return () => document.removeEventListener('pointerdown', onDown)
  }, [open, props.families])

  const groups = useMemo(() => {
    const q = query.trim().toLowerCase()
    const shown = props.families.filter((f) => f.name.toLowerCase().includes(q))
    return (['incluida', 'sistema', 'tuya'] as const)
      .map((origin) => ({ origin, items: shown.filter((f) => f.origin === origin) }))
      .filter((g) => g.items.length)
  }, [props.families, query])

  const close = () => {
    setOpen(false)
    setQuery('')
    buttonRef.current?.focus()
  }

  const upload = async (file: File) => {
    setUploading(true)
    try {
      const result = await api.uploadFont(file)
      props.onUploaded(result.agregadas, result.fuentes)
      close()
    } catch (e) {
      props.onError(e instanceof Error ? e.message : 'No se pudo agregar la fuente.')
    } finally {
      setUploading(false)
    }
  }

  return (
    <div ref={rootRef} className="min-w-0">
      <span id="font-label" className="mb-1 block text-[#C7C7CC]">
        Fuente
      </span>
      <button
        ref={buttonRef}
        type="button"
        aria-haspopup="dialog"
        aria-expanded={open}
        aria-labelledby="font-label font-current"
        onClick={() => (open ? close() : setOpen(true))}
        className="flex h-10 w-full min-w-0 items-center gap-2 rounded-control border border-borde bg-elevada px-3 hover:bg-elevada-2"
      >
        <span id="font-current" className="min-w-0 flex-1 truncate text-left text-[15px]" style={{ fontFamily: fontStack(props.value) }}>
          {props.value}
        </span>
        <IconChevronDown size={14} className="shrink-0 text-texto-2" />
      </button>
      {open && (
        <div
          role="dialog"
          aria-label="Elegir fuente"
          onKeyDown={(e) => {
            if (e.key === 'Escape') {
              e.stopPropagation()
              close()
            }
          }}
          ref={popRef}
          className="mt-1 flex max-h-[340px] flex-col overflow-hidden rounded-control border border-borde bg-elevada"
        >
          <div className="border-b border-white/[0.06] p-2">
            <label htmlFor="font-search" className="sr-only">
              Buscar fuente
            </label>
            <input
              id="font-search"
              ref={searchRef}
              value={query}
              onChange={(e) => setQuery(e.target.value)}
              placeholder={`Buscar entre ${props.families.length} fuentes`}
              className="h-9 w-full rounded-[8px] border border-borde bg-superficie px-3 text-texto placeholder:text-texto-2"
            />
          </div>
          <div className="scroll-thin flex-1 overflow-y-auto p-1">
            {groups.map((g) => (
              <div key={g.origin} role="group" aria-labelledby={`fonts-${g.origin}`}>
                <p id={`fonts-${g.origin}`} className="px-2.5 pb-1 pt-2 text-[11px] font-medium text-texto-2">
                  {ORIGIN_LABELS[g.origin]}
                </p>
                {g.items.map((f) => (
                  <button
                    key={f.name}
                    type="button"
                    aria-pressed={f.name === props.value}
                    onClick={() => {
                      props.onChange(f)
                      close()
                    }}
                    className={`flex w-full min-w-0 items-center rounded-[8px] px-2.5 py-1.5 text-left text-[16px] hover:bg-elevada-2 ${
                      f.name === props.value ? 'bg-elevada-2 text-acento' : ''
                    }`}
                    style={{ fontFamily: fontStack(f.name) }}
                  >
                    <span className="min-w-0 flex-1 truncate">{f.name}</span>
                  </button>
                ))}
              </div>
            ))}
            {!groups.length && <p className="px-2.5 py-3 text-texto-2">Ninguna fuente se llama así.</p>}
          </div>
          <div className="border-t border-white/[0.06] p-2">
            <input
              ref={fileRef}
              type="file"
              accept=".ttf,.otf,.ttc,font/ttf,font/otf"
              className="sr-only"
              tabIndex={-1}
              aria-hidden="true"
              onChange={(e) => {
                const file = e.target.files?.[0]
                e.target.value = ''
                if (file) upload(file)
              }}
            />
            <button
              type="button"
              disabled={uploading}
              onClick={() => fileRef.current?.click()}
              className="flex h-9 w-full items-center justify-center gap-2 rounded-[8px] bg-superficie font-medium hover:bg-elevada-2"
            >
              <IconUpload size={14} />
              {uploading ? 'Agregando…' : 'Agregar una fuente tuya (.ttf u .otf)'}
            </button>
          </div>
        </div>
      )}
    </div>
  )
}
