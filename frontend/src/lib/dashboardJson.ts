import { isApiError } from '@inator/ui-kit/api'
import type { DashboardsDefinition } from '../api/contracts'

// A page as JSON (`{ name, cards }`), or all of them (`{ pages: [{ id?,
// name, scope, cards }] }`): read from the editor, the problems the server names, what
// a Save of all of them (or an import by name) does with the pages there,
// the name of an exported file.

export type Problem = { at: string; message: string }

/** The text as JSON, or where it stops being JSON ("Line 4: …"); `problem: ''` while empty. */
export function parseJson(text: string): { value: unknown } | { problem: string } {
  if (!text.trim()) return { problem: '' }
  try {
    return { value: JSON.parse(text) }
  } catch (error) {
    const message = error instanceof Error ? error.message : String(error)
    const at = /position (\d+)/.exec(message)
    const line = at ? text.slice(0, Number(at[1])).split('\n').length : null
    // "… in JSON at position 37 (line 3 column 5)": the line says where.
    const plain = message.replace(/ in JSON at position \d+.*$|\s*\(line \d+ column \d+\)$/, '')
    return { problem: line ? `Line ${line}: ${plain}` : plain }
  }
}

type Json = Record<string, unknown>
const record = (value: unknown): Json | null =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Json) : null

/** A file of all pages (`pages`), rather than one page's (`cards`). */
export function isAllPages(value: unknown): boolean {
  return Array.isArray(record(value)?.pages)
}

const named = (head: string, name: unknown) =>
  typeof name === 'string' && name ? `${head} “${name}”` : head

/** "Card 3 “RAM” · tile 2 · query": where a problem is in one page's cards. */
function inCards(path: unknown[], page: Json | null): string {
  if (path[0] !== 'cards' || typeof path[1] !== 'number') return path.join(' · ')
  const cards = page?.cards
  const card = record(Array.isArray(cards) ? cards[path[1]] : null)
  const head = named(`Card ${path[1] + 1}`, card?.title)
  // A card's shape is checked by its kind, which comes first ("query ·
  // aggregate"); the card's own search, "query", stays.
  const inside = path.length > 3 && path[2] === card?.kind ? path.slice(3) : path.slice(2)
  // ["tiles", 1, "field"] → "tile 2 · field"
  const rest: string[] = []
  for (const part of inside) {
    if (typeof part === 'number' && rest.at(-1) === 'tiles')
      rest[rest.length - 1] = `tile ${part + 1}`
    else rest.push(String(part))
  }
  return [head, ...rest].join(' · ')
}

/**
 * Where a problem is, said as the editor has it: "Card 3 “RAM” · tile 2 ·
 * query" in a page, "Page 2 “Garage” · Card 3 “RAM” · query" in all of them.
 */
function where(loc: unknown[], value: unknown): string {
  const path = loc.filter((part) => part !== 'body' && part !== 'definition')
  if (path[0] === 'delete') return 'Deleted pages'
  if (path[0] !== 'pages') return inCards(path, record(value)) || 'The page'
  if (typeof path[1] !== 'number') return 'The pages'
  const pages = record(value)?.pages
  const page = record(Array.isArray(pages) ? pages[path[1]] : null)
  const head = named(`Page ${path[1] + 1}`, page?.name)
  return path.length > 2 ? `${head} · ${inCards(path.slice(2), page)}` : head
}

/**
 * Where the key at `path` starts in `text` (JSON as it was sent): its offset,
 * or null when the text has no such key.
 */
function keyAt(text: string, path: unknown[]): number | null {
  let i = 0
  let found: number | null = null
  const space = () => {
    while (/\s/.test(text[i] ?? '')) i += 1
  }
  const string = () => {
    i += 1
    while (i < text.length && text[i] !== '"') i += text[i] === '\\' ? 2 : 1
    i += 1
  }
  const value = (at: unknown[]): void => {
    space()
    const open = text[i]
    if (open === '{' || open === '[') {
      i += 1
      for (let index = 0; ; index += 1) {
        space()
        if (text[i] === '}' || text[i] === ']' || i >= text.length) break
        let key: unknown = index
        if (open === '{') {
          const start = i
          string()
          key = JSON.parse(text.slice(start, i))
          const here = [...at, key]
          if (
            found === null &&
            here.length === path.length &&
            here.every((part, n) => part === path[n])
          )
            found = start
          space()
          i += 1 // :
        }
        value([...at, key])
        space()
        if (text[i] === ',') i += 1
      }
      i += 1
    } else if (open === '"') string()
    else while (i < text.length && !/[\s,}\]]/.test(text[i])) i += 1
  }
  value([])
  return found
}

/** A key the format does not have: "Line 2: Unknown field "version"", its place after the line. */
function unknownKey(loc: unknown[], value: unknown, text: string): Problem | null {
  const path = loc.filter((part) => part !== 'body' && part !== 'definition')
  const key = path.at(-1)
  if (typeof key !== 'string') return null
  // A page's file sent as a file of that one page: its keys are the page's.
  const offset =
    keyAt(text, path) ??
    (path[0] === 'pages' && path[1] === 0 && !isAllPages(parseValue(text))
      ? keyAt(text, path.slice(2))
      : null)
  const parent = path.slice(0, -1)
  const line = offset === null ? null : text.slice(0, offset).split('\n').length
  const place = parent.length ? where(['definition', ...parent], value) : ''
  return {
    at: [line ? `Line ${line}` : '', place].filter(Boolean).join(' · ') || 'The file',
    message: `Unknown field "${key}"`,
  }
}

