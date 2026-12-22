// The Things search language in the browser: the pieces of a query for its
// colours, and what to suggest at the caret. The server reads the query
// (backend/app/application/thing_query); this only follows its rules for
// words, keys and quotes closely enough to colour them, and the server's
// 422 says where a query is wrong.
import { aliasKeys, BUILTIN_SPEC } from './builtinFields'

type TokenKind = 'space' | 'text' | 'phrase' | 'key' | 'dot' | 'op' | 'value' | 'logic' | 'error'

/** A piece of the query; `start` and `end` are string (UTF-16) indices. */
export interface QueryToken {
  kind: TokenKind
  start: number
  end: number
}

export const QUERY_MAX_LENGTH = 500

/** What the Things page searches by before anything is typed, until the
 * workspace sets its own default search: what one owns. */
export const DEFAULT_SEARCH = 'status:owned'

/** The Things page's tree of every Thing that holds Things, the wanted and
 * gone ones too, as the dashboard counts them: what /places and the
 * dashboard's Places card open, searched by alone (the workspace's default
 * search is not under it). */
export const EVERY_HOLDER = 'has:children layout:tree'

/** The keys of one part and what each searches. */
const QUERY_KEYS: readonly { key: string; detail: string }[] = [
  { key: 'class', detail: 'Things of a class' },
  { key: 'status', detail: 'owned, wanted or gone' },
  { key: 'tag', detail: 'Things with a tag' },
  { key: 'place', detail: 'Anywhere inside a thing; !place: at the top level' },
  { key: 'in', detail: 'Anywhere inside a thing: in:"Gaming PC"' },
  { key: 'parent', detail: 'Directly inside: parent:rack; !parent: at the top level' },
  { key: 'list', detail: 'The things of a list: list:"Wish list"' },
  { key: 'is', detail: 'is:incomplete: a class misses something' },
  { key: 'has', detail: 'has:photo; has:children: holds things' },
  { key: 'maintenance', detail: 'maintenance:due (30 days), :overdue; !maintenance' },
  { key: 'name', detail: 'Name has the text' },
  { key: 'maker', detail: 'Manufacturer has the text' },
  { key: 'model', detail: 'Model has the text' },
  { key: 'serial', detail: 'Serial number has the text' },
  { key: 'shop', detail: 'Shop has the text' },
  { key: 'price', detail: 'Price: price>1000, price:100..500, price>1000eur' },
  { key: 'bought', detail: 'Bought on: bought:2025, bought:2025-01..2025-06, bought>-1y' },
  { key: 'warranty', detail: 'Warranty until: warranty<today, warranty<+30d, !warranty' },
  { key: 'qty', detail: 'Quantity: qty>1, qty:2..10' },
  { key: 'quantity', detail: 'Quantity: quantity>1, as qty' },
  { key: 'added', detail: 'Added on: added:2026-11, added>2026-10-01 (UTC days), added>-7d' },
  { key: 'changed', detail: 'Last changed: changed>-7d, changed:2026-11' },
  { key: 'link', detail: 'Link has the text: link:aliexpress, !link' },
  { key: 'currency', detail: 'Price currency, the whole code: currency:eur' },
  { key: 'notes', detail: 'Notes have the text' },
  { key: 'asset', detail: 'Asset id, whole: asset:000-123, !asset' },
  { key: 'sort', detail: 'Order: sort:price:desc, sort:class.field, sort:sum(price)' },
  { key: 'layout', detail: 'How the list shows: layout:tree, layout:cards, layout:table' },
]

/** What `sort:` orders by besides class fields, as the server reads it
 * (`backend/app/application/thing_query/sorting.py`). */
const SORT_KEYS: readonly { key: string; detail: string }[] = [
  { key: 'name', detail: 'Name' },
  { key: 'added', detail: 'When it was added' },
  { key: 'changed', detail: 'When it was last changed' },
  { key: 'bought', detail: 'Purchase date' },
  { key: 'price', detail: 'Price, the total of its quantity' },
  { key: 'warranty', detail: 'When the warranty ends' },
  { key: 'status', detail: 'Status' },
  { key: 'quantity', detail: 'Quantity' },
  { key: 'maker', detail: 'Manufacturer' },
  { key: 'model', detail: 'Model' },
  { key: 'serial', detail: 'Serial number' },
  { key: 'shop', detail: 'Shop' },
  { key: 'asset', detail: 'Asset id' },
  { key: 'class', detail: 'First class' },
  { key: 'place', detail: 'The place it is directly in' },
]
const SORT_WAYS: readonly [string, string][] = [
  ['desc', 'Largest, latest or Z first'],
  ['asc', 'Smallest, earliest or A first'],
]
/** A key under another name, as each built-in field declares it
 * (`builtinFields`): one key with it, in a term and in a sort. */
const SAME_KEY: Record<string, string> = aliasKeys()
/** Aliases the suggestions leave out: the key itself is offered. */
const KEY_ALIASES = new Set(
  Object.keys(SAME_KEY).filter((alias) => !QUERY_KEYS.some(({ key }) => key === alias)),
)

/** The built-in classes' own fields, as the server names them
 * (`backend/app/application/thing_query/sections.py`, from the same spec): each
 * with the key a term about it is (`details.manufacturer` is `maker`) and its
 * sort, if any. Purchase & warranty's price has its currency as a field too. */
const SECTION_FIELDS: Record<
  string,
  { name: string; label: string; type: string; key?: string; sort?: string }[]
> = Object.fromEntries(
  BUILTIN_SPEC.map((block) => [
    block.key,
    block.fields.flatMap((field) => [
      {
        name: refName(field.name),
        label: field.name,
        type: field.type === 'money' ? 'number' : field.type,
        key: field.key,
        ...(field.sortable ? { sort: field.key } : {}),
      },
      ...(field.type === 'money'
        ? [{ name: 'currency', label: 'Currency', type: 'text', key: 'currency' }]
        : []),
    ]),
  ]),
)
/** Each section's fields under their other names: the key and the aliases. */
const SECTION_SHORT: Record<string, Record<string, string>> = Object.fromEntries(
  BUILTIN_SPEC.map((block) => [
    block.key,
    Object.fromEntries(
      block.fields.flatMap((field) =>
        [field.key, ...field.aliases]
          .filter((name) => name !== refName(field.name))
          .map((name) => [name, refName(field.name)]),
      ),
    ),
  ]),
)
const SECTION_NAMES: Record<string, string> = Object.fromEntries(
  BUILTIN_SPEC.map((block) => [block.key, block.name]),
)

/** The keys the empty search offers to start from, as `key:` and what each searches. */
export function startingKeys(): QuerySuggestion[] {
  return ['class', 'tag', 'place', 'status', 'is', 'sort'].map((key) => ({
    label: `${key}:`,
    detail: QUERY_KEYS.find((one) => one.key === key)?.detail ?? '',
    text: `${key}:`,
    caret: key.length + 1,
  }))
}

