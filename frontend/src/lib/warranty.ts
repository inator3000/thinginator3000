import { localDateKey, parseLocalDate } from '@inator/ui-kit/v2'

/** `years` calendar years after the day `key` (`YYYY-MM-DD`); 29 Feb lands on 28 Feb. */
export function yearsAfter(key: string, years: number): string | null {
  const day = parseLocalDate(key)
  if (!day) return null
  const year = day.getFullYear() + years
  const month = day.getMonth()
  const last = new Date(2000, 0, 1)
  last.setFullYear(year, month + 1, 0)
  const out = new Date(2000, 0, 1)
  out.setFullYear(year, month, Math.min(day.getDate(), last.getDate()))
  return localDateKey(out)
}

export type WarrantyChoice = { years: number; label: string; until: string }

/**
 * "Warranty until" one, two or three years on: from the day it was bought, or
 * from `today` without one (`fromToday`, which the form says).
 */
export function warrantyChoices(
  bought: string | null | undefined,
  today: Date = new Date(),
): { fromToday: boolean; choices: WarrantyChoice[] } {
  const fromToday = !bought || !parseLocalDate(bought)
  const base = fromToday ? (localDateKey(today) ?? '') : (bought as string)
  const choices = [1, 2, 3].flatMap((years) => {
    const until = yearsAfter(base, years)
    return until ? [{ years, label: `+${years}y`, until }] : []
  })
  return { fromToday, choices }
}
