// With no printer connected a label is drawn as wide as the widest printhead
// of a printer the app can drive (niimbluelib's models): every one of them
// prints no wider than that preview shows, and a label wider than all of
// them is not drawn whole (a 1000 mm square would be 11,811 dots a side).
import { modelsLibrary } from '@mmote/niimbluelib'
import { expect, it } from 'vitest'
import { NO_PRINTER, printableMm } from '../../src/lib/niimbot/label'

it('draws as wide as the widest printhead of a printer the app drives, and no wider', () => {
  const widest = Math.max(...modelsLibrary.map((one) => (one.printheadPixels * 25.4) / one.dpi))
  expect(printableMm(NO_PRINTER)).toBeGreaterThanOrEqual(widest)
  expect(printableMm(NO_PRINTER) - widest).toBeLessThan(25.4 / NO_PRINTER.dpi)
})
