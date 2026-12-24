import { correction, generate } from 'lean-qr'
import { type BuiltinId, builtinTemplate, DEFAULT_BUILTIN } from './builtins'
import {
  fillFields,
  type LabelFields,
  type LabelMm,
  type LabelTemplateSpec,
  LINE_HEIGHT,
  type LineItem,
  MM_PER_PT,
  type QrItem,
  type RectItem,
  repeatOf,
  slotSize,
  type TextItem,
} from './templates'

// A Thing's label for a Niimbot label printer, as the printer's dots: one
// bit a dot, at the printer's resolution, for the label stock chosen. The
// label is drawn as it reads, along the tape (the long side across, a 12 mm
// tape's 12 mm up and down), then turned for the printer: the D11_H takes it
// sideways, its 12 mm printhead across the tape ("left" print direction).
//
// Its QR code is the one the label page prints (the Thing's link) drawn dot
// for dot: whole printer dots to a module, never fewer than two, at error
// correction H while the modules stay three dots or more and M where H would
// make them smaller, with one light module round it. What else the label
// holds and where is its template's (templates.ts, builtins.ts): text in
// its box, lines and boxes, all in mm and drawn here at the printer's dots.
// A template that repeats draws a Thing in each slot along the label, with a
// dashed cut line of one dot after each Thing, kept off what the slots hold.

/** A label stock: `across` the tape (the printhead's side) and `along` it, in mm. */
export interface NiimbotLabelSize {
  id: string
  name: string
  across: number
  along: number
}

export const NIIMBOT_LABEL_SIZES: readonly NiimbotLabelSize[] = [
  { id: '12x40', name: '12 × 40 mm, with gaps (T12×40)', across: 12, along: 40 },
  { id: '12x30', name: '12 × 30 mm, with gaps', across: 12, along: 30 },
  { id: '12x22', name: '12 × 22 mm, with gaps', across: 12, along: 22 },
  { id: '15x30', name: '15 × 30 mm, with gaps', across: 15, along: 30 },
]
export const DEFAULT_LABEL_SIZE = '12x40'

/** What a printer offers to draw on: its dots an inch, its printhead's width in dots. */
export interface PrinterGeometry {
  dpi: number
  printheadPixels: number
}
/** The D11_H's: what the app prints for on a printer whose model it does not know. */
export const D11_H: PrinterGeometry = { dpi: 300, printheadPixels: 142 }
/**
 * The widest printhead of a printer the app can drive, in mm: niimbluelib's
 * widest, the ET10's, 1600 dots at 203 dpi.
 */
const WIDEST_PRINTHEAD_MM = (1600 * 25.4) / 203
/**
 * No printer connected: the label is drawn whole (any printer may come), at
 * the D11_H's 300 dpi, a resolution to draw at, across as far as the widest
 * printhead of a printer the app can drive ({@link WIDEST_PRINTHEAD_MM}): a
 * label wider than that no printer here prints, and drawn whole a 1000 mm
 * square would be 11,811 × 11,811 dots, half a gigabyte a preview.
 */
export const NO_PRINTER: PrinterGeometry = {
  dpi: D11_H.dpi,
  printheadPixels: Math.ceil((WIDEST_PRINTHEAD_MM * D11_H.dpi) / 25.4),
}
/** A printer connected: its own geometry, and the name the app shows it by. */
export interface ConnectedPrinter extends PrinterGeometry {
  name: string
  /** True: the app does not know its model, and prints for the D11_H ({@link D11_H}). */
  unknownModel?: boolean
}

/** One bit a dot, row after row: `data[y * width + x]` is 1 for a black dot. */
export interface Bitmap {
  width: number
  height: number
  data: Uint8Array
}

/** What a label shows: the Thing's link in its QR code, its fields in its text. */
export interface LabelContent extends LabelFields {
  /** What the QR code holds: the Thing's link. */
  url: string
  /** The label number (`000-244`), or null for a Thing without one. */
  code: string | null
  name: string
  /** A blank label: its name is a line to write it on by hand ({@link writeInRule}). */
  writeIn?: boolean
}

