// A Thing's row (Things → Rows, and every list that starts a row with a
// Thing) shows its cover photo whole in a small square frame, as the card
// view's tile does, never cropped into a round avatar: the frame is the
// darker inset colour, the photo sits a little way in from its edge (a
// square photo fills it edge to edge), and a cut-out (a transparent PNG)
// sits on the frame's colour. A Thing without a
// photo, or with one the browser cannot show, starts its row with the kit's
// avatar at the frame's full size and no frame round it, so the rows line up,
// and the row is as tall as it was with the kit's 36px avatar. Read off the
// pixels Chromium paints.
import '@inator/ui-kit/style/core.css'
import { Card, CardRows, EntityAvatar, Row } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import { transport } from '../../src/api/client'
import ThingRow from '../../src/components/ThingRow.vue'
import ThingThumb from '../../src/components/ThingThumb.vue'
import { clearImageCache } from '../../src/lib/files'

type Rgb = [number, number, number]
const RED: Rgb = [230, 20, 30]
const GREEN: Rgb = [20, 200, 60]
const BLUE: Rgb = [30, 60, 220]
const MAGENTA: Rgb = [220, 20, 200]
const WHITE: Rgb = [255, 255, 255]

/** The kit's avatar a row started with: the box the frame keeps. */
const SIZE = 36
/** The gap, in CSS pixels, at least, between a photo and the frame's edge. */
const PADDING = 2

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

const thing = (photo: boolean): ThingSummary =>
  ({
    id: '019f0000-0000-7000-8000-000000000100',
    parent_id: null,
    name: 'Kettle',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'Bosch',
    model: null,
    tags: [],
    path: [],
    classes: [],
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
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearImageCache()
})

/** Rows of `things` in a card, 480px wide, every cover `photo`; after them a
 * row started by the kit's 36px avatar, as rows were. */
async function rows(things: ThingSummary[], photo?: Blob) {
  if (photo) vi.spyOn(transport, 'request').mockResolvedValue(photo as never)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const Host = defineComponent(
    () => () =>
      h('div', { style: 'width: 480px' }, [
        h(Card, null, () =>
          h(CardRows, null, () => [
            ...things.map((t) => h(ThingRow, { thing: t })),
            h(
              Row,
              { class: 'reference-row' },
              {
                leading: () => h(EntityAvatar, { name: 'Kettle', shape: 'rounded', size: SIZE }),
                default: () => [
                  h('span', { class: 't-line t-strong' }, 'Kettle'),
                  h('span', { class: 't-meta' }, h('span', { class: 't-line' }, 'Bosch')),
                ],
              },
            ),
          ]),
        ),
      ]),
  )
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  // A cover that is not a picture never decodes: the row is measured as it falls back.
  for (const img of wrapper.element.querySelectorAll<HTMLImageElement>('.ik-row__leading img'))
    await img.decode().catch(() => undefined)
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
  const reference = wrapper.element.querySelector<HTMLElement>('.reference-row')!
  const els = [...wrapper.element.querySelectorAll<HTMLElement>('.t-thing-row')]
  expect(els).toHaveLength(things.length)
  return {
    referenceHeight: reference.getBoundingClientRect().height,
    reference: await pixels(reference),
    rows: await Promise.all(els.map(pixels)),
  }
}

/** The pixels Chromium paints for `el`, in device pixels. */
async function capture(el: HTMLElement) {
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
  return { at, width: bitmap.width, height: bitmap.height }
}

/** A row's painted pixels, and the frame its photo goes in, in them. */
async function pixels(el: HTMLElement) {
  const { at, width } = await capture(el)
  const box = el.getBoundingClientRect()
  // What starts the row: the frame, or before it the round avatar.
  const thumb = el.querySelector<HTMLElement>('.ik-row__leading > *')!
  const scale = width / box.width
  const r = thumb.getBoundingClientRect()
  const rel = { left: r.left - box.left, top: r.top - box.top, width: r.width, height: r.height }
  const frame = {
    left: rel.left * scale,
    top: rel.top * scale,
    width: rel.width * scale,
    height: rel.height * scale,
  }
  /** The box the colours in `of` cover inside the frame, or null. */
  const extent = (of: Rgb[]) => {
    let found: { left: number; top: number; right: number; bottom: number } | null = null
    for (let y = Math.ceil(frame.top); y < frame.top + frame.height - 1; y++)
      for (let x = Math.ceil(frame.left); x < frame.left + frame.width - 1; x++) {
        if (!of.some((c) => close(at(x, y), c))) continue
        found = found
          ? {
              left: Math.min(found.left, x),
              top: Math.min(found.top, y),
              right: Math.max(found.right, x + 1),
              bottom: Math.max(found.bottom, y + 1),
            }
          : { left: x, top: y, right: x + 1, bottom: y + 1 }
      }
    return found
  }
  /** The frame's colour, a pixel in from its left edge, half way down. */
  const frameEdge = () => at(frame.left + 1 * scale, frame.top + frame.height / 2)
  /** The fill a few pixels in from the left edge, half way down: clear of
   * the outline and of the letters. */
  const fill = () => at(frame.left + 4 * scale, frame.top + frame.height / 2)
  /** The row's own surface, beside the frame on its right. */
  const surface = () => at(frame.left + frame.width + 4 * scale, frame.top + 2 * scale)
  return {
    at,
    rel,
    frame,
    scale,
    extent,
    frameEdge,
    fill,
    surface,
    height: box.height,
    text: thumb.textContent?.trim(),
    style: getComputedStyle(thumb),
  }
}

