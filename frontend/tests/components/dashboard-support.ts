// Dashboard v2 answers for the component tests: the workspace's "Home" and its cards.
import type { DashboardCard, DashboardCards, Dashboards } from '../../src/api/contracts'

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

/** A built-in card where the page draws it by default. */
export function builtin(
  key: NonNullable<DashboardCard['builtin_key']>,
  hidden = false,
): DashboardCard {
  const wide = key === 'recently_added' || key === 'places'
  return {
    key,
    kind: 'builtin',
    builtin_key: key,
    column: wide ? 'wide' : 'narrow',
    span: 'column',
    click_through: true,
    hidden,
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
