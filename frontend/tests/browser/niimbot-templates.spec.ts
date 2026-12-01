// Label templates drawn by a real canvas in Chromium, as they print: every
// built-in template on every label size (the rolls, wider and squarish
// ones, a long one), its QR code reading back as the Thing's link off the
// very dots that print, every dot inside what its items say they take (the
// code's square, each text's box: nothing past the label or over another),
// the text shrunk or cut to its box; a workspace's own template (the YAML
// example) as written, its lines and boxes where it puts them. "3 per
// label" holds three Things a label, each slot's code reading as its own
// Thing's and its label number written whole under it, a dashed cut after
// each Thing, a slot with none blank.
import jsQR from 'jsqr'
import { describe, expect, it } from 'vitest'
import { blankLabel } from '../../src/lib/blankLabels'
import { BUILTIN_TEMPLATES, builtinTemplate } from '../../src/lib/niimbot/builtins'
import { labelContent } from '../../src/lib/niimbot/content'
import {
  type Bitmap,
  bitmapPixels,
  D11_H,
  fitText,
  type LabelContent,
  LabelTooSmallError,
  loadLabelFonts,
  printableMm,
  renderTemplate,
  slotEdges,
} from '../../src/lib/niimbot/label'
import {
  checkTemplate,
  LINE_HEIGHT,
  type TextItem,
  type TemplateItem,
  templateDefinition,
} from '../../src/lib/niimbot/templates'

const URL_SHORT = 'HTTPS://THINGS.EXAMPLE.NET/A/000-244'
const URL_LONG = 'HTTPS://THINGS.EXAMPLE.NET/A/0F8FAD5B-D9CB-469F-A165-70867728950E/000-244'
const DOTS = (mm: number) => Math.round((mm * 300) / 25.4)

const decode = (bitmap: Bitmap) =>
  jsQR(bitmapPixels(bitmap), bitmap.width, bitmap.height, { inversionAttempts: 'dontInvert' })
    ?.data ?? null

const content = (url: string, name = 'Cordless drill, 18 V'): LabelContent => ({
  url,
  code: '000-244',
  name,
  place: 'Shelf 2',
  class: 'Power tool',
  bought: '14 Mar 2025',
  fields: { 'serial number': 'SN-4471' },
})

/** Where each item may draw, in dots: a code's square, a text's box. */
function areas(items: readonly TemplateItem[], along: number) {
  return items.map((item) => {
    if (item.kind === 'qrcode')
      return { x: DOTS(item.x), y: DOTS(item.y), w: DOTS(item.size), h: DOTS(item.size) }
    if (item.kind === 'text')
      return {
        x: DOTS(item.x),
        y: DOTS(item.y),
        w: DOTS(item.width ?? along - item.x),
        h: Math.round(item.lines * ((item.font * 300) / 72) * LINE_HEIGHT),
      }
    throw new Error('the built-in templates draw codes and text only')
  })
}

/** The black dots outside every area, and the black dots inside each. */
function inkBy(bitmap: Bitmap, boxes: ReturnType<typeof areas>) {
  const inside = boxes.map(() => 0)
  let outside = 0
  for (let y = 0; y < bitmap.height; y++) {
    for (let x = 0; x < bitmap.width; x++) {
      if (!bitmap.data[y * bitmap.width + x]) continue
      const at = boxes.findIndex((b) => x >= b.x && x < b.x + b.w && y >= b.y && y < b.y + b.h)
      if (at < 0) outside++
      else inside[at]!++
    }
  }
  return { outside, inside }
}

const SIZES = [
  { across: 12, along: 40 },
  { across: 12, along: 30 },
  { across: 12, along: 22 },
  { across: 15, along: 30 },
  { across: 12, along: 60 },
  { across: 25, along: 25 },
  { across: 20, along: 100 },
]
const WITH_QR = new Set(['qr-code', 'qr-name-code', 'qr-name-place'])

