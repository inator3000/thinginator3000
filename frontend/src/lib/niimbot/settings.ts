import { computed, effectScope, getCurrentScope, onScopeDispose, reactive, watch } from 'vue'
import {
  DEFAULT_LABEL_SIZE,
  NIIMBOT_LABEL_SIZES,
  type NiimbotLabelSize,
  type PrintOffset,
} from './label'
import { LABEL_ACROSS, LABEL_ALONG } from './templates'

// The Niimbot print's settings, kept on this device: the label stock (one of
// the rolls, or a size typed in), the print density (1–5), the offset every
// print is moved by (whole dots, either way, across and along), the copies of
// each label and the template each label size was last printed with (by
// size, `12x40`: `builtin:<id>` or a workspace template's id).
const KEY = 'thinginator.niimbot.settings'

export interface NiimbotSettings {
  sizeId: string
  customAcross: number
  customAlong: number
  density: number
  /** Every print moved on its label by this many dots, for a printer that prints off the middle. */
  offset: PrintOffset
  copies: number
  /** The template last printed each size with, as this device kept it before the server did: read, no longer written. */
  templates: Record<string, string>
}

export const CUSTOM_SIZE = 'custom'
const DEFAULTS: NiimbotSettings = {
  sizeId: DEFAULT_LABEL_SIZE,
  customAcross: 12,
  customAlong: 40,
  density: 3,
  offset: { across: 0, along: 0 },
  copies: 1,
  templates: {},
}
/** The most an offset moves a print either way, in dots (under a millimetre at 300 dpi). */
export const MAX_OFFSET = 10

const clamp = (value: unknown, min: number, max: number, fallback: number) =>
  typeof value === 'number' && Number.isFinite(value)
    ? Math.min(max, Math.max(min, value))
    : fallback

/** An offset in whole dots, no further than {@link MAX_OFFSET} either way; 0 for anything else. */
export const offsetDots = (value: unknown) =>
  Math.round(clamp(value, -MAX_OFFSET, MAX_OFFSET, 0)) || 0

/** The templates remembered by size: strings only, and not a great many. */
function templateRefs(value: unknown): Record<string, string> {
  if (typeof value !== 'object' || value === null || Array.isArray(value)) return {}
  const kept = Object.entries(value).filter(
    (entry): entry is [string, string] =>
      typeof entry[1] === 'string' && entry[0].length <= 16 && entry[1].length <= 64,
  )
  return Object.fromEntries(kept.slice(0, 50))
}

/** Settings read back from storage, anything out of range at its default. */
export function readSettings(raw: string | null): NiimbotSettings {
  let kept: Partial<NiimbotSettings> = {}
  try {
    kept = raw ? (JSON.parse(raw) as Partial<NiimbotSettings>) : {}
  } catch {
    // Unreadable: the defaults.
  }
  const known =
    kept.sizeId === CUSTOM_SIZE || NIIMBOT_LABEL_SIZES.some((one) => one.id === kept.sizeId)
  return {
    sizeId: known ? kept.sizeId! : DEFAULTS.sizeId,
    customAcross: clamp(kept.customAcross, ...LABEL_ACROSS, DEFAULTS.customAcross),
    customAlong: clamp(kept.customAlong, ...LABEL_ALONG, DEFAULTS.customAlong),
    density: Math.round(clamp(kept.density, 1, 5, DEFAULTS.density)),
    offset: {
      across: offsetDots(kept.offset?.across),
      along: offsetDots(kept.offset?.along),
    },
    copies: Math.round(clamp(kept.copies, 1, 99, DEFAULTS.copies)),
    templates: templateRefs(kept.templates),
  }
}

function settingsKept() {
  let raw: string | null = null
  try {
    raw = localStorage.getItem(KEY)
  } catch {
    // No storage: the defaults, for this visit.
  }
  const scope = effectScope(true)
  const kept = scope.run(() => {
    const settings = reactive(readSettings(raw))
    watch(settings, () => {
      try {
        localStorage.setItem(KEY, JSON.stringify(settings))
      } catch {
        // Kept for this visit only.
      }
    })
    const size = computed<NiimbotLabelSize>(() => {
      const roll = NIIMBOT_LABEL_SIZES.find((one) => one.id === settings.sizeId)
      if (roll) return roll
      const across = clamp(settings.customAcross, ...LABEL_ACROSS, DEFAULTS.customAcross)
      const along = clamp(settings.customAlong, ...LABEL_ALONG, DEFAULTS.customAlong)
      return { id: CUSTOM_SIZE, name: `${across} × ${along} mm`, across, along }
    })
    return { settings, size }
  })!
  return { ...kept, stop: () => scope.stop() }
}

// One set for every user at once (the Labels page's Printer and a print
// dialog over it change the same settings); read again from storage when
// the first user of a while comes.
let shared: ReturnType<typeof settingsKept> | null = null
let users = 0

/** The device's print settings, shared by everything open that prints. */
export function useNiimbotSettings() {
  if (!users || !shared) {
    shared?.stop()
    shared = settingsKept()
  }
  const kept = shared
  if (getCurrentScope()) {
    users++
    onScopeDispose(() => {
      users--
    })
  }
  return { settings: kept.settings, size: kept.size }
}