const parseValue = (text: string) => {
  const parsed = parseJson(text)
  return 'value' in parsed ? parsed.value : null
}

/**
 * The server's 422 for `value` (written as `text`) as problems with their
 * places; null for any other failure.
 */
export function refused(error: unknown, value: unknown, text = ''): Problem[] | null {
  if (!isApiError(error) || error.status !== 422) return null
  const detail = (error.body as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) return null
  return detail.map(
    (item: { loc?: unknown[]; msg?: string; type?: string }) =>
      (item.type === 'extra_forbidden' && unknownKey(item.loc ?? [], value, text)) || {
        at: where(item.loc ?? [], value),
        message: item.msg ?? '',
      },
  )
}

type Held = DashboardsDefinition['pages'][number]
type Planned = {
  name: string
  scope: string
  // `matched`: a page there, by its name; `new`: added; `deleted`: left out.
  what: 'matched' | 'new' | 'deleted'
}
export type Plan = {
  pages: Planned[]
  // The ids of the pages deleted, as Save names them.
  remove: string[]
  // More than one page there for a page by its name: the server says which.
  unclear: boolean
}

/** What names a page: its scope and name, case and the spaces around it aside, as the server has it. */
const key = (scope: unknown, name: unknown) =>
  typeof name === 'string' ? `${String(scope)}\n${name.trim().toLowerCase()}` : null

/**
 * What saving `value` does with the pages of `held`, as the server does it.
 * A page without an id (or any, `ids: false`: an import) is the page there
 * of its name and scope when only one is and no id names it; else it is new.
 * A page there that none is is deleted (`deletes`: Edit all pages). `scope`:
 * the scope every page of the file takes (an import all just for me).
 */
export function plan(
  held: Held[],
  value: unknown,
  { ids = true, deletes = true, scope }: { ids?: boolean; deletes?: boolean; scope?: string } = {},
): Plan {
  const list = record(value)?.pages
  const pages = (Array.isArray(list) ? list : []).map(record)
  const given = (page: Json | null) => (ids && typeof page?.id === 'string' ? page.id : null)
  const named = new Set(pages.map(given).filter(Boolean))
  const candidates = new Map<string, Held[]>()
  for (const page of held) {
    const at = key(page.scope, page.name)
    if (at && !named.has(page.id ?? '')) candidates.set(at, [...(candidates.get(at) ?? []), page])
  }
  const wanting = new Map<string, number[]>()
  pages.forEach((page, index) => {
    const at = given(page) ? null : key(scope ?? page?.scope, page?.name)
    if (at && candidates.has(at)) wanting.set(at, [...(wanting.get(at) ?? []), index])
  })
  const matched = new Map<number, Held>()
  let unclear = false
  for (const [at, indexes] of wanting) {
    const found = candidates.get(at) ?? []
    if (found.length === 1 && indexes.length === 1) matched.set(indexes[0], found[0])
    else unclear = true
  }
  const kept = new Set([...named, ...[...matched.values()].map((page) => page.id)])
  const planned: Planned[] = pages.flatMap((page, index) =>
    given(page)
      ? []
      : [
          {
            name: String(page?.name ?? ''),
            scope: String(scope ?? page?.scope ?? ''),
            what: matched.has(index) ? ('matched' as const) : ('new' as const),
          },
        ],
  )
  const gone = deletes ? held.filter((page) => !kept.has(page.id)) : []
  return {
    pages: [
      ...planned,
      ...gone.map((page) => ({ name: page.name, scope: page.scope, what: 'deleted' as const })),
    ],
    remove: gone.map((page) => page.id).filter((id): id is string => Boolean(id)),
    unclear,
  }
}

/** A page's file as a file of all pages of that one page, in `scope`; null when it is no page. */
export function asAllPages(value: unknown, scope: string): unknown {
  const page = record(value)
  if (!page) return null
  // Keys a page does not have stay where they were, refused there.
  const { name, cards, ...rest } = page
  return { ...rest, pages: [{ name, cards, scope }] }
}

/** All pages for a file: without ids, which say nothing in another workspace. */
export function exported(definition: DashboardsDefinition) {
  return { pages: definition.pages.map(({ id: _id, ...page }) => page) }
}

/** "Garage & tools" → "Garage & tools.dashboard.json"; what a file name may not hold, a dash. */
export function fileName(name: string) {
  // biome-ignore lint/suspicious/noControlCharactersInRegex: control characters are what it removes
  const safe = name.replace(/[\u0000-\u001f/\\:*?"<>|]+/g, '-').trim()
  return `${safe || 'dashboard'}.dashboard.json`
}

/** JSON as Edit JSON shows it: two spaces, a final newline. */
export function pretty(value: unknown): string {
  return `${JSON.stringify(value, null, 2)}\n`
}
