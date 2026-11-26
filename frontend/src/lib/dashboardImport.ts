import type { DashboardsDefinition, DashboardsImportInput } from '../api/contracts'
import { asAllPages, isAllPages } from './dashboardJson'

// Import's plan: the pages of a file (a page's own, or all pages), each with
// what Import does with it (add it, replace the page of its name, or skip
// it) and who sees it, as `POST /dashboards/import-pages` takes it.

export type Scope = 'shared' | 'personal'
export type Mode = 'add' | 'replace' | 'skip'
type Held = DashboardsDefinition['pages'][number]
type Json = Record<string, unknown>

const record = (value: unknown): Json | null =>
  value && typeof value === 'object' && !Array.isArray(value) ? (value as Json) : null

/** One page of the file, as Review shows it. */
export type FilePage = {
  index: number
  name: string
  cards: number
  // The scope the file gives it (a page's own file: the one Import offers first).
  scope: Scope
}

export type Read =
  | { state: 'empty' }
  | { state: 'error'; problem: string; line?: number; column?: number }
  | { state: 'ok'; file: unknown; pages: FilePage[] }

const NOT_PAGES = 'Not a page: a page has a name and cards; all pages, a list under pages'

/**
 * The file as Import reads it, from what the YAML reader gave (`parsed`): a
 * file of all pages, or a page's own as a file of that one page in `scope`.
 */
export function readFile(
  parsed: { value: unknown } | { problem: string; line?: number; column?: number },
  scope: Scope,
): Read {
  if (!('value' in parsed)) {
    if (!parsed.problem) return { state: 'empty' }
    // The line and column are said apart: "Line 9, column 16: bad
    // indentation" is "bad indentation" there.
    const problem = parsed.problem.replace(/^Line \d+, column \d+: /, '')
    return { state: 'error', problem, line: parsed.line, column: parsed.column }
  }
  const file = isAllPages(parsed.value) ? parsed.value : asAllPages(parsed.value, scope)
  const list = record(file)?.pages
  if (!Array.isArray(list) || !list.every((page) => record(page)))
    return { state: 'error', problem: NOT_PAGES }
  if (!list.length) return { state: 'error', problem: 'The file has no pages' }
  const pages = (list as Json[]).map((page, index) => ({
    index,
    name: typeof page.name === 'string' ? page.name : '',
    cards: Array.isArray(page.cards) ? page.cards.length : 0,
    scope: page.scope === 'personal' ? ('personal' as const) : ('shared' as const),
  }))
  return { state: 'ok', file, pages }
}

/** What names a page: its name, case and the spaces around it aside, as the server has it. */
const key = (name: string) => name.trim().toLowerCase()

/** The pages there (the member may change) a page of the file would replace in `scope`. */
export function sameName(held: Held[], name: string, scope: Scope): Held[] {
  return held.filter((page) => page.scope === scope && key(page.name) === key(name))
}

export type Row = { index: number; mode: Mode; scope: Scope }

/**
 * Whether page `index` of the file may replace in `scope`: exactly one page
 * there has its name, and no other page of the file replaces that one
 * already (the server would not know which of them it is).
 */
export function canReplace(
  rows: Row[],
  pages: FilePage[],
  held: Held[],
  index: number,
  scope: Scope,
): boolean {
  const page = pages[index]
  if (!page || sameName(held, page.name, scope).length !== 1) return false
  return !rows.some(
    (row, at) =>
      at !== index &&
      row.mode === 'replace' &&
      row.scope === scope &&
      key(pages[at]?.name ?? '') === key(page.name),
  )
}

/**
 * Each page's first plan: in the file's scope (one's own, for a member who
 * adds no shared page), replacing the page of its name there when it may
 * (the first page of the file of that name), else added.
 */
export function firstPlan(pages: FilePage[], held: Held[], canAddShared: boolean): Row[] {
  const rows: Row[] = []
  for (const page of pages) {
    const scope = canAddShared ? page.scope : 'personal'
    const mode = canReplace(rows, pages, held, page.index, scope) ? 'replace' : 'add'
    rows.push({ index: page.index, mode, scope })
  }
  return rows
}

/** The plan with page `index`'s scope changed: a replace it no longer may make becomes an add. */
export function withScope(
  rows: Row[],
  pages: FilePage[],
  held: Held[],
  index: number,
  scope: Scope,
): Row[] {
  return rows.map((row, at) => {
    if (at !== index) return row
    const mode =
      row.mode === 'replace' && !canReplace(rows, pages, held, index, scope) ? 'add' : row.mode
    return { ...row, scope, mode }
  })
}

/**
 * The body of the import: the file with only the pages imported (a skipped
 * one is not sent, so it is not read at all), each with its plan, and the
 * file's page each page sent is (`origin`), for the server's problems.
 */
export function importBody(
  file: unknown,
  rows: Row[],
): {
  body: Omit<DashboardsImportInput, 'definition'> & { definition: unknown }
  origin: number[]
} {
  const all = record(file)
  const list = Array.isArray(all?.pages) ? all.pages : []
  const kept = rows.filter((row) => row.mode !== 'skip')
  return {
    body: {
      definition: { ...all, pages: kept.map((row) => list[row.index]) },
      pages: kept.map(({ mode, scope }, index) => ({ index, mode, scope })),
    },
    origin: kept.map((row) => row.index),
  }
}

export function plural(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`
}
