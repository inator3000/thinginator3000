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
 * Each page's first plan: in the file's scope (one's own, for a member who
 * adds no shared page), replacing the page of its name there when exactly
 * one is, else added.
 */
export function firstPlan(pages: FilePage[], held: Held[], canAddShared: boolean): Row[] {
  return pages.map((page) => {
    const scope = canAddShared ? page.scope : 'personal'
    const mode = sameName(held, page.name, scope).length === 1 ? 'replace' : 'add'
    return { index: page.index, mode, scope }
  })
}

/** The plan with a page's scope changed: a replace with no page there to replace becomes an add. */
export function withScope(row: Row, scope: Scope, held: Held[], name: string): Row {
  const mode = row.mode === 'replace' && sameName(held, name, scope).length !== 1 ? 'add' : row.mode
  return { ...row, scope, mode }
}

/** The body of the import: the file and each page's plan (a skipped page without scope). */
export function importBody(
  file: unknown,
  rows: Row[],
): Omit<DashboardsImportInput, 'definition'> & { definition: unknown } {
  return {
    definition: file,
    pages: rows.map(({ index, mode, scope }) =>
      mode === 'skip' ? { index, mode } : { index, mode, scope },
    ),
  }
}

export function plural(count: number, one: string, many = `${one}s`) {
  return `${count} ${count === 1 ? one : many}`
}