/** The built-in field `section.field` names (`purchase.price`, `details.maker`), if it names one. */
function sectionField(section: string, field: string) {
  const fields = SECTION_FIELDS[section]
  if (!fields) return undefined
  const name = SECTION_SHORT[section]?.[field] ?? field
  return fields.find((item) => item.name === name)
}
/** The comparisons whose value may be another field (`quantity<consumable.keep`). */
const ORDERING = new Set(['<', '<=', '>', '>='])
/** A field written as a value: `consumable.keep`, `warranty`. */
const FIELD_VALUE =
  /^[\p{L}\p{N}_-]*\p{L}[\p{L}\p{N}_-]*(?:\.[\p{L}\p{N}_-]*\p{L}[\p{L}\p{N}_-]*)?$/u
/** The built-in fields a search names by one word, by their key and each alias,
 * with the type they compare as (a price as a number). */
const BUILTIN_KEYS: Record<string, { label: string; type: string }> = Object.fromEntries(
  BUILTIN_SPEC.flatMap((block) =>
    block.fields.flatMap((field) =>
      [field.key, ...field.aliases].map((name) => [
        name,
        { label: field.name, type: field.type === 'money' ? 'number' : field.type },
      ]),
    ),
  ),
)

/** What a key compares as (`number`, `date`…), if it is a field. */
function keyType(head: string, field: string | undefined, owners: Owner[]): string | undefined {
  if (field === undefined) return BUILTIN_KEYS[head]?.type
  const found = owners.find((item) => item.ref === head)
  return (
    found?.fields.find((candidate) => refName(candidate.name) === field)?.type ??
    sectionField(head, field)?.type
  )
}

/** The fields a field of `type` is compared with, as a value writes them and
 * what each is: the built-in ones by their key, the others as `class.field`. */
function comparableFields(type: string, owners: Owner[]): [string, string][] {
  const builtin = BUILTIN_SPEC.flatMap((block) =>
    block.fields
      .filter((field) => (field.type === 'money' ? 'number' : field.type) === type)
      .map((field): [string, string] => [field.key, field.name]),
  )
  const own = owners.flatMap((owner) =>
    owner.fields
      .filter((item) => item.type === type && KEY_NAME.test(refName(item.name)))
      .filter(
        (item) => !(owner.ref in SECTION_FIELDS) || !sectionField(owner.ref, refName(item.name)),
      )
      .map((item): [string, string] => [
        `${owner.ref}.${refName(item.name)}`,
        `${owner.name}: ${item.name}`,
      ]),
  )
  return [...builtin, ...own]
}

/** Whether a value after `op` is a field of the Thing, as the server reads it
 * (`thing_query.syntax.field_named`): a class field, or a built-in field's key. */
function fieldValue(op: string, value: string): boolean {
  if (!ORDERING.has(op) || !FIELD_VALUE.test(value)) return false
  return value.includes('.') || value.toLowerCase() in BUILTIN_KEYS
}

const STATUSES = ['owned', 'wanted', 'gone'] as const
const IS_VALUES = [['incomplete', 'A class misses a required field or a slot']] as const
const HAS_VALUES = [
  ['photo', 'At least one photo'],
  ['children', 'Something directly inside'],
] as const
/** What `layout:` takes, as the server reads it (`thing_query/layout.py`):
 * the Things page's views by the switcher's words. */
const LAYOUTS = ['tree', 'cards', 'table'] as const
export type Layout = (typeof LAYOUTS)[number]
const LAYOUT_VALUES = [
  ['tree', 'The tree (rows where a list has none)'],
  ['cards', 'Cards'],
  ['table', 'A table'],
] as const
const MAINTENANCE_VALUES = [
  ['due', 'Planned within 30 days, or overdue'],
  ['overdue', 'Planned for a day that has passed'],
] as const

// As the server: a name has a letter, and only letters, digits, _ and -.
const NAME = String.raw`(?=[\p{L}\p{M}\p{N}_-]*[\p{L}\p{M}])[\p{L}\p{M}\p{N}_][\p{L}\p{M}\p{N}_-]*`
const KEYED = new RegExp(`^(${NAME})(?:(\\.)(${NAME}))?(!=|>=|<=|:|=|<|>)`, 'u')
const BANG_KEY = new RegExp(`^(${NAME})(?:(\\.)(${NAME}))?$`, 'u')
// `sum(price)`, `total(server.ram)`: a key whose word holds parentheses, as
// the server reads it (`sum` and `total` are one); only a whole field inside
// makes one (`sum(ram OR cpu)` stays a word and a group).
const SUMS = ['sum', 'total'] as const
const TOTAL = `(?:sum|total)\\((?:${NAME})(?:\\.(?:${NAME}))?\\)`
/** `total(x)` and `sum(x)` (any case) as the one key `sum(x)`; another key as it is. */
const SUM_KEY = new RegExp(`^(?:sum|total)\\(([^()\\s]+)\\)$`, 'iu')
export function sumKey(key: string): string {
  const inside = SUM_KEY.exec(key)?.[1]
  return inside === undefined ? key : `sum(${inside.toLowerCase()})`
}
const TOTAL_AT = new RegExp(`^${TOTAL}`, 'iu')
const TOTAL_KEYED = new RegExp(`^(${TOTAL})(!=|>=|<=|:|=|<|>)`, 'iu')
const TOTAL_WHOLE = new RegExp(`^${TOTAL}$`, 'iu')

function isSpace(char: string | undefined): boolean {
  return char !== undefined && /\s/u.test(char)
}

function wordEnd(text: string, start: number): number {
  let end = start
  while (end < text.length && !isSpace(text[end])) {
    if (text[end] === '(') {
      const total = totalEnd(text, start, end)
      if (total < 0) break
      end = total
      continue
    }
    if ('()"'.includes(text[end] as string)) break
    end += 1
  }
  return end
}

/** Where `sum(field)` ends for the `(` at `at` of a word from `start` that is one, else -1. */
function totalEnd(text: string, start: number, at: number): number {
  const name = SUMS.find((one) => text.slice(at - one.length, at).toLowerCase() === one)
  if (name === undefined) return -1
  const lead = at - name.length
  if (lead < start || (lead > start && !':=<>!'.includes(text[lead - 1] as string))) return -1
  const match = TOTAL_AT.exec(text.slice(lead))
  return match ? lead + match[0].length : -1
}

/** Where the quote opened at `start` closes (past it), or -1 if it never does. */
function quoteEnd(text: string, start: number): number {
  let i = start + 1
  while (i < text.length) {
    if (text[i] === '\\' && (text[i + 1] === '"' || text[i + 1] === '\\')) i += 2
    else if (text[i] === '"') return i + 1
    else i += 1
  }
  return -1
}

function atTermStart(text: string, i: number): boolean {
  return i === 0 || isSpace(text[i - 1]) || text[i - 1] === '(' || text[i - 1] === '-'
}

