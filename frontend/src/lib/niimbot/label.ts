import { correction, generate } from 'lean-qr'

// A Thing's label for a Niimbot label printer, as the printer's dots: one
// bit a dot, at the printer's resolution, for the label stock chosen. The
// label is drawn as it reads, along the tape (the long side across, a 12 mm
// tape's 12 mm up and down), then turned for the printer: the D11_H takes it
// sideways, its 12 mm printhead across the tape ("left" print direction).
//
// Its QR code is the one the label page prints (the Thing's link) drawn dot
// for dot: whole printer dots to a module, never fewer than two, at error
// correction H while the modules stay three dots or more and M where H would
// make them smaller, with one light module round it. At its right the
// label number in bold, and the name above it on the lines left over.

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
/** The D11_H's, until a connected printer says otherwise. */
export const D11_H: PrinterGeometry = { dpi: 300, printheadPixels: 142 }

/** One bit a dot, row after row: `data[y * width + x]` is 1 for a black dot. */
export interface Bitmap {
  width: number
  height: number
  data: Uint8Array
}

export interface LabelContent {
  /** What the QR code holds: the Thing's link. */
  url: string
  /** The label number (`000-244`), or null for a Thing without one. */
  code: string | null
  name: string
}

export interface RenderedLabel {
  /** The label as it reads: `along` wide, `across` high. */
  bitmap: Bitmap
  /** Printer dots to one QR module, and the correction level drawn. */
  moduleDots: number
  correction: 'H' | 'M'
}

const mmToDots = (mm: number, dpi: number) => Math.round((mm * dpi) / 25.4)

/** A label's size in dots as it reads: the printhead bounds what crosses the tape. */
function labelDots(size: Pick<NiimbotLabelSize, 'across' | 'along'>, printer = D11_H) {
  return {
    width: mmToDots(size.along, printer.dpi),
    height: Math.min(mmToDots(size.across, printer.dpi), printer.printheadPixels),
  }
}

export class LabelTooSmallError extends Error {
  constructor() {
    super('The label is too small for a QR code that scans')
  }
}

type QrCode = ReturnType<typeof generate>

/**
 * The code for `text` in a square of `room` dots: H while a module stays three
 * dots or more, else M; whole dots to a module, two at the least.
 */
function fitQr(text: string, room: number) {
  let best: { code: QrCode; moduleDots: number; correction: 'H' | 'M' } | null = null
  for (const level of ['H', 'M'] as const) {
    const code = generate(text, { minCorrectionLevel: correction[level] })
    const moduleDots = Math.floor(room / (code.size + 2))
    if (!best || moduleDots > best.moduleDots) best = { code, moduleDots, correction: level }
    if (moduleDots >= 3) break
  }
  if (!best || best.moduleDots < 2) throw new LabelTooSmallError()
  return best
}

const CODE_FONT = '700 {px}px "JetBrains Mono", ui-monospace, "DejaVu Sans Mono", monospace'
const NAME_FONT = '600 {px}px Inter, system-ui, "DejaVu Sans", Arial, sans-serif'
const font = (pattern: string, px: number) => pattern.replace('{px}', String(px))

/** The fonts the labels are written in, loaded before a canvas draws with them. */
export async function loadLabelFonts() {
  if (typeof document === 'undefined' || !document.fonts) return
  await Promise.allSettled([
    document.fonts.load(font(CODE_FONT, 40), '000-244'),
    document.fonts.load(font(NAME_FONT, 24), 'Aa'),
  ])
}

function newCanvas(width: number, height: number) {
  const canvas = document.createElement('canvas')
  canvas.width = width
  canvas.height = height
  const context = canvas.getContext('2d', { willReadFrequently: true })
  if (!context) throw new Error('The browser cannot draw the label')
  return { canvas, context }
}

/** Words to at most `lines` lines of `width`, the last cut with an ellipsis. */
function wrap(context: CanvasRenderingContext2D, text: string, width: number, maxLines: number) {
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
  const cut = at < words.length
  return lines.map((one, index) =>
    context.measureText(one).width > width || (cut && index === lines.length - 1)
      ? ellipsize(context, one, width)
      : one,
  )
}

function ellipsize(context: CanvasRenderingContext2D, text: string, width: number) {
  let kept = text
  while (kept && context.measureText(`${kept}…`).width > width) kept = kept.slice(0, -1).trimEnd()
  return `${kept}…`
}

