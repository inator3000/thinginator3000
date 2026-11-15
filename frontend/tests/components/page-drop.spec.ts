// Files dragged onto the Thing page from outside: the Photos and Documents cards
// light up while the files are over the page, the one under the pointer more;
// a drop sends each file where it fits. A drag that starts in the page (a photo
// nudged with the mouse) is no upload. An image pasted on the page becomes a
// photo, unless the paste goes into text or a dialog is open.
import { flushPromises, mount } from '@vue/test-utils'
import { clearToasts, Toaster } from '@inator/ui-kit/v2'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, onTestFinished, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000e1'

const lamp = {
  id: LAMP,
  parent_id: null,
  name: 'Lamp',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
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
  purchase_shown: true,
  slot: null,
  cover: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

function photo(index: number) {
  const id = `019f0000-0000-7000-8000-0000000002${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: LAMP,
    name: `IMG_${index}.jpg`,
    content_type: 'image/jpeg',
    size_bytes: 1000,
    width: 1600,
    height: 1200,
    is_cover: index === 0,
    thumbnail_url: `/api/things/${LAMP}/photos/${id}/thumbnail`,
    original_url: `/api/things/${LAMP}/photos/${id}/original`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

function document_(index: number, name = `manual-${index}.pdf`) {
  const id = `019f0000-0000-7000-8000-0000000003${String(index).padStart(2, '0')}`
  return {
    id,
    thing_id: LAMP,
    name,
    kind: null,
    content_type: 'application/pdf',
    size_bytes: 120_000,
    download_url: `/api/things/${LAMP}/documents/${id}/file`,
    created_at: '2026-10-19T10:00:00Z',
  }
}

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  uploadPhoto: vi.fn(),
  documents: vi.fn(),
  uploadDocument: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
}))
const transport = vi.hoisted(() => ({
  request: vi.fn(async () => new Blob(['webp bytes'], { type: 'image/webp' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, transport, api: { ...real.api, ...api } }
})

import { defineComponent, h } from 'vue'
import { usePageFileDrop, usePastedImages } from '../../src/lib/pageDrop'
import ThingView from '../../src/views/things/ThingView.vue'
import { clearImageCache } from '../../src/lib/files'
import { asRole, inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
let created = 0

beforeEach(() => {
  vi.spyOn(URL, 'createObjectURL').mockImplementation(() => `blob:photo-${created++}`)
  vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
  clearImageCache()
  vi.clearAllMocks()
  vi.useRealTimers()
  clearToasts()
  document.body.innerHTML = ''
})

async function openLamp({
  photos = [0, 1],
  photoLimit = 20,
  documents = [] as number[],
  documentLimit = 50,
  fails = false,
} = {}) {
  if (fails) api.getThing.mockRejectedValue(new Error('down'))
  else api.getThing.mockResolvedValue({ ...lamp })
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: photos.map(photo), limit: photoLimit })
  api.uploadPhoto.mockImplementation(async () => photo(9))
  api.documents.mockResolvedValue({
    items: documents.map((n) => document_(n)),
    limit: documentLimit,
  })
  api.uploadDocument.mockImplementation(async (_id: string, file: File) => document_(9, file.name))
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${LAMP}`)
  // The cards' add buttons are edit mode's: the page opens in it, as last left.
  localStorage.setItem('thinginator.editMode', 'on')
  wrapper = mount(
    {
      components: { Toaster },
      template: '<router-view /><Toaster />',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  expect(document.body.textContent).toContain(fails ? 'Something went wrong' : 'Lamp')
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

/** A paste of ``files`` at ``target``, as the browser hands it over. */
function pasteOn(target: Element, files: File[]) {
  const event = new Event('paste', { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'clipboardData', { value: { files } })
  target.dispatchEvent(event)
  return event
}

const image = (name = 'shelf.jpg') => new File(['jpeg bytes'], name, { type: 'image/jpeg' })
const pdf = (name = 'receipt.pdf') => new File(['%PDF'], name, { type: 'application/pdf' })

const photosCard = () => document.body.querySelector('[data-drop="photos"]')!
const documentsCard = () => document.body.querySelector('[data-drop="documents"]')!
const hint = (card: Element) => card.querySelector('.t-drop-hint')
const pageHeader = () => document.body.querySelector('header')!

describe('files dragged over the Thing page', () => {
  it('light both cards up, the one under the pointer more', async () => {
    await openLamp()
    const over = drag('dragover', documentsCard(), [image()])
    await flushPromises()
    expect(over.defaultPrevented).toBe(true)
    expect((over as DragEvent).dataTransfer?.dropEffect).toBe('copy')
    expect(hint(photosCard())?.textContent?.trim()).toBe('Drop to add photos')
    expect(hint(documentsCard())?.textContent?.trim()).toBe('Drop to add documents')
    expect(hint(documentsCard())?.classList).toContain('t-drop-hint--hover')
    expect(hint(photosCard())?.classList).not.toContain('t-drop-hint--hover')
    // Over the header neither card is under the pointer; both still take files.
    drag('dragover', pageHeader(), [image()])
    await flushPromises()
    expect(hint(documentsCard())?.classList).not.toContain('t-drop-hint--hover')
    expect(hint(photosCard())).not.toBeNull()
  })

  it('say so quietly on a card that is full, and add nothing there', async () => {
    await openLamp({ photos: [0, 1], photoLimit: 2, documents: [0], documentLimit: 1 })
    drag('dragover', photosCard(), [image()])
    await flushPromises()
    expect(hint(photosCard())?.textContent?.trim()).toBe('No room for more photos')
    expect(hint(photosCard())?.classList).not.toContain('t-drop-hint--hover')
    expect(hint(photosCard())?.classList).toContain('t-drop-hint--full')
    expect(hint(documentsCard())?.textContent?.trim()).toBe('No room for more documents')
    expect(hint(documentsCard())?.classList).toContain('t-drop-hint--full')
    expect(hint(documentsCard())?.classList).not.toContain('t-drop-hint--hover')
    // As the card's own Add button says.
    expect(documentsCard().querySelector('button[aria-label="Add a document"]')).toHaveProperty(
      'disabled',
      true,
    )
    drag('drop', photosCard(), [image(), pdf()])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument).not.toHaveBeenCalled()
    expect(photosCard().textContent).toContain('No room for more photos.')
    expect(documentsCard().textContent).toContain('No room for more documents.')
    // Nothing went to Documents, so the page does not say it did.
    expect(document.body.textContent).not.toContain('added to Documents')
  })

  it('go dark once the files leave the window', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await openLamp()
    drag('dragover', photosCard(), [image()])
    await flushPromises()
    expect(hint(photosCard())).not.toBeNull()
    vi.advanceTimersByTime(250)
    drag('dragover', photosCard(), [image()])
    vi.advanceTimersByTime(250)
    await flushPromises()
    // Still coming: still lit.
    expect(hint(photosCard())).not.toBeNull()
    vi.advanceTimersByTime(100)
    await flushPromises()
    expect(hint(photosCard())).toBeNull()
    expect(hint(documentsCard())).toBeNull()
  })

  it('go dark when the drag ends', async () => {
    await openLamp()
    drag('dragover', photosCard(), [image()])
    await flushPromises()
    drag('dragend', document.body, [])
    await flushPromises()
    expect(hint(photosCard())).toBeNull()
    expect(hint(documentsCard())).toBeNull()
  })

  it('are none of its business while no Thing is shown', async () => {
    await openLamp({ fails: true })
    const over = drag('dragover', document.body, [image()])
    const dropped = drag('drop', document.body, [image()])
    const pasted = pasteOn(document.body, [image()])
    await flushPromises()
    expect(over.defaultPrevented).toBe(false)
    expect(dropped.defaultPrevented).toBe(false)
    expect(pasted.defaultPrevented).toBe(false)
  })

  it('are none of its business once the page is left', async () => {
    await openLamp()
    await router.push('/things')
    await flushPromises()
    const over = drag('dragover', document.body, [image()])
    const dropped = drag('drop', document.body, [image()])
    const pasted = pasteOn(document.body, [image()])
    await flushPromises()
    expect(over.defaultPrevented).toBe(false)
    expect(dropped.defaultPrevented).toBe(false)
    expect(pasted.defaultPrevented).toBe(false)
    expect(api.uploadPhoto).not.toHaveBeenCalled()
  })

  it("leave a photo of the page's own, nudged and dropped, alone", async () => {
    await openLamp()
    const hero = photosCard().querySelector('button img')!
    const file = image()
    drag('dragstart', hero, [file])
    const over = drag('dragover', photosCard(), [file])
    await flushPromises()
    expect(over.defaultPrevented).toBe(false)
    expect(hint(photosCard())).toBeNull()
    drag('drop', photosCard(), [file])
    drag('dragend', hero, [file])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument).not.toHaveBeenCalled()
  })

  it('are taken from outside once an earlier drag in the page has ended', async () => {
    await openLamp()
    const hero = photosCard().querySelector('button img')!
    drag('dragstart', hero, [])
    drag('dragend', hero, [])
    const file = image()
    drag('dragover', photosCard(), [file])
    drag('drop', photosCard(), [file])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(LAMP, file)
    expect(hint(photosCard())).toBeNull()
  })

  it('are left to a dialog that is open', async () => {
    await openLamp()
    const edit = [...document.body.querySelectorAll('button')].find(
      (node) => node.getAttribute('aria-label') === 'Edit',
    )
    edit?.click()
    await flushPromises()
    expect(document.body.querySelector('dialog[open]')).not.toBeNull()
    const over = drag('dragover', document.body, [image()])
    await flushPromises()
    expect(over.defaultPrevented).toBe(false)
    expect(hint(photosCard())).toBeNull()
    drag('drop', document.body, [image()])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
  })
})

describe('files dropped on the Thing page', () => {
  it('on Documents all go to documents, photos too', async () => {
    await openLamp()
    const shot = image()
    const receipt = pdf()
    const dropped = drag('drop', documentsCard(), [shot, receipt])
    await flushPromises()
    expect(dropped.defaultPrevented).toBe(true)
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument.mock.calls.map(([, file]) => file)).toEqual([shot, receipt])
    // The card reloads with what was added.
    expect(api.documents).toHaveBeenCalledTimes(2)
    expect(document.body.textContent).not.toContain('added to Documents')
  })

  it('on Photos the images go to photos, the rest to documents, said once', async () => {
    await openLamp()
    const shot = image()
    const receipt = pdf()
    drag('drop', photosCard(), [shot, receipt])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(LAMP, shot)
    expect(api.uploadDocument).toHaveBeenCalledExactlyOnceWith(LAMP, receipt, {})
    expect(document.body.textContent).toContain('receipt.pdf is not a photo: added to Documents.')
  })

  it('elsewhere on the page go by type the same way', async () => {
    await openLamp()
    const shot = image()
    const receipt = pdf()
    const notes = new File(['hello'], 'notes.txt', { type: 'text/plain' })
    drag('drop', pageHeader(), [shot, receipt, notes])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(LAMP, shot)
    expect(api.uploadDocument.mock.calls.map(([, file]) => file)).toEqual([receipt, notes])
    expect(document.body.textContent).toContain('2 files are not photos: added to Documents.')
  })

  it('as photos only the kinds Photos takes; a GIF is a document', async () => {
    await openLamp()
    const gif = new File(['GIF89a'], 'loop.gif', { type: 'image/gif' })
    drag('drop', photosCard(), [gif])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument).toHaveBeenCalledExactlyOnceWith(LAMP, gif, {})
  })

  it('say only what went to Documents', async () => {
    await openLamp()
    api.uploadDocument.mockRejectedValueOnce(new Error('Broken file'))
    drag('drop', photosCard(), [pdf('broken.pdf'), pdf('manual.pdf')])
    await flushPromises()
    expect(document.body.textContent).toContain('manual.pdf is not a photo: added to Documents.')
    expect(document.body.textContent).not.toContain('2 files are not photos')
    expect(documentsCard().textContent).toMatch(/broken\.pdf: .*Broken file/)
  })

  it('say nothing when no document went in', async () => {
    await openLamp()
    api.uploadDocument.mockRejectedValueOnce(new Error('Broken file'))
    drag('drop', pageHeader(), [pdf('broken.pdf')])
    await flushPromises()
    expect(document.body.textContent).not.toContain('added to Documents')
  })

  it('only images, anywhere, say nothing about documents', async () => {
    await openLamp()
    drag('drop', pageHeader(), [image()])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledOnce()
    expect(api.uploadDocument).not.toHaveBeenCalled()
    expect(document.body.textContent).not.toContain('added to Documents')
  })

  it('on Documents keep its limit and say what did not go in', async () => {
    await openLamp({ documents: [0, 1], documentLimit: 3 })
    api.uploadDocument.mockRejectedValueOnce(new Error('File too large'))
    drag('drop', documentsCard(), [pdf('big.pdf'), pdf('second.pdf')])
    await flushPromises()
    expect(api.uploadDocument).toHaveBeenCalledOnce()
    const card = documentsCard().textContent ?? ''
    expect(card).toContain('Only 1 more document fits.')
    expect(card).toMatch(/big\.pdf: .*File too large/)
    // Nothing went in: no reload.
    expect(api.documents).toHaveBeenCalledOnce()
  })

  it("clear the last batch's problems as the next one starts, on either card", async () => {
    await openLamp()
    api.uploadDocument.mockRejectedValueOnce(new Error('Broken file'))
    api.uploadPhoto.mockRejectedValueOnce(new Error('Broken photo'))
    drag('drop', pageHeader(), [image('bad.jpg'), pdf('bad.pdf')])
    await flushPromises()
    expect(documentsCard().textContent).toContain('bad.pdf')
    expect(photosCard().textContent).toContain('bad.jpg')
    api.uploadDocument.mockImplementationOnce(() => new Promise(() => {}))
    api.uploadPhoto.mockImplementationOnce(() => new Promise(() => {}))
    drag('drop', pageHeader(), [image('good.jpg'), pdf('good.pdf')])
    await flushPromises()
    expect(documentsCard().textContent).toContain('Uploading…')
    expect(documentsCard().textContent).not.toContain('bad.pdf')
    expect(photosCard().textContent).toContain('Uploading…')
    expect(photosCard().textContent).not.toContain('bad.jpg')
  })

  it('one batch after another when a second comes in while the first uploads', async () => {
    await openLamp()
    let release: () => void = () => {}
    api.uploadDocument.mockImplementationOnce(
      (_id: string, file: File) =>
        new Promise((resolve) => {
          release = () => resolve(document_(8, file.name))
        }),
    )
    drag('drop', documentsCard(), [pdf('first.pdf')])
    await flushPromises()
    expect(documentsCard().textContent).toContain('Uploading…')
    drag('drop', documentsCard(), [pdf('second.pdf')])
    await flushPromises()
    expect(api.uploadDocument).toHaveBeenCalledOnce()
    release()
    await flushPromises()
    expect(api.uploadDocument.mock.calls.map(([, file]) => file.name)).toEqual([
      'first.pdf',
      'second.pdf',
    ])
    expect(documentsCard().textContent).not.toContain('Uploading')
  })
})

