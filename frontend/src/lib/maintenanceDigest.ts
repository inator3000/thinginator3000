import type { SelectOption } from '@inator/ui-kit/v2'

/** The zone when the browser names none, as on the server. */
export const DIGEST_FALLBACK_ZONE = 'Europe/Kyiv'

/** The day's half hours, `00:00` to `23:30`: when the digest may come. */
export function digestTimes(): SelectOption<string>[] {
  return Array.from({ length: 48 }, (_, i) => {
    const value = `${String(Math.floor(i / 2)).padStart(2, '0')}:${i % 2 ? '30' : '00'}`
    return { value, label: value }
  })
}

/** The browser's IANA zones, with `current` among them even if this browser does not know it. */
export function timeZoneChoices(current?: string): SelectOption<string>[] {
  let names: string[] = []
  try {
    names = Intl.supportedValuesOf('timeZone')
  } catch {
    names = []
  }
  // The fallback only when the browser names none: Chrome spells Kyiv `Europe/Kiev`.
  const all = new Set(names.length ? names : [DIGEST_FALLBACK_ZONE])
  if (current) all.add(current)
  return [...all].sort().map((value) => ({ value, label: value.replaceAll('_', ' ') }))
}