/** The query as consecutive pieces, spaces included, for its colours. */
export function tokenize(text: string): QueryToken[] {
  const out: QueryToken[] = []
  const push = (kind: TokenKind, start: number, end: number) => {
    if (end > start) out.push({ kind, start, end })
  }
  let i = 0
  while (i < text.length) {
    const char = text[i] as string
    if (isSpace(char)) {
      let end = i
      while (end < text.length && isSpace(text[end])) end += 1
      push('space', i, end)
      i = end
      continue
    }
    if (char === '(' || char === ')') {
      push('logic', i, i + 1)
      i += 1
      continue
    }
    if (
      char === '-' &&
      atTermStart(text, i) &&
      i + 1 < text.length &&
      !isSpace(text[i + 1]) &&
      text[i + 1] !== ')'
    ) {
      push('logic', i, i + 1)
      i += 1
      continue
    }
    if (char === '"') {
      const end = quoteEnd(text, i)
      if (end < 0) {
        push('error', i, text.length)
        break
      }
      push('phrase', i, end)
      i = end
      continue
    }
    const end = wordEnd(text, i)
    const word = text.slice(i, end)
    if (word === 'OR') {
      push('logic', i, end)
      i = end
      continue
    }
    if (char === '!' && !word.startsWith('!=')) {
      push('op', i, i + 1)
      // `!key:*` is `!key`: its `:*` is one piece, no value of the key.
      const bare = word.slice(1).replace(/:\*$/u, '')
      const key = BANG_KEY.exec(bare)
      if (TOTAL_WHOLE.test(bare)) push('key', i + 1, i + 1 + bare.length)
      else if (key) keyTokens(push, i + 1, key)
      else push('error', i + 1, end)
      if (key || TOTAL_WHOLE.test(bare)) push('op', i + 1 + bare.length, end)
      i = end
      continue
    }
    const total = TOTAL_KEYED.exec(word)
    if (total) {
      // The whole of `total(server.ram)` is the key, as one.
      const key = total[1] as string
      push('key', i, i + key.length)
      push('op', i + key.length, i + total[0].length)
      const valueStart = i + total[0].length
      if (valueStart < end) {
        push('value', valueStart, end)
        i = end
      } else if (text[valueStart] === '"') {
        const close = quoteEnd(text, valueStart)
        if (close < 0) {
          push('error', valueStart, text.length)
          break
        }
        push('value', valueStart, close)
        i = close
      } else {
        i = end
      }
      continue
    }
    if (TOTAL_WHOLE.test(word)) {
      // The server's message says what it needs: an operator, or sort:.
      push('error', i, end)
      i = end
      continue
    }
    const keyed = KEYED.exec(word)
    if (!keyed) {
      push('text', i, end)
      i = end
      continue
    }
    keyTokens(push, i, keyed)
    const opStart = i + keyed[0].length - (keyed[4] as string).length
    push('op', opStart, i + keyed[0].length)
    const valueStart = i + keyed[0].length
    if (valueStart < end) {
      push('value', valueStart, end)
      i = end
    } else if (text[valueStart] === '"') {
      const close = quoteEnd(text, valueStart)
      if (close < 0) {
        push('error', valueStart, text.length)
        break
      }
      push('value', valueStart, close)
      i = close
    } else {
      i = end
    }
  }
  return out
}

function keyTokens(
  push: (kind: TokenKind, start: number, end: number) => void,
  start: number,
  match: RegExpExecArray,
) {
  const first = match[1] as string
  push('key', start, start + first.length)
  if (match[2]) {
    push('dot', start + first.length, start + first.length + 1)
    push('key', start + first.length + 1, start + first.length + 1 + (match[3] as string).length)
  }
}

/** The plain words of a query, what a name is matched by (`class:server nas`
 * is `nas`): its words and phrases, not its terms, and not what `-` leaves
 * out, a word or a group (`-(nas) ssd` is `ssd`), as the backend's
 * `plain_words`. A query the language can't read is all words. */
export function queryWords(text: string): string {
  const tokens = tokenize(text).filter((token) => token.kind !== 'space')
  if (tokens.some((token) => token.kind === 'error')) return text.trim()
  const words: string[] = []
  // A `-` right before the token at `index`.
  const negated = (index: number) => {
    const before = tokens[index - 1]
    const token = tokens[index] as QueryToken
    return (
      !!before &&
      before.kind === 'logic' &&
      before.end === token.start &&
      text[before.start] === '-'
    )
  }
  // For each open group: whether `-` leaves it out.
  const groups: boolean[] = []
  tokens.forEach((token, index) => {
    const piece = text.slice(token.start, token.end)
    if (token.kind === 'logic' && piece === '(') groups.push(negated(index))
    if (token.kind === 'logic' && piece === ')') groups.pop()
    if (token.kind !== 'text' && token.kind !== 'phrase') return
    if (groups.some(Boolean) || negated(index)) return
    words.push(token.kind === 'phrase' ? piece.slice(1, -1).replace(/\\(.)/gu, '$1') : piece)
  })
  return words.join(' ')
}

/** The server counts a span in code points; a string index counts UTF-16 units. */
export function codePointIndex(text: string, codePoints: number): number {
  let index = 0
  for (let seen = 0; seen < codePoints && index < text.length; seen += 1) {
    const code = text.codePointAt(index) as number
    index += code > 0xffff ? 2 : 1
  }
  return index
}

export interface QueryProblem {
  message: string
  /** String indices into the query. */
  start: number
  end: number
}

/** The server's `thing.query_invalid` answer for `text`, or null for any other. */
export function queryProblem(text: string, body: unknown): QueryProblem | null {
  const detail = (body as { detail?: unknown } | null)?.detail as
    | { code?: unknown; message?: unknown; params?: { start?: unknown; end?: unknown } }
    | undefined
  if (!detail || detail.code !== 'thing.query_invalid' || typeof detail.message !== 'string')
    return null
  const start = Number(detail.params?.start ?? 0)
  const end = Number(detail.params?.end ?? start)
  return {
    message: detail.message,
    start: codePointIndex(text, start),
    end: codePointIndex(text, Math.max(end, start)),
  }
}

// -- suggestions ------------------------------------------------------------

export interface QueryVocabulary {
  classes: {
    name: string
    fields: {
      name: string
      type: string
      unit?: string | null
      /** A choice field's options: what `class.field:` offers. */
      options?: readonly string[]
    }[]
  }[]
  tags: string[]
  places: string[]
  /** The workspace's lists, for `list:`. */
  lists?: string[]
  /** The fields each built-in class's workspace added (`details`, `purchase`). */
  sections?: Record<string, { name: string; type: string; unit?: string | null }[]>
}

/** The fields each built-in class's workspace added, as `QueryVocabulary.sections`. */
export function builtinSections(
  items: readonly {
    key: string
    custom_fields: { name: string; type: string; unit?: string | null }[]
  }[],
): Record<string, { name: string; type: string; unit?: string | null }[]> {
  return Object.fromEntries(items.map((item) => [item.key, item.custom_fields]))
}

type Owner = {
  name: string
  ref: string
  fields: { name: string; type: string; options?: readonly string[] }[]
}

/** The built-in section a class name would take in the search (`Details`,
 * `PURCHASE`, `details!`), as its page names it: no class may go by it. */
export function reservedSection(name: string): string | undefined {
  return SECTION_NAMES[refName(name)]
}

/** What `x.` offers fields of: the classes, and Details and Purchase with
 * their own fields and those added. `details` and `purchase` are always the
 * sections, as the server reads them. */
