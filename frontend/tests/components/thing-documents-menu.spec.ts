// A PDF's row opens the file in a tab of its own when the row is clicked; a
// picture opens in the kit's image viewer (the photos' one), paging through
// the document pictures, with Download there; a text file shows as its text
// in a dialog, with Download at hand. A picture reaches the page only as an
// allowlisted raster type: SVG is rasterized, never inlined. The ⋮ menu is a separate control: opening it, renaming
// or deleting never downloads. Delete
// asks once, in a dialog that names the file.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ThingDocument } from '../../src/api/contracts'

const LAMP = '019f0000-0000-7000-8000-0000000000b1'
const manual: ThingDocument = {
  id: '019f0000-0000-7000-8000-0000000000d1',
  thing_id: LAMP,
  name: 'Lamp manual.pdf',
  kind: 'manual',
  content_type: 'application/pdf',
  size_bytes: 120_000,
  download_url: `/api/things/${LAMP}/documents/019f0000-0000-7000-8000-0000000000d1/file`,
  created_at: '2026-10-19T10:00:00Z',
}

const api = vi.hoisted(() => ({
  documents: vi.fn(),
  fileBlob: vi.fn(),
  deleteDocument: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
const runtime = vi.hoisted(() => ({ downloadBlob: vi.fn() }))
vi.mock('@inator3000/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator3000/ui-kit/runtime')>()),
  ...runtime,
}))

import ThingDocuments from '../../src/components/ThingDocuments.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  api.documents.mockResolvedValue({ items: [manual], limit: 50 })
  api.fileBlob.mockResolvedValue(new Blob(['%PDF']))
  api.deleteDocument.mockResolvedValue({ ok: true })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const openDocuments = () => openDocumentsNamed('Lamp manual.pdf')

async function openDocumentsNamed(name: string) {
  wrapper = mount(
    {
      components: { ThingDocuments, ConfirmHost },
      template: `<ThingDocuments thing-id="${LAMP}" /><ConfirmHost />`,
    },
    { attachTo: document.body, global: { stubs: { transition: false } } },
  )
  await flushPromises()
  expect(document.body.textContent).toContain(name)
}

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

const menuTrigger = () => document.body.querySelector('[aria-label="Lamp manual.pdf actions"]')

/** Opens the row's ⋮ menu and picks the item whose text starts with `label`. */
async function choose(label: string) {
  const trigger = menuTrigger()
  await press(trigger)
  // The menu the button controls, not another row's.
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const item = [...(menu?.querySelectorAll('[role="menuitem"]') ?? [])].find((option) =>
    option.textContent?.trim().startsWith(label),
  )
  await press(item)
}

describe('a document row', () => {
  it('has its ⋮ as a frameless button: quiet, at the row’s end (the kit’s button rule)', async () => {
    await openDocuments()
    const trigger = menuTrigger()
    expect(trigger?.classList.contains('ik-button--quiet')).toBe(true)
    expect(trigger?.classList.contains('ik-button--soft')).toBe(false)
  })

  it('opens a PDF in a tab of its own when the row itself is clicked, downloading nothing', async () => {
    const tab = { location: { href: '' }, close: vi.fn() }
    const open = vi.spyOn(window, 'open').mockReturnValue(tab as unknown as Window)
    await openDocuments()
    await press(document.body.querySelector('.t-docs__row .ik-row__main'))

    // Opened in the click, before the file is fetched: no pop-up blocker stops it.
    expect(open).toHaveBeenCalledTimes(1)
    expect(api.fileBlob).toHaveBeenCalledTimes(1)
    expect(api.fileBlob).toHaveBeenCalledWith(manual.download_url)
    expect(tab.location.href).toMatch(/^blob:/)
    expect(runtime.downloadBlob).not.toHaveBeenCalled()
  })

  it('downloads the PDF once when a pop-up blocker refuses the tab', async () => {
    vi.spyOn(window, 'open').mockReturnValue(null)
    await openDocuments()
    await press(document.body.querySelector('.t-docs__row .ik-row__main'))

    expect(runtime.downloadBlob).toHaveBeenCalledTimes(1)
  })

  it('does not download when the ⋮ menu opens', async () => {
    await openDocuments()
    await press(menuTrigger())

    expect(document.body.textContent).toContain('Rename or change kind')
    expect(api.fileBlob).not.toHaveBeenCalled()
  })

  it('renames without downloading', async () => {
    await openDocuments()
    await choose('Rename')

    expect(document.body.querySelector('dialog.ik-modal[open]')).not.toBeNull()
    expect(api.fileBlob).not.toHaveBeenCalled()
  })
})

