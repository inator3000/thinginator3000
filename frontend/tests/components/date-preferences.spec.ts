// Things' dates follow the account's date and time preferences (Settings →
// Account → Preferences, ui-kit 2.9.0): its date format, its clock and its
// zone, which moves a stamped moment to that zone's day. A pure date (bought,
// warranty) stays the day it names in every zone.
// vitest.config.ts pins TZ=Europe/Kyiv (UTC+2 in November).
import { useDateTimePreferences } from '@inator/ui-kit/v2'
import { afterEach, expect, it } from 'vitest'
import { addedText, formatDate, whenText } from '../../src/lib/things'

const prefs = useDateTimePreferences()
// Back to the specs' own (setup-date-preferences.ts).
afterEach(() => {
  prefs.date.value = 'named'
  prefs.time.value = '24h'
  prefs.timeZone.value = null
})

// 00:30 on the 19th in Kyiv; still the 18th in UTC.
const justAfterMidnight = '2026-11-18T22:30:00Z'

it("writes a day in the account's date format", () => {
  prefs.date.value = 'dotted'
  expect(formatDate('2026-11-19')).toBe('19.11.2026')
  prefs.date.value = 'iso'
  expect(formatDate('2026-11-19')).toBe('2026-11-19')
  prefs.date.value = 'named'
  expect(formatDate('2026-11-19')).toBe('19 Nov 2026')
})

it("shows a stamped moment on the chosen zone's day; a pure date does not move", () => {
  prefs.date.value = 'iso'
  expect(formatDate(justAfterMidnight)).toBe('2026-11-19')
  prefs.timeZone.value = 'UTC'
  expect(formatDate(justAfterMidnight)).toBe('2026-11-18')
  expect(formatDate('2026-11-19')).toBe('2026-11-19')
})

it("says today's time on the account's clock", () => {
  const now = new Date('2026-11-19T12:00:00Z')
  prefs.time.value = '24h'
  expect(whenText(justAfterMidnight, now)).toBe('00:30')
  prefs.time.value = '12h'
  expect(whenText(justAfterMidnight, now)).toMatch(/^12:30\s?AM$/)
})

it("counts today and yesterday on the chosen zone's clock", () => {
  // Noon UTC on the 19th; the moment is 00:30 on the 19th in Kyiv, 22:30 on the 18th in UTC.
  const now = new Date('2026-11-19T12:00:00Z')
  prefs.date.value = 'iso'
  prefs.timeZone.value = 'UTC'
  expect(whenText(justAfterMidnight, now)).toBe('Yesterday')
  expect(whenText('2026-11-17T12:00:00Z', now)).toBe('2026-11-17')
})

it("calls a thing added today on the chosen zone's clock", () => {
  // Noon UTC on the 19th. 00:30 on the 19th in Kyiv is the 18th in UTC.
  const now = new Date('2026-11-19T12:00:00Z')
  prefs.timeZone.value = 'UTC'
  expect(addedText(justAfterMidnight, now)).not.toBe('Today')
  // 23:30 on the 18th in Kyiv is the 19th in Tokyo, as is noon UTC.
  prefs.timeZone.value = 'Asia/Tokyo'
  expect(addedText('2026-11-18T21:30:00Z', now)).toBe('Today')
})
