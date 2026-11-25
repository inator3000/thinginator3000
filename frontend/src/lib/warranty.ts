import { addLocalDays, addLocalYears, localDateKey, parseLocalDate } from '@inator/ui-kit/v2'

export type DateChoice = { label: string; value: string }
export type WarrantyChoice = { years: number; label: string; until: string }

/** "Bought on" in one press: today and yesterday, on the local calendar. */
export function boughtChoices(today: Date = new Date()): DateChoice[] {
  const key = localDateKey(today) ?? ''
  const yesterday = addLocalDays(key, -1)
  return [
    { label: 'Today', value: key },
    ...(yesterday ? [{ label: 'Yesterday', value: yesterday }] : []),
  ]
}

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
    const until = addLocalYears(base, years)
    return until ? [{ years, label: `+${years}y`, until }] : []
  })
  return { fromToday, choices }
}