function fieldOwners(vocabulary: QueryVocabulary): Owner[] {
  const classes = vocabulary.classes
    .map((item) => ({ ...item, ref: refName(item.name) }))
    .filter((item) => !SECTION_NAMES[item.ref])
  const sections = Object.entries(SECTION_FIELDS).map(([section, own]) => ({
    name: SECTION_NAMES[section] as string,
    ref: section,
    fields: [
      ...own.map((item) => ({ name: item.name, type: item.type })),
      ...(vocabulary.sections?.[section] ?? []),
    ],
  }))
  return [...classes, ...sections]
}

export interface QuerySuggestion {
  /** What the list shows. */
  label: string
  detail: string
  /** The query and caret once it is taken. */
  text: string
  caret: number
}

/** How the query names a class or field: lower case, a space as `_`. */
export function refName(name: string): string {
  return name
    .toLowerCase()
    .split(/[^\p{L}\p{N}_-]+/u)
    .filter(Boolean)
    .join('_')
}

// What the parser reads as a key name: a letter among letters, digits, `_` and `-`.
const KEY_NAME = /^(?=[\p{L}\p{N}_-]*\p{L})[\p{L}\p{N}_][\p{L}\p{N}_-]*$/u

/** Text as one quoted phrase: whatever it holds, the query reads it as plain text. */
export function queryPhrase(text: string): string {
  return `"${text.replace(/[\\"]/gu, '\\$&')}"`
}

/** A value as the query writes it: quoted if it has a space, a quote, a
 * parenthesis or a `|` (which unquoted is "either"), or is `*` ("any"). */