/**
 * Whether a text item of a blank label is its name's write-in line: the item
 * names the name and prints nothing else for it (the blank has no other
 * values). Text that says more (`Name: {name}`) keeps its words, the name
 * written short.
 */
export function isWriteIn(text: string, content: LabelContent): boolean {
  if (!content.writeIn) return false
  return !!fillFields(text, content).trim() && !fillFields(text, { ...content, name: '' }).trim()
}

/** The write-in line's thickness, in mm: thin as a ruled line, thick enough to print. */
const WRITE_IN_LEAST = 0.25
const WRITE_IN_MOST = 0.4

/**
 * A blank label's write-in line in a text item's box (`x`, `y`, `w` wide,
 * `h` high, its font `em` high; all in mm): across the whole box, at the
 * foot of its last line, so the box above it is the room to write in.
 */
export function writeInRule(box: { x: number; y: number; w: number; h: number }, em: number) {
  const h = Math.min(Math.max(WRITE_IN_LEAST, em * 0.1), WRITE_IN_MOST, box.h / 4)
  // Where the last line's letters stand, kept inside the box.
  const y = Math.min(box.y + box.h - em * 0.25, box.y + box.h - h) - h / 2
  return { x: box.x, y: Math.max(box.y, y), w: box.w, h }
}

export interface RenderedLabel {
  /** The label as it reads: `along` wide, `across` high. */
  bitmap: Bitmap
  /** Printer dots to one module of its first QR code, and the correction drawn (null: no code). */
  moduleDots: number | null
  correction: 'H' | 'M' | null
}

/** Millimetres as whole printer dots. */
export const mmToDots = (mm: number, dpi: number) => Math.round((mm * dpi) / 25.4)

/** How far across the tape a printer prints, in mm: its printhead's width. */
export const printableMm = (printer: PrinterGeometry = D11_H) =>
  (printer.printheadPixels * 25.4) / printer.dpi

/**
 * What the connected printer leaves blank of a label wider across than its
 * printhead prints, in words; null when it prints the label whole, and with
 * none connected (no model guessed: any printer may come).
 */
export function pastThePrinthead(size: LabelMm, printer: ConnectedPrinter | null): string | null {
  if (!printer) return null
  const printable = printableMm(printer)
  if (size.across <= printable + 0.05) return null
  const tenth = (value: number) => String(Math.round(value * 10) / 10)
  const prints = printer.unknownModel
    ? `This app does not know ${printer.name}’s model and prints for a D11_H, ${tenth(printable)} mm across`
    : `${printer.name} prints ${tenth(printable)} mm across`
  return `${prints}: the outer ${tenth(size.across - printable)} mm of this ${tenth(size.across)} mm label are not printed.`
}

/** A label's size in dots as it reads: the printhead bounds what crosses the tape. */
function labelDots(size: LabelMm, printer = D11_H) {
  return {
    width: mmToDots(size.along, printer.dpi),
    height: Math.min(mmToDots(size.across, printer.dpi), printer.printheadPixels),
  }
}

export class LabelTooSmallError extends Error {
  /** The QR code's place among the template's items. */
  readonly item: number
  /** The side it needs for modules of two dots, in mm. */
  readonly needMm: number
  constructor(item = 0, needMm = 0) {
    super('The label is too small for a QR code that scans')
    this.item = item
    this.needMm = needMm
  }
}

type QrCode = ReturnType<typeof generate>

/**
 * The code for `text` in a square of `room` dots: H while a module stays three
 * dots or more, else M; whole dots to a module, two at the least.
 */
