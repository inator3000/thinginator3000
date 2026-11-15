// The Photos card is a card like the page's others, its title and its add
// button in the header, and one framed square that scrolls through every
// photo, the cover first, with a counter over it and a tap on a photo opening
// it (Misaka 18149, 18160, 21354).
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

import ThingPhotos from '../../src/components/ThingPhotos.vue'
import { clearImageCache } from '../../src/lib/files'
import { defineComponent, h } from 'vue'
import { provideCanEdit } from '../../src/lib/editMode'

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
    width: 1200,
    height: 1200,
    is_cover: index === 0,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

async function card(count: number, canEdit = true) {
  api.photos.mockResolvedValue({
    items: Array.from({ length: count }, (_, i) => photo(i)),
    limit: 20,
  })
  // The page says whether the user may edit; a viewer's page says no.
  const Page = defineComponent({
    setup() {
      provideCanEdit(canEdit)
      return () => h(ThingPhotos, { thingId: THING, thingName: 'EVA-00' })
    },
  })
  wrapper = mount(Page, { attachTo: document.body })
  await flushPromises()
  const buttons = [...document.body.querySelectorAll<HTMLButtonElement>('.t-photos-card button')]
  return {
    photos: buttons.filter((b) => b.getAttribute('aria-label')?.startsWith('Open ')),
    button: (name: string) => buttons.find((b) => b.getAttribute('aria-label') === name),
  }
}

describe('the Photos card', () => {
  it('scrolls through every photo, the cover first, in the API order', async () => {
    const { photos } = await card(8)
    expect(photos.map((b) => b.getAttribute('aria-label'))).toEqual(
      Array.from({ length: 8 }, (_, i) => `Open EVA-00, photo ${i + 1}`),
    )
    expect(document.body.textContent).not.toMatch(/\+\d/)
  })

  it("loads every thumbnail through the API's transport, which carries the credentials", async () => {
    // An <img src> cannot send them: a tile asking for the URL as it is would stay blank.
    const { photos } = await card(2)
    expect(transport.request).toHaveBeenCalledTimes(2)
    for (const index of [0, 1]) {
      expect(transport.request).toHaveBeenCalledWith(
        `/things/${THING}/photos/${photo(index).id}/thumbnail`,
        expect.objectContaining({ responseType: 'blob' }),
      )
    }
    const sources = photos.map((b) => b.querySelector('img')?.getAttribute('src'))
    expect(sources).toHaveLength(2)
    for (const src of sources) expect(src).toMatch(/^blob:photo-\d+$/)
    expect(new Set(sources).size).toBe(2)
  })

  it('is titled Photos like the other cards, with nothing else in its header', async () => {
    await card(3)
    const header = document.body.querySelector('.t-photos-card .ik-card__header')
    expect(header?.textContent?.trim()).toBe('Photos')
  })

  it("opens the file picker from the header's add button", async () => {
    const { button } = await card(3)
    const opened: HTMLInputElement[] = []
    vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(function (
      this: HTMLInputElement,
    ) {
      opened.push(this)
    })
    button('Add photos')!.click()
    expect(opened).toHaveLength(1)
    expect(opened[0].type).toBe('file')
    expect(opened[0].multiple).toBe(true)
    expect(opened[0].hasAttribute('capture')).toBe(false)
  })

  it('opens the photo tapped in the viewer, with its cover and delete actions', async () => {
    vi.spyOn(HTMLImageElement.prototype, 'decode').mockResolvedValue(undefined)
    const { photos } = await card(5)
    photos[3].click()
    await flushPromises()
    // The kit's viewer is a native <dialog>, shown modal over the page.
    const dialog = document.body.querySelector<HTMLDialogElement>('dialog.ik-photo-viewer')!
    expect(dialog.open).toBe(true)
    expect(dialog.textContent).toContain('IMG_3.jpg')
    expect(dialog.querySelector('[aria-label="Set as cover"]')).toBeTruthy()
    expect(dialog.querySelector('[aria-label="Delete"]')).toBeTruthy()
  })

  it('opens a photo for a viewer with Download only: no cover to set, nothing to delete', async () => {
    vi.spyOn(HTMLImageElement.prototype, 'decode').mockResolvedValue(undefined)
    const { photos } = await card(3, false)
    photos[1].click()
    await flushPromises()
    const dialog = document.body.querySelector<HTMLDialogElement>('dialog.ik-photo-viewer')!
    expect(dialog.open).toBe(true)
    expect(dialog.querySelector('[aria-label="Set as cover"]')).toBeNull()
    expect(dialog.querySelector('[aria-label="Delete"]')).toBeNull()
    expect(dialog.querySelector('[aria-label="Download"]')).toBeTruthy()
  })

  it('counts the photos and follows the scroll', async () => {
    await card(5)
    const count = () =>
      document.body
        .querySelector('.t-photos-card')
        ?.textContent?.match(/\d+\s*\/\s*\d+/)?.[0]
        .replace(/\s+/g, ' ')
    expect(count()).toBe('1 / 5')
    const scroller = document.body.querySelector<HTMLElement>('.t-strip__scroller')!
    Object.defineProperty(scroller, 'clientWidth', { configurable: true, value: 340 })
    Object.defineProperty(scroller, 'scrollWidth', { configurable: true, value: 5 * 340 })
    scroller.scrollLeft = 2 * 340
    scroller.dispatchEvent(new Event('scroll'))
    await flushPromises()
    expect(count()).toBe('3 / 5')
  })

  it('shows one photo alone, without a counter', async () => {
    const { photos, button } = await card(1)
    expect(photos).toHaveLength(1)
    expect(button('Add photos')).toBeTruthy()
    expect(document.body.querySelector('.t-photos-card')?.textContent).not.toMatch(/\d\s*\/\s*\d/)
  })

  it('with no photo is its header and one row that adds the first', async () => {
    await card(0)
    const empty = document.body.querySelector<HTMLButtonElement>('.t-photos-card .ik-card__empty')
    expect(empty?.textContent?.trim()).toBe('No photos yet · add one')
    expect(document.body.querySelector('.t-photos-card .t-strip')).toBeNull()
    const opened: HTMLInputElement[] = []
    vi.spyOn(HTMLInputElement.prototype, 'click').mockImplementation(function (
      this: HTMLInputElement,
    ) {
      opened.push(this)
    })
    empty!.click()
    expect(opened).toHaveLength(1)
    expect(opened[0].hasAttribute('capture')).toBe(false)
  })
})