/** The largest whole-pixel size up to `max` at which `text` fits in `width`. */
function fitFont(
  context: CanvasRenderingContext2D,
  pattern: string,
  text: string,
  width: number,
  max: number,
) {
  let px = max
  for (; px > 8; px--) {
    context.font = font(pattern, px)
    if (context.measureText(text).width <= width) break
  }
  context.font = font(pattern, px)
  return px
}

/** Draws `content` on a label of `size`: its dots as the label reads. */
export function renderLabel(
  content: LabelContent,
  size: Pick<NiimbotLabelSize, 'across' | 'along'>,
  printer: PrinterGeometry = D11_H,
): RenderedLabel {
  const { width, height } = labelDots(size, printer)
  const { context } = newCanvas(width, height)
  context.fillStyle = '#fff'
  context.fillRect(0, 0, width, height)
  context.fillStyle = '#000'
  context.textBaseline = 'alphabetic'

  // A millimetre at each end, where a label's gap may fall a little off; half
  // of one at the tape's edges.
  const endMargin = mmToDots(1, printer.dpi)
  const edgeMargin = mmToDots(0.4, printer.dpi)
  const gap = mmToDots(1, printer.dpi)
  const tall = height - 2 * edgeMargin
  // Beside the text when the label is long enough for both, above it otherwise.
  const side = width - 2 * endMargin >= tall * 2.2
  const qrRoom = side ? tall : Math.min(width - 2 * endMargin, Math.round(tall * 0.72))
  const qr = fitQr(content.url, qrRoom)
  const qrSide = (qr.code.size + 2) * qr.moduleDots
  const qrX = side ? endMargin : Math.round((width - qrSide) / 2)
  const qrY = side ? Math.round((height - qrSide) / 2) : edgeMargin
  for (let y = 0; y < qr.code.size; y++) {
    for (let x = 0; x < qr.code.size; x++) {
      if (!qr.code.get(x, y)) continue
      context.fillRect(
        qrX + (x + 1) * qr.moduleDots,
        qrY + (y + 1) * qr.moduleDots,
        qr.moduleDots,
        qr.moduleDots,
      )
    }
  }

  // The text's box: right of the code, or under it.
  const box = side
    ? { x: qrX + qrSide + gap, y: edgeMargin, w: width - endMargin - (qrX + qrSide + gap), h: tall }
    : {
        x: endMargin,
        y: qrY + qrSide,
        w: width - 2 * endMargin,
        h: height - edgeMargin - (qrY + qrSide),
      }
  if (box.w > 16 && box.h > 12) {
    const codeText = content.code ?? ''
    const codePx = codeText
      ? fitFont(context, CODE_FONT, codeText, box.w, Math.round(box.h * (side ? 0.4 : 0.9)))
      : 0
    const codeHeight = Math.round(codePx * 0.74)
    const namePx = Math.max(12, Math.round(box.h * 0.2))
    context.font = font(NAME_FONT, namePx)
    const nameRoom = box.h - codeHeight - (codeText ? Math.round(namePx * 0.5) : 0)
    const nameLines = side ? Math.min(2, Math.floor(nameRoom / Math.round(namePx * 1.15))) : 0
    const lines = nameLines > 0 && content.name ? wrap(context, content.name, box.w, nameLines) : []
    const lineHeight = Math.round(namePx * 1.15)
    const blockHeight =
      lines.length * lineHeight +
      (codeText ? codeHeight + (lines.length ? Math.round(namePx * 0.45) : 0) : 0)
    let y = box.y + Math.max(0, Math.round((box.h - blockHeight) / 2))
    context.textAlign = side ? 'left' : 'center'
    const x = side ? box.x : box.x + box.w / 2
    for (const line of lines) {
      context.font = font(NAME_FONT, namePx)
      context.fillText(line, x, y + Math.round(namePx * 0.8))
      y += lineHeight
    }
    if (codeText) {
      if (lines.length) y += Math.round(namePx * 0.45)
      context.font = font(CODE_FONT, codePx)
      context.fillText(codeText, x, y + codeHeight)
    }
  }

  return {
    bitmap: threshold(context, width, height),
    moduleDots: qr.moduleDots,
    correction: qr.correction,
  }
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
