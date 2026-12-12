import type { IconName } from '@inator3000/ui-kit/v2'

// A dashboard card's header icon: its own (`icon` on the card, a name of the
// kit's icon set or one emoji, drawn by the kit's IconGlyph) or else the one
// its kind draws, which these name.

type CardKind = 'query' | 'group' | 'chart'

/** The icon a card draws unless it has one: a search's magnifier, a chart's bars, the warranty and maintenance formats'; tiles, places, needs attention, classes and a group none. */
export function defaultCardIcon(kind: CardKind, aggregate?: string | null): IconName | null {
  if (kind === 'chart') return 'stats'
  if (kind !== 'query') return null
  if (aggregate === 'warranty') return 'warranty'
  if (aggregate === 'due') return 'maintenance'
  if (['tiles', 'places', 'missing', 'classes'].includes(aggregate ?? '')) return null
  return 'search'
}

/** First in the picker: what a card about Things is most likely about. */
export const SUGGESTED_CARD_ICONS: readonly IconName[] = [
  'search',
  'inventory',
  'storage',
  'places',
  'maintenance',
  'warranty',
  'price',
  'tag',
  'categories',
  'date',
  'photo',
  'document',
  'note',
  'part',
  'favourite',
  'flag',
  'stats',
  'reports',
  'tasks',
  'lists',
  'archive',
  'home',
  'people',
  'lock',
  'car',
  'bike',
  'tools',
  'power',
  'laptop',
  'monitor',
  'book',
  'clothes',
  'gift',
  'kitchen',
  'shipping',
]