describe('files and images for a viewer of the workspace', () => {
  it('are none of the page’s business: a drop and a paste upload nothing', async () => {
    asRole('viewer')
    await openLamp()
    drag('drop', pageHeader(), [image(), pdf()])
    const event = pasteOn(document.body, [new File(['png'], 'image.png', { type: 'image/png' })])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument).not.toHaveBeenCalled()
    expect(event.defaultPrevented).toBe(false)
  })
})

describe('an image pasted on the Thing page', () => {
  const paste = (files: File[], target: Element = document.body) => pasteOn(target, files)

  it('becomes a photo', async () => {
    await openLamp()
    const shot = new File(['png bytes'], 'image.png', { type: 'image/png' })
    const event = paste([shot])
    await flushPromises()
    expect(event.defaultPrevented).toBe(true)
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(LAMP, shot)
  })

  it('is left alone when it is no photo Photos takes', async () => {
    await openLamp()
    const event = paste([pdf(), new File(['GIF89a'], 'loop.gif', { type: 'image/gif' })])
    await flushPromises()
    expect(event.defaultPrevented).toBe(false)
    expect(api.uploadPhoto).not.toHaveBeenCalled()
    expect(api.uploadDocument).not.toHaveBeenCalled()
  })

  it('goes into the text being typed, not to the photos', async () => {
    await openLamp()
    for (const markup of [
      '<input type="text">',
      '<input type="search">',
      '<textarea></textarea>',
      '<div contenteditable="true"><span>note</span></div>',
    ]) {
      const box = document.createElement('div')
      box.innerHTML = markup
      document.body.append(box)
      const field = box.firstElementChild as HTMLElement
      field.tabIndex = 0
      field.focus()
      const event = paste([image()], field.querySelector('span') ?? field)
      await flushPromises()
      expect(event.defaultPrevented, markup).toBe(false)
      box.remove()
    }
    expect(api.uploadPhoto).not.toHaveBeenCalled()
  })

  it('still becomes a photo with a button focused', async () => {
    await openLamp()
    const button = document.createElement('button')
    document.body.append(button)
    button.focus()
    paste([image()])
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledOnce()
  })

  it('is ignored while a dialog is open', async () => {
    await openLamp()
    const edit = [...document.body.querySelectorAll('button')].find(
      (node) => node.getAttribute('aria-label') === 'Edit',
    )
    edit?.click()
    await flushPromises()
    ;(document.activeElement as HTMLElement | null)?.blur()
    paste([image()])
    await flushPromises()
    expect(api.uploadPhoto).not.toHaveBeenCalled()
  })
})

