// The Things Filters panel's keys beyond Class, Status, Tag and the places
// (ThingsView): Incomplete, Photo, Maintenance and the From/To ranges,
// each read from the query's own top-level terms and written back as one
// term, so the panel and the search field say the same (docs/reference/query-language.md).
// Apart from thingQuery so that only the Things page loads it.
import {
  type KeyTerm,
  type QueryToken,
  tidied,
  tokenize,
  topTerms,
  withoutTerms,
} from './thingQuery'

/** The query's top-level `key:value` terms (`is:incomplete`, `has:photo`): one value, any case. */
function flagTerms(text: string, key: string, value: string): KeyTerm[] {
  return topTerms(text, key).filter(
    (term) => term.op === ':' && !term.raw.startsWith('"') && term.raw.toLowerCase() === value,
  )
}

/** Whether the query has a top-level `key:value` (`is:incomplete`): what a
 * checkbox of the Filters panel shows. */
export function queryFlag(text: string, key: string, value: string): boolean {
  return flagTerms(text, key, value).length > 0
}

/** The query with its top-level `key:value` terms taken out and, `on`, one put in at the end. */
export function withQueryFlag(text: string, key: string, value: string, on: boolean): string {
  const out = withoutTerms(text, flagTerms(text, key, value))
  return on ? [out, `${key}:${value}`].filter(Boolean).join(' ') : out
}

/** What the Photo filter shows: '' any, `has:photo` with one, `-has:photo` without. */
export type PhotoShown = '' | 'with' | 'without'

/** The top-level `-has:photo` terms (`-` right before it, not `--`). */
function withoutPhotoTerms(text: string): KeyTerm[] {
  return topTerms(text, 'has', true).filter(
    (term) => term.op === ':' && term.raw.toLowerCase() === 'photo',
  )
}

/** With for a top-level `has:photo`, Without for a `-has:photo`; Any for
 * neither, and for both (no one of the three says that). */
export function queryPhoto(text: string): PhotoShown {
  const withPhoto = queryFlag(text, 'has', 'photo')
  const without = withoutPhotoTerms(text).length > 0
  if (withPhoto === without) return ''
  return withPhoto ? 'with' : 'without'
}

/** The query with its top-level `has:photo` and `-has:photo` terms replaced
 * by the one `shown` says, at the end; none for Any. */
export function withQueryPhoto(text: string, shown: PhotoShown): string {
  const out = withoutTerms(text, [...flagTerms(text, 'has', 'photo'), ...withoutPhotoTerms(text)])
  const term = shown === 'with' ? 'has:photo' : shown === 'without' ? '-has:photo' : ''
  return [out, term].filter(Boolean).join(' ')
}

/** What the Maintenance filter shows: `maintenance:*` planned, `:due`, `:overdue`, `!maintenance` none. */
export type MaintenanceShown = '' | 'planned' | 'due' | 'overdue' | 'none'

/** The top-level `!key` (and `!key:*`) terms: none of the key. */
function noneTerms(text: string, key: string): KeyTerm[] {
  const tokens = tokenize(text).filter((token) => token.kind !== 'space')
  const piece = (index: number) => {
    const token = tokens[index]
    return token ? text.slice(token.start, token.end) : ''
  }
  const out: KeyTerm[] = []
  let depth = 0
  tokens.forEach((token, index) => {
    if (token.kind === 'logic' && piece(index) === '(') depth += 1
    if (token.kind === 'logic' && piece(index) === ')') depth -= 1
    if (depth !== 0 || token.kind !== 'op' || piece(index) !== '!') return
    const named = tokens[index + 1]
    if (named?.kind !== 'key' || piece(index + 1).toLowerCase() !== key) return
    if (tokens[index + 2]?.kind === 'dot') return
    const filled = piece(index + 2) === ':' && piece(index + 3) === '*'
    const last = filled ? index + 3 : index + 1
    const before = tokens[index - 1]
    if (before && before.kind === 'logic' && before.end === token.start) return
    if (piece(index - 1) === 'OR' || piece(last + 1) === 'OR') return
    const end = (tokens[last] as QueryToken).end
    out.push({ op: '!', raw: '', start: token.start, end })
  })
  return out
}

export function queryMaintenance(text: string): MaintenanceShown {
  const terms = topTerms(text, 'maintenance').filter((term) => term.op === ':')
  const none = noneTerms(text, 'maintenance')
  if (none.length && !terms.length) return 'none'
  if (terms.length !== 1 || none.length) return ''
  const value = (terms[0] as KeyTerm).raw.toLowerCase()
  if (value === '*') return 'planned'
  return value === 'due' || value === 'overdue' ? value : ''
}

/** The query with its top-level `maintenance:` and `!maintenance` terms
 * replaced by the one `shown` says, at the end; none for ''. */
