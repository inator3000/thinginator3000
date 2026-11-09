// A Thing's photos open in the kit's full-screen viewer (Misaka 18703,
// «Да, давай» 18720). What stays the app's: Set as cover and Delete call the
// photos API for the photo on screen, Delete only once the centred
// confirmation says so, and Download saves that photo's original.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const THING = '019f0000-0000-7000-8000-0000000000c1'

const api = vi.hoisted(() => ({
  photos: vi.fn(),
  uploadPhoto: vi.fn(),
  setCover: vi.fn(),
  deletePhoto: vi.fn(async () => ({ ok: true })),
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

let wrapper: ReturnType<typeof mount> | undefined
let created = 0

beforeEach(() => {
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:photo-${created++}`)
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  vi.spyOn(HTMLImageElement.prototype, 'decode').mockResolvedValue(undefined)
})

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  await flushPromises()
  clearImageCache()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

function photo(index: number, cover = index === 0) {
  const id = `019f0000-0000-7000-8000-0000000001${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: THING,
    name: `IMG_${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 1000,
    width: 1200,
    height: 900,
    is_cover: cover,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}
const three = () => [photo(0), photo(1), photo(2)]

async function openPhoto(index: number) {
  api.photos.mockResolvedValue({ items: three(), limit: 20 })
  wrapper = mount(ThingPhotos, {
    props: { thingId: THING, thingName: 'EVA-00' },
    attachTo: document.body,
  })
  await flushPromises()
  document.body
    .querySelectorAll<HTMLButtonElement>('.t-photos-card button[aria-label^="Open "]')
    [index].click()
  await flushPromises()
  return viewerDialog()
}

// The kit's viewer is a native <dialog>, in the DOM whether open or not.
const viewerDialog = () => document.body.querySelector<HTMLDialogElement>('dialog.ik-photo-viewer')!
// The dialogs' leave transition (220 ms): a closed dialog is gone from the top
// layer only then, and a confirmation on its way out takes no new question.
const settled = () => new Promise((resolve) => setTimeout(resolve, 300))
async function viewerOpen() {
  await settled()
  return viewerDialog().open
}
const action = (viewer: HTMLElement, label: string) =>
  viewer.querySelector<HTMLButtonElement>(`[aria-label="${label}"]`)
// The newest one: a cancelled confirmation may still be leaving.
const confirmation = () =>
  [...document.body.querySelectorAll<HTMLElement>('dialog.ik-confirm')].at(-1) ?? null
function press(box: HTMLElement | null, label: string) {
  const target = [...(box?.querySelectorAll('button') ?? [])].find(
    (node) => node.textContent?.trim() === label,
  )
  expect(target, label).toBeTruthy()
  target!.click()
}

describe("a Thing's photo viewer", () => {
  it('shows the photo tapped full screen with its file name, size and weight', async () => {
    const viewer = await openPhoto(1)
    expect(viewer.open).toBe(true)
    expect(viewer.getAttribute('aria-label')).toBe('Photos of EVA-00')
    expect(viewer.textContent).toContain('IMG_1.jpg')
    expect(viewer.textContent).toContain('1200×900 · 1,000 B')
    expect(viewer.textContent).toMatch(/2\s*\/\s*3/)
  })

  it('makes the photo on screen the cover and stays on it', async () => {
    api.setCover.mockResolvedValue({ items: [photo(1, true), photo(0, false), photo(2)] })
    const viewer = await openPhoto(1)
    action(viewer, 'Set as cover')!.click()
    await flushPromises()
    expect(api.setCover).toHaveBeenCalledExactlyOnceWith(THING, photo(1).id)
    expect(viewer.textContent).toContain('IMG_1.jpg')
    expect(viewer.textContent).toContain('Cover')
    expect(action(viewer, 'Set as cover')).toBeNull()
  })

  it('offers no Set as cover on the cover', async () => {
    const viewer = await openPhoto(0)
    expect(action(viewer, 'Set as cover')).toBeNull()
    expect(action(viewer, 'Delete')).toBeTruthy()
  })

  it('deletes only once the centred confirmation is accepted, then closes', async () => {
    const viewer = await openPhoto(2)
    action(viewer, 'Delete')!.click()
    await flushPromises()
    expect(confirmation()?.textContent).toContain('Delete this photo?')
    press(confirmation(), 'Cancel')
    await flushPromises()
    expect(api.deletePhoto).not.toHaveBeenCalled()

    await settled()
    api.photos.mockResolvedValue({ items: [photo(0), photo(1)], limit: 20 })
    action(viewer, 'Delete')!.click()
    await flushPromises()
    // Asked again, the question takes its answer once it is fully in.
    await settled()
    press(confirmation(), 'Delete')
    await flushPromises()
    expect(api.deletePhoto).toHaveBeenCalledExactlyOnceWith(THING, photo(2).id)
    expect(await viewerOpen()).toBe(false)
    expect(
      document.body.querySelectorAll('.t-photos-card button[aria-label^="Open "]'),
    ).toHaveLength(2)
  })

  it('closes on Escape, as any dialog, and leaves the photos as they are', async () => {
    const viewer = await openPhoto(1)
    // happy-dom raises no `cancel` on Escape itself: the event as the browser sends it.
    viewer.dispatchEvent(new Event('cancel', { cancelable: true }))
    await flushPromises()
    expect(await viewerOpen()).toBe(false)
    expect(api.deletePhoto).not.toHaveBeenCalled()
    expect(api.setCover).not.toHaveBeenCalled()
    expect(
      document.body.querySelectorAll('.t-photos-card button[aria-label^="Open "]'),
    ).toHaveLength(3)
  })

  it('drops a deleted photo and says so on the card when the reload fails', async () => {
    const viewer = await openPhoto(1)
    api.photos.mockRejectedValue(new Error('offline'))
    action(viewer, 'Delete')!.click()
    await flushPromises()
    press(confirmation(), 'Delete')
    await flushPromises()
    expect(api.deletePhoto).toHaveBeenCalledExactlyOnceWith(THING, photo(1).id)
    expect(await viewerOpen()).toBe(false)
    const card = document.body.querySelector('.t-photos-card')!
    expect(
      [...card.querySelectorAll('button[aria-label^="Open "]')].map((b) =>
        b.getAttribute('aria-label'),
      ),
    ).toEqual(['Open EVA-00, photo 1', 'Open EVA-00, photo 2'])
    expect(card.querySelector('[role="alert"]')?.textContent).toMatch(
      /could not be reloaded|offline/,
    )
  })

  it('drops the reload notice once a later reload works', async () => {
    let viewer = await openPhoto(1)
    api.photos.mockRejectedValueOnce(new Error('offline'))
    action(viewer, 'Delete')!.click()
    await flushPromises()
    press(confirmation(), 'Delete')
    await flushPromises()
    const card = document.body.querySelector('.t-photos-card')!
    expect(card.textContent).toMatch(/could not be reloaded|offline/)

    await settled()
    api.photos.mockResolvedValue({ items: [photo(0)], limit: 20 })
    card.querySelectorAll<HTMLButtonElement>('button[aria-label^="Open "]')[1].click()
    await flushPromises()
    viewer = viewerDialog()
    action(viewer, 'Delete')!.click()
    await flushPromises()
    press(confirmation(), 'Delete')
    await flushPromises()
    expect(card.querySelectorAll('button[aria-label^="Open "]')).toHaveLength(1)
    expect(card.textContent).not.toMatch(/could not be reloaded|offline/)
  })

  it('drops the reload notice once a cover change brings the photos', async () => {
    const viewer = await openPhoto(1)
    api.photos.mockRejectedValueOnce(new Error('offline'))
    action(viewer, 'Delete')!.click()
    await flushPromises()
    press(confirmation(), 'Delete')
    await flushPromises()
    const card = document.body.querySelector('.t-photos-card')!
    expect(card.textContent).toMatch(/could not be reloaded|offline/)

    api.setCover.mockResolvedValue({ items: [photo(2, true), photo(0, false)] })
    card.querySelectorAll<HTMLButtonElement>('button[aria-label^="Open "]')[1].click()
    await flushPromises()
    const again = viewerDialog()
    action(again, 'Set as cover')!.click()
    await flushPromises()
    expect(api.setCover).toHaveBeenCalledExactlyOnceWith(THING, photo(2).id)
    expect(card.textContent).not.toMatch(/could not be reloaded|offline/)
  })

  it('keeps the viewer open with the error when the delete fails, and Delete can be tried again', async () => {
    api.deletePhoto.mockRejectedValueOnce(new Error('offline'))
    const viewer = await openPhoto(1)
    action(viewer, 'Delete')!.click()
    await flushPromises()
    press(confirmation(), 'Delete')
    await flushPromises()
    expect(await viewerOpen()).toBe(true)
    expect(viewer.textContent).toMatch(/could not be deleted|offline/)
    expect(
      document.body.querySelectorAll('.t-photos-card button[aria-label^="Open "]'),
    ).toHaveLength(3)

    await settled()
    api.photos.mockResolvedValue({ items: [photo(0), photo(2)], limit: 20 })
    action(viewer, 'Delete')!.click()
    await flushPromises()
    await settled()
    press(confirmation(), 'Delete')
    await flushPromises()
    expect(api.deletePhoto).toHaveBeenCalledTimes(2)
    expect(await viewerOpen()).toBe(false)
  })

  it("downloads the photo's original under its file name", async () => {
    const saved: string[] = []
    vi.spyOn(HTMLAnchorElement.prototype, 'click').mockImplementation(function (
      this: HTMLAnchorElement,
    ) {
      saved.push(this.download)
    })
    const viewer = await openPhoto(1)
    transport.request.mockClear()
    action(viewer, 'Download')!.click()
    await flushPromises()
    expect(transport.request).toHaveBeenCalledWith(
      `/things/${THING}/photos/${photo(1).id}/original`,
      expect.objectContaining({ responseType: 'blob' }),
    )
    expect(saved).toEqual(['IMG_1.jpg'])
  })
})