describe('the built-in templates', () => {
  // "3 per label" draws a Thing a slot: below.
  for (const template of BUILTIN_TEMPLATES.filter((one) => one.id !== 'qr-code-3')) {
    for (const size of SIZES) {
      it(`${template.name} fits ${size.across} × ${size.along} mm, every dot where an item may draw`, async () => {
        await loadLabelFonts()
        const spec = builtinTemplate(template.id, size, printableMm(D11_H))
        // As its duplicate's YAML would be: a template that holds.
        const checked = checkTemplate(templateDefinition(spec))
        expect(checked.ok ? [] : checked.problems).toEqual([])
        for (const url of WITH_QR.has(template.id) ? [URL_SHORT, URL_LONG] : [URL_SHORT]) {
          const rendered = renderTemplate(
            spec,
            content(url, 'A cordless drill with a very long name that goes on and on'),
          )
          expect([rendered.bitmap.width, rendered.bitmap.height]).toEqual([
            DOTS(size.along),
            Math.min(DOTS(size.across), 142),
          ])
          const ink = inkBy(rendered.bitmap, areas(spec.items, size.along))
          expect(ink.outside).toBe(0)
          // Each item drew something: the code, and every text (shrunk or cut, never left out).
          expect(ink.inside.every((dots) => dots > 0)).toBe(true)
          if (WITH_QR.has(template.id)) {
            expect(rendered.moduleDots).toBeGreaterThanOrEqual(2)
            expect(decode(rendered.bitmap)).toBe(url)
          } else expect(rendered.moduleDots).toBeNull()
        }
      })
    }
  }

  it('leaves a missing value empty: no name, nothing where the name goes', async () => {
    await loadLabelFonts()
    const size = { across: 12, along: 40 }
    const spec = builtinTemplate('qr-name-code', size, printableMm(D11_H))
    const boxes = areas(spec.items, size.along)
    const named = inkBy(renderTemplate(spec, content(URL_SHORT)).bitmap, boxes)
    const nameless = inkBy(renderTemplate(spec, { ...content(URL_SHORT), name: '' }).bitmap, boxes)
    expect(named.inside[1]).toBeGreaterThan(0)
    expect(nameless.inside[1]).toBe(0)
    expect(nameless.inside[2]).toBe(named.inside[2])
  })

  it('makes a big code bigger than the code beside a QR code', async () => {
    await loadLabelFonts()
    const size = { across: 12, along: 40 }
    const font = (id: 'big-code' | 'qr-code') =>
      builtinTemplate(id, size, printableMm(D11_H)).items.find((one) => one.kind === 'text')!
    expect((font('big-code') as { font: number }).font).toBeGreaterThan(
      (font('qr-code') as { font: number }).font,
    )
  })

  it('refuses a label too small for a QR code that scans, naming the code and the side it needs', () => {
    const spec = builtinTemplate('qr-code', { across: 5, along: 10 }, printableMm(D11_H))
    let refused: unknown = null
    try {
      renderTemplate(spec, content(URL_LONG))
    } catch (error) {
      refused = error
    }
    expect(refused).toBeInstanceOf(LabelTooSmallError)
    expect((refused as LabelTooSmallError).item).toBe(0)
    expect((refused as LabelTooSmallError).needMm).toBeGreaterThan(
      spec.items[0]!.kind === 'qrcode' ? spec.items[0]!.size : 0,
    )
    // A template without a code prints there.
    const name = builtinTemplate('name-only', { across: 5, along: 10 }, printableMm(D11_H))
    expect(renderTemplate(name, content(URL_LONG)).bitmap.width).toBe(DOTS(10))
  })
})

