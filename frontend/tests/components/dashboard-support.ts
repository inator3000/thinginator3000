// Dashboard v2 answers for the component tests: the workspace's "Home" and its cards.
import type {
  DashboardCard,
  DashboardCardResult,
  DashboardCards,
  Dashboards,
} from '../../src/api/contracts'

const HOME = { id: 'home', name: 'Home', scope: 'shared', can_edit: true } as const

export function dashboardsBody(canEdit = true): Dashboards {
  return { dashboards: [{ ...HOME, can_edit: canEdit }], last_id: null, can_add_shared: canEdit }
}

export function cardsBody(cards: DashboardCard[], canEdit = true): DashboardCards {
  return { dashboard: { ...HOME, can_edit: canEdit }, cards, can_edit: canEdit }
}

const result = (things: number) => ({ things })

/** The Counts group as 0030 and a new dashboard have it, with these counts. */
export function countsGroup(counts: {
  things: number
  places: number
  wanted: number
  gone: number
  week?: number
  top?: number
}): DashboardCard {
  return {
    key: 'counts-id',
    id: 'counts-id',
    kind: 'group',
    title: null,
    column: 'wide',
    span: 'row',
    click_through: true,
    hidden: false,
    tiles: [
      {
        id: 't1',
        label: 'Things',
        query: '-is:place',
        aggregate: 'count',
        note: '+{n} this week',
        note_query: '-is:place added>-7d',
        note_count: counts.week ?? 0,
        result: result(counts.things),
      },
      {
        id: 't2',
        label: 'Places',
        query: 'is:place',
        aggregate: 'count',
        note: '{n} top level',
        note_query: 'is:place !place',
        note_count: counts.top ?? 0,
        result: result(counts.places),
      },
      {
        id: 't3',
        label: 'Wanted',
        query: 'status:wanted -is:place',
        aggregate: 'count',
        tone: 'brand',
        note: 'to get later',
        result: result(counts.wanted),
      },
      {
        id: 't4',
        label: 'Gone',
        query: 'status:gone -is:place',
        aggregate: 'count',
        note: 'sold, given, thrown',
        result: result(counts.gone),
      },
    ],
  }
}

export const BUILTIN_KEYS = [
  'recently_added',
  'places',
  'paid',
  'warranties_ending',
  'maintenance_due',
  'needs_attention',
  'classes',
] as const
type BuiltinKey = (typeof BUILTIN_KEYS)[number]

const HOME_CARDS: Record<BuiltinKey, Partial<DashboardCard> & { result: DashboardCardResult }> = {
  recently_added: {
    title: 'Recently added',
    query: '-is:place sort:added:desc',
    aggregate: 'tiles',
    top_n: 10,
    result: { things: 0, rows: [] },
  },
  places: {
    title: 'Places',
    query: 'is:place !place sort:name',
    aggregate: 'places',
    top_n: 20,
    result: { things: 0, rows: [] },
  },
  paid: {
    title: 'What it cost',
    query: 'status:owned',
    aggregate: 'sum',
    field: 'price',
    field_label: 'Price',
    result: { things: 0, valued: 0, lines: [] },
  },
  warranties_ending: {
    title: 'Warranties ending',
    query: 'status:owned warranty:-7d..+30d sort:warranty',
    aggregate: 'warranty',
    top_n: 8,
    result: { things: 0, rows: [], soon_days: 30 },
  },
  maintenance_due: {
    title: 'Maintenance due',
    query: 'status:owned',
    aggregate: 'due',
    top_n: 8,
    result: { things: 0, due: 0, overdue: 0, entries: [] },
  },
  needs_attention: {
    title: 'Needs attention',
    query: 'status:owned',
    aggregate: 'missing',
    top_n: 5,
    result: { things: 0, rows: [], has_classes: false },
  },
  classes: {
    title: 'Classes',
    query: '',
    aggregate: 'classes',
    top_n: 6,
    result: { things: 0, classes: [], class_count: 0 },
  },
}

/**
 * A built-in card as a new Home has it (a query card of its format), where
 * the page draws it by default; its id is the built-in's key. `result`
 * replaces what it shows (nothing, by default).
 */
export function builtin(
  key: BuiltinKey,
  hidden = false,
  result?: Partial<DashboardCardResult>,
): DashboardCard {
  const card = HOME_CARDS[key]
  return {
    key,
    id: key,
    kind: 'query',
    field: null,
    top_n: null,
    column: key === 'recently_added' || key === 'places' ? 'wide' : 'narrow',
    span: 'column',
    click_through: true,
    hidden,
    ...card,
    result: { ...card.result, ...result },
  }
}
