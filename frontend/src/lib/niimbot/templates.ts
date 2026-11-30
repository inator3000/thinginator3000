// A label template: what a printed label holds and where, in mm from the
// label's top left as it reads (`x` along the tape, `y` across it). Its items
// are QR codes (the Thing's link), text with the Thing's fields in braces
// ({code}, {name}, {place}, {path}, {class}, {bought}, {field:Field name}),
// lines and boxes. `repeat` (1 to 4) splits the label along its length into
// that many equal slots, a Thing in each: the items are then placed in a slot
// and drawn in every one (`slotSize`). A workspace keeps its own as JSON (written as YAML in the
// editor); the built-in ones are drawn for each label size (builtins.ts).
//
// `checkTemplate` reads a definition as the server checks it before keeping
// it (backend app/application/label_templates/definition.py): the same rules
// and words, each problem with where it is (`['items', 2, 'x']`), so the
// editor names a problem's line while it is typed.

export type Location = readonly (string | number)[]
export interface TemplateProblem {
  at: Location
  message: string
}

export interface QrItem {
  kind: 'qrcode'
  x: number
  y: number
  size: number
}
export interface TextItem {
  kind: 'text'
  text: string
  x: number
  y: number
  /** To the label's end when not given. */
  width: number | null
  font: number
  lines: number
  align: 'left' | 'center' | 'right'
  /** Where fewer lines than `lines` sit in the text's box. */
  valign: 'top' | 'middle' | 'bottom'
  bold: boolean
  mono: boolean
  /** A smaller font, down to half, before the text is cut with "…". */
  shrink: boolean
}
export interface LineItem {
  kind: 'line'
  x1: number
  y1: number
  x2: number
  y2: number
  width: number
}
export interface RectItem {
  kind: 'rect'
  x: number
  y: number
  w: number
  h: number
  width: number
  fill: boolean
}
export type TemplateItem = QrItem | TextItem | LineItem | RectItem

/** A label's size in mm: across the tape (the printhead's side) and along it. */
export interface LabelMm {
  across: number
  along: number
}

export interface LabelTemplateSpec {
  name: string
  size: LabelMm
  /** The Things one label holds, side by side along it, each in a slot of its own; 1 when not given. */
  repeat?: number
  items: TemplateItem[]
  /** Where each item was given in the definition (`['items', 2]`). */
  where: Location[]
}

// A label's sides, in mm (the server's own bound: definition.py): what the
// app can draw, not what one printer takes. A label is drawn at its
// printer's resolution on a canvas, and a canvas stops at 32,767 dots a
// side: 1000 mm holds up to about 830 dpi. What a printer prints across is
// its printhead's (label.ts, pastThePrinthead).
/** The mm a label may be across the tape: the least and the most. */
export const LABEL_ACROSS = [5, 1000] as const
/** The mm a label may be along the tape: the least and the most. */
export const LABEL_ALONG = [10, 1000] as const
const MAX_ITEMS = 40
const MAX_NAME = 80
const MAX_TEXT = 200
const FONT_PT = [4, 72] as const
const MAX_LINES = 5
const STROKE_MM = [0.1, 5] as const
const REPEAT = [1, 4] as const
const REPEAT_HELP = `repeat is how many Things one label holds, side by side along it: a whole number, ${REPEAT[0]} to ${REPEAT[1]}`

/** The Things a label of `spec` holds. */
export const repeatOf = (spec: Pick<LabelTemplateSpec, 'repeat'>) => spec.repeat ?? 1
/** One Thing's part of a label of `spec`, in mm: its slot, the label itself for one. */
export const slotSize = (spec: Pick<LabelTemplateSpec, 'size' | 'repeat'>): LabelMm => ({
  across: spec.size.across,
  along: spec.size.along / repeatOf(spec),
})
/** A text line is 1.2 of its font size high; a point is 1/72 inch. */
export const LINE_HEIGHT = 1.2
export const MM_PER_PT = 25.4 / 72
const EPSILON = 1e-6
const DEFAULT_FONT = 8
const DEFAULT_STROKE = 0.3

