import type { TextMeasure } from './label'

// What a sheet's label measures its words with: dots of a fine printer, as a
// Niimbot label's are in its own, so both are fitted alike, in finer steps.
export const DOTS_PER_MM = 600 / 25.4
/** The smallest text a label is printed with before its words are cut with "…", in points. */
export const SMALLEST_PT = 5

let measure: TextMeasure | null = null
/** A canvas's measure; a rough one (glyphs ~0.6 em) where the browser draws no canvas. */
export function measurer(): TextMeasure {
  if (measure) return measure
  const context =
    typeof document === 'undefined' ? null : document.createElement('canvas').getContext('2d')
  if (context) return (measure = context)
  let px = 10
  measure = {
    get font() {
      return `${px}px sans-serif`
    },
    set font(value: string) {
      px = Number(/([\d.]+)px/.exec(value)?.[1] ?? 10)
    },
    measureText: (text: string) => ({ width: text.length * px * 0.6 }) as TextMetrics,
  }
  return measure
}