describe('a workspace’s own template', () => {
  const EXAMPLE = {
    name: 'Shelf label',
    size: '12x40',
    items: [
      { qrcode: { x: 0, y: 0, size: 12 } },
      { text: '{name}', x: 13, y: 1, font: 9, lines: 2 },
      { text: '{code} · {place}', x: 13, y: 8, font: 7 },
    ],
  }

  it('draws the example as written, its code reading and its text in its boxes', async () => {
    await loadLabelFonts()
    const checked = checkTemplate(EXAMPLE)
    if (!checked.ok) throw new Error(JSON.stringify(checked.problems))
    const rendered = renderTemplate(checked.spec, content(URL_LONG))
    expect([rendered.bitmap.width, rendered.bitmap.height]).toEqual([472, 142])
    expect(decode(rendered.bitmap)).toBe(URL_LONG)
    const ink = inkBy(rendered.bitmap, areas(checked.spec.items, 40))
    expect(ink.outside).toBe(0)
    expect(ink.inside.every((dots) => dots > 0)).toBe(true)
  })

  it('puts a class field in, and nothing for a field the Thing does not have', async () => {
    await loadLabelFonts()
    const draw = (text: string) => {
      const checked = checkTemplate({ ...EXAMPLE, items: [{ text, x: 1, y: 1, font: 12 }] })
      if (!checked.ok) throw new Error(JSON.stringify(checked.problems))
      return renderTemplate(checked.spec, content(URL_SHORT)).bitmap.data.reduce((a, b) => a + b, 0)
    }
    expect(draw('{field:Serial number}')).toBeGreaterThan(0)
    expect(draw('{field:Colour}')).toBe(0)
  })

  it('draws a line and a box where they are put, whole dots', async () => {
    const checked = checkTemplate({
      ...EXAMPLE,
      items: [
        { line: { x1: 0, y1: 6, x2: 40, y2: 6, width: 0.5 } },
        { rect: { x: 2, y: 2, w: 10, h: 4, fill: true } },
      ],
    })
    if (!checked.ok) throw new Error(JSON.stringify(checked.problems))
    const { bitmap } = renderTemplate(checked.spec, content(URL_SHORT))
    const at = (x: number, y: number) => bitmap.data[y * bitmap.width + x]
    expect(at(DOTS(30), DOTS(6))).toBe(1)
    expect(at(DOTS(30), DOTS(4))).toBe(0)
    expect(at(DOTS(5), DOTS(3))).toBe(1)
    expect(at(DOTS(15), DOTS(3))).toBe(0)
  })

  it('shrinks text that may shrink before cutting it, and cuts text that may not', async () => {
    await loadLabelFonts()
    const long = 'Bosch Professional GSR 18V-55 cordless drill driver'
    const ink = (shrink: boolean) => {
      const checked = checkTemplate({
        ...EXAMPLE,
        items: [{ text: '{name}', x: 1, y: 2, width: 20, font: 14, shrink }],
      })
      if (!checked.ok) throw new Error(JSON.stringify(checked.problems))
      const { bitmap } = renderTemplate(checked.spec, content(URL_SHORT, long))
      const boxes = areas(checked.spec.items, 40)
      // The text's lowest dot: a smaller font ends higher in its box.
      let lowest = 0
      for (let y = 0; y < bitmap.height; y++)
        for (let x = 0; x < bitmap.width; x++) if (bitmap.data[y * bitmap.width + x]) lowest = y
      return { ...inkBy(bitmap, boxes), lowest }
    }
    const shrunk = ink(true)
    const cut = ink(false)
    expect(shrunk.outside).toBe(0)
    expect(cut.outside).toBe(0)
    expect(shrunk.lowest).toBeLessThan(cut.lowest)
  })
})

/** Columns `from` to `to` of a bitmap, the first `skip` of them left white. */
function columns(bitmap: Bitmap, from: number, to: number, skip = 0): Bitmap {
  const width = to - from
  const data = new Uint8Array(width * bitmap.height)
  for (let y = 0; y < bitmap.height; y++)
    for (let x = skip; x < width; x++)
      data[y * width + x] = bitmap.data[y * bitmap.width + from + x]!
  return { width, height: bitmap.height, data }
}

describe('3 per label · QR + code', () => {
  const slotContent = (at: number): LabelContent => ({
    ...content(`HTTPS://THINGS.EXAMPLE.NET/A/000-00${at + 1}`),
    code: `TH-000${at + 1}`,
  })
  const rolls = [
    { across: 12, along: 40 },
    { across: 12, along: 30 },
    { across: 15, along: 30 },
  ]
  for (const size of rolls) {
    it(`holds three Things on ${size.across} × ${size.along} mm: each slot’s code its own Thing’s, its label number whole under it`, async () => {
      await loadLabelFonts()
      const spec = builtinTemplate('qr-code-3', size, printableMm(D11_H))
      // As its duplicate's YAML would be: a template that holds, three a label.
      const checked = checkTemplate(templateDefinition(spec))
      expect(checked.ok ? checked.spec.repeat : checked.problems).toBe(3)
      const qr = spec.items.find((one) => one.kind === 'qrcode')!
      expect(qr.size).toBeGreaterThanOrEqual(9)
      const rendered = renderTemplate(spec, [0, 1, 2].map(slotContent))
      expect(rendered.moduleDots).toBeGreaterThanOrEqual(3)
      const { bitmap } = rendered
      const edges = slotEdges(bitmap.width, 3)
      const slot = size.along / 3
      for (let at = 0; at < 3; at++) {
        // The slot past its first column, where the cut after the Thing before it runs.
        const part = columns(bitmap, edges[at]!, edges[at + 1]!, at ? 1 : 0)
        expect(decode(part)).toBe(slotContent(at).url)
        const ink = inkBy(part, areas(spec.items, slot))
        expect(ink.outside).toBe(0)
        expect(ink.inside.every((dots) => dots > 0)).toBe(true)
      }
      // The label number fits its box whole, at 5 pt or more: never cut with "…".
      const text = spec.items.find((one): one is TextItem => one.kind === 'text')!
      const fitted = fitText(
        document.createElement('canvas').getContext('2d')!,
        text,
        'TH-0001',
        DOTS(text.width!),
        (text.font * 300) / 72,
      )
      expect(fitted.lines).toEqual(['TH-0001'])
      expect(fitted.size).toBeGreaterThanOrEqual((5 * 300) / 72)
    })
  }

  it('still reads a link that names its workspace', async () => {
    await loadLabelFonts()
    const spec = builtinTemplate('qr-code-3', rolls[0]!, printableMm(D11_H))
    const { bitmap } = renderTemplate(spec, [content(URL_LONG), null, null])
    expect(decode(columns(bitmap, 0, slotEdges(bitmap.width, 3)[1]!))).toBe(URL_LONG)
  })

  it('leaves a slot with no Thing blank, a dashed cut of one dot after each Thing, off what it holds', async () => {
    await loadLabelFonts()
    const spec = builtinTemplate('qr-code-3', rolls[0]!, printableMm(D11_H))
    const { bitmap } = renderTemplate(spec, [slotContent(0), null, null])
    const edges = slotEdges(bitmap.width, 3)
    const ink = (from: number, to: number) => {
      let dots = 0
      for (let y = 0; y < bitmap.height; y++)
        for (let x = from; x < to; x++) dots += bitmap.data[y * bitmap.width + x]!
      return dots
    }
    // The cut after the one Thing: dashed (black and white along it), and
    // nothing beside it; none after the blank slot.
    const cut = ink(edges[1]!, edges[1]! + 1)
    expect(cut).toBeGreaterThan(bitmap.height / 4)
    expect(cut).toBeLessThan(bitmap.height * 0.75)
    expect(ink(edges[1]! - 2, edges[1]!) + ink(edges[1]! + 1, edges[1]! + 3)).toBe(0)
    expect(ink(edges[1]! + 1, bitmap.width)).toBe(0)
    // A full label: a cut after the first and second Thing.
    const full = renderTemplate(spec, [0, 1, 2].map(slotContent)).bitmap
    for (const edge of edges.slice(1, 3)) {
      let dots = 0
      for (let y = 0; y < full.height; y++) dots += full.data[y * full.width + edge]!
      expect(dots).toBeGreaterThan(full.height / 4)
    }
  })
})