const FIELDS = ['code', 'name', 'place', 'path', 'class', 'bought'] as const
const KINDS = ['qrcode', 'text', 'line', 'rect'] as const
type Kind = (typeof KINDS)[number]
const KEYS: Record<Kind, readonly string[]> = {
  qrcode: ['x', 'y', 'size'],
  text: ['x', 'y', 'width', 'font', 'lines', 'align', 'valign', 'bold', 'mono', 'shrink'],
  line: ['x1', 'y1', 'x2', 'y2', 'width'],
  rect: ['x', 'y', 'w', 'h', 'width', 'fill'],
}
/**
 * A definition with its keys in the order one writes them: name, size, items,
 * and each item's kind first, then its keys as listed above. The server hands
 * a definition back in its database's order (PostgreSQL's jsonb: shortest key
 * first), which would show a text item as `- x: 13` with its text at the end.
 */
export function inWrittenOrder(definition: unknown): unknown {
  if (!isPlainObject(definition)) return definition
  const top = ordered(definition, ['name', 'size', 'repeat', 'items'])
  if (Array.isArray(top.items)) top.items = top.items.map(itemInWrittenOrder)
  return top
}

function itemInWrittenOrder(item: unknown): unknown {
  if (!isPlainObject(item)) return item
  const kind = KINDS.find((one) => one in item)
  if (!kind) return item
  const own = item[kind]
  const out = ordered(item, [kind, ...KEYS[kind]])
  if (isPlainObject(own)) out[kind] = ordered(own, KEYS[kind])
  return out
}

function isPlainObject(value: unknown): value is Record<string, unknown> {
  return typeof value === 'object' && value !== null && !Array.isArray(value)
}

function ordered(value: Record<string, unknown>, first: readonly string[]) {
  const out: Record<string, unknown> = {}
  for (const key of first) if (key in value) out[key] = value[key]
  for (const [key, one] of Object.entries(value)) if (!(key in out)) out[key] = one
  return out
}

const REQUIRED: Record<Kind, readonly string[]> = {
  qrcode: ['x', 'y', 'size'],
  text: ['x', 'y'],
  line: ['x1', 'y1', 'x2', 'y2'],
  rect: ['x', 'y', 'w', 'h'],
}
const ALIGNS = ['left', 'center', 'right'] as const
const VALIGNS = ['top', 'middle', 'bottom'] as const
const FIELD_HELP = 'use {code}, {name}, {place}, {path}, {class}, {bought} or {field:Field name}'
const SIZE_HELP = `size is across × along the tape in mm, as 12x40: ${LABEL_ACROSS[0]} to ${LABEL_ACROSS[1]} across, ${LABEL_ALONG[0]} to ${LABEL_ALONG[1]} along`

/** A length as the editor shows it: `12`, `12.5`. */
export const mm = (value: number) => String(Math.round(value * 100) / 100)

/** `12x40`, as a size's key. */
export const sizeKey = (size: LabelMm) => `${mm(size.across)}x${mm(size.along)}`

/**
 * What a new template starts with, drawn for `size`: a QR code and two texts,
 * one key a line, the QR code's place in its own mapping as a saved template
 * reopens (`templateDefinition`).
 */
export const starterTemplate = (size: LabelMm) => `name: Shelf label
size: ${sizeKey(size)}
items:
  - qrcode:
      x: 0
      y: 0
      size: 12
  - text: "{name}"
    x: 13
    y: 1
    font: 9
    lines: 2
  - text: "{code} · {place}"
    x: 13
    y: 8
    font: 7
`

/** `12x40` (or `12 × 40`) within the sizes a label may be, else null. */
function parseSize(value: unknown): LabelMm | null {
  if (typeof value !== 'string') return null
  const found = /^\s*(\d+(?:\.\d+)?)\s*[x×]\s*(\d+(?:\.\d+)?)\s*$/.exec(value)
  if (!found) return null
  const across = Number(found[1])
  const along = Number(found[2])
  if (
    across < LABEL_ACROSS[0] ||
    across > LABEL_ACROSS[1] ||
    along < LABEL_ALONG[0] ||
    along > LABEL_ALONG[1]
  )
    return null
  return { across, along }
}