function fitQr(text: string, room: number, item: number, dpi: number) {
  let best: { code: QrCode; moduleDots: number; correction: 'H' | 'M' } | null = null
  for (const level of ['H', 'M'] as const) {
    const code = generate(text, { minCorrectionLevel: correction[level] })
    const moduleDots = Math.floor(room / (code.size + 2))
    if (!best || moduleDots > best.moduleDots) best = { code, moduleDots, correction: level }
    if (moduleDots >= 3) break
  }
  if (!best || best.moduleDots < 2) {
    const need = ((best ? best.code.size + 2 : 0) * 2 * 25.4) / dpi
    throw new LabelTooSmallError(item, Math.ceil(need * 2) / 2)
  }
  return best
}

const MONO = '"JetBrains Mono", ui-monospace, "DejaVu Sans Mono", monospace'
const SANS = 'Inter, system-ui, "DejaVu Sans", Arial, sans-serif'
/** The labels' font (mono or not, bold or not): its weight and its families. */
export const fontFace = (item: Pick<TextItem, 'mono' | 'bold'>) => ({
  weight: item.mono ? (item.bold ? 700 : 500) : item.bold ? 800 : 600,
  family: item.mono ? MONO : SANS,
})
/** The labels' font at `px`, as a canvas names it. */
export const fontOf = (item: Pick<TextItem, 'mono' | 'bold'>, px: number) => {
  const face = fontFace(item)
  return `${face.weight} ${px}px ${face.family}`
}

/** Letters of each file a font comes in (Latin and symbols; Cyrillic): only the files these need load. */
const FONT_SAMPLE = 'Aa 0-9 Її'
/** The fonts the labels are written in, loaded before a canvas draws with them. */
export async function loadLabelFonts() {
  if (typeof document === 'undefined' || !document.fonts) return
  await Promise.allSettled(
    [true, false].flatMap((mono) =>
      [true, false].map((bold) => document.fonts.load(fontOf({ mono, bold }, 24), FONT_SAMPLE)),
    ),
  )
}

function newCanvas(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (!context) throw new Error('The browser cannot draw the label')
  return { canvas, context }
}

/**
 * Words to at most `maxLines` lines of `width`, the last cut with an
 * ellipsis; `cut`: something did not fit.
 */
/** What text is measured with: a canvas's, or a stand-in where the browser has none. */
export type TextMeasure = Pick<CanvasRenderingContext2D, 'font' | 'measureText'>

function wrap(context: TextMeasure, text: string, width: number, maxLines: number) {
  const words = text.split(/\s+/).filter(Boolean)
  const lines: string[] = []
  let line = ''
  let at = 0
  for (; at < words.length; at++) {
    const next = line ? `${line} ${words[at]}` : words[at]!
    // A word longer than the line stays on its own, cut below.
    if (!line || context.measureText(next).width <= width) {
      line = next
      continue
    }
    lines.push(line)
    line = words[at]!
    if (lines.length === maxLines) {
      line = ''
      break
    }
  }
  if (line) lines.push(line)
  const rest = at < words.length
  let cut = rest
  const kept = lines.map((one, index) => {
    if (context.measureText(one).width > width || (rest && index === lines.length - 1)) {
      cut = true
      return ellipsize(context, one, width)
    }
    return one
  })
  return { lines: kept, cut }
}

function ellipsize(context: TextMeasure, text: string, width: number) {
  let kept = text
  while (kept && context.measureText(`${kept}…`).width > width) kept = kept.slice(0, -1).trimEnd()
  return `${kept}…`
}

function drawQr(
  context: CanvasRenderingContext2D,
  item: QrItem,
  index: number,
  url: string,
  dpi: number,
) {
  const room = mmToDots(item.size, dpi)
  const qr = fitQr(url, room, index, dpi)
  const side = (qr.code.size + 2) * qr.moduleDots
  // In the middle of its square, whole dots either side.
  const left = mmToDots(item.x, dpi) + Math.floor((room - side) / 2)
  const top = mmToDots(item.y, dpi) + Math.floor((room - side) / 2)
  for (let y = 0; y < qr.code.size; y++) {
    for (let x = 0; x < qr.code.size; x++) {
      if (!qr.code.get(x, y)) continue
      context.fillRect(
        left + (x + 1) * qr.moduleDots,
        top + (y + 1) * qr.moduleDots,
        qr.moduleDots,
        qr.moduleDots,
      )
    }
  }
  return qr
}

