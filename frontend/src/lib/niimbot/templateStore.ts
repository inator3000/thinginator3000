import { reactive } from 'vue'
import { isApiError } from '@inator/ui-kit/api'
import { api, workspaceStore } from '../../api/client'
import type { LabelTemplate, LabelTemplates } from '../../api/contracts'
import {
  BUILTIN_TEMPLATES,
  type BuiltinId,
  builtinFits,
  builtinTemplate,
  DEFAULT_BUILTIN,
  isBuiltinId,
} from './builtins'
import { checkTemplate, type LabelMm, type LabelTemplateSpec, sizeKey } from './templates'

// The workspace's label templates, read once a visit where a print dialog
// or the templates' editor first needs them, and the template each label
// size or sheet stock starts with: the one last picked for it, kept by the
// server for the whole workspace (`defaults`), so it follows its members
// from device to device. A template is named by a ref: `builtin:<id>` or its id.

export const BUILTIN = 'builtin:'
export const DEFAULT_REF = `${BUILTIN}${DEFAULT_BUILTIN}`
/** A sheet stock's key among the `defaults`, beside the label sizes': `sheet:a4-3x8`. */
export const SHEET = 'sheet:'
export const sheetKey = (stock: string) => `${SHEET}${stock}`

const state = reactive({
  items: [] as LabelTemplate[],
  defaults: {} as Record<string, string>,
  status: 'idle' as 'idle' | 'loading' | 'ready' | 'failed',
})
let loading: Promise<void> | null = null
// The workspace they were read in: another one open reads its own.
let readIn: string | null = null
const openWorkspace = () => String(workspaceStore.activeWorkspaceId ?? '')

export function useLabelTemplates() {
  if (state.status === 'idle' || readIn !== openWorkspace()) void reloadLabelTemplates()
  return state
}

/** Read again; a failure leaves the built-in templates to pick from. */
function reloadLabelTemplates(): Promise<void> {
  if (readIn !== openWorkspace()) {
    readIn = openWorkspace()
    state.items = []
    state.defaults = {}
    state.status = 'idle'
    loading = null
  }
  const asked = readIn
  loading ??= api
    .labelTemplates()
    .then((templates) => {
      if (asked === readIn) applyLabelTemplates(templates)
    })
    .catch(() => {
      if (asked === readIn) state.status = 'failed'
    })
    .finally(() => {
      loading = null
    })
  if (state.status !== 'ready') state.status = 'loading'
  return loading
}

export function applyLabelTemplates(templates: LabelTemplates) {
  state.items = templates.items
  state.defaults = templates.defaults
  state.status = 'ready'
}

/** A saved template in the list, in name order, as the server keeps it. */
export function keepLabelTemplate(template: LabelTemplate) {
  const others = state.items.filter((one) => one.id !== template.id)
  state.items = [...others, template].sort((a, b) =>
    a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
  )
  // Redrawn for another size, it is no longer what its old size starts
  // with; a sheet stock scales it, and keeps it.
  for (const [key, ref] of Object.entries(state.defaults))
    if (ref === template.id && key !== template.size && !key.startsWith(SHEET))
      delete state.defaults[key]
}

export function dropLabelTemplate(id: string) {
  state.items = state.items.filter((one) => one.id !== id)
  for (const [size, ref] of Object.entries(state.defaults))
    if (ref === id) delete state.defaults[size]
}

// A pick is the workspace's at once on this page, and the server's a moment
// later (the last of quick picks for a key); one who may not change the
// workspace's templates (a viewer) keeps theirs for this visit only.
const SAVE_AFTER_MS = 400
const saving = new Map<string, ReturnType<typeof setTimeout>>()

/**
 * Remember `ref` as what `key` (a label size, `12x40`, or `sheetKey(stock)`)
 * starts with. `failed` hears of a save that did not go through: not of a
 * template deleted meanwhile, which the next read passes over anyway.
 */
export function rememberTemplate(
  key: string,
  ref: string,
  { save, failed }: { save: boolean; failed?: (error: unknown) => void },
) {
  if (state.defaults[key] === ref) return
  state.defaults = { ...state.defaults, [key]: ref }
  if (!save) return
  const workspace = readIn
  clearTimeout(saving.get(key))
  saving.set(
    key,
    setTimeout(() => {
      saving.delete(key)
      if (workspace !== readIn) return
      api.setLabelTemplateDefault(key, ref).catch((error: unknown) => {
        if (workspace === readIn && !(isApiError(error) && error.status === 404)) failed?.(error)
      })
    }, SAVE_AFTER_MS),
  )
}

export interface TemplateChoice {
  ref: string
  name: string
  builtin: boolean
}

/**
 * What a label of `size` may be printed with: the built-in ones that fit it
 * ("3 per label" on a long enough one), then the workspace's for that size.
 */
