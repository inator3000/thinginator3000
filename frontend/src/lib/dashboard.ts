import type { IconName } from '@inator/ui-kit/v2'
import type { Dashboard, DashboardCard, DashboardCardResult, DashboardTile } from '../api/contracts'
import { formatMoney } from './currency'

/** What a query card does with its Things: a figure, a list, or a format. */
export type Aggregate = NonNullable<DashboardCard['aggregate']>
/** The wide column (tiles and rows of Things) or the narrow one beside it (totals, short lists). */
export type Column = DashboardCard['column']
/** One column, or the whole row. */
type Span = DashboardCard['span']

/**
 * The formats: the search's Things as photo tiles, as
 * places with what is in them, with their warranty's end, their maintenance
 * due, what their classes miss, or the classes they are in.
 */
const FORMATS = ['tiles', 'places', 'warranty', 'due', 'missing', 'classes'] as const
export type Format = (typeof FORMATS)[number]

export function isFormat(aggregate: Aggregate | null | undefined): aggregate is Format {
  return (FORMATS as readonly string[]).includes(aggregate ?? '')
}

/** What shows as a list (the wide column); a figure or a short list goes in the narrow one. */
const WIDE_AGGREGATES: ReadonlySet<Aggregate> = new Set(['top', 'rows', 'tiles', 'places'])

export function aggregateColumn(aggregate: Aggregate): Column {
  return WIDE_AGGREGATES.has(aggregate) ? 'wide' : 'narrow'
}

/** A card Add card fills in whole: a search, what it does with it, its title, field, N and icon. */
export interface CardPreset {
  key: string
  title: string
  query: string
  aggregate: Aggregate
  field?: string
  topN?: number
  // Its own header icon; none: its kind's.
  icon?: IconName
}

/**
 * The dashboard's built-in cards, each a search in its format, as a new Home
 * has them (the server's `home`) and Add card offers them. Warranties
 * ending names no window: the server lists the workspace's own (Settings).
 */
export const BUILT_IN_CARDS: readonly CardPreset[] = [
  {
    key: 'preset:added',
    title: 'Recently added',
    query: '-is:place sort:added:desc',
    aggregate: 'tiles',
    topN: 10,
  },
  {
    key: 'preset:places',
    title: 'Places',
    query: 'is:place !place sort:name',
    aggregate: 'places',
    topN: 20,
    icon: 'storage',
  },
  {
    key: 'preset:paid',
    title: 'What it cost',
    query: 'status:owned',
    aggregate: 'sum',
    icon: 'price',
  },
  {
    key: 'preset:warranties',
    title: 'Warranties ending',
    query: 'status:owned sort:warranty',
    aggregate: 'warranty',
    topN: 8,
  },
  {
    key: 'preset:due',
    title: 'Maintenance due',
    query: 'status:owned',
    aggregate: 'due',
    topN: 8,
  },
  {
    key: 'preset:attention',
    title: 'Needs attention',
    query: 'status:owned',
    aggregate: 'missing',
    topN: 5,
    icon: 'warning',
  },
  {
    key: 'preset:classes',
    title: 'Classes',
    query: '',
    aggregate: 'classes',
    topN: 6,
    icon: 'categories',
  },
]

/** How many a top, rows or a format shows at most (the server's `TOP_MAX`). */
export const TOP_MAX = 20

/**
 * How many a top, rows or a format shows unless told: as many as the
 * built-in card of that format shows, ten otherwise.
 */
export function defaultTopN(aggregate: Aggregate): number {
  return BUILT_IN_CARDS.find((card) => card.aggregate === aggregate)?.topN ?? 10
}

/** The cards a dashboard holds at most (the server's cap). */
export const MAX_CARDS = 24

/**
 * What the page shows when the dashboard's cards could not be read: once
 * the board is read, the Counts group and the built-in cards of its
 * figures (all but Places, which the board does not hold).
 */
export function defaultCards(summary?: Dashboard | null): DashboardCard[] {
  return summary ? [countsGroup(summary), ...boardCards(summary)] : []
}

