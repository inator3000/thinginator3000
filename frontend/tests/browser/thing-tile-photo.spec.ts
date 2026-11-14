// A Thing's tile in the Things card view puts its cover photo in the same
// inset frame a tile without a photo shows (Misaka: the photo tiles should
// look like the others): the frame keeps its size, its corners and its
// darker colour, the "N inside" badge and the code chip stay where they are,
// and the photo is shown whole (never cropped) inside it, a little way off
// the frame's edge, so a white product photo does not run into the tile and
// a cut-out (a transparent PNG) sits on the frame's colour. A square photo
// has the frame's shape and fills it edge to edge (Misaka: no frame inside
// the frame). Read off the pixels Chromium paints.
import '@inator/ui-kit/style/core.css'
import { Card, CardContent } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import { transport } from '../../src/api/client'
import ThingTile from '../../src/components/ThingTile.vue'
import { clearImageCache } from '../../src/lib/files'

type Rgb = [number, number, number]
const RED: Rgb = [230, 20, 30]
const GREEN: Rgb = [20, 200, 60]
const BLUE: Rgb = [30, 60, 220]
const MAGENTA: Rgb = [220, 20, 200]
const WHITE: Rgb = [255, 255, 255]

/** The gap, in CSS pixels, at least, between a photo and the frame's edge. */
const PADDING = 6

/** WCAG relative luminance, and the contrast ratio of two colours. */
const luminance = (c: Rgb) => {
  const [r, g, b] = c.map((v) => {
    const s = v / 255
    return s <= 0.04045 ? s / 12.92 : ((s + 0.055) / 1.055) ** 2.4
  })
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}
const contrast = (a: Rgb, b: Rgb) => {
  const [hi, lo] = [luminance(a), luminance(b)].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}
/** A computed `rgb(…)` colour (opaque) as numbers. */
const rgb = (value: string): Rgb => {
  const parts = value.match(/[\d.]+/g)!.map(Number)
  expect(parts[3] ?? 1, `${value} is opaque`).toBe(1)
  return [parts[0], parts[1], parts[2]]
}
const close = (a: Rgb, b: Rgb, slack = 10) => a.every((v, i) => Math.abs(v - b[i]) <= slack)
const css = ([r, g, b]: Rgb) => `rgb(${r}, ${g}, ${b})`

/** A photo `w`×`h`: blue, its first 10% red and its last 10% green along its
 * long side, so a crop shows as a missing end. */
async function banded(w: number, h: number): Promise<Blob> {
  const canvas = new OffscreenCanvas(w, h)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = css(BLUE)
  ctx.fillRect(0, 0, w, h)
  const tall = h > w
  const band = Math.round((tall ? h : w) / 10)
  ctx.fillStyle = css(RED)
  if (tall) ctx.fillRect(0, 0, w, band)
  else ctx.fillRect(0, 0, band, h)
  ctx.fillStyle = css(GREEN)
  if (tall) ctx.fillRect(0, h - band, w, band)
  else ctx.fillRect(w - band, 0, band, h)
  return canvas.convertToBlob({ type: 'image/png' })
}

/** A product shot: a small blue object on an opaque white ground, `w`×`h`. */
async function whiteBackdrop(w = 400, h = 400): Promise<Blob> {
  const canvas = new OffscreenCanvas(w, h)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = css(WHITE)
  ctx.fillRect(0, 0, w, h)
  ctx.fillStyle = css(BLUE)
  ctx.fillRect(160, 160, 80, 80)
  return canvas.convertToBlob({ type: 'image/png' })
}

/** A cut-out: a magenta square in the middle of a transparent 400×400 PNG. */
async function cutout(): Promise<Blob> {
  const canvas = new OffscreenCanvas(400, 400)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = css(MAGENTA)
  ctx.fillRect(150, 150, 100, 100)
  return canvas.convertToBlob({ type: 'image/png' })
}

