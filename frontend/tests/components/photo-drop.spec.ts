// A slight drag of a photo inside the page is not an upload: Chrome puts the
// dragged image in the drag as a file, and the Photos card took it for a new
// photo — a duplicate (Misaka 17830). Files dragged in from outside still upload.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const THING = '019f0000-0000-7000-8000-0000000000c1'

const api = vi.hoisted(() => ({
  photos: vi.fn(),
  uploadPhoto: vi.fn(),
}))
const transport = vi.hoisted(() => ({
  request: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport, api: { ...real.api, ...api } }
})

import DocumentModal from '../../src/components/DocumentModal.vue'
import ThingPhotos from '../../src/components/ThingPhotos.vue'
import { clearImageCache } from '../../src/lib/files'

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
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

function photo(index: number) {
  const id = `019f0000-0000-7000-8000-0000000001${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: THING,
    name: `IMG_${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 1000,
    width: 1600,
    height: 1200,
    is_cover: index === 0,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

/** A drag event carrying ``files`` the way the browser hands them over. */
function drag(type: string, target: Element, files: File[]) {
  const event = new Event(type, { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'dataTransfer', {
    value: { types: ['Files'], files, dropEffect: 'none' },
  })
  target.dispatchEvent(event)
  return event
}

const image = () => new File(['jpeg bytes'], 'image.jpg', { type: 'image/jpeg' })

async function photosCard() {
  api.photos.mockResolvedValue({ items: [0, 1, 2].map(photo), limit: 20 })
  api.uploadPhoto.mockImplementation(async () => photo(3))
  wrapper = mount(ThingPhotos, {
    props: { thingId: THING, thingName: 'Server Shelf' },
    attachTo: document.body,
  })
  await flushPromises()
  const card = document.body.querySelector('.t-photos-card')!
  // The cover: the first photo of the row.
  const hero = document.body.querySelector('.t-photos-card button img')!
  return { card, hero }
}

describe('the Photos card', () => {
  it('ignores its own main photo dragged a few pixels and dropped on it', async () => {
    const { card, hero } = await photosCard()
    const file = image()
    drag('dragstart', hero, [file])
    const over = drag('dragover', card, [file])
    await flushPromises()
    expect(over.defaultPrevented).toBe(false)
    expect(card.classList).not.toContain('t-photos-card--drop')
    drag('drop', card, [file])
    drag('dragend', hero, [file])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
  })

  it('uploads a photo dragged in from outside the page', async () => {
    const { card, hero } = await photosCard()
    // An earlier in-page drag has ended; this one starts outside.
    drag('dragstart', hero, [])
    drag('dragend', hero, [])
    const file = image()
    const over = drag('dragover', card, [file])
    await flushPromises()
    expect(over.defaultPrevented).toBe(true)
    expect(card.classList).toContain('t-photos-card--drop')
    drag('drop', card, [file])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(THING, file)
  })

  it('names its photos by the Thing and their place, not by file name', async () => {
    const { card, hero } = await photosCard()
    expect(hero.closest('button')?.getAttribute('aria-label')).toBe('Open Server Shelf, photo 1')
    expect(card.textContent).not.toContain('IMG_0.jpg')
  })
})

describe('the Add document dialog', () => {
  async function dialog() {
    wrapper = mount(DocumentModal, {
      props: { thingId: THING, show: true },
      attachTo: document.body,
    })
    await flushPromises()
    return document.body.querySelector('.ak-file-dropzone')!
  }

  it('takes no file from a drag that started in the page', async () => {
    const zone = await dialog()
    const file = image()
    drag('dragstart', document.body, [file])
    drag('drop', zone, [file])
    drag('dragend', document.body, [file])
    await flushPromises()
    expect(document.body.textContent).not.toContain('image.jpg')
  })

  it('takes a file dragged in from outside', async () => {
    const zone = await dialog()
    drag('drop', zone, [image()])
    await flushPromises()
    expect(document.body.textContent).toContain('image.jpg')
  })
})
