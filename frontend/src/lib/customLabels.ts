import { workspaceStore } from '../api/client'
import { MAX_LABELS } from './labelPicks'

// Custom labels: a text of one's own printed once, no Thing and no template.
// One is an entry of the Labels page's To print like a Thing's, its id
// `custom:<random>`: that id alone is in the list remembered and in the
// address. What it says is kept beside the list, on this device for each
// workspace, never in the address or on the server, and forgotten once its
// entry leaves the list.

const PREFIX = 'custom:'
const KEY = 'thinginator.labels.custom.'
const keyOf = () => `${KEY}${workspaceStore.activeWorkspaceId ?? ''}`

/** The longest text and the most copies one custom label takes. */
export const CUSTOM_TEXT_MAX = 500
export const CUSTOM_COPIES_MAX = 99
/** How much of its text names a label where a list is said in words. */
const NAME_MAX = 80

const ALIGNS = ['left', 'center', 'right'] as const
export type CustomAlign = (typeof ALIGNS)[number]
export interface CustomLabel {
  /** As typed, its line breaks kept; nothing in it is a placeholder. */
  text: string
  align: CustomAlign
  copies: number
}

export const isCustom = (id: string) => id.startsWith(PREFIX)
// Not crypto.randomUUID: the app may be served over plain http, where there is none.
export const newCustomId = () =>
  `${PREFIX}${Date.now().toString(36)}${Math.random().toString(36).slice(2, 10)}`

/** `text` as it prints: no blank lines round it, no spaces at a line's end. */
export function customText(text: string): string {
  return text
    .replace(/\r\n?/g, '\n')
    .replace(/\t/g, ' ')
    .replace(/[^\S\n]+$/gm, '')
    .replace(/^\n+|\n+$/g, '')
}

function readLabel(value: unknown): CustomLabel | null {
  if (typeof value !== 'object' || value === null) return null
  const kept = value as Partial<CustomLabel>
  if (typeof kept.text !== 'string' || !kept.text.trim()) return null
  const copies = Math.round(Number(kept.copies))
  return {
    text: kept.text.slice(0, CUSTOM_TEXT_MAX),
    align: ALIGNS.find((one) => one === kept.align) ?? 'center',
    copies: copies >= 1 ? Math.min(copies, CUSTOM_COPIES_MAX) : 1,
  }
}

function readAll(): Record<string, unknown> {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(keyOf()) ?? '{}')
    return kept && typeof kept === 'object' && !Array.isArray(kept)
      ? (kept as Record<string, unknown>)
      : {}
  } catch {
    return {}
  }
}
function writeAll(kept: Record<string, unknown>) {
  try {
    if (Object.keys(kept).length) localStorage.setItem(keyOf(), JSON.stringify(kept))
    else localStorage.removeItem(keyOf())
  } catch {
    // Kept for this visit only.
  }
}

/** Whether a `storage` event's key is this workspace's custom labels (changed in another tab). */
export const isCustomKey = (key: string | null) => key === keyOf()

/** What custom label `id` says; null when this device does not know it (another's link). */
export const customLabel = (id: string): CustomLabel | null => readLabel(readAll()[id])

export function keepCustom(id: string, label: CustomLabel): void {
  writeAll({ ...readAll(), [id]: label })
}

/** Forgets those of `ids` that are custom labels. */
export function forgetCustoms(ids: readonly string[]): void {
  const gone = new Set(ids.filter(isCustom))
  if (!gone.size) return
  const kept = readAll()
  const left = Object.entries(kept).filter(([id]) => !gone.has(id))
  if (left.length < Object.keys(kept).length) writeAll(Object.fromEntries(left))
}

/** The entry of a custom label, as the label pages and the To print rows read it. */
export function customEntry(id: string, custom: CustomLabel) {
  const words = custom.text.trim().replace(/\s+/g, ' ')
  return {
    id,
    name: words.length > NAME_MAX ? `${words.slice(0, NAME_MAX - 1).trimEnd()}…` : words,
    custom,
    // No class fields to read for it.
    applied_classes: [] as never[],
  }
}

type Entry = { custom?: CustomLabel }
/** The labels one entry prints: a custom label's copies, else one. */
const labelsOf = (one: Entry) => one.custom?.copies ?? 1
/** The labels `list` prints, a custom label's copies each one. */
export const labelTotal = (list: readonly Entry[]) =>
  list.reduce((sum, one) => sum + labelsOf(one), 0)

/** The first of `list` that together are {@link MAX_LABELS} labels at most. */
export function withinMost<T extends Entry>(list: readonly T[]): T[] {
  let sum = 0
  const past = list.findIndex((one) => (sum += labelsOf(one)) > MAX_LABELS)
  return past < 0 ? [...list] : list.slice(0, past)
}
/** The same for a list remembered as ids. */
export function idsWithinMost(ids: readonly string[]): string[] {
  const kept = readAll()
  return withinMost(
    ids.map((id) => ({ id, custom: (isCustom(id) && readLabel(kept[id])) || undefined })),
  ).map((one) => one.id)
}