function queryValue(value: string): string {
  return /[\s"()\\|]/u.test(value) || value === '' || value === '*' || /^any$/iu.test(value)
    ? queryPhrase(value)
    : value
}

/** Where the word the caret is in starts: back to a space or a parenthesis,
 * past those of a `sum(...)` (`sort:sum(pr‸`). */
function wordStart(text: string, caret: number): number {
  let start = caret
  while (start > 0 && !isSpace(text[start - 1])) {
    const char = text[start - 1] as string
    if (char === '(' || char === ')') {
      const open = char === '(' ? start - 1 : text.lastIndexOf('(', start - 2)
      const name = SUMS.find((one) => text.slice(open - one.length, open).toLowerCase() === one)
      const lead = open - (name?.length ?? 0)
      const inside = text.slice(open + 1, start - 1)
      const closes = char === '(' || !/[\s()]/u.test(inside)
      if (name === undefined || lead < 0 || !closes) break
      start = lead
      continue
    }
    start -= 1
  }
  return start
}

/** What `sum(` adds up: price, qty and the number fields, each `[inside, detail]`. */
function totalFields(vocabulary: QueryVocabulary): [string, string][] {
  const fields = vocabulary.classes.flatMap((cls) =>
    KEY_NAME.test(refName(cls.name))
      ? cls.fields
          .filter((item) => item.type === 'number' && KEY_NAME.test(refName(item.name)))
          .map((item): [string, string] => [
            `${refName(cls.name)}.${refName(item.name)}`,
            `${cls.name} · ${item.name} incl. everything inside`,
          ])
      : [],
  )
  const added = Object.entries(vocabulary.sections ?? {}).flatMap(([section, own]) =>
    own
      .filter((item) => item.type === 'number' && KEY_NAME.test(refName(item.name)))
      .map((item): [string, string] => [
        `${section}.${refName(item.name)}`,
        `${SECTION_NAMES[section] ?? section} · ${item.name} incl. everything inside`,
      ]),
  )
  return [
    ['price', 'Price incl. everything inside: price × quantity, per currency'],
    ['qty', 'Quantity incl. everything inside: the pieces'],
    ...fields,
    ...added,
  ]
}

function insideQuote(text: string, caret: number): boolean {
  let i = 0
  while (i < caret) {
    if (text[i] === '"') {
      const end = quoteEnd(text, i)
      if (end < 0 || end > caret) return true
      i = end
    } else i += 1
  }
  return false
}

const FIELD_DETAIL: Record<string, string> = {
  text: 'text: field:value has it, = is it',
  url: 'link: field:value has it',
  number: 'number: > < >= <= = !=, a..b',
  date: 'date: 2025, 2025-06, >2025-06, <today, <+60d, a..b, :* filled',
  choice: 'choice: field:option is it',
  boolean: 'yes/no: field:yes, field:no',
  item: 'slot: :* filled, :name what fills it',
}

/** What to offer at `caret`: keys and class names at a word's start, a class's
 * fields after `class.`, values after `class:`, `status:`, `tag:` and `place:`. */
export function suggestions(
  text: string,
  caret: number,
  vocabulary: QueryVocabulary,
  limit = 8,
): QuerySuggestion[] {
  if (insideQuote(text, caret)) return []
  let start = wordStart(text, caret)
  let end = caret
  while (end < text.length && !isSpace(text[end]) && !'()'.includes(text[end] as string)) end += 1
  let word = text.slice(start, caret)
  const negated = word.startsWith('-')
  // A leading - or ! belongs to the term, not to the key.
  while (word.startsWith('-')) {
    start += 1
    word = word.slice(1)
  }
  const bang = word.startsWith('!')
  if (bang) {
    start += 1
    word = word.slice(1)
  }
  if (!word || word === 'OR') return []

  const replace = (insert: string, label = insert, detail = '', tail = ''): QuerySuggestion => {
    const before = text.slice(0, start)
    const after = text.slice(end)
    const spaced = tail === ' ' && after.startsWith(' ') ? '' : tail
    return {
      label,
      detail,
      text: `${before}${insert}${spaced}${after}`,
      caret: before.length + insert.length + spaced.length,
    }
  }
  const lower = word.toLowerCase()
  const classes = vocabulary.classes.map((item) => ({ ...item, ref: refName(item.name) }))
  const owners = fieldOwners(vocabulary)

  // `sum(‸` (or `total(‸`, as typed): what it adds up, the parenthesis closed
  // (once, if one follows).
  const summing = /^(sum|total)\(([^()\s]*)$/iu.exec(word)
  if (summing) {
    if (text[end] === ')') end += 1
    const name = (summing[1] as string).toLowerCase()
    const prefix = (summing[2] as string).toLowerCase()
    return totalFields(vocabulary)
      .filter(([inside]) => inside.startsWith(prefix) && inside !== prefix)
      .slice(0, limit)
      .map(([inside, detail]) => replace(`${name}(${inside})`, `${name}(${inside})`, detail))
  }

  const keyed = /^([^\s:<>=!.|]+)(?:\.([^\s:<>=!|]*))?(?:(!=|>=|<=|:|=|<|>)(.*))?$/u.exec(word)
  if (!keyed) return []
  const [, head = '', field, op, value] = keyed

  if (op !== undefined && value !== undefined && !bang && field === undefined) {
    if (head.toLowerCase() === 'sort')
      return negated || op !== ':' ? [] : sortOffers(word, value, vocabulary, replace, limit)
  }
  if (op !== undefined && value !== undefined && !bang) {
    // A value after key: complete the part after the last |.
    const bar = value.lastIndexOf('|')
    const valuePrefix = value.slice(bar + 1).toLowerCase()
    const lead = `${word.slice(0, word.length - value.length)}${bar >= 0 ? value.slice(0, bar + 1) : ''}`
    // `key:any`, last: no filter on the key (not after -, which it cannot leave out).
    const anyOffer =
      op === ':' && !negated && bar < 0 && 'any'.startsWith(valuePrefix) && valuePrefix !== 'any'
        ? [replace(`${lead}any`, 'any', 'No filter on this key', ' ')]
        : []
    // Each value with one detail for all, or its own (`[value, detail]`).
    const offer = (values: readonly (string | readonly [string, string])[], detail = '') => [
      ...values
        .map((one) => (typeof one === 'string' ? ([one, detail] as const) : one))
        .filter(([candidate]) => candidate.toLowerCase().startsWith(valuePrefix))
        .filter(([candidate]) => candidate.toLowerCase() !== valuePrefix)
        .slice(0, limit - anyOffer.length)
        .map(([candidate, said]) =>
          replace(`${lead}${queryValue(candidate)}`, candidate, said, ' '),
        ),
      ...anyOffer,
    ]
    // `quantity<cons‸`: another field of the same type, compared Thing by Thing.
    const type = keyType(head.toLowerCase(), field?.toLowerCase(), owners)
    if (ORDERING.has(op) && bar < 0 && /^\p{L}/u.test(valuePrefix)) {
      if (type !== 'number' && type !== 'date') return []
      return comparableFields(type, owners)
        .filter(([candidate]) => candidate.startsWith(valuePrefix) && candidate !== valuePrefix)
        .slice(0, limit)
        .map(([candidate, said]) => replace(`${lead}${candidate}`, candidate, said, ' '))
    }
    if (field !== undefined) {
      const found = owners.find((item) => item.ref === head.toLowerCase())
      const item =
        found?.fields.find((candidate) => refName(candidate.name) === field.toLowerCase()) ??
        sectionField(head.toLowerCase(), field.toLowerCase())
      if (!item || op !== ':') return []
      // A choice's options, a yes/no's answers: the values it can be.
      if (item.type === 'choice' && 'options' in item && item.options?.length)
        return offer(item.options, 'Option')
      if (item.type === 'boolean') return offer(['yes', 'no'], 'Answer')
      const filled =
        item.type !== 'number' && valuePrefix === ''
          ? [replace(`${lead}*`, '*', 'Filled: any value', ' ')]
          : []
      return [...filled, ...anyOffer]
    }
    const key = head.toLowerCase()
    if (key === 'class')
      return offer(
        classes.map((item) => item.ref),
        'Class',
      )
    if (key === 'status') return offer([...STATUSES], 'Status')
    if (key === 'tag') return offer(vocabulary.tags, 'Tag')
    if (key === 'place') return offer(vocabulary.places, 'Place')
    if (key === 'list') return offer(vocabulary.lists ?? [], 'List')
    // Any Thing's name is taken; those holding Things are the names the page knows.
    if (key === 'in') return offer(vocabulary.places, 'Anywhere inside it')
    if (key === 'parent') return offer(vocabulary.places, 'Directly inside it')
    if (key === 'is') return offer(IS_VALUES)
    if (key === 'has') return offer(HAS_VALUES)
    if (key === 'maintenance') return offer(MAINTENANCE_VALUES)
    // Like sort:, it stands alone: not after -.
    if (key === 'layout') return negated || op !== ':' ? [] : offer(LAYOUT_VALUES)
    if (QUERY_KEYS.some((known) => known.key === key) || KEY_ALIASES.has(key)) return anyOffer
    return []
  }
  if (op !== undefined) return []

  if (field !== undefined) {
    const found = owners.find((item) => item.ref === head.toLowerCase())
    if (!found) return []
    return found.fields
      .filter((item) => KEY_NAME.test(refName(item.name)))
      .filter((item) => refName(item.name).startsWith(field.toLowerCase()))
      .slice(0, limit)
      .map((item) => {
        const ref = `${found.ref}.${refName(item.name)}`
        // A number or a date takes its own operator; the others start with :.
        const suffix = bang || item.type === 'number' || item.type === 'date' ? '' : ':'
        return replace(
          `${ref}${suffix}`,
          ref,
          FIELD_DETAIL[item.type] ?? item.type,
          bang ? ' ' : '',
        )
      })
  }

  // One letter is any word yet: a key or a class is offered from the second.
  if (word.length < 2) return []
  const keys = bang
    ? []
    : QUERY_KEYS.filter(({ key }) => key.startsWith(lower) && !KEY_ALIASES.has(key)).map(
        ({ key, detail }) => replace(`${key}:`, `${key}:`, detail),
      )
  // A field's sum where its key is offered (`pri‸`: `price:`, `sum(price)`).
  if (!bang)
    for (const [inside, detail] of totalFields(vocabulary))
      if (!inside.includes('.') && inside.startsWith(lower))
        keys.push(replace(`sum(${inside})`, `sum(${inside})`, detail))
  for (const name of SUMS)
    if (`${name}(`.startsWith(lower))
      keys.push(
        replace(
          `${name}(`,
          `${name}(…)`,
          `It and everything inside added up: ${name}(price)>1000, sort:${name}(price)`,
        ),
      )
  const ofClasses = owners
    .filter((item) => KEY_NAME.test(item.ref) && item.ref.startsWith(lower))
    .map((item) => replace(`${item.ref}.`, `${item.ref}.`, `Fields of ${item.name}`))
  return [...keys, ...ofClasses].slice(0, limit)
}

type Replace = (insert: string, label?: string, detail?: string, tail?: string) => QuerySuggestion

/** After `sort:`: its keys and the classes' fields that have a value, then
 * `:desc` and `:asc` once a key is whole. */
function sortOffers(
  word: string,
  value: string,
  vocabulary: QueryVocabulary,
  replace: Replace,
  limit: number,
): QuerySuggestion[] {
  const classes = vocabulary.classes.map((item) => ({ ...item, ref: refName(item.name) }))
  const lead = word.slice(0, word.length - value.length)
  const colon = value.lastIndexOf(':')
  const ways = (key: string, prefix: string) =>
    SORT_WAYS.filter(([way]) => way.startsWith(prefix) && way !== prefix).map(([way, detail]) =>
      replace(`${lead}${key}:${way}`, `${key}:${way}`, detail, ' '),
    )
  if (colon >= 0) return ways(value.slice(0, colon), value.slice(colon + 1).toLowerCase())
  const prefix = value.toLowerCase()
  const fields = classes.flatMap((cls) =>
    KEY_NAME.test(cls.ref)
      ? cls.fields
          .filter((item) => item.type !== 'item' && KEY_NAME.test(refName(item.name)))
          .map((item) => ({
            key: `${cls.ref}.${refName(item.name)}`,
            detail: `${cls.name} · ${item.name}`,
          }))
      : [],
  )
  // The fields added to Details and Purchase; their own are SORT_KEYS.
  const added = Object.entries(vocabulary.sections ?? {}).flatMap(([section, own]) =>
    own
      .filter((item) => KEY_NAME.test(refName(item.name)))
      .map((item) => ({
        key: `${section}.${refName(item.name)}`,
        detail: `${SECTION_NAMES[section] ?? section} · ${item.name}`,
      })),
  )
  // Each sum right after its field (`price`, `sum(price)`), the classes' after them all.
  // A total( ) as typed is offered as typed: once the prefix spells it (`tot`),
  // not for any field that starts with a t (`tower.ram`, `sum(tower.ram)`).
  const spellsTotal =
    prefix.startsWith('total(') || (prefix.length >= 3 && 'total('.startsWith(prefix))
  const name = spellsTotal ? 'total' : 'sum'
  const sums = totalFields(vocabulary).map(([inside, detail]) => ({
    key: `${name}(${inside})`,
    detail,
    inside,
    after: inside === 'qty' ? 'quantity' : inside,
  }))
  const keys: { key: string; detail: string; inside?: string }[] = [
    ...SORT_KEYS.flatMap((one) => [one, ...sums.filter((sum) => sum.after === one.key)]),
    ...fields,
    ...added,
    ...sums.filter((sum) => !SORT_KEYS.some((one) => one.key === sum.after)),
  ]
  if (keys.some((one) => one.key === prefix) || sortKey(prefix) !== prefix) return ways(value, '')
  const anyOffer = 'any'.startsWith(prefix)
    ? [replace(`${lead}any`, 'any', 'Lets go of the sorts before it', ' ')]
    : []
  return [
    ...keys
      // A sum by its field too: `sort:p‸` offers `sum(price)`.
      .filter(
        (one) => one.key.startsWith(prefix) || (prefix !== '' && !!one.inside?.startsWith(prefix)),
      )
      .slice(0, limit - anyOffer.length)
      .map((one) => replace(`${lead}${one.key}`, one.key, one.detail)),
    ...anyOffer,
  ]
}

export interface KeyTerm {
  op: string
  /** As typed, quotes and all. */
  raw: string
  start: number
  end: number
}

function unquote(value: string): string {
  return value.startsWith('"') ? value.slice(1, -1).replace(/\\(.)/gu, '$1') : value
}

// A term as its tokens' kinds: `class:server`, `server.ram>=8`, `-has:photo`, `!tag`, `!tag:*`.
const TERM_KINDS = /^(?:logic )?(?:key (?:dot key )?op value|op key(?: dot key)?(?: op)?)$/

// Refused by the server inside parentheses, even alone in them: not read there.
const ALONE = ['sort', 'layout']

/**
 * The query's tokens, spaces left out, and the parentheses around one term
 * alone, which say nothing (`(class:server)` is `class:server`; `-(…)` and
 * `(a b)` stay): `outer` has where such a term's own parentheses start and
 * end, by the start of the term.
 */
export function unwrapped(text: string): {
  tokens: QueryToken[]
  outer: Map<number, [number, number]>
} {
  let tokens = tokenize(text).filter((token) => token.kind !== 'space')
  const outer = new Map<number, [number, number]>()
  const is = (token: QueryToken | undefined, char: string) =>
    token?.kind === 'logic' && text.slice(token.start, token.end) === char
  for (let open = tokens.length - 1; open >= 0; open -= 1) {
    if (!is(tokens[open], '(')) continue
    const close = tokens.findIndex((token, at) => at > open && is(token, ')'))
    const inside = tokens.slice(open + 1, close)
    const start = tokens[open] as QueryToken
    const before = tokens[open - 1]
    if (close < 0 || !TERM_KINDS.test(inside.map((token) => token.kind).join(' '))) continue
    if (inside[0]?.kind === 'logic' && !is(inside[0], '-')) continue
    const named = inside.find((token) => token.kind === 'key') as QueryToken
    if (ALONE.includes(text.slice(named.start, named.end).toLowerCase())) continue
    if (is(before, '-') && before?.end === start.start) continue
    outer.set((inside[0] as QueryToken).start, [start.start, (tokens[close] as QueryToken).end])
    tokens = [...tokens.slice(0, open), ...inside, ...tokens.slice(close + 1)]
  }
  return { tokens, outer }
}

/** The `<key>:` and `<key>=` terms that stand on their own at the top level:
 * not in a group, not one side of an OR, and not negated (`negated`: negated
 * by one `-`, which the term's span then takes in). */
export function topTerms(
  text: string,
  key: string,
  negated = false,
  ops: readonly string[] = [':', '='],
): KeyTerm[] {
  const { tokens, outer } = unwrapped(text)
  const piece = (index: number) => {
    const token = tokens[index]
    return token ? text.slice(token.start, token.end) : ''
  }
  // A `-` right before the token at `index`.
  const minus = (index: number) => {
    const before = tokens[index - 1]
    const token = tokens[index]
    return !!before && !!token && piece(index - 1) === '-' && before.end === token.start
  }
  const out: KeyTerm[] = []
  let depth = 0
  tokens.forEach((token, index) => {
    if (token.kind === 'logic' && piece(index) === '(') depth += 1
    if (token.kind === 'logic' && piece(index) === ')') depth -= 1
    if (depth !== 0 || token.kind !== 'key' || piece(index).toLowerCase() !== key) return
    // The field half of `class.field` is no key of its own (`details.bought` is not `bought`).
    if (tokens[index - 1]?.kind === 'dot') return
    const op = tokens[index + 1]
    const value = tokens[index + 2]
    if (!op || op.kind !== 'op' || !value || value.kind !== 'value') return
    if (!ops.includes(piece(index + 1))) return
    const first = negated ? index - 1 : index
    if (negated && (!minus(index) || minus(index - 1))) return
    const before = tokens[first - 1]
    if (!negated && before && before.kind === 'logic' && before.end === token.start) return
    if (piece(first - 1) === 'OR' || piece(index + 3) === 'OR') return
    const start = (tokens[first] as QueryToken).start
    const [from, to] = outer.get(start) ?? [start, value.end]
    out.push({ op: piece(index + 1), raw: piece(index + 2), start: from, end: to })
  })
  return out
}

/**
 * `text` with each run of spaces between its terms made one, trimmed. A
 * quoted value is one token, so the spaces in it stay as typed: two in
 * `name:"a  b"` are part of what it looks for.
 */
export function tidied(text: string): string {
  let out = ''
  let at = 0
  for (const token of tokenize(text)) {
    out += text.slice(at, token.start)
    out += token.kind === 'space' ? ' ' : text.slice(token.start, token.end)
    at = token.end
  }
  return (out + text.slice(at)).trim()
}

/** `text` without `terms`, the spaces between its terms closed up (`tidied`). */
export function withoutTerms(text: string, terms: readonly KeyTerm[]): string {
  let out = text
  // Back to front, so each term's indices still hold.
  for (const found of [...terms].sort((a, b) => b.start - a.start))
    out = `${out.slice(0, found.start)}${out.slice(found.end)}`
  return tidied(out)
}

/** What a filter beside the field shows for `key`: the value of the query's
 * one top-level `key:` or `key=` term when it names one thing (not `a|b`,
 * not `*`), else null. */
export function queryTerm(text: string, key: string): { op: string; value: string } | null {
  const terms = topTerms(text, key)
  if (terms.length !== 1) return null
  const { op, raw } = terms[0] as KeyTerm
  if (raw === '*' || (!raw.startsWith('"') && raw.includes('|'))) return null
  return { op, value: unquote(raw) }
}

/** The class the selector shows: the query's one top-level `class:` term
 * naming one class, or null. */
export function queryClass(text: string): string | null {
  return queryTerm(text, 'class')?.value ?? null
}

/**
 * The query with its top-level `key:`/`key=` terms taken out and, for a
 * value, `key<op><value>` put in: where the first of them stood, else at the
 * front for a class (the selector that comes first) and at the end for the
 * rest. The rest of the query stays as typed.
 */
export function withQueryTerm(
  text: string,
  key: string,
  value: string | null,
  op: ':' | '=' = ':',
): string {
  const terms = topTerms(text, key)
  const term = value ? `${key}${op}${queryValue(value)}` : ''
  const inPlace = key !== 'class' && terms.length > 0
  let out = text
  // Back to front, so each term's indices still hold.
  for (let index = terms.length - 1; index >= 0; index -= 1) {
    const found = terms[index] as KeyTerm
    const put = inPlace && index === 0 ? term : ''
    out = `${out.slice(0, found.start)}${put}${out.slice(found.end)}`
  }
  out = tidied(out)
  if (!term || inPlace) return out
  if (key === 'class') return out ? `${term} ${out}` : term
  return out ? `${out} ${term}` : term
}

/** The query with its top-level `class:` terms replaced by `class:<ref>` at
 * the front, or taken out for null; the rest stays as typed. */
export function withQueryClass(text: string, ref: string | null): string {
  return withQueryTerm(text, 'class', ref)
}

// -- the default search ------------------------------------------------------

/** The built-in field `section.field` reads in `vocabulary`, as the server
 * resolves it: a field added under a short name (`purchase.vendor`) is the
 * added field instead. */
function builtinField(section: string, field: string, vocabulary?: QueryVocabulary) {
  const found = sectionField(section, field)
  if (found?.name === field) return found
  const added = vocabulary?.sections?.[section] ?? []
  return added.some((item) => refName(item.name) === field) ? undefined : found
}

/** What a key is about, as the server reads it: `maker` and `manufacturer`
 * are one (`qty` and `quantity` too), as is `details.manufacturer`, a class field (`server.board`) any case. */
function keyAbout(
  text: string,
  tokens: QueryToken[],
  index: number,
  vocabulary?: QueryVocabulary,
): string {
  const piece = (at: number) => {
    const token = tokens[at] as QueryToken
    return text.slice(token.start, token.end).toLowerCase()
  }
  const key = piece(index)
  if (tokens[index + 1]?.kind === 'dot' && tokens[index + 2]?.kind === 'key') {
    const field = piece(index + 2)
    const found = builtinField(key, field, vocabulary)
    // A built-in field is one key under each of its names (`purchase.vendor` is `purchase.shop`).
    return found ? (found.key ?? `${key}.${found.name}`) : `${key}.${field}`
  }
  return SAME_KEY[key] ?? sumKey(key)
}

/** The keys the terms of `text` are about, however deep. */
export function keysAbout(text: string, vocabulary?: QueryVocabulary): Set<string> {
  const tokens = tokenize(text).filter((token) => token.kind !== 'space')
  const out = new Set<string>()
  tokens.forEach((token, index) => {
    // The field half of `class.field` is read with its class.
    if (token.kind === 'key' && tokens[index - 1]?.kind !== 'dot')
      out.add(keyAbout(text, tokens, index, vocabulary))
  })
  return out
}

/** The terms that stand side by side at the top level of `text` (an OR and
 * what it joins are one, a group is one), each as written. */
function sideBySide(text: string): string[] {
  const tokens = tokenize(text)
  const out: string[] = []
  let depth = 0
  let start = -1
  let end = -1
  let joined = false
  tokens.forEach((token, index) => {
    if (token.kind === 'space') return
    const piece = text.slice(token.start, token.end)
    const or = token.kind === 'logic' && piece === 'OR'
    const spaced = tokens[index - 1]?.kind === 'space'
    if (start < 0) start = token.start
    else if (depth === 0 && spaced && !or && !joined) {
      out.push(text.slice(start, end))
      start = token.start
    }
    joined = or
    if (token.kind === 'logic' && piece === '(') depth += 1
    if (token.kind === 'logic' && piece === ')') depth -= 1
    end = token.end
  })
  if (start >= 0) out.push(text.slice(start, end))
  return out
}

/**
 * The query the Things page sends: what is typed, laid over the workspace's
 * default search. A typed term about a key takes the place of the default's
 * terms about it (`status:wanted` of `status:owned`, `status:any` drops
 * it); the default's other terms stay, first.
 */
export function withDefaultSearch(
  base: string,
  typed: string,
  vocabulary?: QueryVocabulary,
): string {
  return [...defaultTermsKept(base, typed, vocabulary), typed.trim()].filter(Boolean).join(' ')
}

/** The default search's terms that what is typed leaves in place, each as written. */
function defaultTermsKept(base: string, typed: string, vocabulary?: QueryVocabulary): string[] {
  const said = keysAbout(typed, vocabulary)
  return sideBySide(base).filter(
    (term) => ![...keysAbout(term, vocabulary)].some((key) => said.has(key)),
  )
}

export interface DefaultFilter {
  /** The default search's terms as written (`status:owned`, `tag:home`):
   * those about one key (or keys a term joins) go together, as `key:any`
   * drops every term about its key. */
  terms: string[]
  /** The keys they are about: `key:any` for each drops them. */
  keys: string[]
}

/** The filters of the default search still applied under what is typed: the
 * terms a typed `key:any` could drop, grouped by the keys they share. A
 * `sort:` term filters nothing, and a plain word has no key to drop it by:
 * neither is one. */
export function defaultFilters(
  base: string,
  typed: string,
  vocabulary?: QueryVocabulary,
): DefaultFilter[] {
  const out: DefaultFilter[] = []
  for (const term of defaultTermsKept(base, typed, vocabulary)) {
    const keys = [...keysAbout(term, vocabulary)]
    if (!keys.length || keys.includes('sort') || keys.includes('layout')) continue
    const sharing = out.filter((one) => one.keys.some((key) => keys.includes(key)))
    const merged = {
      terms: [...sharing.flatMap((one) => one.terms), term],
      keys: [...new Set([...sharing.flatMap((one) => one.keys), ...keys])],
    }
    out.splice(0, out.length, ...out.filter((one) => !sharing.includes(one)), merged)
  }
  return out
}

/** The layout the query's top-level `layout:` terms ask for, as the server
 * reads them: the last one, `layout:any` letting go of those before it; null
 * for none (or one the server refuses). */
export function queryLayout(text: string): Layout | null {
  let out: Layout | null = null
  for (const term of topTerms(text, 'layout')) {
    if (term.op !== ':') continue
    const raw = unquote(term.raw).toLowerCase()
    if (raw === 'any' && !term.raw.startsWith('"')) out = null
    else if ((LAYOUTS as readonly string[]).includes(raw)) out = raw as Layout
  }
  return out
}

/** What the query finds, without its top-level `layout:` terms, which find
 * every Thing: null where one names no layout (the server refuses it). */
export function withoutLayout(text: string): string | null {
  const named = topTerms(text, 'layout').every(
    (term) =>
      term.op === ':' &&
      ['any', ...LAYOUTS].includes(term.raw.toLowerCase()) &&
      !term.raw.startsWith('"'),
  )
  return named ? withQueryTerm(text, 'layout', null) : null
}

/** The query with its top-level `layout:` terms replaced by one for `layout`
 * (where the first stood, else at the end), or taken out for null. */
export function withQueryLayout(text: string, layout: Layout | null): string {
  return withQueryTerm(text, 'layout', layout)
}

/** What `count` Things the default's `terms` hide are: `status:owned` (or
 * `status:owned|gone -status:gone`) hides the Wanted and Gone ones; other
 * terms say they are what hides them. */
export function hiddenByLabel(terms: string[], count: number): string {
  const statuses = terms.map((term) => /^(-?)status:([a-z|]+)$/i.exec(term))
  if (statuses.every(Boolean)) {
    let shown: string[] = [...STATUSES]
    for (const [, not, values] of statuses as RegExpExecArray[]) {
      const named = (values as string).toLowerCase().split('|')
      shown = shown.filter((value) => named.includes(value) !== !!not)
    }
    const hidden = STATUSES.filter((value) => !shown.includes(value))
    if (hidden.length && hidden.length < STATUSES.length)
      return `${count} ${hidden.map((value) => value[0]?.toUpperCase() + value.slice(1)).join(' or ')}`
  }
  return `${count} outside ${terms.join(' ')}`
}

/** The query with its top-level `key:`/`key=` terms taken out and `key:any`
 * put at the end: no filter on the key, the default search's term on it
 * dropped too. */
export function withQueryAny(text: string, key: string): string {
  return [withQueryTerm(text, key, null), `${key}:any`].filter(Boolean).join(' ')
}

// -- sort: ------------------------------------------------------------------

export interface QuerySort {
  /** A key of SORT_KEYS or a class field (`server.ram`), lower case. */
  key: string
  direction: 'asc' | 'desc'
}

/** The query's top-level `sort:` terms in order, as the server orders by
 * them: `sort:any` lets go of those before it. */
export function querySorts(text: string, vocabulary?: QueryVocabulary): QuerySort[] {
  let out: QuerySort[] = []
  for (const term of topTerms(text, 'sort')) {
    if (term.op !== ':') continue
    const raw = unquote(term.raw).toLowerCase()
    if (raw === 'any' && !term.raw.startsWith('"')) {
      out = []
      continue
    }
    const colon = raw.lastIndexOf(':')
    const way = raw.slice(colon + 1)
    out.push(
      colon >= 0 && (way === 'asc' || way === 'desc')
        ? { key: sortKey(raw.slice(0, colon), vocabulary), direction: way }
        : { key: sortKey(raw, vocabulary), direction: 'asc' },
    )
  }
  return out
}

/** A sort key as the Sort menu knows it: `purchase.price` is `price`,
 * `details.manufacturer` and `manufacturer` are `maker`, `qty` is `quantity`,
 * `total(price)` is `sum(price)`. */
function sortKey(key: string, vocabulary?: QueryVocabulary): string {
  if (SUM_KEY.test(key)) return sumKey(key)
  const [section = '', field] = key.split('.')
  if (field === undefined) return SAME_KEY[key] ?? key
  return builtinField(section, field, vocabulary)?.sort ?? key
}

/** The term `sort` writes for `key` in `direction` (`sort:server.ram:desc`). */
function sortTerm(key: string, direction: 'asc' | 'desc'): string {
  return `sort:${key}${direction === 'desc' ? ':desc' : ''}`
}

/** The query with its top-level `sort:` terms replaced by one for `key`, at the end. */
export function withQuerySort(text: string, key: string, direction: 'asc' | 'desc'): string {
  const out = withQueryTerm(text, 'sort', null)
  return [out, sortTerm(key, direction)].filter(Boolean).join(' ')
}

/** The query with its top-level `sort:` terms replaced by `sorts`: where the
 * first of them stood, else at the end; none takes them out. */
export function withQuerySorts(text: string, sorts: readonly QuerySort[]): string {
  const terms = topTerms(text, 'sort')
  const put = sorts.map((one) => sortTerm(one.key, one.direction)).join(' ')
  if (!terms.length) return [text.trim(), put].filter(Boolean).join(' ')
  let out = text
  // Back to front, so each term's indices still hold.
  for (let index = terms.length - 1; index >= 0; index -= 1) {
    const found = terms[index] as KeyTerm
    out = `${out.slice(0, found.start)}${index === 0 ? put : ''}${out.slice(found.end)}`
  }
  return tidied(out)
}

/**
 * The query's pieces for its colours: those of `tokenize`, with a `sort:`
 * term's value taken apart as the server reads it, its class field coloured
 * as a key (`sort:` `server` `.` `ram`) and its direction as a value (`:desc`).
 */
export function highlightTokens(text: string): QueryToken[] {
  const tokens = tokenize(text)
  const out: QueryToken[] = []
  tokens.forEach((token, index) => {
    const op = tokens[index - 1]
    const key = tokens[index - 2]
    // `quantity<consumable.keep`: the value is a field, coloured as a key.
    if (
      token.kind === 'value' &&
      op?.kind === 'op' &&
      fieldValue(text.slice(op.start, op.end), text.slice(token.start, token.end))
    ) {
      const dot = text.indexOf('.', token.start)
      if (dot < 0 || dot >= token.end) out.push({ ...token, kind: 'key' })
      else
        out.push(
          { kind: 'key', start: token.start, end: dot },
          { kind: 'dot', start: dot, end: dot + 1 },
          { kind: 'key', start: dot + 1, end: token.end },
        )
      return
    }
    const sorted =
      token.kind === 'value' &&
      op?.kind === 'op' &&
      text.slice(op.start, op.end) === ':' &&
      key?.kind === 'key' &&
      tokens[index - 3]?.kind !== 'dot' &&
      text.slice(key.start, key.end).toLowerCase() === 'sort' &&
      text[token.start] !== '"'
    if (!sorted) {
      out.push(token)
      return
    }
    const raw = text.slice(token.start, token.end)
    const colon = raw.lastIndexOf(':')
    const way = raw.slice(colon + 1).toLowerCase()
    const keyEnd = colon >= 0 && (way === 'asc' || way === 'desc') ? token.start + colon : token.end
    const dot = text.indexOf('.', token.start)
    const push = (kind: QueryToken['kind'], start: number, end: number) => {
      if (end > start) out.push({ kind, start, end })
    }
    // `sort:sum(server.ram)`: the sum is one key.
    if (TOTAL_WHOLE.test(text.slice(token.start, keyEnd))) push('key', token.start, keyEnd)
    else if (dot >= 0 && dot < keyEnd) {
      push('key', token.start, dot)
      push('dot', dot, dot + 1)
      push('key', dot + 1, keyEnd)
    } else push('key', token.start, keyEnd)
    if (keyEnd < token.end) {
      push('op', keyEnd, keyEnd + 1)
      push('value', keyEnd + 1, token.end)
    }
  })
  return out
}
