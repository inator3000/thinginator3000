// The Thing form's photos as one list in Chromium (Misaka 2026-11-26): the
// saved photos and one picked in the form are the same row, a square
// picture of the photo cropped to fill (44–56px), as tall as each other; the
// drop zone under the list is one compact row as wide as it. A photo dragged
// by its handle below another stays there, and Save sends that order.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { h, ref } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { transitionsEnded } from './transitions'

const THING = 't-camera'
const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  updateThing: vi.fn(),
  photos: vi.fn(),
  uploadPhoto: vi.fn(),
  deletePhoto: vi.fn(),
  reorderPhotos: vi.fn(),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
}))
// A wide picture (3:1): the square crops it.
async function widePicture(colour: string) {
  const canvas = document.createElement('canvas')
  canvas.width = 300
  canvas.height = 100
  const context = canvas.getContext('2d')!
  context.fillStyle = colour
  context.fillRect(0, 0, 300, 100)
  return new Promise<Blob>((done) => canvas.toBlob((blob) => done(blob!), 'image/png'))
}
const transport = vi.hoisted(() => ({ request: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import { clearImageCache } from '../../src/lib/files'

function photo(index: number) {
  const id = `019f0000-0000-7000-8000-0000000003${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: THING,
    name: `IMG_${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 365_363,
    width: 1200,
    height: 400,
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
  photos_count: 3,
  documents_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined
const shown = ref(false)

beforeEach(async () => {
  setActivePinia(createPinia())
  const pictures = [await widePicture('#c33'), await widePicture('#3c3'), await widePicture('#33c')]
  transport.request.mockImplementation(
    async (path: string) => pictures[Number(path.match(/03(\d\d)\//)?.[1] ?? 0)],
  )
  api.photos.mockResolvedValue({ items: [photo(0), photo(1), photo(2)], limit: 20 })
  api.updateThing.mockImplementation(async (_id: string, body: Record<string, unknown>) => ({
    ...camera,
    ...body,
  }))
  api.reorderPhotos.mockImplementation(async () => ({ items: [], limit: 20 }))
})

afterEach(async () => {
  shown.value = false
  wrapper?.unmount()
  wrapper = undefined
  await flushPromises()
  clearImageCache()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function openForm() {
  wrapper = mount(
    {
      render: () =>
        h(ThingFormModal, {
          show: shown.value,
          thing: camera,
          'onUpdate:show': (value: boolean) => (shown.value = value),
        }),
    },
    { attachTo: document.body },
  )
  await flushPromises()
  shown.value = true
  await flushPromises()
  await vi.waitFor(() => {
    const images = [...document.querySelectorAll<HTMLImageElement>('dialog li img')]
    if (images.length < 3 || !images.every((img) => img.complete && img.naturalWidth > 0))
      throw new Error('loading')
  })
}

const field = () =>
  [...document.querySelectorAll<HTMLElement>('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith('Photos'),
  )!
const rows = () => [...field().querySelectorAll<HTMLLIElement>('li')]
const names = () => rows().map((row) => row.querySelector('strong')?.textContent?.trim())

it('shows saved and picked photos as the same row with a square picture, the compact drop zone under them', async () => {
  await openForm()
  const input = field().querySelector<HTMLInputElement>('input[type="file"]')!
  const picked = new File([await widePicture('#cc3')], 'new.png', { type: 'image/png' })
  const files = new DataTransfer()
  files.items.add(picked)
  input.files = files.files
  input.dispatchEvent(new Event('change'))
  await flushPromises()
  await vi.waitFor(() => {
    const img = rows()[3]?.querySelector('img')
    if (!img?.complete || !img.naturalWidth) throw new Error('loading')
  })
  expect(names()).toEqual(['IMG_0.jpg', 'IMG_1.jpg', 'IMG_2.jpg', 'new.png'])
  await transitionsEnded()
  // As tall as each other inside the rule between rows.
  const heights = rows().map((row) => row.clientHeight)
  expect(new Set(heights).size).toBe(1)
  for (const row of rows()) {
    const img = row.querySelector('img')!
    const box = img.getBoundingClientRect()
    expect(Math.abs(box.width - box.height)).toBeLessThan(0.5)
    expect(box.width).toBeGreaterThanOrEqual(44)
    expect(box.width).toBeLessThanOrEqual(56)
    expect(getComputedStyle(img).objectFit).toBe('cover')
  }
  // The cover's star is filled, the others' only drawn.
  const starFill = (row: HTMLElement) =>
    getComputedStyle(row.querySelector('[aria-label^="Cover photo"] svg *')!).fill
  expect(starFill(rows()[0]!)).not.toBe('none')
  expect(rows().slice(1).map(starFill)).toEqual(['none', 'none', 'none'])
  const list = field().querySelector('ul')!.getBoundingClientRect()
  const zone = field().querySelector('.ik-dropzone')!.getBoundingClientRect()
  expect(zone.top).toBeGreaterThanOrEqual(list.bottom)
  expect(zone.height).toBeLessThanOrEqual(56)
  expect(Math.abs(zone.width - list.width)).toBeLessThan(1)
})

it('drags a photo by its handle below another; Save sends that order', async () => {
  await openForm()
  // In the middle of the form's scroller: near its edge a drag scrolls it.
  field().querySelector('ul')!.scrollIntoView({ block: 'center' })
  await new Promise((done) => requestAnimationFrame(done))
  const handle = rows()[0]!.querySelector<HTMLElement>('[data-file-list-handle]')!
  const from = handle.getBoundingClientRect()
  const at = { x: from.left + from.width / 2, y: from.top + from.height / 2 }
  const third = rows()[2]!.getBoundingClientRect()
  const end = { x: at.x, y: third.top + third.height / 2 + 6 }
  const init = { pointerId: 7, pointerType: 'mouse', isPrimary: true, bubbles: true, button: 0 }
  handle.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  window.dispatchEvent(
    new PointerEvent('pointermove', { ...init, clientX: at.x, clientY: at.y + 8 }),
  )
  for (let step = 1; step <= 10; step += 1) {
    window.dispatchEvent(
      new PointerEvent('pointermove', {
        ...init,
        clientX: end.x,
        clientY: at.y + ((end.y - at.y) * step) / 10,
      }),
    )
    await new Promise((done) => requestAnimationFrame(done))
  }
  window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: end.x, clientY: end.y }))
  await vi.waitFor(() => expect(names()).toEqual(['IMG_1.jpg', 'IMG_2.jpg', 'IMG_0.jpg']))
  const save = [...document.querySelectorAll<HTMLButtonElement>('dialog button')].find(
    (node) => node.textContent?.trim() === 'Save',
  )!
  save.click()
  await vi.waitFor(() => expect(api.reorderPhotos).toHaveBeenCalled())
  expect(api.reorderPhotos).toHaveBeenCalledExactlyOnceWith(THING, [
    photo(1).id,
    photo(2).id,
    photo(0).id,
  ])
})
