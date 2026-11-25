import { addLocalDays, addLocalYears, parseLocalDate, todayKey } from '@inator/ui-kit/v2'

export type DateChoice = { label: string; value: string }
export type WarrantyChoice = { years: number; label: string; until: string }

/**
 * "Bought on" in one press: today and yesterday, on the calendar of the page's
 * zone (`todayKey`: the chosen zone, else the browser's), so "Today" is the day
 * the date picker marks as today.
 */
export function boughtChoices(now: Date = new Date(), timeZone?: string): DateChoice[] {
  const key = todayKey(now, timeZone)
  const yesterday = addLocalDays(key, -1)
  return [
    { label: 'Today', value: key },
    ...(yesterday ? [{ label: 'Yesterday', value: yesterday }] : []),
  ]
}

/**
 * "Warranty until" one, two or three years on: from the day it was bought, or
 * from today without one (`fromToday`, which the form says), today on the
 * page's zone's calendar as for `boughtChoices`.
 */
export function warrantyChoices(
  bought: string | null | undefined,
  now: Date = new Date(),
  timeZone?: string,
): { fromToday: boolean; choices: WarrantyChoice[] } {
  const fromToday = !bought || !parseLocalDate(bought)
  const base = fromToday ? todayKey(now, timeZone) : (bought as string)
  const choices = [1, 2, 3].flatMap((years) => {
    const until = addLocalYears(base, years)
    return until ? [{ years, label: `+${years}y`, until }] : []
  })
  return { fromToday, choices }
}