const thing = (photo: boolean, extra: Partial<ThingSummary> = {}): ThingSummary =>
  ({
    id: '019f0000-0000-7000-8000-000000000100',
    parent_id: null,
    name: 'Kettle',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    tags: [],
    path: [],
    children_count: 0,
    descendants_count: 0,
    cover: photo
      ? {
          id: '019f0000-0000-7000-8000-000000000200',
          thumbnail_url: '/api/things/019f0000-0000-7000-8000-000000000100/photos/p/thumbnail',
          width: 1,
          height: 1,
        }
      : null,
    ...extra,
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearImageCache()
})

/** The Things card view's tiles, each 200px wide, side by side in a card;
 * every cover is `photo`. */
async function tiles(things: ThingSummary[], photo?: Blob) {
  if (photo) vi.spyOn(transport, 'request').mockResolvedValue(photo as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const Host = defineComponent(
    () => () =>
      h(Card, null, () =>
        h(CardContent, null, () =>
          h(
            'div',
            { style: 'display: flex; gap: 16px' },
            things.map((t) => h('div', { style: 'width: 200px' }, h(ThingTile, { thing: t }))),
          ),
        ),
      ),
  )
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  for (const img of wrapper.element.querySelectorAll<HTMLImageElement>('.t-tile__photo'))
    await img.decode()
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  const els = [...wrapper.element.querySelectorAll<HTMLElement>('.t-tile')]
  expect(els).toHaveLength(things.length)
  return Promise.all(els.map(pixels))
}

/** A tile's painted pixels, and the frame the photo goes in, in them. */
async function pixels(el: HTMLElement) {
  const base64 = await page.screenshot({ element: el, save: false })
  const blob = await (await fetch(`data:image/png;base64,${base64}`)).blob()
  const bitmap = await createImageBitmap(blob)
  const canvas = new OffscreenCanvas(bitmap.width, bitmap.height)
  const ctx = canvas.getContext('2d')!
  ctx.drawImage(bitmap, 0, 0)
  const data = ctx.getImageData(0, 0, bitmap.width, bitmap.height).data
  const at = (x: number, y: number): Rgb => {
    const i = (Math.round(y) * bitmap.width + Math.round(x)) * 4
    return [data[i], data[i + 1], data[i + 2]]
  }
  const box = el.getBoundingClientRect()
  const art = el.querySelector<HTMLElement>('.t-tile__art')!
  const scale = bitmap.width / box.width
  const within = (r: DOMRect) => ({
    left: r.left - box.left,
    top: r.top - box.top,
    width: r.width,
    height: r.height,
  })
  const rel = within(art.getBoundingClientRect())
  const frame = {
    left: rel.left * scale,
    top: rel.top * scale,
    width: rel.width * scale,
    height: rel.height * scale,
  }
  /** The box the colours in `of` cover inside the frame, or null. */
  const extent = (of: Rgb[]) => {
    let box: { left: number; top: number; right: number; bottom: number } | null = null
    for (let y = Math.ceil(frame.top); y < frame.top + frame.height - 1; y++)
      for (let x = Math.ceil(frame.left); x < frame.left + frame.width - 1; x++) {
        if (!of.some((c) => close(at(x, y), c))) continue
        box = box
          ? {
              left: Math.min(box.left, x),
              top: Math.min(box.top, y),
              right: Math.max(box.right, x + 1),
              bottom: Math.max(box.bottom, y + 1),
            }
          : { left: x, top: y, right: x + 1, bottom: y + 1 }
      }
    return box
  }
  /** Where an overlay sits in the tile, in CSS pixels, or null. */
  const placed = (selector: string) => {
    const found = el.querySelector(selector)
    return found ? within(found.getBoundingClientRect()) : null
  }
  /** The frame's colour, a few pixels in from its left edge, half way down. */
  const frameEdge = () => at(frame.left + 3 * scale, frame.top + frame.height / 2)
  /** The tile's own surface, in its padding beside the frame. */
  const surface = () => at(frame.left / 2, frame.top + frame.height / 2)
  return { at, frame, scale, extent, placed, frameEdge, surface, style: getComputedStyle(art) }
}

describe("a Thing's tile in the card view", () => {
  it('puts the photo in the frame a tile without a photo shows: same box, corners, colour and overlays', async () => {
    const extra = { asset_label: 'TH-0042', children_count: 2 } as Partial<ThingSummary>
    const [photo, bare] = await tiles(
      [thing(true, extra), thing(false, extra)],
      await whiteBackdrop(400, 300),
    )
    expect(photo.frame).toEqual(bare.frame)
    expect(photo.style.borderRadius).toBe(bare.style.borderRadius)
    expect(photo.style.backgroundColor).toBe(bare.style.backgroundColor)
    // The frame is seen: darker than the tile round it, on both.
    expect(close(bare.frameEdge(), bare.surface(), 3), 'the frame stands off the tile').toBe(false)
    expect(close(photo.frameEdge(), bare.frameEdge(), 3), 'the frame colour round the photo').toBe(
      true,
    )
    expect(photo.placed('.t-tile__badge'), '"2 inside"').toEqual(bare.placed('.t-tile__badge'))
    expect(photo.placed('.t-tile__asset'), 'the code chip').toEqual(bare.placed('.t-tile__asset'))
  })

  it("keeps a white product photo that is not square off the frame's edge, the frame's colour all round it", async () => {
    const [tile] = await tiles([thing(true)], await whiteBackdrop(400, 300))
    const { frame, scale, extent, at, frameEdge } = tile
    const white = extent([WHITE])!
    expect(white, 'the photo is seen').not.toBeNull()
    const pad = PADDING * scale
    expect(white.left - frame.left).toBeGreaterThanOrEqual(pad)
    expect(white.top - frame.top).toBeGreaterThanOrEqual(pad)
    expect(frame.left + frame.width - white.right).toBeGreaterThanOrEqual(pad)
    expect(frame.top + frame.height - white.bottom).toBeGreaterThanOrEqual(pad)
    // As wide as the frame but for that gap: shown whole, not shrunk away.
    expect(white.right - white.left).toBeGreaterThan(frame.width - 24 * scale)
    // The middle of each side of the gap is the frame's colour.
    const edge = frameEdge()
    for (const [x, y] of [
      [frame.left + frame.width / 2, frame.top + 3 * scale],
      [frame.left + frame.width - 3 * scale, frame.top + frame.height / 2],
      [frame.left + frame.width / 2, frame.top + frame.height - 3 * scale],
    ])
      expect(close(at(x, y), edge, 3), `the frame at ${Math.round(x)},${Math.round(y)}`).toBe(true)
  })

  it("fills the frame edge to edge with a square photo, the frame's corners rounding it", async () => {
    const [tile] = await tiles([thing(true)], await whiteBackdrop())
    const { frame, scale, extent, at, style } = tile
    const white = extent([WHITE])!
    expect(white, 'the photo is seen').not.toBeNull()
    // Up to the frame's edge on every side (a pixel of anti-aliasing aside).
    expect(white.left - frame.left).toBeLessThanOrEqual(1.5 * scale)
    expect(white.top - frame.top).toBeLessThanOrEqual(1.5 * scale)
    expect(frame.left + frame.width - white.right).toBeLessThanOrEqual(1.5 * scale)
    expect(frame.top + frame.height - white.bottom).toBeLessThanOrEqual(1.5 * scale)
    // White where the gap round a photo was, half way along each side.
    for (const [x, y] of [
      [frame.left + frame.width / 2, frame.top + 2 * scale],
      [frame.left + 2 * scale, frame.top + frame.height / 2],
    ])
      expect(close(at(x, y), WHITE), `white at ${Math.round(x)},${Math.round(y)}`).toBe(true)
    // The frame's round corner clips it: its very corner is not white.
    expect(parseFloat(style.borderRadius)).toBeGreaterThan(0)
    expect(close(at(frame.left + 1, frame.top + 1), WHITE)).toBe(false)
  })

  it('shows a tall cover whole inside the frame: its top and its bottom, at its own shape', async () => {
    const [{ frame, scale, extent }] = await tiles([thing(true)], await banded(300, 900))
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the top of the photo is seen').not.toBeNull()
    expect(green, 'the bottom of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    const pad = PADDING * scale
    expect(photo.top - frame.top).toBeGreaterThanOrEqual(pad)
    expect(frame.top + frame.height - photo.bottom).toBeGreaterThanOrEqual(pad)
    // As tall as the frame but for the gap, and a third as wide: the whole photo, unscaled in shape.
    expect(photo.bottom - photo.top).toBeGreaterThan(frame.height - 24 * scale)
    expect((photo.right - photo.left) / (photo.bottom - photo.top)).toBeCloseTo(1 / 3, 1)
    expect(red!.top).toBeLessThan(green!.top)
  })

  it('shows a wide cover whole inside the frame: its left and its right ends, at its own shape', async () => {
    const [{ frame, scale, extent }] = await tiles([thing(true)], await banded(900, 300))
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the left end of the photo is seen').not.toBeNull()
    expect(green, 'the right end of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    const pad = PADDING * scale
    expect(photo.left - frame.left).toBeGreaterThanOrEqual(pad)
    expect(frame.left + frame.width - photo.right).toBeGreaterThanOrEqual(pad)
    expect(photo.right - photo.left).toBeGreaterThan(frame.width - 24 * scale)
    expect((photo.bottom - photo.top) / (photo.right - photo.left)).toBeCloseTo(1 / 3, 1)
    expect(red!.left).toBeLessThan(green!.left)
  })

  // The chips on the frame (Misaka: "Wanted" and the asset ID were
  // translucent and read poorly over a white product photo) stand on a
  // near-black ground of their own, so the word on each reads at 4.5:1 or
  // better however white the photo under it is.
  it('keeps the chips on a white photo dark and their words legible', async () => {
    const extra = { status: 'wanted', quantity: 2, asset_label: '000-285' } as Partial<ThingSummary>
    const [tile] = await tiles([thing(true, extra)], await whiteBackdrop())
    const { at, scale, placed, extent } = tile
    expect(extent([WHITE]), 'the white photo is seen').not.toBeNull()
    const el = wrapper!.element.querySelector<HTMLElement>('.t-tile')!
    for (const [selector, word] of [
      ['.t-tile__badge', 'Wanted'],
      ['.t-tile__quantity', '×2'],
      ['.t-tile__asset', '000-285'],
    ] as const) {
      const holder = el.querySelector<HTMLElement>(selector)
      expect(holder?.textContent?.trim(), selector).toBe(word)
      const chip = placed(selector)!
      // On the photo, not the frame's dark edge round it.
      const photo = placed('.t-tile__photo')!
      expect(chip.left + 3, `${word} is over the photo`).toBeGreaterThan(photo.left)
      // The chip's ground, in its padding left of the word, half way down.
      const ground = at((chip.left + 4) * scale, (chip.top + chip.height / 2) * scale)
      expect(luminance(ground), `${word}'s ground is dark: ${ground}`).toBeLessThan(0.08)
      const ink = rgb(getComputedStyle(holder!.firstElementChild ?? holder!).color)
      expect(contrast(ink, ground), `${word}: ${ink} on ${ground}`).toBeGreaterThanOrEqual(4.5)
    }
  })

  it("shows a transparent cover on the frame's colour, as a tile without a photo", async () => {
    const [cut, bare] = await tiles([thing(true), thing(false)], await cutout())
    expect(cut.extent([MAGENTA]), 'the object is seen').not.toBeNull()
    const inset = bare.frameEdge()
    expect(close(inset, cut.surface(), 3), 'the frame is not the tile').toBe(false)
    // Between the frame's edge and the object, the photo is transparent: the frame shows.
    const { frame, at } = cut
    const off = frame.width * 0.15
    for (const [x, y] of [
      [frame.left + off, frame.top + off],
      [frame.left + frame.width - off, frame.top + frame.height - off],
      [frame.left + frame.width / 2, frame.top + off],
    ])
      expect(close(at(x, y), inset, 3), `the frame at ${Math.round(x)},${Math.round(y)}`).toBe(true)
  })
})