/**
 * `text` in a box `width` wide of the item's lines at `px` (in dots, or
 * pixels: the same for both): wrapped, smaller down to half where the item may shrink,
 * then cut with "…". The lines and the font's size they are written at.
 * `smallest`: where it may shrink, a size under half it may go on down to
 * (a sheet's label: the smallest readable size) before it is cut.
 */
export function fitText(
  context: TextMeasure,
  item: Pick<TextItem, 'lines' | 'shrink' | 'mono' | 'bold'>,
  text: string,
  width: number,
  px: number,
  smallest?: number,
): { lines: string[]; size: number } {
  const least = item.shrink ? Math.min(px / 2, smallest ?? px / 2) : px
  const step = Math.max(1, px / 40)
  let size = px
  for (;;) {
    context.font = fontOf(item, size)
    const fitted = wrap(context, text, width, item.lines)
    if (!fitted.cut || size - step < least) return { lines: fitted.lines, size }
    size -= step
  }
}

/**
 * A text item's words in its box (its width, its lines of its font): wrapped,
 * smaller down to half where it may shrink, then cut with "…"; never past
 * the box, whatever the font draws.
 */
function drawText(
  context: CanvasRenderingContext2D,
  item: TextItem,
  content: LabelContent,
  label: LabelMm,
  dpi: number,
) {
  if (isWriteIn(item.text, content)) {
    const em = item.font * MM_PER_PT
    const w = item.width ?? label.along - item.x
    const rule = writeInRule({ x: item.x, y: item.y, w, h: item.lines * em * LINE_HEIGHT }, em)
    // Whole dots, never blurred.
    const left = mmToDots(rule.x, dpi)
    context.fillRect(
      left,
      mmToDots(rule.y, dpi),
      mmToDots(rule.x + rule.w, dpi) - left,
      Math.max(1, mmToDots(rule.h, dpi)),
    )
    return
  }
  const text = fillFields(item.text, content).trim()
  if (!text) return
  const x = mmToDots(item.x, dpi)
  const top = mmToDots(item.y, dpi)
  const width = mmToDots(item.width ?? label.along - item.x, dpi)
  const px = (item.font * dpi) / 72
  const height = Math.round(item.lines * px * LINE_HEIGHT)
  const fitted = fitText(context, item, text, width, px)
  const size = fitted.size
  const lineHeight = size * LINE_HEIGHT
  const block = fitted.lines.length * lineHeight
  const offset =
    item.valign === 'middle' ? (height - block) / 2 : item.valign === 'bottom' ? height - block : 0
  context.font = fontOf(item, size)
  context.save()
  context.beginPath()
  context.rect(x, top, width, height)
  context.clip()
  context.textAlign = item.align
  context.textBaseline = 'middle'
  const at = item.align === 'left' ? x : item.align === 'center' ? x + width / 2 : x + width
  fitted.lines.forEach((line, index) => {
    context.fillText(line, at, top + offset + (index + 0.5) * lineHeight)
  })
  context.restore()
}

function drawLine(context: CanvasRenderingContext2D, item: LineItem, dpi: number) {
  const stroke = Math.max(1, mmToDots(item.width, dpi))
  const [x1, y1, x2, y2] = [item.x1, item.y1, item.x2, item.y2].map((one) => mmToDots(one, dpi))
  // Straight across or down: whole dots, never blurred.
  if (y1 === y2)
    context.fillRect(
      Math.min(x1!, x2!),
      y1! - Math.floor(stroke / 2),
      Math.abs(x2! - x1!) || 1,
      stroke,
    )
  else if (x1 === x2)
    context.fillRect(x1! - Math.floor(stroke / 2), Math.min(y1!, y2!), stroke, Math.abs(y2! - y1!))
  else {
    context.lineWidth = stroke
    context.beginPath()
    context.moveTo(x1!, y1!)
    context.lineTo(x2!, y2!)
    context.stroke()
  }
}