/** The open confirmation, and its answer that reads `label`. */
const question = () => document.body.querySelector('dialog.ik-confirm[open]')
const answer = (label: string) =>
  [...(question()?.querySelectorAll('button') ?? [])].find(
    (button) => button.textContent?.trim() === label,
  )
const names = () =>
  [...document.body.querySelectorAll('.t-docs__row .t-strong')].map((el) => el.textContent)

describe('deleting a document', () => {
  it('asks once, naming the file, and deletes it on Delete without downloading', async () => {
    await openDocuments()
    await choose('Delete')

    expect(question()?.textContent).toContain('Delete “Lamp manual.pdf”?')
    expect(api.deleteDocument).not.toHaveBeenCalled()

    api.documents.mockResolvedValue({ items: [], limit: 50 })
    await press(answer('Delete'))

    expect(api.deleteDocument).toHaveBeenCalledTimes(1)
    expect(api.deleteDocument).toHaveBeenCalledWith(LAMP, manual.id)
    expect(names()).toEqual([])
    expect(api.fileBlob).not.toHaveBeenCalled()
  })

  it('deletes nothing on Cancel', async () => {
    await openDocuments()
    await choose('Delete')
    await press(answer('Cancel'))

    expect(api.deleteDocument).not.toHaveBeenCalled()
    expect(names()).toEqual(['Lamp manual.pdf'])
  })

  it('says on the card when the delete fails', async () => {
    api.deleteDocument.mockRejectedValue(new Error('Service unavailable'))
    await openDocuments()
    await choose('Delete')
    await press(answer('Delete'))

    expect(document.body.textContent).toMatch(
      /Service unavailable|The document could not be deleted/,
    )
    expect(names()).toEqual(['Lamp manual.pdf'])
  })
})

