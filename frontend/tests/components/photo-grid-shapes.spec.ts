// The Photos card keeps one layout whatever the photos' shapes: a tall
// portrait beside the cover once grew its tile to the photo's own height and
// left an empty band under the cover (Misaka 17801).
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const THING = '019f0000-0000-7000-8000-0000000000c1'

const api = vi.hoisted(() => ({
  photos: vi.fn(),
  fileBlob: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingPhotos from '../../src/components/ThingPhotos.vue'
import { clearImageCache } from '../../src/lib/files'

type Shape = [width: number, height: number]
const ORDINARY: Shape = [1600, 1200]
const TALL: Shape = [900, 2100]
const PANORAMA: Shape = [2400, 600]

let wrapper: ReturnType<typeof mount> | undefined
let created = 0

beforeEach(() => {
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:photo-${created++}`)
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearImageCache()
  document.body.innerHTML = ''
})

function photo(index: number, [width, height]: Shape) {
  const id = `019f0000-0000-7000-8000-0000000001${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: THING,
    name: `photo-${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 1000,
    width,
    height,
    is_cover: index === 0,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail-${width}x${height}`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

/** The boxes the card lays out, after every image has loaded at its own size. */
async function boxes(shapes: Shape[]) {
  wrapper?.unmount()
  api.photos.mockResolvedValue({ items: shapes.map((shape, i) => photo(i, shape)), limit: 20 })
  wrapper = mount(ThingPhotos, {
    props: { thingId: THING, thingName: 'Rack' },
    attachTo: document.body,
  })
  await flushPromises()
  const images = [...document.body.querySelectorAll<HTMLImageElement>('.t-photos img')]
  expect(images).toHaveLength(Math.min(shapes.length, 3))
  for (const [i, image] of images.entries()) {
    const [width, height] = shapes[i]!
    Object.defineProperty(image, 'naturalWidth', { value: width, configurable: true })
    Object.defineProperty(image, 'naturalHeight', { value: height, configurable: true })
    image.dispatchEvent(new Event('load'))
  }
  await flushPromises()
  const box = (element: Element) => ({
    class: element.getAttribute('class'),
    style: element.getAttribute('style'),
  })
  return {
    grid: box(document.body.querySelector('.t-photos')!),
    hero: box(document.body.querySelector('.t-photos__hero')!),
    tiles: [...document.body.querySelectorAll('.t-photos__strip > *')].map(box),
  }
}

describe('the Photos card', () => {
  it('lays out a tall portrait beside the cover in the same tile as an ordinary photo', async () => {
    const ordinary = await boxes([ORDINARY, ORDINARY, ORDINARY])
    expect(ordinary.tiles).toHaveLength(2)
    for (const shapes of [
      [ORDINARY, PANORAMA, TALL],
      [ORDINARY, TALL, PANORAMA],
      [TALL, PANORAMA, TALL],
    ] as Shape[][]) {
      expect(await boxes(shapes)).toEqual(ordinary)
    }
  })

  it('shows the photos beside the cover whole, not cropped', async () => {
    const { tiles } = await boxes([ORDINARY, TALL, PANORAMA, ORDINARY])
    for (const tile of tiles) expect(tile.class).toContain('t-thumb--whole')
  })

  it('lays out a pair the same whatever the second photo is', async () => {
    const ordinary = await boxes([ORDINARY, ORDINARY])
    expect(await boxes([PANORAMA, TALL])).toEqual(ordinary)
  })
})