export function templateChoices(size: LabelMm, templates = state.items): TemplateChoice[] {
  const key = sizeKey(size)
  return [
    ...BUILTIN_TEMPLATES.filter((one) => builtinFits(one.id, size)).map((one) => ({
      ref: `${BUILTIN}${one.id}`,
      name: one.name,
      builtin: true,
    })),
    ...templates
      .filter((one) => one.size === key)
      .map((one) => ({ ref: one.id, name: one.name, builtin: false })),
  ]
}

/**
 * The template a print starts with for `size`: the one last picked for it
 * in the workspace, else the one this device kept before the server did
 * (`onDevice`), else "QR + code"; one no longer there is passed over.
 */
export function startingTemplate(
  size: LabelMm,
  onDevice: Readonly<Record<string, string>> = {},
  defaults = state.defaults,
  templates = state.items,
): string {
  const key = sizeKey(size)
  const there = new Set(templateChoices(size, templates).map((one) => one.ref))
  for (const ref of [defaults[key], onDevice[key]]) if (ref && there.has(ref)) return ref
  return DEFAULT_REF
}

const builtinOf = (ref: string): BuiltinId | null => {
  const id = ref.startsWith(BUILTIN) ? ref.slice(BUILTIN.length) : ''
  return isBuiltinId(id) ? id : null
}

/** The template `ref` names, drawn for `size`; "QR + code" where it names none there is. */
export function templateSpec(
  ref: string,
  size: LabelMm,
  printable: number,
  templates = state.items,
): Pick<LabelTemplateSpec, 'size' | 'items' | 'repeat'> & { name: string } {
  const builtin = builtinOf(ref)
  if (!builtin) {
    const kept = templates.find((one) => one.id === ref)
    const checked = kept ? checkTemplate(kept.definition) : null
    if (checked?.ok) return checked.spec
  }
  return builtinTemplate(builtin ?? DEFAULT_BUILTIN, size, printable)
}

// A sheet's labels (Sheets & PDF on the Labels page) take any template: a
// built-in one drawn for the sheet's label, the code beside the text once
// the label is half again as long as it is high; a workspace's at its own
// size, scaled to the label. Each label stock starts with the one last
// picked for it, kept in the workspace's `defaults` as `sheet:<stock>`;
// "QR + name + code" until one is chosen, as the sheets' labels were.

const SHEET_DEFAULT_REF = `${BUILTIN}qr-name-code`
const SHEET_SIDE_FROM = 1.5

/** What a sheet's labels may be printed with: the built-in ones, then all the workspace's, each with its size. */
export function sheetTemplateChoices(templates = state.items): TemplateChoice[] {
  return [
    ...BUILTIN_TEMPLATES.map((one) => ({
      ref: `${BUILTIN}${one.id}`,
      name: one.name,
      builtin: true,
    })),
    ...templates.map((one) => ({
      ref: one.id,
      name: `${one.name}, ${one.size.replace('x', ' × ')} mm`,
      builtin: false,
    })),
  ]
}

/**
 * The template a label stock's sheets start with: the one last picked for it
 * in the workspace, else the one this device kept before the server did
 * (`onDevice`, by stock), else "QR + name + code".
 */
export function startingSheetTemplate(
  stock: string,
  onDevice: Readonly<Record<string, string>> = {},
  defaults = state.defaults,
  templates = state.items,
): string {
  const there = new Set(sheetTemplateChoices(templates).map((one) => one.ref))
  for (const ref of [defaults[sheetKey(stock)], onDevice[stock]])
    if (ref && there.has(ref)) return ref
  return SHEET_DEFAULT_REF
}

/** The template `ref` names for a sheet's label of `area` mm; "QR + name + code" where it names none there is. */
export function sheetTemplateSpec(
  ref: string,
  area: LabelMm,
  templates = state.items,
): Pick<LabelTemplateSpec, 'size' | 'items' | 'repeat'> & { name: string } {
  const builtin = builtinOf(ref)
  if (!builtin) {
    const kept = templates.find((one) => one.id === ref)
    const checked = kept ? checkTemplate(kept.definition) : null
    if (checked?.ok) return checked.spec
  }
  return builtinTemplate(
    builtin ?? builtinOf(SHEET_DEFAULT_REF)!,
    area,
    area.across,
    SHEET_SIDE_FROM,
    true,
  )
}

/** The size a workspace template `ref` is drawn for, in mm; null for a built-in one (drawn for any). */
export function sheetTemplateSize(ref: string, templates = state.items): LabelMm | null {
  if (builtinOf(ref)) return null
  const kept = templates.find((one) => one.id === ref)
  const checked = kept ? checkTemplate(kept.definition) : null
  return checked?.ok ? checked.spec.size : null
}
