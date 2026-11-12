// A Thing's tile in the Things card view shows its cover photo whole, never
// cropped (Misaka: "don't crop thumbnails"): a tall or a wide photo fits
// inside the square frame with all four of its edges seen, and a cut-out
// product photo (a transparent PNG) sits on the tile's own surface, with no
// box of another colour round it. Read off the pixels Chromium paints.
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

/** A cut-out: a magenta square in the middle of a transparent 400×400 PNG. */
async function cutout(): Promise<Blob> {
  const canvas = new OffscreenCanvas(400, 400)
  const ctx = canvas.getContext('2d')!
  ctx.fillStyle = css(MAGENTA)
  ctx.fillRect(150, 150, 100, 100)
  return canvas.convertToBlob({ type: 'image/png' })
}

const thing = (): ThingSummary =>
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
    cover: {
      id: '019f0000-0000-7000-8000-000000000200',
      thumbnail_url: '/api/things/019f0000-0000-7000-8000-000000000100/photos/p/thumbnail',
      width: 1,
      height: 1,
    },
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearImageCache()
})

/** The Things card view's tile, 200px wide in a card, its cover `photo`. */
async function tile(photo: Blob) {
  vi.spyOn(transport, 'request').mockResolvedValue(photo as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const Host = defineComponent(
    () => () =>
      h(Card, null, () =>
        h(CardContent, null, () =>
          h('div', { style: 'width: 200px' }, h(ThingTile, { thing: thing() })),
        ),
      ),
  )
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  const img = wrapper.element.querySelector<HTMLImageElement>('.t-tile__photo')
  expect(img, 'the cover is shown').not.toBeNull()
  await img!.decode()
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  return pixels(wrapper.element.querySelector('.t-tile') as HTMLElement)
}

/** The tile's painted pixels, and the frame the photo goes in, in them. */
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
  const art = el.querySelector('.t-tile__art')!.getBoundingClientRect()
  const scale = bitmap.width / box.width
  const frame = {
    left: (art.left - box.left) * scale,
    top: (art.top - box.top) * scale,
    width: art.width * scale,
    height: art.height * scale,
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
  return { at, frame, extent }
}

describe("a Thing's tile in the card view", () => {
  it('shows a tall cover whole: its top and its bottom inside the frame, at its own shape', async () => {
    const { frame, extent } = await tile(await banded(300, 900))
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the top of the photo is seen').not.toBeNull()
    expect(green, 'the bottom of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    // As tall as the frame and a third as wide: the whole photo, unscaled in shape.
    expect(photo.bottom - photo.top).toBeGreaterThan(frame.height - 4)
    expect((photo.right - photo.left) / (photo.bottom - photo.top)).toBeCloseTo(1 / 3, 1)
    expect(red!.top).toBeLessThan(green!.top)
  })

  it('shows a wide cover whole: its left and its right ends inside the frame, at its own shape', async () => {
    const { frame, extent } = await tile(await banded(900, 300))
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the left end of the photo is seen').not.toBeNull()
    expect(green, 'the right end of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    expect(photo.right - photo.left).toBeGreaterThan(frame.width - 4)
    expect((photo.bottom - photo.top) / (photo.right - photo.left)).toBeCloseTo(1 / 3, 1)
    expect(red!.left).toBeLessThan(green!.left)
  })

  it("shows a transparent cover on the tile's own surface, with no box round it", async () => {
    const { at, frame, extent } = await tile(await cutout())
    expect(extent([MAGENTA]), 'the object is seen').not.toBeNull()
    // The tile's surface, in its padding beside the frame.
    const surface = at(frame.left / 2, frame.top + frame.height / 2)
    // Between the frame's edge and the object, the photo is transparent.
    const inset = frame.width * 0.15
    for (const [x, y] of [
      [frame.left + inset, frame.top + inset],
      [frame.left + frame.width - inset, frame.top + frame.height - inset],
      [frame.left + frame.width / 2, frame.top + inset],
    ])
      expect(at(x, y), `the surface at ${Math.round(x)},${Math.round(y)}`).toEqual(surface)
  })
})