describe('a page that takes dropped and pasted files', () => {
  it('lets them be once it is gone', async () => {
    const onDrop = vi.fn()
    const onImages = vi.fn()
    const page = mount(
      defineComponent({
        setup() {
          usePageFileDrop(() => true, onDrop)
          usePastedImages(() => true, onImages)
          return () => h('p', 'page')
        },
      }),
      { attachTo: document.body },
    )
    expect(drag('dragover', document.body, [image()]).defaultPrevented).toBe(true)
    page.unmount()
    expect(drag('dragover', document.body, [image()]).defaultPrevented).toBe(false)
    expect(drag('drop', document.body, [image()]).defaultPrevented).toBe(false)
    expect(pasteOn(document.body, [image()]).defaultPrevented).toBe(false)
    expect(onDrop).not.toHaveBeenCalled()
    expect(onImages).not.toHaveBeenCalled()
  })
})

describe('photos added to the Photos card', () => {
  it('from the Add button upload like dropped ones', async () => {
    await openLamp()
    const picker = photosCard().querySelector<HTMLInputElement>('input[type="file"][multiple]')!
    const shot = image()
    Object.defineProperty(picker, 'files', { value: [shot], configurable: true })
    picker.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(api.uploadPhoto).toHaveBeenCalledExactlyOnceWith(LAMP, shot)
  })

  it('bring the page up to date and the row to its new end', async () => {
    // Each thumbnail a hundred pixels wide: the row's end moves with what it shows.
    const width = vi
      .spyOn(HTMLElement.prototype, 'scrollWidth', 'get')
      .mockImplementation(function (this: HTMLElement) {
        return this.children.length * 100
      })
    const scrollTo = vi.fn()
    const jsdomScrollTo = HTMLElement.prototype.scrollTo
    HTMLElement.prototype.scrollTo = scrollTo
    onTestFinished(() => {
      width.mockRestore()
      HTMLElement.prototype.scrollTo = jsdomScrollTo
    })
    await openLamp()
    const loads = api.getThing.mock.calls.length
    const events = api.thingEvents.mock.calls.length
    drag('drop', photosCard(), [image()])
    await flushPromises()
    expect(api.getThing.mock.calls.length).toBe(loads + 1)
    expect(api.thingEvents.mock.calls.length).toBe(events + 1)
    const row = photosCard().querySelector<HTMLElement>('.t-strip__scroller')!
    expect(scrollTo).toHaveBeenLastCalledWith({ left: row.scrollWidth, behavior: 'smooth' })
  })

  it('leave the page as it is when none went in', async () => {
    await openLamp()
    api.uploadPhoto.mockRejectedValueOnce(new Error('Broken photo'))
    const loads = api.getThing.mock.calls.length
    drag('drop', photosCard(), [image()])
    await flushPromises()
    expect(api.getThing.mock.calls.length).toBe(loads)
  })
})
