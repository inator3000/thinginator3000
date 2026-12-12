// Things' dates follow the account's date and time preferences (Settings →
// Account → Preferences, ui-kit 2.9.0): its date format, its clock and its
// zone, which moves a stamped moment to that zone's day. A pure date (bought,
// warranty) stays the day it names in every zone.
// vitest.config.ts pins TZ=Europe/Kyiv (UTC+2 in November).
import { useDateTimePreferences } from '@inator3000/ui-kit/v2'
import { afterEach, expect, it, vi } from 'vitest'
import { rowWhen } from '../../src/lib/history'
import { dayKey } from '../../src/lib/maintenance'
import { addedText, agoText, daysUntil, formatDate, whenText } from '../../src/lib/things'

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

it('writes an earlier day of this year on a Recently added badge as day and month, with no dot after the month', () => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date('2026-11-26T12:00:00Z'))
  try {
    prefs.date.value = 'dotted'
    expect(addedText('2026-11-20T09:00:00Z')).toBe('20.11')
    expect(addedText('2025-11-20T09:00:00Z')).toBe('20.11.2025')
    prefs.date.value = 'named'
    expect(addedText('2026-11-20T09:00:00Z')).toBe('20 Nov')
  } finally {
    vi.useRealTimers()
  }
})

it("counts a done entry's today and yesterday in History on the chosen zone's clock", () => {
  const now = new Date('2026-11-19T12:00:00Z')
  prefs.timeZone.value = 'UTC'
  // Done on the 19th, logged at 22:30 UTC on the 18th: the 19th is today on both clocks.
  expect(
    rowWhen({ at: '2026-11-18T22:30:00Z', maintenance: { done_on: '2026-11-19' } as never }, now),
  ).toBe('Today')
  // 20:00 UTC on the 18th is already the 19th in Tokyo: an entry done on the 18th was yesterday.
  prefs.timeZone.value = 'Asia/Tokyo'
  const tokyoNow = new Date('2026-11-18T20:00:00Z')
  expect(
    rowWhen(
      { at: '2026-11-18T19:00:00Z', maintenance: { done_on: '2026-11-18' } as never },
      tokyoNow,
    ),
  ).toBe('Yesterday')
})

it("is today on the chosen zone's clock wherever the page counts days", () => {
  // 00:30 on the 19th in Kyiv, still 22:30 on the 18th in UTC.
  const now = new Date('2026-11-18T22:30:00Z')
  prefs.timeZone.value = 'UTC'
  // A done or skipped entry's day, Maintenance's and the dashboard's `today`.
  expect(dayKey(now)).toBe('2026-11-18')
  // Days left and how long ago, from that day.
  expect(daysUntil('2026-11-19', now)).toBe(1)
  expect(agoText('2026-11-17', now)).toBe('1d ago')
  // A moment's day is the zone's too: 23:30 UTC on the 17th, the 18th in Kyiv.
  expect(daysUntil('2026-11-17T23:30:00Z', now)).toBe(-1)
})
