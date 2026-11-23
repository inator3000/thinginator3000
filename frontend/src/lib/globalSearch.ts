import {
  createApiSearchSource,
  type GlobalSearchHints,
  type GlobalSearchSource,
  type GlobalSearchToken,
  type NavEntry,
  navSearchSource,
} from '@inator/ui-kit/v2'
import { searchRequest } from '../api/client'
import type { BuiltinClass, PlaceNode, Tag, ThingClass, ThingList } from '../api/contracts'
import {
  builtinSections,
  highlightTokens,
  type QueryVocabulary,
  queryWords,
  startingKeys,
  suggestions,
} from './thingQuery'
// The Things box's colours for the painted field (`thingColours`), with the dialog that uses them.
import '../styles/query-colors.css'

// The scopes the Things language is typed in: All, Things and Places.
const THINGS_SCOPES = new Set<string | null>([null, 'things', 'places'])
const SUGGESTED = 6

// What the dialog completes from and its saved searches: read again each
// time it opens on the empty field, so a new class or list is offered.
let reading: Promise<{ vocabulary: QueryVocabulary; saved: ThingList[] }> | null = null

function readWorkspace() {
  const read = <T>(route: string) => searchRequest<T>(route, {})
  reading = Promise.all([
    // Each read on its own: one failing leaves the others, and the keys are offered anyway.
    read<{ items: ThingClass[] }>('/classes').catch(() => ({ items: [] as ThingClass[] })),
    read<Tag[]>('/things/tags').catch(() => [] as Tag[]),
    read<{ items: PlaceNode[] }>('/places/tree').catch(() => ({ items: [] as PlaceNode[] })),
    read<{ items: ThingList[] }>('/lists').catch(() => null),
    read<{ items: BuiltinClass[] }>('/classes/builtin').catch(() => null),
  ]).then(([classes, tags, tree, lists, builtins]) => ({
    vocabulary: {
      classes: classes.items.map((item) => ({ name: item.name, fields: item.fields })),
      tags: tags.map((item) => item.name),
      places: [...new Set(tree.items.map((item) => item.name))],
      lists: lists ? lists.items.map((item) => item.name) : [],
      sections: builtins ? builtinSections(builtins.items) : {},
    },
    saved: lists ? lists.items.filter((item) => item.kind === 'dynamic') : [],
  }))
  // A failed read is tried again on the next ask.
  reading.catch(() => {
    reading = null
  })
  return reading
}

/** The Things language's hints: its keys on the empty field, then what
 * the Things page's search box offers at the caret (`cla` → `class:`,
 * `class:` → the workspace's classes). */
export async function thingHints(
  text: string,
  { caret, scope }: { caret: number; scope: string | null },
): Promise<GlobalSearchHints> {
  if (!THINGS_SCOPES.has(scope)) return {}
  if (!text.trim()) return { chips: startingKeys() }
  const { vocabulary } = await (reading ?? readWorkspace())
  return { completions: suggestions(text, caret, vocabulary, SUGGESTED) }
}

/** The query in the Things box's colours (`highlightTokens`, styles/query-colors.css):
 * its keys, operators and values; plain words stay plain. */
export function thingColours(text: string): GlobalSearchToken[] {
  return highlightTokens(text)
    .filter((token) => token.kind !== 'text' && token.kind !== 'space')
    .map(({ start, end, kind }) => ({ start, end, className: `t-q-${kind}` }))
}

/** The empty field's saved searches: the workspace's dynamic lists. */
const savedSearches: GlobalSearchSource = {
  scopes: [],
  empty: true,
  async search(text, { scope }) {
    if (text || scope) return []
    const { saved } = await readWorkspace()
    const hits = saved.map((one) => ({
      id: String(one.id),
      title: one.name,
      url: `/things?list=${one.id}`,
      subtitle: one.q || null,
      icon: 'lists',
    }))
    return hits.length ? [{ key: 'saved', label: 'Saved searches', hits, total: hits.length }] : []
  },
}

// The "/" dialog's sources: the backend's providers (app/application/search.py),
// in its order (Wanted, then Gone last), with the Things language's hints; the saved
// searches on the empty field; then the menu's pages, without a request, off
// the empty field in All and matched by a text's plain words (`class:server
// set` finds Settings).
export function searchSources(pages: readonly NavEntry[]): GlobalSearchSource[] {
  return [
    {
      ...createApiSearchSource({
        request: searchRequest,
        scopes: [
          { key: 'things', label: 'Things' },
          { key: 'places', label: 'Places' },
          { key: 'lists', label: 'Lists' },
          { key: 'classes', label: 'Classes' },
        ],
      }),
      suggest: thingHints,
      highlight: thingColours,
    },
    savedSearches,
    navSearchSource(pages, { empty: 'scope', words: queryWords }),
  ]
}