/** What is wrong with the fields in `text`, or null. */
export function fieldProblem(text: string): string | null {
  let at = 0
  while (at < text.length) {
    const char = text[at]
    if (char === '{') {
      if (text.startsWith('{{', at)) {
        at += 2
        continue
      }
      const end = text.indexOf('}', at)
      const inner = end < 0 ? '' : text.slice(at + 1, end)
      if (end < 0 || inner.includes('{')) return 'a { without its }: write {{ for a brace'
      if (inner.startsWith('field:')) {
        if (!inner.slice('field:'.length).trim())
          return '{field:…} names a field: {field:Serial number}'
      } else if (!(FIELDS as readonly string[]).includes(inner)) {
        return `unknown field {${inner}}: ${FIELD_HELP}`
      }
      at = end + 1
      continue
    }
    if (char === '}') {
      if (text.startsWith('}}', at)) {
        at += 2
        continue
      }
      return 'a } without its {: write }} for a brace'
    }
    at++
  }
  return null
}

/** What a label's text is filled with: the Thing's values, empty where it has none. */
export interface LabelFields {
  code?: string | null
  name?: string | null
  /** The place it is in. */
  place?: string | null
  /** Every place it is in, outermost first: `Garage › Shelf 2`. */
  path?: string | null
  class?: string | null
  bought?: string | null
  /** Class fields by name, any case. */
  fields?: Readonly<Record<string, string | null | undefined>>
}

/** `text` with each field in braces put in, a missing one empty. */
export function fillFields(text: string, values: LabelFields): string {
  const byName = new Map(
    Object.entries(values.fields ?? {}).map(([name, value]) => [name.trim().toLowerCase(), value]),
  )
  return text.replace(/\{\{|\}\}|\{([^{}]*)\}/g, (whole, inner: string | undefined) => {
    if (whole === '{{') return '{'
    if (whole === '}}') return '}'
    const name = inner ?? ''
    if (name.startsWith('field:'))
      return byName.get(name.slice('field:'.length).trim().toLowerCase()) ?? ''
    if ((FIELDS as readonly string[]).includes(name))
      return values[name as (typeof FIELDS)[number]] ?? ''
    return ''
  })
}

