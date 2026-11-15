// A document row downloads the file when the row is clicked; its ⋮ menu is a
// separate control: opening it, renaming or deleting never downloads. Delete
// asks once, in a dialog that names the file.
import { ConfirmHost } from '@inator/ui-kit/v2'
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
vi.mock('@inator/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/runtime')>()),
  ...runtime,
}))

import ThingDocuments from '../../src/components/ThingDocuments.vue'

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

async function openDocuments() {
  wrapper = mount(
    {
      components: { ThingDocuments, ConfirmHost },
      template: `<ThingDocuments thing-id="${LAMP}" /><ConfirmHost />`,
    },
    { attachTo: document.body, global: { stubs: { transition: false } } },
  )
  await flushPromises()
  expect(document.body.textContent).toContain('Lamp manual.pdf')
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
  it('downloads once when the row itself is clicked', async () => {
    await openDocuments()
    await press(document.body.querySelector('.t-docs__row .ik-row__main'))

    expect(api.fileBlob).toHaveBeenCalledTimes(1)
    expect(api.fileBlob).toHaveBeenCalledWith(manual.download_url)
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
