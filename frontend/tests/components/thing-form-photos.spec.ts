// The Edit form shows the Thing's photos, cover first, as its page does: a tap
// opens one in the image viewer, Remove takes one off (the tile says so, Undo
// brings it back) and only Save deletes it, after the Thing's own changes;
// Cancel forgets it. More photos go in from the same field, added on Save.
import { clearToasts, Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { h, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const THING = 't-camera'
const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(),
  updateThing: vi.fn(),
  photos: vi.fn(),
  uploadPhoto: vi.fn(),
  deletePhoto: vi.fn(),
  reorderPhotos: vi.fn(),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
}))
const transport = vi.hoisted(() => ({
  request: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import { clearImageCache } from '../../src/lib/files'

function photo(index: number) {
  const id = `019f0000-0000-7000-8000-0000000002${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: THING,
    name: `IMG_${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 1000,
    width: 1200,
    height: 900,
    is_cover: index === 0,
    thumbnail_url: `/api/things/${THING}/photos/${id}/thumbnail`,
    original_url: `/api/things/${THING}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

const camera = {
  id: THING,
  parent_id: null,
  name: 'Camera',
  asset_id: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: 'EUR',
  vendor: null,
  warranty_until: null,
  tags: [],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: false,
  slot: null,
  photos_count: 2,
  documents_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined
const shown = ref(false)
// How often the form told the page its photos changed.
const photosChanged = ref(0)

beforeEach(() => {
  setActivePinia(createPinia())
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => 'blob:thumb')
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
  vi.spyOn(HTMLImageElement.prototype, 'decode').mockResolvedValue(undefined)
  api.photos.mockResolvedValue({ items: [photo(0), photo(1)], limit: 20 })
  api.updateThing.mockImplementation(async (_id: string, body: Record<string, unknown>) => ({
    ...camera,
    ...body,
  }))
  api.deletePhoto.mockResolvedValue({ ok: true })
  api.uploadPhoto.mockImplementation(async () => photo(2))
  api.reorderPhotos.mockImplementation(async () => ({ items: [], limit: 20 }))
})

afterEach(async () => {
  shown.value = false
  photosChanged.value = 0
  wrapper?.unmount()
  wrapper = undefined
  await flushPromises()
  clearImageCache()
  clearToasts()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function openForm() {
  wrapper = mount(
    {
      render: () => [
        h(ThingFormModal, {
          show: shown.value,
          thing: camera,
          'onUpdate:show': (value: boolean) => (shown.value = value),
          onPhotosChanged: () => (photosChanged.value += 1),
        }),
        h(Toaster),
      ],
    },
    { attachTo: document.body },
  )
  await flushPromises()
  shown.value = true
  await flushPromises()
}

const photosField = () =>
  [...document.body.querySelectorAll<HTMLElement>('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith('Photos'),
  ) ?? null
const buttonNamed = (name: string, root: ParentNode | null = document.body) =>
  [...(root?.querySelectorAll<HTMLButtonElement>('button') ?? [])].find(
    (node) => (node.getAttribute('aria-label') ?? node.textContent?.trim()) === name,
  ) ?? null
async function press(element: HTMLElement | null) {
  if (!element) throw new Error('no such control')
  element.click()
  await flushPromises()
}
async function save(label: string) {
  await press(buttonNamed(label))
}

describe('the photos in the Edit form', () => {
  it('lists the Thing’s photos, cover first, each to open and to remove', async () => {
    await openForm()
    expect(api.photos).toHaveBeenCalledWith(THING, expect.anything())
    const field = photosField()
    expect(field).not.toBeNull()
    expect(buttonNamed('Open Camera, photo 1', field)).not.toBeNull()
    expect(buttonNamed('Open Camera, photo 2', field)).not.toBeNull()
    expect(field?.textContent).toContain('Cover')
    const remove = buttonNamed('Remove photo 2', field)
    // A destructive control in a row of others: quiet, in the danger tone.
    expect(remove?.classList.contains('ik-button--quiet')).toBe(true)
    expect(remove?.classList.contains('ik-button--danger')).toBe(true)

    await press(buttonNamed('Open Camera, photo 2', field))
    await new Promise((resolve) => setTimeout(resolve, 300))
    const viewer = document.body.querySelector<HTMLDialogElement>('dialog.ik-photo-viewer')
    expect(viewer?.open).toBe(true)
    expect(viewer?.textContent).toContain('IMG_1.jpg')
  })

  it('deletes a removed photo on Save, after the Thing’s changes, and nothing else', async () => {
    await openForm()
    await press(buttonNamed('Remove photo 2', photosField()))
    // Taken off, not gone: Undo is at hand and nothing was deleted yet.
    expect(buttonNamed('Undo removing photo 2', photosField())).not.toBeNull()
    expect(api.deletePhoto).not.toHaveBeenCalled()

    await save('Save')
    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.deletePhoto).toHaveBeenCalledExactlyOnceWith(THING, photo(1).id)
    expect(api.updateThing.mock.invocationCallOrder[0]).toBeLessThan(
      api.deletePhoto.mock.invocationCallOrder[0]!,
    )
    // The page's Photos card reloads: it shows what is left.
    expect(photosChanged.value).toBe(1)
  })

  it('tells the page nothing about photos when none was taken off or added', async () => {
    await openForm()
    const name = [...document.body.querySelectorAll<HTMLElement>('.ik-field')]
      .find((node) => node.textContent?.trim().startsWith('Name'))
      ?.querySelector('input')
    name!.value = 'Camera body'
    name!.dispatchEvent(new Event('input'))
    await flushPromises()
    await save('Save')
    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(photosChanged.value).toBe(0)
  })

  it('keeps a photo Undo brought back', async () => {
    await openForm()
    await press(buttonNamed('Remove photo 1', photosField()))
    await press(buttonNamed('Undo removing photo 1', photosField()))
    expect(buttonNamed('Remove photo 1', photosField())).not.toBeNull()
    await save('Save')
    expect(api.deletePhoto).not.toHaveBeenCalled()
  })

  it('deletes nothing when the form is cancelled', async () => {
    await openForm()
    await press(buttonNamed('Remove photo 1', photosField()))
    await press(buttonNamed('Cancel'))
    // Asked first: a removal is a change to throw away.
    const discard = [...document.body.querySelectorAll<HTMLButtonElement>('dialog[open] button')]
      .filter((node) => /Discard/.test(node.textContent ?? ''))
      .at(-1)
    if (discard) await press(discard)
    expect(api.updateThing).not.toHaveBeenCalled()
    expect(api.deletePhoto).not.toHaveBeenCalled()
  })

  it('adds photos chosen in the form once the Thing is saved', async () => {
    await openForm()
    const input = photosField()?.querySelector<HTMLInputElement>('input[type="file"]')
    expect(input).toBeTruthy()
    const file = new File(['png'], 'new.png', { type: 'image/png' })
    Object.defineProperty(input!, 'files', { value: [file], configurable: true })
    input!.dispatchEvent(new Event('change'))
    await flushPromises()
    await save('Save')
    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(THING, file)
    expect(photosChanged.value).toBe(1)
  })

  it('says on a toast when a removed photo could not be deleted, the Thing saved', async () => {
    api.deletePhoto.mockRejectedValue(new Error('offline'))
    await openForm()
    await press(buttonNamed('Remove photo 2', photosField()))
    await save('Save')
    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(document.body.textContent).toMatch(/photo .*could not be deleted|was not deleted/i)
  })
})

// One list for every photo (Misaka 2026-11-26): the saved ones and those
// picked in the form are the same row with a picture of the photo, its name,
// its type and size (or how its upload goes), Cover and Remove at its end;
// a handle (or Alt+↑ / Alt+↓) puts them in another order, Cover makes one
// the first, and Save leaves the Thing's photos in that order, the picked
// ones where they were put.
describe('one list of photos in the Thing form', () => {
  const rows = () => [...(photosField()?.querySelectorAll<HTMLLIElement>('li') ?? [])]
  const names = () => rows().map((row) => row.querySelector('strong')?.textContent?.trim())
  async function pick(files: File[]) {
    const input = photosField()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('no photo input')
    Object.defineProperty(input, 'files', { value: files, configurable: true })
    input.dispatchEvent(new Event('change'))
    await flushPromises()
  }
  async function keys(row: HTMLElement | undefined, key: string) {
    const handle = row?.querySelector<HTMLElement>('[data-file-list-handle]')
    if (!handle) throw new Error('no handle on the row')
    handle.focus()
    handle.dispatchEvent(
      new KeyboardEvent('keydown', { key, altKey: true, bubbles: true, cancelable: true }),
    )
    await flushPromises()
  }
  const coverButtons = () =>
    rows().map((row) =>
      [...row.querySelectorAll<HTMLButtonElement>('button')].find((node) =>
        /^Cover photo \d+$/.test(node.getAttribute('aria-label') ?? ''),
      ),
    )
  const newPhoto = new File(['png'], 'new.png', { type: 'image/png' })

  it('lists saved and picked photos as the same row, each with a picture, in one list', async () => {
    await openForm()
    await pick([newPhoto])
    const field = photosField()
    expect(field?.querySelectorAll('ul')).toHaveLength(1)
    expect(names()).toEqual(['IMG_0.jpg', 'IMG_1.jpg', 'new.png'])
    // The same row: a handle, a picture, the name over its type and size, Cover, Remove.
    for (const row of rows()) {
      expect(row.className).toBe(rows()[0]!.className)
      expect(row.querySelector('[data-file-list-handle]')).not.toBeNull()
      expect(row.querySelector('img')).not.toBeNull()
    }
    expect(rows()[0]!.textContent).toContain('image/jpeg')
    expect(rows()[2]!.textContent).toContain('image/png')
    expect(buttonNamed('Remove photo 3', field)).not.toBeNull()
    expect(coverButtons().every(Boolean)).toBe(true)
  })

  it('lists a new Thing’s picked photos as the same rows, the first its cover', async () => {
    wrapper = mount(
      {
        render: () => [
          h(ThingFormModal, {
            show: shown.value,
            'onUpdate:show': (value: boolean) => (shown.value = value),
          }),
          h(Toaster),
        ],
      },
      { attachTo: document.body },
    )
    await flushPromises()
    shown.value = true
    await flushPromises()
    await pick([new File(['a'], 'front.jpg', { type: 'image/jpeg' }), newPhoto])
    expect(names()).toEqual(['front.jpg', 'new.png'])
    expect(
      rows().every(
        (row) => row.querySelector('img') && row.querySelector('[data-file-list-handle]'),
      ),
    ).toBe(true)
    expect(coverButtons().map((button) => button?.getAttribute('aria-pressed'))).toEqual([
      'true',
      'false',
    ])
  })

  it('moves a photo with Alt+↓ and Save sends the Thing’s new order', async () => {
    await openForm()
    await keys(rows()[0], 'ArrowDown')
    expect(names()).toEqual(['IMG_1.jpg', 'IMG_0.jpg'])
    expect(api.reorderPhotos).not.toHaveBeenCalled()
    await save('Save')
    expect(api.reorderPhotos).toHaveBeenCalledExactlyOnceWith(THING, [photo(1).id, photo(0).id])
    expect(photosChanged.value).toBe(1)
  })

  it('has one cover: Cover on another photo makes it the first, and Save sends that', async () => {
    await openForm()
    expect(coverButtons().map((button) => button?.getAttribute('aria-pressed'))).toEqual([
      'true',
      'false',
    ])
    await press(coverButtons()[1]!)
    expect(names()).toEqual(['IMG_1.jpg', 'IMG_0.jpg'])
    expect(coverButtons().map((button) => button?.getAttribute('aria-pressed'))).toEqual([
      'true',
      'false',
    ])
    // Cover on the cover changes nothing: there is always one.
    await press(coverButtons()[0]!)
    expect(names()).toEqual(['IMG_1.jpg', 'IMG_0.jpg'])
    await save('Save')
    expect(api.reorderPhotos).toHaveBeenCalledExactlyOnceWith(THING, [photo(1).id, photo(0).id])
  })

  it('uploads a picked photo moved between saved ones and leaves it there', async () => {
    await openForm()
    await pick([newPhoto])
    await keys(rows()[2], 'ArrowUp')
    expect(names()).toEqual(['IMG_0.jpg', 'new.png', 'IMG_1.jpg'])
    // The server puts an upload last; Save puts it back where it was put.
    api.photos.mockResolvedValue({ items: [photo(0), photo(1), photo(2)], limit: 20 })
    await save('Save')
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(THING, newPhoto)
    expect(api.reorderPhotos).toHaveBeenCalledExactlyOnceWith(THING, [
      photo(0).id,
      photo(2).id,
      photo(1).id,
    ])
    expect(api.uploadPhoto.mock.invocationCallOrder[0]).toBeLessThan(
      api.reorderPhotos.mock.invocationCallOrder[0]!,
    )
  })

  it('sends no order when a photo is only added at the end', async () => {
    await openForm()
    await pick([newPhoto])
    api.photos.mockResolvedValue({ items: [photo(0), photo(1), photo(2)], limit: 20 })
    await save('Save')
    expect(api.uploadPhoto).toHaveBeenCalledOnce()
    expect(api.reorderPhotos).not.toHaveBeenCalled()
  })

  it('says in a picked photo’s row that it is uploading, and in another’s that it failed', async () => {
    await openForm()
    let finish: (value: unknown) => void = () => {}
    api.uploadPhoto
      .mockRejectedValueOnce(new Error('too large'))
      .mockImplementationOnce(() => new Promise((resolve) => (finish = resolve)))
    await pick([new File(['a'], 'bad.jpg', { type: 'image/jpeg' }), newPhoto])
    await save('Save')
    const [bad, good] = rows().slice(2)
    expect(bad?.textContent).toMatch(/could not be added|too large/)
    expect(good?.textContent).toContain('Uploading')
    expect(good?.getAttribute('aria-busy')).toBe('true')
    finish(photo(2))
    await flushPromises()
  })
})