function drawRect(context: CanvasRenderingContext2D, item: RectItem, dpi: number) {
  const [x, y, w, h] = [item.x, item.y, item.w, item.h].map((one) => mmToDots(one, dpi))
  if (item.fill) {
    context.fillRect(x!, y!, w!, h!)
    return
  }
  const stroke = Math.max(1, mmToDots(item.width, dpi))
  context.fillRect(x!, y!, w!, stroke)
  context.fillRect(x!, y! + h! - stroke, w!, stroke)
  context.fillRect(x!, y!, stroke, h!)
  context.fillRect(x! + w! - stroke, y!, stroke, h!)
}

/**
 * A label of `size` drawn by `draw` on a white canvas in black, as the
 * printer's dots: the same canvas and threshold as a template's.
 */
export function drawLabel(
  size: LabelMm,
  draw: (context: CanvasRenderingContext2D, width: number, height: number) => void,
  printer: PrinterGeometry = D11_H,
): Bitmap {
  const { width, height } = labelDots(size, printer)
  const { context } = newCanvas(width, height)
  context.fillStyle = '#fff'
  context.fillRect(0, 0, width, height)
  context.fillStyle = '#000'
  context.strokeStyle = '#000'
  draw(context, width, height)
  return threshold(context, width, height)
}

/** Where each slot of a label `width` dots long starts, and the end: `repeat + 1` columns. */
export function slotEdges(width: number, repeat: number): number[] {
  return Array.from({ length: repeat + 1 }, (_, at) => Math.round((at * width) / repeat))
}

/** A cut line's dashes, in dots: this many black, as many white. */
const DASH = 4
/** The dots either side of a cut line kept clear of what the slots hold, or the dash there is left out. */
const CUT_CLEAR = 2

/**
 * Draws `content` with `template`: its dots as the label reads. A template
 * that repeats takes a Thing a slot (`content` as a list, null for a slot
 * left blank), or the one Thing in every slot.
 */
export function renderTemplate(
  template: Pick<LabelTemplateSpec, 'size' | 'items' | 'repeat'>,
  content: LabelContent | readonly (LabelContent | null)[],
  printer: PrinterGeometry = D11_H,
): RenderedLabel {
  let first: { moduleDots: number; correction: 'H' | 'M' } | null = null
  const repeat = repeatOf(template)
  const slot = slotSize(template)
  const slots = Array.from({ length: repeat }, (_, at) =>
    Array.isArray(content) ? (content[at] ?? null) : (content as LabelContent),
  )
  let edges: number[] = []
  const bitmap = drawLabel(
    template.size,
    (context, width, height) => {
      edges = slotEdges(width, repeat)
      slots.forEach((one, at) => {
        if (!one) return
        context.save()
        context.translate(edges[at]!, 0)
        context.beginPath()
        context.rect(0, 0, edges[at + 1]! - edges[at]!, height)
        context.clip()
        template.items.forEach((item, index) => {
          if (item.kind === 'qrcode') {
            const qr = drawQr(context, item, index, one.url, printer.dpi)
            first ??= qr
          } else if (item.kind === 'text') drawText(context, item, one, slot, printer.dpi)
          else if (item.kind === 'line') drawLine(context, item, printer.dpi)
          else drawRect(context, item, printer.dpi)
        })
        context.restore()
      })
    },
    printer,
  )
  // A cut after each Thing: what follows it is another Thing, or blank to cut away.
  for (let at = 1; at < repeat; at++) if (slots[at - 1]) drawCut(bitmap, edges[at]!)
  const qr = first as { moduleDots: number; correction: 'H' | 'M' } | null
  return {
    bitmap,
    moduleDots: qr?.moduleDots ?? null,
    correction: qr?.correction ?? null,
  }
}

