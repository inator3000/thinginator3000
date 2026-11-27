import { reactive } from 'vue'
import { api, workspaceStore } from '../../api/client'
import type { LabelTemplate, LabelTemplates } from '../../api/contracts'
import {
  BUILTIN_TEMPLATES,
  type BuiltinId,
  builtinTemplate,
  DEFAULT_BUILTIN,
  isBuiltinId,
} from './builtins'
import { checkTemplate, type LabelMm, type LabelTemplateSpec, sizeKey } from './templates'

// The workspace's label templates, read once a visit where a print dialog
// or the templates' editor first needs them, and the template each label
// size starts with. A template is named by a ref: `builtin:<id>` or its id.

export const BUILTIN = 'builtin:'
export const DEFAULT_REF = `${BUILTIN}${DEFAULT_BUILTIN}`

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
  // Redrawn for another size, it is no longer the default of its old one.
  for (const [size, ref] of Object.entries(state.defaults))
    if (ref === template.id && size !== template.size) delete state.defaults[size]
}

export function dropLabelTemplate(id: string) {
  state.items = state.items.filter((one) => one.id !== id)
  for (const [size, ref] of Object.entries(state.defaults))
    if (ref === id) delete state.defaults[size]
}

export interface TemplateChoice {
  ref: string
  name: string
  builtin: boolean
}

/** What a label of `size` may be printed with: the built-in ones, then the workspace's for that size. */
export function templateChoices(size: LabelMm, templates = state.items): TemplateChoice[] {
  const key = sizeKey(size)
  return [
    ...BUILTIN_TEMPLATES.map((one) => ({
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
 * The template a print starts with for `size`: the one this device last
 * printed it with, else the workspace's default for the size, else "QR + code";
 * one no longer there is passed over.
 */
export function startingTemplate(
  size: LabelMm,
  remembered: Readonly<Record<string, string>>,
  defaults = state.defaults,
  templates = state.items,
): string {
  const key = sizeKey(size)
  const there = new Set(templateChoices(size, templates).map((one) => one.ref))
  for (const ref of [remembered[key], defaults[key]]) if (ref && there.has(ref)) return ref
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
): Pick<LabelTemplateSpec, 'size' | 'items'> & { name: string } {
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
// size, scaled to the label. Each label stock keeps its own on the device;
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

/** The template a label stock's sheets start with: the one last chosen for it, else "QR + name + code". */
export function startingSheetTemplate(
  stock: string,
  remembered: Readonly<Record<string, string>>,
  templates = state.items,
): string {
  const ref = remembered[stock]
  if (ref && sheetTemplateChoices(templates).some((one) => one.ref === ref)) return ref
  return SHEET_DEFAULT_REF
}

/** The template `ref` names for a sheet's label of `area` mm; "QR + name + code" where it names none there is. */
export function sheetTemplateSpec(
  ref: string,
  area: LabelMm,
  templates = state.items,
): Pick<LabelTemplateSpec, 'size' | 'items'> & { name: string } {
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