export function withQueryMaintenance(text: string, shown: MaintenanceShown): string {
  const out = withoutTerms(text, [
    ...topTerms(text, 'maintenance'),
    ...noneTerms(text, 'maintenance'),
  ])
  const term =
    shown === 'none'
      ? '!maintenance'
      : shown === 'planned'
        ? 'maintenance:*'
        : shown
          ? `maintenance:${shown}`
          : ''
  return [out, term].filter(Boolean).join(' ')
}

/** A From/To filter's two ends (`yyyy-MM-dd`, or an amount for price), '' for an open end. */
export interface QueryRange {
  from: string
  to: string
}

const RANGE_OPS = [':', '=', '>=', '>', '<=', '<'] as const
const DATE_VALUE = /^(\d{4})(?:-(\d{2})(?:-(\d{2}))?)?$/u
const AMOUNT_VALUE = /^\d+(?:\.\d+)?$/u
const pad = (value: number) => String(value).padStart(2, '0')
const isoDay = (date: Date) =>
  `${date.getUTCFullYear()}-${pad(date.getUTCMonth() + 1)}-${pad(date.getUTCDate())}`

/** The first and the last day a written date covers (`2025`, `2025-06`, `2025-06-14`), or null. */
function dateBounds(value: string): [string, string] | null {
  const match = DATE_VALUE.exec(value)
  if (!match) return null
  const year = Number(match[1])
  const month = match[2] === undefined ? null : Number(match[2])
  const day = match[3] === undefined ? null : Number(match[3])
  if (month !== null && (month < 1 || month > 12)) return null
  if (month === null) return [`${year}-01-01`, `${year}-12-31`]
  const last = new Date(Date.UTC(year, month, 0)).getUTCDate()
  if (day === null) return [`${year}-${pad(month)}-01`, `${year}-${pad(month)}-${pad(last)}`]
  if (day < 1 || day > last) return null
  return [value, value]
}

/** The day `days` from `day` (`yyyy-MM-dd`). */
function dayFrom(day: string, days: number): string {
  const date = new Date(`${day}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return isoDay(date)
}

/** The ends one term on a range key says, or null for one two fields cannot say. */
function termRange(term: KeyTerm, amount: boolean): Partial<QueryRange> | null {
  if (term.raw.startsWith('"')) return null
  const bounds = (value: string): [string, string] | null =>
    amount ? (AMOUNT_VALUE.test(value) ? [value, value] : null) : dateBounds(value)
  if (term.op === ':' || term.op === '=') {
    const dots = term.raw.indexOf('..')
    if (dots >= 0) {
      const low = bounds(term.raw.slice(0, dots))
      const high = bounds(term.raw.slice(dots + 2))
      return low && high ? { from: low[0], to: high[1] } : null
    }
    const one = bounds(term.raw)
    return one ? { from: one[0], to: one[1] } : null
  }
  const one = bounds(term.raw)
  if (!one) return null
  if (term.op === '>=') return { from: one[0] }
  if (term.op === '<=') return { to: one[1] }
  // An amount has no "next" one the fields could say.
  if (amount) return null
  return term.op === '>' ? { from: dayFrom(one[1], 1) } : { to: dayFrom(one[0], -1) }
}

/** What the From/To filter of `key` (`bought`, `warranty`, `added`, `changed`,
 * `price`) shows: the ends its top-level terms say together, or both empty
 * for any term two fields cannot say (a relative date, a currency, `*`). */
export function queryRange(text: string, key: string): QueryRange {
  const none = { from: '', to: '' }
  const terms = topTerms(text, key, false, RANGE_OPS)
  const out: QueryRange = { ...none }
  for (const term of terms) {
    const ends = termRange(term, key === 'price')
    if (!ends) return none
    for (const side of ['from', 'to'] as const) {
      const end = ends[side]
      if (end === undefined) continue
      if (out[side]) return none
      out[side] = end
    }
  }
  return out
}

/** The query with the top-level terms on `key` replaced by the one `range`
 * says (`key:a..b`, `key:a` for one day, `key>=a`, `key<=b`, none for an open
 * range), where the first of them stood, else at the end. */
export function withQueryRange(text: string, key: string, range: QueryRange): string {
  const terms = topTerms(text, key, false, RANGE_OPS)
  const { from, to } = range
  const term =
    from && to
      ? `${key}:${from === to ? from : `${from}..${to}`}`
      : from
        ? `${key}>=${from}`
        : to
          ? `${key}<=${to}`
          : ''
  if (!terms.length) return [text.trim(), term].filter(Boolean).join(' ')
  let out = text
  for (let index = terms.length - 1; index >= 0; index -= 1) {
    const found = terms[index] as KeyTerm
    out = `${out.slice(0, found.start)}${index === 0 ? term : ''}${out.slice(found.end)}`
  }
  return tidied(out)
}
