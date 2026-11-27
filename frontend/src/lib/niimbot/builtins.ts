import {
  type LabelMm,
  type LabelTemplateSpec,
  LINE_HEIGHT,
  MM_PER_PT,
  type TemplateItem,
  type TextItem,
} from './templates'

// The built-in label templates, drawn for the label they print on: each
// one's items placed in mm from the label's size and the width the printer
// prints across, so they fit every roll and a size typed in. On a long label
// the QR code sits at the left end with the text beside it, on a squarish
// one on top with the text under it. Text shrinks (down to half) before it
// is cut with "…". "3 per label" splits the label into three slots along
// it, a Thing in each: its QR code as large as leaves a line of code under it.
//
// The server knows them by id only (BUILTINS in the backend's
// label_templates commands), to name a size's default.

export const BUILTIN_TEMPLATES = [
  { id: 'qr-code', name: 'QR + code' },
  { id: 'qr-name-code', name: 'QR + name + code' },
  { id: 'qr-name-place', name: 'QR + name + place' },
  { id: 'big-code', name: 'Big code' },
  { id: 'name-only', name: 'Name only' },
  { id: 'qr-code-3', name: '3 per label · QR + code' },
] as const
export type BuiltinId = (typeof BUILTIN_TEMPLATES)[number]['id']
export const DEFAULT_BUILTIN: BuiltinId = 'qr-code'

export const isBuiltinId = (id: string): id is BuiltinId =>
  BUILTIN_TEMPLATES.some((one) => one.id === id)

/** "3 per label"'s Things a label, and the shortest slot it is offered for (a QR code of three-dot modules). */
const THREE = 3
const SLOT_LEAST = 10

/** Whether the built-in template `id` is offered for a Niimbot label of `size`: "3 per label" on one 30 mm or longer. */
export const builtinFits = (id: BuiltinId, size: LabelMm) =>
  id !== 'qr-code-3' || size.along / THREE >= SLOT_LEAST - 1e-9

// A millimetre at each end, where a label's gap may fall a little off; less
// at the tape's edges; a millimetre between the code and its text.
const END = 1
const EDGE = 0.4
const GAP = 1
const MIN_EM = 4 * MM_PER_PT

const down = (value: number) => Math.floor(value * 10 + 1e-9) / 10
const near = (value: number) => Math.round(value * 10) / 10

interface Box {
  x: number
  y: number
  w: number
  h: number
}
interface Row {
  text: string
  /** The font's size in mm, before the rows are fitted to the box. */
  em: number
  lines?: number
  mono?: boolean
  bold?: boolean
  valign?: TextItem['valign']
}

/**
 * Rows of text one under the other, in the middle of `box`: smaller all
 * alike where they would not fit, a row dropped where its font would be
 * smaller than 4 pt.
 */
function stack(box: Box, rows: Row[], align: TextItem['align']): TextItem[] {
  const gap = (row: Row) => row.em * 0.2
  const height = (scale: number) =>
    rows.reduce(
      (sum, row, index) =>
        sum + (row.lines ?? 1) * row.em * scale * LINE_HEIGHT + (index ? gap(row) * scale : 0),
      0,
    )
  const scale = Math.min(1, box.h / height(1))
  const kept = rows.filter((row) => row.em * scale >= MIN_EM)
  if (kept.length < rows.length) return kept.length ? stack(box, kept, align) : []
  const fonts = rows.map((row) => down((row.em * scale) / MM_PER_PT))
  const used = rows.reduce(
    (sum, row, index) =>
      sum +
      (row.lines ?? 1) * fonts[index]! * MM_PER_PT * LINE_HEIGHT +
      (index ? gap(row) * scale : 0),
    0,
  )
  let y = box.y + Math.max(0, (box.h - used) / 2)
  return rows.map((row, index) => {
    const font = fonts[index]!
    if (index) y += gap(row) * scale
    const item: TextItem = {
      kind: 'text',
      text: row.text,
      // Rounded down, so the duplicate's YAML stays on the label.
      x: near(box.x),
      y: down(y + 0.04),
      width: down(box.w),
      font,
      lines: row.lines ?? 1,
      align,
      valign: row.valign ?? 'middle',
      bold: row.bold ?? false,
      mono: row.mono ?? false,
      shrink: true,
    }
    y += item.lines * font * MM_PER_PT * LINE_HEIGHT
    return item
  })
}

const code = (em: number): Row => ({ text: '{code}', em, mono: true, bold: true })

/** A slot's blank at either end, where the label is cut between two Things. */
const SLOT_END = 0.5
/** A line of 5 pt, the smallest the code under a slot's QR code is written at. */
const CODE_LINE = 5 * MM_PER_PT * LINE_HEIGHT
/** Bold mono's glyphs are ~0.6 em: an 8-character code's width, in em. */
const CODE_EMS = 8 * 0.6

