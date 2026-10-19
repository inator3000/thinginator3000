// Beside the cover a tall or wide photo shows whole in a tile of the card's
// own size, like the cover (Misaka 17801: a tall portrait grew its tile).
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

/** The tiles beside the cover, once the card has its photos. */
async function sideTiles(shapes: Shape[]) {
  api.photos.mockResolvedValue({ items: shapes.map((shape, i) => photo(i, shape)), limit: 20 })
  wrapper = mount(ThingPhotos, {
    props: { thingId: THING, thingName: 'Rack' },
    attachTo: document.body,
  })
  await flushPromises()
  return [...document.body.querySelectorAll('.t-photos__strip > *')]
}

// The layout itself (tiles sharing the cover's height whatever the photos'
// shapes) needs a browser layout run; happy-dom does none, so the screenshots
// of PR #14 check it, not this spec.
describe('the Photos card', () => {
  it('shows the photos beside the cover whole, not cropped', async () => {
    const tiles = await sideTiles([ORDINARY, TALL, PANORAMA, ORDINARY])
    expect(tiles).toHaveLength(2)
    for (const tile of tiles) expect(tile.getAttribute('class')).toContain('t-thumb--whole')
  })
})