describe('a preview', () => {
  const doc = (n: number, name: string, type: string): ThingDocument => ({
    ...manual,
    id: `019f0000-0000-7000-8000-0000000000e${n}`,
    name,
    kind: null,
    content_type: type,
    download_url: `/api/things/${LAMP}/documents/e${n}/file`,
  })
  const row = (name: string) =>
    [...document.body.querySelectorAll('.t-docs__row')]
      .find((node) => node.textContent?.includes(name))
      ?.querySelector('.ik-row__main')
  const dialog = () => document.body.querySelector('dialog[open]')

  // The kit's photo viewer, as the Thing's photos use it: a native <dialog>.
  const viewer = () => document.body.querySelector<HTMLDialogElement>('dialog.ik-photo-viewer')
  const settled = () => new Promise((resolve) => setTimeout(resolve, 300))

  it('opens a picture in the shared image viewer, paging through the pictures only', async () => {
    const receipt = doc(1, 'Receipt.jpg', 'image/jpeg')
    const plate = doc(4, 'Plate.png', 'image/png')
    api.documents.mockResolvedValue({ items: [receipt, manual, plate], limit: 50 })
    // The server's blob as it came; the viewer's copy is labelled by the allowlist.
    api.fileBlob.mockResolvedValue(new Blob(['jpeg']))
    const made: Blob[] = []
    vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
      made.push(blob as Blob)
      return `blob:doc-${made.length}`
    })
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    vi.spyOn(HTMLImageElement.prototype, 'decode').mockResolvedValue(undefined)
    const open = vi.spyOn(window, 'open')
    await openDocumentsNamed('Receipt.jpg')
    await press(row('Receipt.jpg'))
    await settled()

    expect(open).not.toHaveBeenCalled()
    expect(viewer()?.open).toBe(true)
    expect(viewer()?.getAttribute('aria-label')).toBe('Pictures in Documents')
    expect(viewer()?.textContent).toContain('Receipt.jpg')
    // Two pictures: the PDF is not among them.
    expect(viewer()?.textContent).toMatch(/1\s*\/\s*2/)
    expect(api.fileBlob).toHaveBeenCalledWith(receipt.download_url)
    // Labelled by the allowlist (the neighbour may be preloaded too).
    expect(made.some((blob) => blob.type === 'image/jpeg')).toBe(true)
    expect(made.every((blob) => ['image/jpeg', 'image/png'].includes(blob.type))).toBe(true)
    const image = viewer()?.querySelector('img[src^="blob:"]')
    expect(image).not.toBeNull()
    // No old-style dialog with its own <img>.
    expect(document.body.querySelector('.d-preview__image')).toBeNull()

    expect(runtime.downloadBlob).not.toHaveBeenCalled()
    viewer()?.querySelector<HTMLButtonElement>('[aria-label="Download"]')?.click()
    await flushPromises()
    expect(runtime.downloadBlob).toHaveBeenCalledWith(expect.any(Blob), 'Receipt.jpg')
  })

  it('never hands the viewer an image type outside the allowlist', async () => {
    const icon = doc(5, 'Logo.svg', 'image/svg+xml')
    api.documents.mockResolvedValue({ items: [icon], limit: 50 })
    api.fileBlob.mockResolvedValue(
      new Blob(['<svg xmlns="http://www.w3.org/2000/svg"><script>parent.pwned=1</script></svg>'], {
        type: 'image/svg+xml',
      }),
    )
    const made: Blob[] = []
    vi.spyOn(URL, 'createObjectURL').mockImplementation((blob) => {
      made.push(blob as Blob)
      return `blob:doc-${made.length}`
    })
    vi.spyOn(URL, 'revokeObjectURL').mockImplementation(() => {})
    await openDocumentsNamed('Logo.svg')
    await press(row('Logo.svg'))
    await settled()
    // Whatever reached the page as a URL is not SVG: rasterized (in a browser)
    // or refused (here, where there is no canvas); never inlined markup.
    for (const node of document.body.querySelectorAll('img')) {
      const index = Number(node.getAttribute('src')?.replace('blob:doc-', '')) - 1
      expect(made[index]?.type).not.toBe('image/svg+xml')
    }
    expect(document.body.querySelector('svg script, iframe, object, embed')).toBeNull()
    expect((window as unknown as { pwned?: number }).pwned).toBeUndefined()
  })

  it('shows a text file as its text', async () => {
    api.documents.mockResolvedValue({ items: [doc(2, 'Notes.txt', 'text/plain')], limit: 50 })
    api.fileBlob.mockResolvedValue(new Blob(['Torque: 25 Nm'], { type: 'text/plain' }))
    await openDocumentsNamed('Notes.txt')
    await press(row('Notes.txt'))
    expect(dialog()?.querySelector('pre')?.textContent).toBe('Torque: 25 Nm')
  })

  it('says so in the viewer when the picture cannot be read', async () => {
    api.documents.mockResolvedValue({ items: [doc(3, 'Photo.png', 'image/png')], limit: 50 })
    api.fileBlob.mockRejectedValue(new Error('offline'))
    await openDocumentsNamed('Photo.png')
    await press(row('Photo.png'))
    await settled()
    expect(viewer()?.textContent).toContain('The image could not be loaded.')
    expect(viewer()?.querySelector('img[src^="blob:"]')).toBeNull()
  })

  it('says so in the dialog when a text file cannot be read', async () => {
    api.documents.mockResolvedValue({ items: [doc(6, 'Notes.txt', 'text/plain')], limit: 50 })
    api.fileBlob.mockRejectedValue(new Error('offline'))
    await openDocumentsNamed('Notes.txt')
    await press(row('Notes.txt'))
    expect(dialog()?.querySelector('.ik-notice--error')).not.toBeNull()
  })
})