/** The class fields the template's text names, as written. */
export function namedFields(spec: Pick<LabelTemplateSpec, 'items'>): string[] {
  const names = new Set<string>()
  for (const item of spec.items) {
    if (item.kind !== 'text') continue
    for (const found of item.text.matchAll(/(?<!\{)\{field:([^{}]+)\}/g))
      names.add(found[1]!.trim())
  }
  return [...names]
}

type Entry = { value: unknown; at: Location }

function number(value: unknown): number | null {
  return typeof value === 'number' && Number.isFinite(value) ? value : null
}

class ItemReader {
  problems: TemplateProblem[] = []
  readonly at: Location
  readonly kind: Kind
  readonly values: Map<string, Entry>
  constructor(at: Location, kind: Kind, values: Map<string, Entry>) {
    this.at = at
    this.kind = kind
    this.values = values
  }

  problem(key: string | null, message: string) {
    const entry = key === null ? undefined : this.values.get(key)
    this.problems.push({ at: entry ? entry.at : this.at, message })
  }

  number(key: string, fallback: number | null = null): number | null {
    const entry = this.values.get(key)
    if (!entry) return fallback
    const value = number(entry.value)
    if (value === null) this.problem(key, `${key} is a number of mm, as 2 or 1.5`)
    return value
  }

  flag(key: string): boolean {
    const entry = this.values.get(key)
    if (!entry) return false
    if (typeof entry.value !== 'boolean') {
      this.problem(key, `${key} is true or false`)
      return false
    }
    return entry.value
  }
}

const isMapping = (value: unknown): value is Record<string, unknown> =>
  typeof value === 'object' && value !== null && !Array.isArray(value)

function readItem(raw: unknown, at: Location): ItemReader | TemplateProblem {
  if (!isMapping(raw))
    return { at, message: `an item is one of ${KINDS.join(', ')}, with where it goes` }
  const kinds = Object.keys(raw).filter((key): key is Kind =>
    (KINDS as readonly string[]).includes(key),
  )
  if (!kinds.length) return { at, message: `an item is one of ${KINDS.join(', ')}` }
  if (kinds.length > 1)
    return { at, message: `an item is one kind: ${kinds[0]} or ${kinds[1]}, not both` }
  const kind = kinds[0]!
  const values = new Map<string, Entry>()
  const item = new ItemReader(at, kind, values)
  const allowed = KEYS[kind]
  const words = `a ${kind === 'qrcode' ? 'QR code' : kind} takes ${allowed.join(', ')}`
  const own = raw[kind]
  if (kind === 'text') {
    if (typeof own !== 'string')
      item.problems.push({
        at: [...at, kind],
        message: 'text is the words to print, in quotes, with {name} and other fields',
      })
    else values.set('text', { value: own, at: [...at, kind] })
  } else if (isMapping(own)) {
    for (const [key, value] of Object.entries(own)) {
      if (!allowed.includes(key))
        item.problems.push({ at: [...at, kind, key], message: `unknown key “${key}”: ${words}` })
      else values.set(key, { value, at: [...at, kind, key] })
    }
  } else if (own !== null && own !== undefined) {
    item.problems.push({
      at: [...at, kind],
      message: `${kind} takes its place beside it: ${words}`,
    })
  }
  for (const [key, value] of Object.entries(raw)) {
    if (key === kind) continue
    if (!allowed.includes(key))
      item.problems.push({ at: [...at, key], message: `unknown key “${key}”: ${words}` })
    else if (values.has(key))
      item.problems.push({ at: [...at, key], message: `${key} is given twice` })
    else values.set(key, { value, at: [...at, key] })
  }
  for (const key of REQUIRED[kind])
    if (!values.has(key)) item.problem(null, `${key} is missing: ${words}`)
  return item
}

function start(item: ItemReader, key: string, value: number | null, label: LabelMm) {
  if (value === null) return
  const end = key.startsWith('x') ? label.along : label.across
  if (value < -EPSILON || value >= end - EPSILON)
    item.problem(key, `${key} ${mm(value)} mm is outside a ${mm(end)} mm label`)
}

function reaches(item: ItemReader, key: string, reach: number, end: number, what: string) {
  if (reach > end + EPSILON)
    item.problem(key, `${what} ends at ${mm(reach)} mm, past the ${mm(end)} mm label`)
}

const on = (value: number | null, end: number): value is number =>
  value !== null && value >= 0 && value < end

function stroke(item: ItemReader): number {
  const width = item.number('width')
  if (width !== null && (width < STROKE_MM[0] || width > STROKE_MM[1]))
    item.problem('width', `width is the line's in mm, ${STROKE_MM[0]} to ${STROKE_MM[1]}`)
  return width ?? DEFAULT_STROKE
}

function checkQr(item: ItemReader, label: LabelMm): QrItem {
  const x = item.number('x')
  const y = item.number('y')
  const size = item.number('size')
  start(item, 'x', x, label)
  start(item, 'y', y, label)
  if (size !== null) {
    if (size <= 0) item.problem('size', "size is the code's side in mm, more than 0")
    else {
      if (on(x, label.along)) reaches(item, 'size', x + size, label.along, 'the code')
      if (on(y, label.across)) reaches(item, 'size', y + size, label.across, 'the code')
    }
  }
  return { kind: 'qrcode', x: x ?? 0, y: y ?? 0, size: size ?? 0 }
}

function checkText(item: ItemReader, label: LabelMm): TextItem {
  const text = item.values.get('text')?.value
  if (typeof text === 'string') {
    if (text.length > MAX_TEXT) item.problem('text', `text is at most ${MAX_TEXT} characters`)
    else {
      const problem = fieldProblem(text)
      if (problem) item.problem('text', problem)
    }
  }
  const x = item.number('x')
  const y = item.number('y')
  start(item, 'x', x, label)
  start(item, 'y', y, label)
  let font = item.number('font', DEFAULT_FONT)
  if (font !== null && (font < FONT_PT[0] || font > FONT_PT[1])) {
    item.problem('font', `font is the size in pt, ${FONT_PT[0]} to ${FONT_PT[1]}`)
    font = null
  }
  let lines: number | null = 1
  const linesEntry = item.values.get('lines')
  if (linesEntry) {
    const raw = linesEntry.value
    if (typeof raw !== 'number' || !Number.isInteger(raw) || raw < 1 || raw > MAX_LINES) {
      item.problem('lines', `lines is a whole number, 1 to ${MAX_LINES}`)
      lines = null
    } else lines = raw
  }
  const alignEntry = item.values.get('align')
  const align = alignEntry?.value ?? 'left'
  if (!(ALIGNS as readonly unknown[]).includes(align))
    item.problem('align', 'align is left, center or right')
  const valign = item.values.get('valign')?.value ?? 'top'
  if (!(VALIGNS as readonly unknown[]).includes(valign))
    item.problem('valign', 'valign is top, middle or bottom')
  const bold = item.flag('bold')
  const mono = item.flag('mono')
  const shrink = item.flag('shrink')
  const width = item.number('width')
  if (width !== null && on(x, label.along)) {
    if (width <= 0) item.problem('width', "width is the text's in mm, more than 0")
    else reaches(item, 'width', x + width, label.along, 'the text')
  }
  if (font !== null && lines !== null && on(y, label.across)) {
    const reach = y + lines * font * MM_PER_PT * LINE_HEIGHT
    if (reach > label.across + EPSILON)
      item.problem(
        item.values.has('font') ? 'font' : 'y',
        `the text ends at ${mm(reach)} mm, past the ${mm(label.across)} mm label: a smaller font or fewer lines`,
      )
  }
  return {
    kind: 'text',
    text: typeof text === 'string' ? text : '',
    x: x ?? 0,
    y: y ?? 0,
    width,
    font: font ?? DEFAULT_FONT,
    lines: lines ?? 1,
    align: (ALIGNS as readonly unknown[]).includes(align) ? (align as TextItem['align']) : 'left',
    valign: (VALIGNS as readonly unknown[]).includes(valign)
      ? (valign as TextItem['valign'])
      : 'top',
    bold,
    mono,
    shrink,
  }
}

function checkLine(item: ItemReader, label: LabelMm): LineItem {
  const ends: Record<string, number> = {}
  for (const key of ['x1', 'x2', 'y1', 'y2']) {
    const value = item.number(key)
    if (value === null) continue
    const end = key.startsWith('x') ? label.along : label.across
    if (value < -EPSILON || value > end + EPSILON)
      item.problem(key, `${key} ${mm(value)} mm is outside a ${mm(end)} mm label`)
    ends[key] = value
  }
  const width = stroke(item)
  return {
    kind: 'line',
    x1: ends.x1 ?? 0,
    y1: ends.y1 ?? 0,
    x2: ends.x2 ?? 0,
    y2: ends.y2 ?? 0,
    width,
  }
}

function checkRect(item: ItemReader, label: LabelMm): RectItem {
  const x = item.number('x')
  const y = item.number('y')
  const w = item.number('w')
  const h = item.number('h')
  start(item, 'x', x, label)
  start(item, 'y', y, label)
  for (const [key, value, from, end] of [
    ['w', w, x, label.along],
    ['h', h, y, label.across],
  ] as const) {
    if (value === null) continue
    if (value <= 0) item.problem(key, `${key} is the box's in mm, more than 0`)
    else if (on(from, end)) reaches(item, key, from + value, end, 'the box')
  }
  const width = stroke(item)
  const fill = item.flag('fill')
  return { kind: 'rect', x: x ?? 0, y: y ?? 0, w: w ?? 0, h: h ?? 0, width, fill }
}

const CHECKS = { qrcode: checkQr, text: checkText, line: checkLine, rect: checkRect }

export type Checked =
  | { ok: true; spec: LabelTemplateSpec }
  | { ok: false; problems: TemplateProblem[] }

/** The template a definition describes, or every problem in it. */
export function checkTemplate(definition: unknown): Checked {
  if (!isMapping(definition))
    return {
      ok: false,
      problems: [{ at: [], message: 'a template is a mapping of name, size and items' }],
    }
  const problems: TemplateProblem[] = []
  for (const key of Object.keys(definition))
    if (!['name', 'size', 'repeat', 'items'].includes(key))
      problems.push({
        at: [key],
        message: `unknown key “${key}”: a template has name, size, repeat, items`,
      })
  const has = (key: string) => key in definition
  const name = definition.name
  let named: string | null = null
  if (typeof name !== 'string' || !name.trim())
    problems.push({ at: has('name') ? ['name'] : [], message: 'name: give the template a name' })
  else if (name.trim().length > MAX_NAME)
    problems.push({ at: ['name'], message: `name is at most ${MAX_NAME} characters` })
  else named = name.trim()
  const size = parseSize(definition.size)
  if (!size) problems.push({ at: has('size') ? ['size'] : [], message: SIZE_HELP })
  let repeat: number | null = 1
  if (has('repeat')) {
    const raw = definition.repeat
    if (typeof raw !== 'number' || !Number.isInteger(raw) || raw < REPEAT[0] || raw > REPEAT[1]) {
      problems.push({ at: ['repeat'], message: REPEAT_HELP })
      repeat = null
    } else repeat = raw
  }
  // What each Thing's items are placed in: a slot of the label, the whole label for one.
  const slot = size && repeat ? slotSize({ size, repeat }) : null
  const items: TemplateItem[] = []
  const where: Location[] = []
  const raw = definition.items
  if (!Array.isArray(raw) || !raw.length)
    problems.push({
      at: has('items') ? ['items'] : [],
      message: 'items: what is on the label, a list of qrcode, text, line, rect',
    })
  else if (raw.length > MAX_ITEMS)
    problems.push({ at: ['items'], message: `a template holds at most ${MAX_ITEMS} items` })
  else
    raw.forEach((one, index) => {
      const item = readItem(one, ['items', index])
      if (!(item instanceof ItemReader)) {
        problems.push(item)
        return
      }
      if (slot) {
        items.push(CHECKS[item.kind](item, slot))
        where.push(item.at)
      }
      problems.push(...item.problems)
    })
  if (problems.length || named === null || !size || !repeat) return { ok: false, problems }
  return { ok: true, spec: { name: named, size, ...(repeat > 1 ? { repeat } : {}), items, where } }
}

const tenth = (value: number) => Math.round(value * 10) / 10

/** A template as its definition: each item as the editor writes it, defaults left out. */
export function templateDefinition(spec: Omit<LabelTemplateSpec, 'where'>) {
  return {
    name: spec.name,
    size: sizeKey(spec.size),
    ...(repeatOf(spec) > 1 ? { repeat: repeatOf(spec) } : {}),
    items: spec.items.map((item) => {
      switch (item.kind) {
        case 'qrcode':
          return { qrcode: { x: tenth(item.x), y: tenth(item.y), size: tenth(item.size) } }
        case 'text':
          return {
            text: item.text,
            x: tenth(item.x),
            y: tenth(item.y),
            ...(item.width === null ? {} : { width: tenth(item.width) }),
            ...(item.font === DEFAULT_FONT ? {} : { font: tenth(item.font) }),
            ...(item.lines === 1 ? {} : { lines: item.lines }),
            ...(item.align === 'left' ? {} : { align: item.align }),
            ...(item.valign === 'top' ? {} : { valign: item.valign }),
            ...(item.bold ? { bold: true } : {}),
            ...(item.mono ? { mono: true } : {}),
            ...(item.shrink ? { shrink: true } : {}),
          }
        case 'line':
          return {
            line: {
              x1: tenth(item.x1),
              y1: tenth(item.y1),
              x2: tenth(item.x2),
              y2: tenth(item.y2),
              ...(item.width === DEFAULT_STROKE ? {} : { width: item.width }),
            },
          }
        case 'rect':
          return {
            rect: {
              x: tenth(item.x),
              y: tenth(item.y),
              w: tenth(item.w),
              h: tenth(item.h),
              ...(item.width === DEFAULT_STROKE ? {} : { width: item.width }),
              ...(item.fill ? { fill: true } : {}),
            },
          }
      }
    }),
  }
}
