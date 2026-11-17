/**
 * When a repeating maintenance series' next entry falls: the backend's rule
 * (`app/application/maintenance/recurrence.py`), for the Mark done preview.
 * Both read the vectors in `backend/tests/fixtures/maintenance-next-dates.json`.
 *
 * `every` `unit`s after a day: a month or a year that lacks the day falls on
 * its last day. `calendar` counts slots from the series' first day, each
 * measured from that day, so month ends do not drift (Jan 31, Feb 28, Mar 31).
 */

export type RepeatUnit = 'day' | 'week' | 'month' | 'year'
export type RepeatAnchor = 'done' | 'calendar'
export type RepeatRule = { every: number; unit: RepeatUnit; anchor: RepeatAnchor }

const LAST = { year: 9999, month: 12, day: 30 }
const DAY_MS = 86_400_000

type Ymd = { year: number; month: number; day: number }

function parse(text: string): Ymd {
  const [year, month, day] = text.slice(0, 10).split('-').map(Number)
  return { year, month, day }
}

function key({ year, month, day }: Ymd): string {
  return `${String(year).padStart(4, '0')}-${String(month).padStart(2, '0')}-${String(day).padStart(2, '0')}`
}

function epochDay({ year, month, day }: Ymd): number {
  const at = new Date(0)
  at.setUTCFullYear(year, month - 1, day)
  return Math.round(at.getTime() / DAY_MS)
}

function fromEpochDay(days: number): Ymd {
  const at = new Date(days * DAY_MS)
  return { year: at.getUTCFullYear(), month: at.getUTCMonth() + 1, day: at.getUTCDate() }
}

function daysInMonth(year: number, month: number): number {
  const at = new Date(0)
  at.setUTCFullYear(year, month, 0)
  return at.getUTCDate()
}

function compare(a: Ymd, b: Ymd): number {
  return epochDay(a) - epochDay(b)
}

/** `count` `unit`s after `day`; null past the last day a date holds. */
function shifted(day: string, count: number, unit: RepeatUnit): string | null {
  const from = parse(day)
  if (unit === 'day' || unit === 'week') {
    const days = epochDay(from) + count * (unit === 'week' ? 7 : 1)
    return days > epochDay(LAST) ? null : key(fromEpochDay(days))
  }
  const index = from.year * 12 + from.month - 1 + count * (unit === 'year' ? 12 : 1)
  const year = Math.floor(index / 12)
  const month = (index % 12) + 1
  if (year > LAST.year) return null
  const found = { year, month, day: Math.min(from.day, daysInMonth(year, month)) }
  return compare(found, LAST) > 0 ? null : key(found)
}

function calendarSlot(startsOn: string, rule: RepeatRule, after: string): string | null {
  const start = parse(startsOn)
  const past = parse(after)
  let k: number
  if (rule.unit === 'day' || rule.unit === 'week') {
    const step = rule.every * (rule.unit === 'week' ? 7 : 1)
    k = Math.max(1, Math.floor((epochDay(past) - epochDay(start)) / step) + 1)
  } else {
    const months = rule.every * (rule.unit === 'year' ? 12 : 1)
    const apart = (past.year - start.year) * 12 + past.month - start.month
    // One slot early at most: a clamped month end may still be on or before `after`.
    k = Math.max(1, Math.floor(apart / months))
  }
  for (;;) {
    const slot = shifted(startsOn, k * rule.every, rule.unit)
    if (slot === null || slot > after) return slot
    k += 1
  }
}

/**
 * The next entry's day after one closed (done or skipped) on `closedOn` that
 * was planned for `scheduledOn`; null past the last day a date holds.
 */
export function nextOn(
  rule: RepeatRule,
  startsOn: string,
  scheduledOn: string | null,
  closedOn: string,
): string | null {
  if (rule.anchor === 'done') return shifted(closedOn, rule.every, rule.unit)
  const after = scheduledOn && scheduledOn > closedOn ? scheduledOn : closedOn
  return calendarSlot(startsOn, rule, after)
}

const UNIT_WORDS: Record<RepeatUnit, [string, string]> = {
  day: ['day', 'days'],
  week: ['week', 'weeks'],
  month: ['month', 'months'],
  year: ['year', 'years'],
}

/** `every 3 months`, `every year`. */
export function repeatText(rule: Pick<RepeatRule, 'every' | 'unit'>): string {
  const [one, many] = UNIT_WORDS[rule.unit]
  return rule.every === 1 ? `every ${one}` : `every ${rule.every} ${many}`
}
