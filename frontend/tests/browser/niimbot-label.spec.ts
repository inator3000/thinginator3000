// A Niimbot label's dots, drawn by a real canvas in Chromium: the size each
// label stock prints at 300 dpi (the D11_H's 142-dot printhead across the
// tape), its QR code reading back as the Thing's link off the very bitmap that
// prints (modules of two printer dots or more), the label number written
// beside it, and the bitmap turned a quarter clockwise for a printer that
// prints "left" (the D11_H): the label's first column becomes the printhead's
// first row, its top at the printhead's far end.
import jsQR from 'jsqr'
import { describe, expect, it } from 'vitest'
import {
  type Bitmap,
  bitmapPixels,
  D11_H,
  forPrintDirection,
  LabelTooSmallError,
  NIIMBOT_LABEL_SIZES,
  renderLabel,
} from '../../src/lib/niimbot/label'

const URL_SHORT = 'HTTPS://THINGS.EXAMPLE.NET/A/000-244'
// A workspace in the path, a longer code.
const URL_LONG = 'HTTPS://THINGS.EXAMPLE.NET/A/0F8FAD5B-D9CB-469F-A165-70867728950E/000-244'

const decode = (bitmap: Bitmap) =>
  jsQR(bitmapPixels(bitmap), bitmap.width, bitmap.height, { inversionAttempts: 'dontInvert' })
    ?.data ?? null

const dark = (bitmap: Bitmap, x0: number, x1: number) => {
  let count = 0
  for (let y = 0; y < bitmap.height; y++) {
    for (let x = x0; x < x1; x++) count += bitmap.data[y * bitmap.width + x]!
  }
  return count
}

/** The columns right of the QR code with any black dot: where the text is. */
function inkColumns(bitmap: Bitmap, from: number) {
  const columns: number[] = []
  for (let x = from; x < bitmap.width; x++) if (dark(bitmap, x, x + 1)) columns.push(x)
  return columns
}

describe('a Niimbot label', () => {
  it('is 472 × 142 dots on the 12 × 40 mm roll, the default', () => {
    const rendered = renderLabel(
      { url: URL_SHORT, code: '000-244', name: 'Cordless drill' },
      NIIMBOT_LABEL_SIZES[0]!,
    )
    expect(NIIMBOT_LABEL_SIZES[0]!.id).toBe('12x40')
    expect([rendered.bitmap.width, rendered.bitmap.height]).toEqual([472, 142])
    expect(rendered.bitmap.data.every((dot) => dot === 0 || dot === 1)).toBe(true)
  })

  it('never crosses the tape wider than the printhead: a 15 mm label prints its 142 dots', () => {
    const rendered = renderLabel(
      { url: URL_SHORT, code: '000-244', name: '' },
      { across: 15, along: 30 },
    )
    expect([rendered.bitmap.width, rendered.bitmap.height]).toEqual([354, 142])
  })

  const sizes = [
    ...NIIMBOT_LABEL_SIZES.map((one) => ({ across: one.across, along: one.along })),
    { across: 25, along: 25 },
    { across: 12, along: 60 },
  ]
  for (const size of sizes) {
    for (const url of [URL_SHORT, URL_LONG]) {
      it(`reads back as the link off its own dots on ${size.across} × ${size.along} mm (${url.length} characters)`, () => {
        const rendered = renderLabel({ url, code: '000-244', name: 'Cordless drill' }, size)
        expect(rendered.moduleDots).toBeGreaterThanOrEqual(2)
        expect(decode(rendered.bitmap)).toBe(url)
      })
    }
  }

  it('is drawn at correction H with modules of three dots or more on the 12 × 40 roll', () => {
    const rendered = renderLabel(
      { url: URL_SHORT, code: '000-244', name: '' },
      { across: 12, along: 40 },
    )
    expect(rendered.correction).toBe('H')
    expect(rendered.moduleDots).toBeGreaterThanOrEqual(3)
  })

  it('writes the label number beside the code, inside the label', () => {
    const size = { across: 12, along: 40 }
    const content = { url: URL_SHORT, name: '' }
    const withCode = renderLabel({ ...content, code: '000-244' }, size).bitmap
    const without = renderLabel({ ...content, code: null }, size).bitmap
    // Without a number, nothing right of the code.
    const qrEnd = 12 + 142
    expect(inkColumns(without, qrEnd)).toEqual([])
    const ink = inkColumns(withCode, qrEnd)
    // Seven characters across more than half of the 26 mm beside the code, short of the label's end.
    expect(Math.max(...ink) - Math.min(...ink)).toBeGreaterThan(160)
    expect(Math.max(...ink)).toBeLessThan(withCode.width - 6)
    // A different number draws differently.
    const other = renderLabel({ ...content, code: '111-777' }, size).bitmap
    expect(Array.from(other.data).join('')).not.toBe(Array.from(withCode.data).join(''))
  })

  it('writes the name too with "QR + name + code", and the code still reads', () => {
    const size = { across: 12, along: 40 }
    const bare = renderLabel(
      { url: URL_SHORT, code: '000-244', name: '' },
      size,
      D11_H,
      'qr-name-code',
    ).bitmap
    const named = renderLabel(
      { url: URL_SHORT, code: '000-244', name: 'A cordless drill with a very long name indeed' },
      size,
      D11_H,
      'qr-name-code',
    ).bitmap
    expect(dark(named, 160, named.width)).toBeGreaterThan(dark(bare, 160, bare.width))
    expect(decode(named)).toBe(URL_SHORT)
  })

  it('refuses a label too small for a code that scans', () => {
    expect(() =>
      renderLabel({ url: URL_LONG, code: null, name: '' }, { across: 5, along: 10 }),
    ).toThrow(LabelTooSmallError)
  })
})

describe('the label turned for the printer', () => {
  const bitmap: Bitmap = {
    width: 3,
    height: 2,
    // Row 0: x . .   Row 1: . . x
    data: Uint8Array.from([1, 0, 0, 0, 0, 1]),
  }

  it('turns a quarter clockwise for "left": the printhead across the label’s height', () => {
    const turned = forPrintDirection(bitmap, 'left')
    expect([turned.width, turned.height]).toEqual([2, 3])
    // The label's top-left dot at the end of the first printed row, its
    // bottom-right one at the start of the last.
    expect(Array.from(turned.data)).toEqual([0, 1, 0, 0, 1, 0])
  })

  it('stays as it is for "top"', () => {
    expect(forPrintDirection(bitmap, 'top')).toBe(bitmap)
  })

  it('turns a whole 12 × 40 label into rows of 142 dots, its code still reading', () => {
    const label = renderLabel(
      { url: URL_SHORT, code: '000-244', name: 'Drill' },
      { across: 12, along: 40 },
    )
    const turned = forPrintDirection(label.bitmap, 'left')
    expect([turned.width, turned.height]).toEqual([142, 472])
    expect(decode(turned)).toBe(URL_SHORT)
  })
})