/** The Counts group a new dashboard has, its figures the board's. */
function countsGroup(summary: Dashboard): DashboardCard {
  const tile = (
    id: string,
    label: string,
    query: string,
    things: number,
    note: string,
    extra: Partial<DashboardTile> = {},
  ): DashboardTile => ({ id, label, query, aggregate: 'count', note, result: { things }, ...extra })
  return {
    key: 'counts',
    id: 'counts',
    kind: 'group',
    title: null,
    column: 'wide',
    span: 'row',
    click_through: true,
    hidden: false,
    tiles: [
      tile('things', 'Things', '-is:place', summary.things, '+{n} this week', {
        note_count: summary.added_last_7_days,
      }),
      tile('places', 'Places', 'is:place', summary.places, '{n} top level', {
        note_count: summary.top_level_places,
      }),
      tile(
        'wanted',
        'Wanted',
        'status:wanted -is:place',
        summary.status_counts.wanted,
        'to get later',
        {
          tone: 'brand',
        },
      ),
      tile(
        'gone',
        'Gone',
        'status:gone -is:place',
        summary.status_counts.gone,
        'sold, given, thrown',
      ),
    ],
  }
}

/** The built-in cards as the board has their figures, in its order. */
function boardCards(summary: Dashboard): DashboardCard[] {
  const results: Record<string, DashboardCardResult> = {
    'preset:added': {
      things: summary.recently_added.length,
      rows: summary.recently_added.map((thing) => ({ thing })),
    },
    'preset:paid': {
      things: summary.things,
      valued: summary.paid_by_currency.reduce((sum, line) => sum + line.things, 0),
      lines: summary.paid_by_currency.map((line) => ({
        currency: line.currency,
        amount: line.total,
        things: line.things,
      })),
    },
    'preset:warranties': {
      things: summary.warranties_ending.length,
      rows: summary.warranties_ending.map((item) => ({ thing: item.thing })),
      soon_days: summary.warranty_soon_days,
    },
    'preset:due': {
      things: summary.maintenance_due_count,
      due: summary.maintenance_due_count,
      overdue: summary.maintenance_overdue_count,
      entries: summary.maintenance_due,
    },
    'preset:attention': {
      things: summary.needs_attention_count,
      rows: summary.needs_attention.map((thing) => ({ thing })),
      has_classes: summary.classes.length > 0,
    },
    'preset:classes': {
      things: summary.things,
      classes: summary.classes
        .slice(0, 6)
        .map((one) => ({ id: one.id, name: one.name, things: one.things_count })),
      class_count: summary.classes.length,
    },
  }
  return BUILT_IN_CARDS.flatMap((preset) => {
    const result = results[preset.key]
    if (!result) return []
    return [
      {
        key: preset.key,
        id: preset.key,
        kind: 'query',
        title: preset.title,
        query: preset.query,
        aggregate: preset.aggregate,
        field: preset.aggregate === 'sum' ? 'price' : null,
        top_n: preset.topN ?? null,
        icon: preset.icon ?? null,
        column: aggregateColumn(preset.aggregate),
        span: 'column',
        click_through: true,
        hidden: false,
        result,
      },
    ]
  })
}

/** What a card is called in Customize: its title, a group's tiles. */
export function cardTitle(card: DashboardCard): string {
  if (card.title) return card.title
  if (card.kind === 'group') return card.tiles?.map((tile) => tile.label).join(' · ') || 'Group'
  return 'Things'
}

/** The Things page of a search: where a card or a tile opens. */
export function thingsLink(query: string | null | undefined) {
  return { path: '/things', query: { q: query ?? '' } }
}

/** A card's place on the dashboard, as Customize drafts it and the layout saves it. */
export interface Placed {
  key: string
  column: Column
  span: Span
  hidden: boolean
}

export function placed(card: DashboardCard): Placed {
  return { key: card.key, column: card.column, span: card.span, hidden: card.hidden ?? false }
}

/**
 * The dashboard as bands, top to bottom: a card across the row on its own,
 * the cards between two such in two columns (each in its order). A phone
 * reads a band's wide column, then its narrow one.
 */
export type Band =
  | { kind: 'row'; key: string }
  | { kind: 'columns'; wide: string[]; narrow: string[] }