/**
 * One slot of "3 per label", `along` × `across` mm: the QR code on top in
 * its middle, as large as leaves a 5 pt line under it (and the slot's ends
 * blank), the code under it, as large as an 8-character code fits.
 */
function slotItems(along: number, across: number): TemplateItem[] {
  const tall = across - 2 * EDGE
  const size = down(Math.min(along - 2 * SLOT_END, tall - CODE_LINE))
  const box = { x: SLOT_END, y: EDGE + size, w: along - 2 * SLOT_END, h: tall - size }
  const em = Math.min(box.h / LINE_HEIGHT, box.w / CODE_EMS)
  return [
    { kind: 'qrcode', x: near((along - size) / 2), y: EDGE, size },
    ...stack(box, [code(em)], 'center'),
  ]
}

/** How many times longer than tall a tape's label is before its code goes beside the text. */
const SIDE_FROM = 2.2
/**
 * On a sheet, the room kept beside the QR code for its text: an 8-character
 * code at 6 pt in bold mono (~0.6 em a character). The code gets smaller
 * for it, down to {@link QR_LEAST} (a phone still reads it).
 */
const TEXT_ROOM = 8 * 0.6 * 6 * MM_PER_PT
const QR_LEAST = 12

/** Where the QR code goes and the box its text takes, for a label of `across` × `along` mm. */
function withQr(along: number, across: number, sideFrom: number, sheet: boolean) {
  const tall = across - 2 * EDGE
  if (along - 2 * END >= tall * sideFrom) {
    const roomy = sheet ? along - 2 * END - GAP - TEXT_ROOM : tall
    const size = down(Math.min(tall, Math.max(roomy, Math.min(tall, QR_LEAST))))
    const x = END + size + GAP
    const y = near(EDGE + (tall - size) / 2)
    return {
      side: true,
      qr: { kind: 'qrcode', x: END, y, size } as const,
      box: { x, y: EDGE, w: along - END - x, h: tall },
    }
  }
  const size = down(Math.min(along - 2 * END, tall * 0.72))
  const below = EDGE + size
  return {
    side: false,
    qr: { kind: 'qrcode', x: near((along - size) / 2), y: EDGE, size } as const,
    box: { x: END, y: below, w: along - 2 * END, h: across - EDGE - below },
  }
}

/**
 * The built-in template `id` drawn for a label of `size`, on a printer that
 * prints `printable` mm across the tape (a wider label's rest stays blank).
 * `sideFrom`: how long a label is, against its height, before its code goes
 * beside the text (a sheet's roomier labels take it sooner than a tape's).
 * `sheet`: a sheet's label, where a short one's QR code gets smaller (not
 * under {@link QR_LEAST}) to leave its text {@link TEXT_ROOM}.
 */
export function builtinTemplate(
  id: BuiltinId,
  size: LabelMm,
  printable: number,
  sideFrom = SIDE_FROM,
  sheet = false,
): Omit<LabelTemplateSpec, 'where'> {
  const name = BUILTIN_TEMPLATES.find((one) => one.id === id)!.name
  const across = Math.min(size.across, printable)
  const along = size.along
  const items: TemplateItem[] = []
  if (id === 'qr-code-3')
    return {
      name,
      size: { across: size.across, along },
      repeat: THREE,
      items: slotItems(along / THREE, across),
    }
  if (id === 'big-code' || id === 'name-only') {
    const box = { x: END, y: EDGE, w: along - 2 * END, h: across - 2 * EDGE }
    const row: Row =
      id === 'big-code'
        ? code(box.h / LINE_HEIGHT)
        : { text: '{name}', em: box.h / (2 * LINE_HEIGHT), lines: 2, bold: true }
    items.push(...stack(box, [row], 'center'))
  } else {
    const { side, qr, box } = withQr(along, across, sideFrom, sheet)
    items.push(qr)
    const h = box.h
    let rows: Row[]
    if (!side)
      rows = [
        id === 'qr-name-place' ? { text: '{name}', em: h / LINE_HEIGHT } : code(h / LINE_HEIGHT),
      ]
    else if (id === 'qr-code') rows = [code(h * 0.5)]
    else if (id === 'qr-name-code')
      rows = [{ text: '{name}', em: h * 0.18, lines: 2, valign: 'bottom' }, code(h * 0.36)]
    else
      rows = [
        { text: '{name}', em: h * 0.22, lines: 2, bold: true, valign: 'bottom' },
        { text: '{place}', em: h * 0.15, valign: 'top' },
      ]
    items.push(...stack(box, rows, side ? 'left' : 'center'))
  }
  return { name, size: { across: size.across, along }, items }
}
