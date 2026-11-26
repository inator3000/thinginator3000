import { computed, reactive, watch } from 'vue'
import { DEFAULT_LABEL_SIZE, NIIMBOT_LABEL_SIZES, type NiimbotLabelSize } from './label'

// The Niimbot print's settings, kept on this device: the label stock (one of
// the rolls, or a size typed in), the print density (1–5) and the copies of
// each label.
const KEY = 'thinginator.niimbot.settings'

export interface NiimbotSettings {
  sizeId: string
  customAcross: number
  customAlong: number
  density: number
  copies: number
}

export const CUSTOM_SIZE = 'custom'
const DEFAULTS: NiimbotSettings = {
  sizeId: DEFAULT_LABEL_SIZE,
  customAcross: 12,
  customAlong: 40,
  density: 3,
  copies: 1,
}

const clamp = (value: unknown, min: number, max: number, fallback: number) =>
  typeof value === 'number' && Number.isFinite(value)
    ? Math.min(max, Math.max(min, value))
    : fallback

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
    customAcross: clamp(kept.customAcross, 5, 50, DEFAULTS.customAcross),
    customAlong: clamp(kept.customAlong, 10, 200, DEFAULTS.customAlong),
    density: Math.round(clamp(kept.density, 1, 5, DEFAULTS.density)),
    copies: Math.round(clamp(kept.copies, 1, 99, DEFAULTS.copies)),
  }
}

export function useNiimbotSettings() {
  let raw: string | null = null
  try {
    raw = localStorage.getItem(KEY)
  } catch {
    // No storage: the defaults, for this visit.
  }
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
    const across = clamp(settings.customAcross, 5, 50, DEFAULTS.customAcross)
    const along = clamp(settings.customAlong, 10, 200, DEFAULTS.customAlong)
    return { id: CUSTOM_SIZE, name: `${across} × ${along} mm`, across, along }
  })
  return { settings, size }
}
