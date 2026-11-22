import {
  createApiSearchSource,
  type GlobalSearchSource,
  type NavEntry,
  navSearchSource,
} from '@inator/ui-kit/v2'
import { searchRequest } from '../api/client'

// The "/" dialog's sources: the backend's providers (app/application/search.py),
// in its order (Gone last), then the menu's pages, matched here without a request.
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
