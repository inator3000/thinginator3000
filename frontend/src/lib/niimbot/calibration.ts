import { type Bitmap, D11_H, drawLabel, fontOf, mmToDots, type PrinterGeometry } from './label'
import type { LabelMm } from './templates'

// The test label: what the printer does with dots, for the label size chosen,
// at the printer's own resolution (300 dpi on the D11_H). It borrows the idea
// of a printer's own self-test and print-quality pages (a frame, corner marks,
// a ladder of line widths, a checker, type sizes); nothing of theirs is copied.
// Each part answers one question about a print:
//
// - A one-dot frame at the label's very edge: where the print starts and
//   stops. A side missing: the label sits off the printhead, or the feed is
//   short of its length.
// - A filled square in each corner, all four the same distance in: unequal
//   gaps on the print say how far it is off, and which way.
// - A millimetre ruler along the top, every fifth tick longer: the label's
//   length as it printed (a stretched or squeezed feed).
// - Lines 1, 2, 3 and 4 dots wide, down the label and across it: the
//   thinnest line a print keeps, each way.
// - A checker of single dots over one of two-dot squares: the density. Even
//   grey at the right one; blotted black too dark; gaps and white streaks
//   too light, or a printhead dot that no longer prints.
// - Text at several point sizes, each saying its size: the smallest that reads.
// - The size, resolution and density it was printed with, along the bottom.

/** The parts' sizes and gaps, in mm. */
const INSET = 1
const CORNER = 1.5
const GAP = 0.5
const SECTION = 1
const FONT_SIZES = [4, 6, 8, 10, 12, 16]

export interface Calibration {
  size: LabelMm
  density: number
}

/** The test label for `size`, as the printer's dots (`density` is written on it). */
export function renderCalibration(
  { size, density }: Calibration,
  printer: PrinterGeometry = D11_H,
): Bitmap {
  const dots = (mm: number) => Math.max(1, mmToDots(mm, printer.dpi))
  return drawLabel(
    size,
    (context, width, height) => {
      const inset = dots(INSET)
      const corner = dots(CORNER)
      const gap = dots(GAP)
      const section = dots(SECTION)

      // The frame, at the edge.
      context.fillRect(0, 0, width, 1)
      context.fillRect(0, height - 1, width, 1)
      context.fillRect(0, 0, 1, height)
      context.fillRect(width - 1, 0, 1, height)

      // The corner squares, the same distance in from both edges at each.
      const far = { x: width - inset - corner, y: height - inset - corner }
      for (const [x, y] of [
        [inset, inset],
        [far.x, inset],
        [inset, far.y],
        [far.x, far.y],
      ] as const)
        context.fillRect(x, y, corner, corner)

      // Between the top squares, the ruler: a tick a millimetre from the left edge.
      const stripLeft = inset + corner + gap
      const stripRight = width - inset - corner - gap
      for (let mm = 1; ; mm++) {
        const x = mmToDots(mm, printer.dpi)
        if (x > stripRight) break
        if (x < stripLeft) continue
        context.fillRect(x, inset, 1, mm % 5 === 0 ? corner : Math.ceil(corner / 2))
      }

      // Between the bottom squares, what it was printed with.
      const info = `${size.along}×${size.across} mm · ${printer.dpi} dpi · density ${density}`
      let infoPx = corner
      const mono = { mono: true, bold: false }
      context.font = fontOf(mono, infoPx)
      while (infoPx > 6 && context.measureText(info).width > stripRight - stripLeft) {
        infoPx -= 1
        context.font = fontOf(mono, infoPx)
      }
      context.textBaseline = 'middle'
      context.textAlign = 'left'
      context.save()
      context.beginPath()
      context.rect(stripLeft, height - inset - corner, stripRight - stripLeft, corner)
      context.clip()
      context.fillText(info, stripLeft, height - inset - corner / 2)
      context.restore()

      // The band between the strips: the sections left to right while they fit.
      const top = inset + corner + gap
      const bottom = height - inset - corner - gap
      const band = bottom - top
      if (band < 8) return
      const right = width - inset
      let x = inset

      // Lines down the label, 1 to 4 dots wide, each its width and two more apart.
      for (let wide = 1; wide <= 4; wide++) {
        context.fillRect(x, top, wide, band)
        x += wide + (wide < 4 ? wide + 2 : 0)
      }
      x += section

      // Lines across, 1 to 4 dots thick, spread down the band.
      const across = dots(4)
      if (x + across <= right) {
        for (let thick = 1; thick <= 4; thick++) {
          const y = top + Math.round(((thick - 0.5) * band) / 4) - Math.floor(thick / 2)
          context.fillRect(x, y, across, thick)
        }
        x += across + section
      }

      // The checkers: single dots over two-dot squares.
      const patch = Math.round(band * 0.6)
      if (x + patch <= right) {
        const half = Math.floor(band / 2)
        for (let dy = 0; dy < band; dy++) {
          const cell = dy < half ? 1 : 2
          for (let dx = 0; dx < patch; dx++) {
            if ((Math.floor(dx / cell) + Math.floor(dy / cell)) % 2 === 0)
              context.fillRect(x + dx, top + dy, 1, 1)
          }
        }
        x += patch + section
      }

      // Text, each size saying itself, standing on the band's floor.
      const sans = { mono: false, bold: false }
      context.textBaseline = 'alphabetic'
      for (const points of FONT_SIZES) {
        const px = (points * printer.dpi) / 72
        if (px > band * 1.05) break
        context.font = fontOf(sans, px)
        const text = `${points}pt`
        const metrics = context.measureText(text)
        if (x + metrics.width > right) break
        context.fillText(text, x, bottom - Math.max(0, metrics.actualBoundingBoxDescent))
        x += metrics.width + section
      }
    },
    printer,
  )
}