describe("a Thing's row", () => {
  it('shows a photo in the frame, and without one the kit avatar in the same box and row height', async () => {
    const {
      referenceHeight,
      reference,
      rows: found,
    } = await rows([thing(true), thing(false)], await whiteBackdrop(400, 300))
    const [photo, bare] = found
    expect(photo.rel).toEqual(bare.rel)
    expect([photo.rel.width, photo.rel.height]).toEqual([SIZE, SIZE])
    expect(photo.style.borderRadius).not.toBe('50%')
    expect(close(photo.frameEdge(), photo.surface(), 3), 'the frame stands off the row').toBe(false)
    // No photo: the avatar is the whole box, painted as the kit's own 36px
    // one, with none of the darker frame round it.
    for (const at of ['frameEdge', 'fill'] as const) {
      expect(close(bare[at](), reference[at](), 3), `the avatar's ${at}`).toBe(true)
      expect(close(bare[at](), photo.frameEdge(), 3), `no frame at the ${at}`).toBe(false)
    }
    expect(bare.text).toBe('KE')
    expect(photo.height).toBe(bare.height)
    expect(photo.height, 'as tall as a row with the 36px avatar').toBe(referenceHeight)
  })

  it("keeps a white product photo that is not square off the frame's edge, square corners and all", async () => {
    const { rows: found } = await rows([thing(true)], await whiteBackdrop(400, 300))
    const { frame, scale, extent } = found[0]
    const white = extent([WHITE])!
    expect(white, 'the photo is seen').not.toBeNull()
    const pad = PADDING * scale
    expect(white.left - frame.left).toBeGreaterThanOrEqual(pad)
    expect(white.top - frame.top).toBeGreaterThanOrEqual(pad)
    expect(frame.left + frame.width - white.right).toBeGreaterThanOrEqual(pad)
    expect(frame.top + frame.height - white.bottom).toBeGreaterThanOrEqual(pad)
    // Fills the frame but for that gap: shown whole, not shrunk away.
    expect(white.right - white.left).toBeGreaterThan(frame.width - 10 * scale)
    // The photo's corners are there: a round avatar would have cut them off.
    const corner = found[0].at(white.left + 2 * scale, white.top + 2 * scale)
    expect(close(corner, WHITE), 'the top left corner of the photo').toBe(true)
  })

  it('fills the frame edge to edge with a square photo', async () => {
    const { rows: found } = await rows([thing(true)], await whiteBackdrop())
    const { frame, scale, extent } = found[0]
    const white = extent([WHITE])!
    expect(white, 'the photo is seen').not.toBeNull()
    expect(white.left - frame.left).toBeLessThanOrEqual(1.5 * scale)
    expect(white.top - frame.top).toBeLessThanOrEqual(1.5 * scale)
    expect(frame.left + frame.width - white.right).toBeLessThanOrEqual(1.5 * scale)
    expect(frame.top + frame.height - white.bottom).toBeLessThanOrEqual(1.5 * scale)
  })

  it('shows a tall cover whole inside the frame: its top and its bottom, at its own shape', async () => {
    const { rows: found } = await rows([thing(true)], await banded(300, 900))
    const { frame, scale, extent } = found[0]
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the top of the photo is seen').not.toBeNull()
    expect(green, 'the bottom of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    const pad = PADDING * scale
    expect(photo.top - frame.top).toBeGreaterThanOrEqual(pad)
    expect(frame.top + frame.height - photo.bottom).toBeGreaterThanOrEqual(pad)
    expect(photo.bottom - photo.top).toBeGreaterThan(frame.height - 10 * scale)
    expect((photo.right - photo.left) / (photo.bottom - photo.top)).toBeCloseTo(1 / 3, 1)
    expect(red!.top).toBeLessThan(green!.top)
  })

  it('shows a wide cover whole inside the frame: its left and its right ends, at its own shape', async () => {
    const { rows: found } = await rows([thing(true)], await banded(900, 300))
    const { frame, scale, extent } = found[0]
    const red = extent([RED])
    const green = extent([GREEN])
    expect(red, 'the left end of the photo is seen').not.toBeNull()
    expect(green, 'the right end of the photo is seen').not.toBeNull()
    const photo = extent([RED, BLUE, GREEN])!
    const pad = PADDING * scale
    expect(photo.left - frame.left).toBeGreaterThanOrEqual(pad)
    expect(frame.left + frame.width - photo.right).toBeGreaterThanOrEqual(pad)
    expect(photo.right - photo.left).toBeGreaterThan(frame.width - 10 * scale)
    expect((photo.bottom - photo.top) / (photo.right - photo.left)).toBeCloseTo(1 / 3, 1)
    expect(red!.left).toBeLessThan(green!.left)
  })

  it('shows the avatar, as a Thing without a photo, when the browser cannot show the cover', async () => {
    await rows([thing(true), thing(false)], new Blob(['not a picture'], { type: 'image/png' }))
    // The broken photo's error comes after it was asked for.
    await new Promise((resolve) => setTimeout(resolve, 200))
    const els = [...document.querySelectorAll<HTMLElement>('.t-thing-row')]
    expect(els[0].querySelector('img'), 'no broken image is left').toBeNull()
    const [broken, bare] = await Promise.all(els.map(pixels))
    expect(broken.text).toBe('KE')
    expect(broken.rel).toEqual(bare.rel)
    for (const at of ['frameEdge', 'fill'] as const)
      expect(close(broken[at](), bare[at](), 3), `the avatar's ${at}`).toBe(true)
  })

  it("shows a transparent cover on the frame's colour", async () => {
    const { rows: found } = await rows([thing(true)], await cutout())
    const [cut] = found
    expect(cut.extent([MAGENTA]), 'the object is seen').not.toBeNull()
    const inset = cut.frameEdge()
    expect(close(inset, cut.surface(), 3), 'the frame is not the row').toBe(false)
    // Between the frame's edge and the object the photo is transparent: the frame shows.
    const { frame, at } = cut
    const off = frame.width * 0.2
    for (const [x, y] of [
      [frame.left + off, frame.top + off],
      [frame.left + frame.width - off, frame.top + frame.height - off],
      [frame.left + frame.width / 2, frame.top + off],
    ])
      expect(close(at(x, y), inset, 3), `the frame at ${Math.round(x)},${Math.round(y)}`).toBe(true)
  })
})

describe("a Thing's thumbnail without a photo", () => {
  // The rows' 36px and the class editor's 28px, and a larger one: where the
  // avatar's corners are tighter than the frame's 8px (28) and where they are
  // rounder, by a sliver (36) and by more than a pixel (48).
  it.each([36, 28, 48])(
    "paints its corners as the kit's own %ipx avatar: no frame round them, no outline cut",
    async (size) => {
      const Host = defineComponent(
        () => () =>
          h(Card, null, () =>
            h('div', { style: 'display: flex; gap: 12px; padding: 12px' }, [
              h('span', { class: 'probe' }, h(ThingThumb, { name: 'Kettle', size })),
              h(
                'span',
                { class: 'probe' },
                h(EntityAvatar, { name: 'Kettle', shape: 'rounded', size }),
              ),
            ]),
          ),
      )
      wrapper = mount(Host, { attachTo: document.body })
      await flushPromises()
      // A little of the card round each, so a frame wider than the avatar shows.
      for (const el of wrapper.element.querySelectorAll<HTMLElement>('.probe'))
        el.style.cssText = 'display: inline-grid; padding: 2px'
      const [thumb, kit] = await Promise.all(
        [...wrapper.element.querySelectorAll<HTMLElement>('.probe')].map(capture),
      )
      expect([thumb.width, thumb.height]).toEqual([kit.width, kit.height])
      // The four corner squares, a third of the box each: clear of the letters.
      const n = Math.round(kit.width / 3)
      for (const [x0, y0] of [
        [0, 0],
        [kit.width - n, 0],
        [0, kit.height - n],
        [kit.width - n, kit.height - n],
      ])
        for (let y = y0; y < y0 + n; y++)
          for (let x = x0; x < x0 + n; x++)
            expect(close(thumb.at(x, y), kit.at(x, y), 3), `at ${x},${y}`).toBe(true)
    },
  )
})
