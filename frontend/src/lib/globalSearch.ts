import {
  createApiSearchSource,
  type GlobalSearchSource,
  type NavEntry,
  navSearchSource,
} from '@inator/ui-kit/v2'
import { searchRequest } from '../api/client'

// The "/" dialog's sources: the backend's providers (app/application/search.py),
// in its order, then the menu's pages, matched here without a request.
export function searchSources(pages: readonly NavEntry[]): GlobalSearchSource[] {
  return [
    createApiSearchSource({
      request: searchRequest,
      scopes: [
        { key: 'things', label: 'Things' },
        { key: 'places', label: 'Places' },
        { key: 'lists', label: 'Lists' },
        { key: 'classes', label: 'Classes' },
      ],
    }),
    navSearchSource(pages),
  ]
}

const LAYOUTS = { a: 'palette', b: 'preview', c: 'inline' } as const
const KEY = 'thinginator.search-layout'

/** WIP preview only, gone once a layout is picked: `?search=a|b|c`, kept for the tab. */
export function searchLayout(query: unknown): 'palette' | 'preview' | 'inline' {
  const asked =
    typeof query === 'string' && query in LAYOUTS ? (query as keyof typeof LAYOUTS) : null
  if (asked) sessionStorage.setItem(KEY, asked)
  const kept = (asked ?? sessionStorage.getItem(KEY)) as keyof typeof LAYOUTS | null
  return (kept && LAYOUTS[kept]) || 'palette'
}
