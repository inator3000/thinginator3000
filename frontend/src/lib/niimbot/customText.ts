import type { CustomLabel } from '../customLabels'
import { labelArea, type LabelFormat } from '../labels'
import {
  type Bitmap,
  D11_H,
  drawLabel,
  fontOf,
  mmToDots,
  type PrinterGeometry,
  type TextMeasure,
} from './label'
import { DOTS_PER_MM, measurer, SMALLEST_PT } from './measure'
import { type LabelMm, LINE_HEIGHT, MM_PER_PT } from './templates'

// A custom label's text (lib/customLabels): alone on its label, as large as
// fits. Its own lines are kept and wrapped between words; a word is broken
// only where whole it would print under 8 pt and broken much larger (or
// whole not at all), and the text cut with "…" only where 5 pt and broken
// words do not hold it. Fitted the same for a
// Niimbot (its dots) and a sheet (ThingLabel's drawing).

/** The font a custom label is written in: a template's name's. */
export const CUSTOM_FACE = { mono: false, bold: false } as const
/** Blank kept at a Niimbot label's ends and at the tape's edges, in mm, as its built-in templates do. */
const END = 1
const EDGE = 0.4

/** Smaller than this many times the smallest size (8 pt to its 5), a text whose words are whole is tried with them broken. */
const SMALL = 8 / 5
/** What breaking words must gain to be worth it: a font this many times larger. */
const WORTH = 1.5

export interface FittedText {
  lines: string[]
  /** The font's size, in what the box was given in. */
  size: number
  /** The text does not fit whole: its end is cut off. */
  cut: boolean
}

/** What one sees as letters: an accent stays on its letter. */
function lettersOf(word: string): string[] {
  if (typeof Intl === 'undefined' || !('Segmenter' in Intl)) return [...word]
  return Array.from(new Intl.Segmenter().segment(word), (one) => one.segment)
}

/** `line` wrapped to `width`; null when a word is wider and may not be broken. */
function wrapped(context: TextMeasure, line: string, width: number, breaking: boolean) {
  const fits = (text: string) => context.measureText(text).width <= width
  if (fits(line)) return [line]
  const out: string[] = []
  let now: string | null = null
  for (const word of line.split(' ')) {
    const next: string = now === null ? word : `${now} ${word}`
    if (fits(next)) {
      now = next
      continue
    }
    if (now?.trim()) out.push(now.trimEnd())
    now = word
    if (fits(word)) continue
    if (!breaking) return null
    now = ''
    for (const letter of lettersOf(word)) {
      if (now && !fits(now + letter)) {
        out.push(now)
        now = ''
      }
      now += letter
    }
  }
  if (now?.trim()) out.push(now.trimEnd())
  return out
}

/** `text` in a box of `width` × `height`: as large as fits, no smaller than `smallest`. */
function fitWords(
  context: TextMeasure,
  text: string,
  width: number,
  height: number,
  smallest: number,
): FittedText {
  const own = text.split('\n')
  const rowsAt = (size: number) => Math.max(1, Math.floor(height / (size * LINE_HEIGHT) + 1e-6))
  /** Every line at `size`; null when a word would have to be broken and may not be. */
  const linesAt = (size: number, breaking: boolean) => {
    context.font = fontOf(CUSTOM_FACE, size)
    const lines: string[] = []
    for (const one of own) {
      const some = wrapped(context, one, width, breaking)
      if (!some) return null
      lines.push(...some)
    }
    return lines
  }
  const wholeAt = (size: number, breaking: boolean) => {
    const lines = linesAt(size, breaking)
    return lines && lines.length <= rowsAt(size) ? lines : null
  }
  const largest = height / LINE_HEIGHT / own.length
  const least = Math.min(smallest, height / LINE_HEIGHT)
  /** The largest size that holds it all, to a hundredth; null when `least` does not. */
  const fitted = (breaking: boolean): FittedText | null => {
    let lines = least <= largest ? wholeAt(least, breaking) : null
    if (!lines) return null
    const top = wholeAt(largest, breaking)
    if (top) return { lines: top, size: largest, cut: false }
    let size = least
    let over = largest
    while (over - size > size / 100) {
      const middle = (size + over) / 2
      const some = wholeAt(middle, breaking)
      if (some) {
        lines = some
        size = middle
      } else over = middle
    }
    return { lines, size, cut: false }
  }
  const whole = fitted(false)
  if (whole && whole.size >= smallest * SMALL) return whole
  const broken = fitted(true)
  if (whole && !(broken && broken.size >= whole.size * WORTH)) return whole
  if (broken) return broken
  const lines = (linesAt(least, true) ?? []).slice(0, rowsAt(least))
  let last = lettersOf(lines.pop() ?? '')
  while (last.length && context.measureText(`${last.join('')}…`).width > width)
    last = last.slice(0, -1)
  return { lines: [...lines, `${last.join('').trimEnd()}…`], size: least, cut: true }
}

/** A custom label for a Niimbot's label of `size`, inside what the printer prints across. */
export function renderCustom(
  custom: CustomLabel,
  size: LabelMm,
  printer: PrinterGeometry = D11_H,
): { bitmap: Bitmap; cut: boolean } {
  let cut = false
  const bitmap = drawLabel(
    size,
    (context, width, height) => {
      const x = mmToDots(END, printer.dpi)
      const y = mmToDots(EDGE, printer.dpi)
      const w = width - 2 * x
      const h = height - 2 * y
      const fitted = fitWords(context, custom.text, w, h, (SMALLEST_PT * printer.dpi) / 72)
      cut = fitted.cut
      const line = fitted.size * LINE_HEIGHT
      const top = y + (h - fitted.lines.length * line) / 2
      context.font = fontOf(CUSTOM_FACE, fitted.size)
      context.textAlign = custom.align
      context.textBaseline = 'middle'
      const at = custom.align === 'left' ? x : custom.align === 'center' ? x + w / 2 : x + w
      fitted.lines.forEach((one, index) => {
        context.fillText(one, at, top + (index + 0.5) * line)
      })
    },
    printer,
  )
  return { bitmap, cut }
}

/** What a sheet's words are fitted to of their width: a drawing sets them a little wider than a canvas measures. */
const DRAWN = 0.99
// The last one fitted: the copies of a label are drawn one after another.
let last: { key: string; fitted: FittedText } | null = null
/**
 * A custom label's words on a sheet's or a roll's label inside its blank
 * edge, its size in mm. `fonts`: whether the labels' fonts are loaded (their
 * words are measured again once they are).
 */
export function fitOnSheet(custom: CustomLabel, format: LabelFormat, fonts: boolean): FittedText {
  const { along, across } = labelArea(format)
  const key = JSON.stringify([custom.text, along, across, fonts])
  if (last?.key === key) return last.fitted
  const fitted = fitWords(
    measurer(),
    custom.text,
    along * DOTS_PER_MM * DRAWN,
    across * DOTS_PER_MM,
    SMALLEST_PT * MM_PER_PT * DOTS_PER_MM,
  )
  last = { key, fitted: { ...fitted, size: fitted.size / DOTS_PER_MM } }
  return last.fitted
}