export function bands(items: readonly Placed[]): Band[] {
  const out: Band[] = []
  let open: Extract<Band, { kind: 'columns' }> | null = null
  for (const item of items) {
    if (item.span === 'row') {
      out.push({ kind: 'row', key: item.key })
      open = null
      continue
    }
    if (!open) {
      open = { kind: 'columns', wide: [], narrow: [] }
      out.push(open)
    }
    open[item.column].push(item.key)
  }
  return out
}

function without(items: readonly Placed[], key: string): [Placed | undefined, Placed[]] {
  const at = items.findIndex((item) => item.key === key)
  return [items[at], items.filter((item) => item.key !== key)]
}

function insertAt(items: Placed[], at: number, item: Placed): Placed[] {
  return [...items.slice(0, at), item, ...items.slice(at)]
}

/**
 * `items` with the card `key` dropped into `column` of the band made of the
 * cards `band` (keys, both columns), at `index` among that column's cards:
 * before the card there, or after the band's last card. Hidden cards keep
 * their places.
 */
export function moveInto(
  items: readonly Placed[],
  key: string,
  band: readonly string[],
  column: Column,
  index: number,
): Placed[] {
  const [moving, rest] = without(items, key)
  if (!moving) return [...items]
  const moved: Placed = { ...moving, column, span: 'column' }
  const members = new Set(band.filter((one) => one !== key))
  const inColumn = rest.filter((item) => members.has(item.key) && item.column === column)
  const before = inColumn[index]
  if (before) return insertAt(rest, rest.indexOf(before), moved)
  let last = -1
  rest.forEach((item, at) => {
    if (members.has(item.key)) last = at
  })
  if (last >= 0) return insertAt(rest, last + 1, moved)
  // Alone in its band: its place stays, its column changes.
  return items.map((item) => (item.key === key ? moved : item))
}

/**
 * `items` with the card `key` across the row, just before the card `beside`
 * or (`after`) just after it. Next to itself, its place stays. Hidden cards
 * keep their places.
 */
export function moveAcross(
  items: readonly Placed[],
  key: string,
  beside: string,
  after: boolean,
): Placed[] {
  const [moving, rest] = without(items, key)
  if (!moving) return [...items]
  const moved: Placed = { ...moving, span: 'row' }
  if (beside === key) return items.map((item) => (item.key === key ? moved : item))
  const at = rest.findIndex((item) => item.key === beside)
  if (at < 0) return [...items]
  return insertAt(rest, after ? at + 1 : at, moved)
}

/**
 * `items` with the card `key` moved one step up (`-1`) or down (`1`) as the
 * page shows it: within its column of its band, then past the card across
 * the row next to the band; a card across the row past the card or band
 * next to it. `null` where it cannot go further.
 */
export function step(items: readonly Placed[], key: string, by: -1 | 1): Placed[] | null {
  const shown = items.filter((item) => !item.hidden)
  const laid = bands(shown)
  const at = laid.findIndex((band) =>
    band.kind === 'row' ? band.key === key : [...band.wide, ...band.narrow].includes(key),
  )
  const band = laid[at]
  if (!band) return null
  const place = (one: string) => items.findIndex((item) => item.key === one)
  const [moving, rest] = without(items, key)
  if (!moving) return null
  if (band.kind === 'columns') {
    const column = band[moving.column]
    const next = column[column.indexOf(key) + by]
    if (next) {
      // Swap with the neighbour of its column.
      const swapped = [...items]
      const a = place(key)
      const b = place(next)
      ;[swapped[a], swapped[b]] = [swapped[b] as Placed, swapped[a] as Placed]
      return swapped
    }
    const beside = laid[at + by]
    if (!beside || beside.kind !== 'row') return null
    // Past the card across the row: the end of the band above, the start of the one below.
    const pivot = rest.findIndex((item) => item.key === beside.key)
    return insertAt(rest, by < 0 ? pivot : pivot + 1, moving)
  }
  const beside = laid[at + by]
  if (!beside) return null
  const keys = beside.kind === 'row' ? [beside.key] : [...beside.wide, ...beside.narrow]
  const spots = keys.map((one) => rest.findIndex((item) => item.key === one))
  return insertAt(rest, by < 0 ? Math.min(...spots) : Math.max(...spots) + 1, moving)
}