describe('a blank label on a Niimbot', () => {
  const blank = () => labelContent(blankLabel(41), 'HTTPS://THINGS.EXAMPLE.NET/A/000-041')
  /** The longest run of black dots in any one row of `box`, in dots. */
  function longestRow(bitmap: Bitmap, box: { x: number; y: number; w: number; h: number }) {
    let longest = 0
    for (let y = box.y; y < Math.min(box.y + box.h, bitmap.height); y++) {
      let run = 0
      for (let x = box.x; x < Math.min(box.x + box.w, bitmap.width); x++) {
        run = bitmap.data[y * bitmap.width + x] ? run + 1 : 0
        longest = Math.max(longest, run)
      }
    }
    return longest
  }

  for (const id of ['qr-name-code', 'qr-name-place', 'name-only'] as const) {
    for (const size of [
      { across: 12, along: 40 },
      { across: 15, along: 30 },
      { across: 20, along: 100 },
    ]) {
      it(`${id} at ${size.across} × ${size.along} mm: a line to write the name on across its whole box`, async () => {
        await loadLabelFonts()
        const spec = builtinTemplate(id, size, printableMm(D11_H))
        const boxes = areas(spec.items, size.along)
        const at = spec.items.findIndex((one) => one.kind === 'text' && one.text === '{name}')
        const box = boxes[at]!
        const { bitmap } = renderTemplate(spec, blank())
        expect(longestRow(bitmap, box)).toBeGreaterThanOrEqual(box.w * 0.9)
        expect(inkBy(bitmap, boxes).outside).toBe(0)
        // A Thing still prints its name there: words, no line across.
        const named = renderTemplate(spec, content(URL_SHORT, 'Drill')).bitmap
        expect(inkBy(named, boxes).inside[at]).toBeGreaterThan(0)
        expect(longestRow(named, box)).toBeLessThan(box.w * 0.5)
      })
    }
  }

  it('keeps the words of a text that says more than the name, and its code', async () => {
    await loadLabelFonts()
    const checked = checkTemplate({
      name: 'Shelf',
      size: '12x40',
      items: [
        { text: 'Name: {name}', x: 1, y: 1, font: 9 },
        { text: '{code}', x: 1, y: 7, font: 9 },
      ],
    })
    if (!checked.ok) throw new Error('the template holds')
    const boxes = areas(checked.spec.items, 40)
    const { bitmap } = renderTemplate(checked.spec, blank())
    const ink = inkBy(bitmap, boxes)
    expect(ink.inside.every((dots) => dots > 0)).toBe(true)
    expect(longestRow(bitmap, boxes[0]!)).toBeLessThan(boxes[0]!.w * 0.5)
  })
})