/** Draws `content` on a label of `size` with a built-in template ("QR + code" unless named). */
export function renderLabel(
  content: LabelContent,
  size: LabelMm,
  printer: PrinterGeometry = D11_H,
  template: BuiltinId = DEFAULT_BUILTIN,
): RenderedLabel {
  return renderTemplate(builtinTemplate(template, size, printableMm(printer)), content, printer)
}

/** A dashed line of one dot down column `x`, a dash left out where the slots' dots come near it. */
function drawCut(bitmap: Bitmap, x: number) {
  const { width, height, data } = bitmap
  const clear = (y: number) => {
    for (let dx = -CUT_CLEAR; dx <= CUT_CLEAR; dx++) {
      const column = x + dx
      if (column >= 0 && column < width && data[y * width + column]) return false
    }
    return true
  }
  const keep = Array.from({ length: height }, (_, y) => clear(y))
  for (let y = 0; y < height; y++) if (y % (2 * DASH) < DASH && keep[y]) data[y * width + x] = 1
}

/** The canvas's pixels as dots: black where darker than mid-grey. */
function threshold(context: CanvasRenderingContext2D, width: number, height: number): Bitmap {
  const pixels = context.getImageData(0, 0, width, height).data
  const data = new Uint8Array(width * height)
  for (let at = 0; at < data.length; at++) {
    const luma = pixels[at * 4]! * 0.299 + pixels[at * 4 + 1]! * 0.587 + pixels[at * 4 + 2]! * 0.114
    data[at] = luma < 128 ? 1 : 0
  }
  return { width, height, data }
}

/**
 * How far a print is moved on its label, in printer dots, to make up for a
 * printer that prints off the middle: `across` down the label as it reads
 * (along the printhead), `along` to its right (along the feed). 0 and 0: as drawn.
 */
export interface PrintOffset {
  across: number
  along: number
}
export const NO_OFFSET: PrintOffset = { across: 0, along: 0 }

/**
 * The label's dots moved by `offset`, the label itself staying put: what
 * leaves it is cut off, what it uncovers blank.
 */
export function offsetLabel(bitmap: Bitmap, { across, along }: PrintOffset): Bitmap {
  const dy = Math.round(across)
  const dx = Math.round(along)
  if (!dx && !dy) return bitmap
  const { width, height } = bitmap
  const data = new Uint8Array(width * height)
  for (let y = Math.max(0, dy); y < Math.min(height, height + dy); y++) {
    const from = (y - dy) * width
    for (let x = Math.max(0, dx); x < Math.min(width, width + dx); x++)
      data[y * width + x] = bitmap.data[from + x - dx]!
  }
  return { width, height, data }
}

/**
 * The label turned for a printer that prints "left": a quarter turn clockwise,
 * so its rows run across the printhead (`height` dots wide) and the label's
 * length feeds out row by row. "top" keeps it as it is.
 */
export function forPrintDirection(bitmap: Bitmap, direction: 'left' | 'top'): Bitmap {
  if (direction === 'top') return bitmap
  const { width, height } = bitmap
  const data = new Uint8Array(width * height)
  // The label's dot (x, y) goes to (height - 1 - y, x) of the turned one.
  for (let y = 0; y < height; y++) {
    for (let x = 0; x < width; x++)
      data[x * height + (height - 1 - y)] = bitmap.data[y * width + x]!
  }
  return { width: height, height: width, data }
}

/** A bitmap as RGBA pixels (black dots on white), for a canvas or a QR decoder. */
export function bitmapPixels(bitmap: Bitmap): Uint8ClampedArray<ArrayBuffer> {
  const pixels = new Uint8ClampedArray(bitmap.width * bitmap.height * 4).fill(255)
  for (let at = 0; at < bitmap.data.length; at++) {
    if (!bitmap.data[at]) continue
    pixels[at * 4] = pixels[at * 4 + 1] = pixels[at * 4 + 2] = 0
  }
  return pixels
}