/** The body of `PUT /dashboards/{id}/layout`. */
export function layoutBody(items: readonly Placed[]) {
  return {
    cards: items.map(({ key, column, span, hidden }) => ({ key, column, span, hidden })),
  }
}

/** "9 things", "1 thing". */
export function thingsText(count: number): string {
  return count === 1 ? '1 thing' : `${count} things`
}

/** A number as a card shows it: grouped, at most two decimals. */
export function numberText(value: string | number, unit?: string | null): string {
  const number = Number(value)
  const text = Number.isFinite(number)
    ? new Intl.NumberFormat('en-GB', { maximumFractionDigits: 2 }).format(number)
    : String(value)
  return unit ? `${text} ${unit}` : text
}

/** How many of a card's Things the total or average counts: "7 of 9 with a value". */
export function valuedText(result: DashboardCardResult, price: boolean): string {
  const things = result.things ?? 0
  const valued = result.valued ?? 0
  if (valued === things) return `of ${thingsText(things)}`
  if (price) {
    const without = things - valued
    return `of ${thingsText(things)} · ${without} without a price`
  }
  return `${valued} of ${things} with a value`
}

/** The money lines of a price card: "€1,240", one per currency, the default first. */
export function moneyLines(result: DashboardCardResult): string[] {
  return (result.lines ?? []).map((line) => formatMoney(line.amount, line.currency))
}

/** The value of a top row: its price, or the number with the field's unit; rows have none. */
export function rowValueText(
  row: NonNullable<DashboardCardResult['rows']>[number],
  unit?: string | null,
): string {
  if (row.value === null || row.value === undefined) return ''
  return row.currency ? formatMoney(row.value, row.currency) : numberText(row.value, unit)
}

/** A tile's figure: its count, or its first money line (the default currency), or its number. */
export function tileValue(tile: DashboardTile): string {
  const result = tile.result
  if (result.error) return '—'
  if (tile.aggregate === 'count') return numberText(result.things ?? 0)
  const [first] = moneyLines(result)
  if (first) return first
  return result.amount === null || result.amount === undefined
    ? '—'
    : numberText(result.amount, result.unit)
}

/** The line under a tile's figure: its other currencies, else its note ("+4 this week"). */
export function tileMeta(tile: DashboardTile): string {
  const more = moneyLines(tile.result).slice(1)
  if (more.length) return `+ ${more.join(' · ')}`
  if (tile.result.error === 'query') return 'Its search no longer reads'
  const note = tile.note ?? ''
  return note.replaceAll('{n}', String(tile.note_count ?? 0))
}

type ChartStep = 'week' | 'month' | 'year'

const MONTHS = ['Jan', 'Feb', 'Mar', 'Apr', 'May', 'Jun', 'Jul', 'Aug', 'Sep', 'Oct', 'Nov', 'Dec']

/** A chart period under its bar, from its first day: "Mar", "2 Mar" (a week from Monday), "2026". */
export function chartPeriodLabel(start: string, step: ChartStep): string {
  const [year, month, day] = start.split('-')
  if (step === 'year') return year ?? start
  const name = MONTHS[Number(month) - 1] ?? month
  return step === 'month' ? (name ?? start) : `${Number(day)} ${name}`
}

/** A period as the search reads it: `2026-03`, `2026`, or a week's seven days. */
export function chartPeriodQuery(start: string, step: ChartStep): string {
  if (step === 'year') return start.slice(0, 4)
  if (step === 'month') return start.slice(0, 7)
  const end = new Date(`${start}T00:00:00Z`)
  end.setUTCDate(end.getUTCDate() + 6)
  return `${start}..${end.toISOString().slice(0, 10)}`
}

/** Where a chart's bar opens: its search, narrowed to the bar's period. */
export function chartBarLink(
  query: string | null | undefined,
  by: 'bought' | 'added',
  start: string,
  step: ChartStep,
) {
  return thingsLink(`${query ?? ''} ${by}:${chartPeriodQuery(start, step)}`.trim())
}
