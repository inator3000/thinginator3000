// Ctrl+S (⌘S) presses Save where a form has one, instead of the browser's
// "Save page": a Thing being edited, Add thing for a new one, a class in its
// editor. With nothing to save the key still does not reach the browser, and
// saves nothing; the button's tooltip names the key. A dialog's Save is
// pressed only while the focus is in that dialog, a page's only while no
// dialog has it. In a dialog with no Save the key does nothing at all; only a
// page with no Save leaves it to the browser.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(),
  updateThing: vi.fn(async (_id: string, body: Record<string, unknown>) => ({ ...lamp, ...body })),
  getClass: vi.fn(),
  updateClass: vi.fn(async (_id: string, body: Record<string, unknown>) => ({
    ...processor,
    ...body,
  })),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
  updateDocument: vi.fn(async () => ({})),
  uploadDocument: vi.fn(async () => ({})),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DocumentModal from '../../src/components/DocumentModal.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import { listenForSaveShortcut } from '../../src/lib/saveShortcut'
import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

const lamp = {
  id: 't-lamp',
  parent_id: null,
  name: 'Lamp',
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'IKEA',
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
  purchase_shown: true,
  slot: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const CPU = '019f0000-0000-7000-8000-0000000000c1'
const processor = {
  id: CPU,
  name: 'Processor',
  description: null,
  fields: [],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const show = ref(false)
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(thing: Record<string, unknown> | null) {
  show.value = false
  const Host = defineComponent({
    setup: () => () =>
      h(ThingFormModal, {
        show: show.value,
        thing,
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

async function openClassEditor() {
  api.getClass.mockResolvedValue(processor)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${CPU}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

function inputNear(label: string, root: ParentNode = document.body) {
  const field = [...root.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return field?.querySelector<HTMLInputElement>('input, textarea')
}

async function type(input: HTMLInputElement | null | undefined, value: string) {
  if (!input) throw new Error('no such field')
  input.focus()
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

const button = (label: string) =>
  [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === label)

/** Ctrl+S (or ⌘S) where the focus is; whether the browser would still save the page. */
async function pressSave(on: Element | null | undefined, keys = { ctrlKey: true }) {
  const event = new KeyboardEvent('keydown', {
    key: 's',
    code: 'KeyS',
    bubbles: true,
    cancelable: true,
    ...keys,
  })
  ;(on ?? document.body).dispatchEvent(event)
  await flushPromises()
  return event.defaultPrevented
}

describe('Ctrl+S in the Thing form', () => {
  it('saves an edit, as Save does, and keeps the browser from saving the page', async () => {
    await openForm(lamp)
    const name = inputNear('Name')
    await type(name, 'Desk lamp')
    expect(await pressSave(name)).toBe(true)
    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.updateThing.mock.calls[0]?.[1]).toMatchObject({ name: 'Desk lamp' })
    expect(show.value).toBe(false)
  })

  it('takes ⌘S too', async () => {
    await openForm(lamp)
    const name = inputNear('Name')
    await type(name, 'Desk lamp')
    expect(await pressSave(name, { metaKey: true } as never)).toBe(true)
    expect(api.updateThing).toHaveBeenCalledOnce()
  })

  it('saves nothing with nothing changed, and still keeps the page from being saved', async () => {
    await openForm(lamp)
    expect(await pressSave(inputNear('Name'))).toBe(true)
    expect(api.updateThing).not.toHaveBeenCalled()
    expect(show.value).toBe(true)
  })

  it('names the key in the Save button’s tooltip', async () => {
    await openForm(lamp)
    expect(button('Save')?.getAttribute('title')).toMatch(/^Save \((Ctrl\+S|⌘S)\)$/)
  })

  it('adds the Thing in the Add thing dialog, as Add thing does', async () => {
    api.createThing.mockResolvedValue({ ...lamp, id: 't-new', name: 'Desk lamp' })
    await openForm(null)
    const name = inputNear('Name')
    await type(name, 'Desk lamp')
    expect(await pressSave(name)).toBe(true)
    expect(api.createThing).toHaveBeenCalledOnce()
    const byKey = api.createThing.mock.calls[0]
    expect(byKey?.[0]).toMatchObject({ name: 'Desk lamp' })
    expect(show.value).toBe(false)

    // The click sends the very same request.
    wrapper?.unmount()
    document.body.innerHTML = ''
    api.createThing.mockClear()
    await openForm(null)
    await type(inputNear('Name'), 'Desk lamp')
    button('Add thing')?.click()
    await flushPromises()
    expect(api.createThing.mock.calls).toEqual([byKey])
  })

  it('shows what is wrong in the Add thing dialog, as the click does', async () => {
    await openForm(null)
    const price = inputNear('Price')
    await type(price, 'abc')
    const invalid = () => document.querySelector('dialog[open] [aria-invalid="true"]')
    expect(invalid()).toBeNull()
    expect(await pressSave(price)).toBe(true)
    expect(api.createThing).not.toHaveBeenCalled()
    expect(show.value).toBe(true)
    expect(invalid()).not.toBeNull()
  })

  it('adds a thing with nothing typed: its class’s template names it', async () => {
    await openForm(null)
    const name = inputNear('Name')
    name?.focus()
    expect(await pressSave(name)).toBe(true)
    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ name: null })
  })

  it('names the key in the Add thing button’s tooltip', async () => {
    await openForm(null)
    expect(button('Add thing')?.getAttribute('title')).toMatch(/^Add thing \((Ctrl\+S|⌘S)\)$/)
  })

  it('leaves Ctrl+Shift+S alone', async () => {
    await openForm(lamp)
    const name = inputNear('Name')
    await type(name, 'Desk lamp')
    expect(await pressSave(name, { ctrlKey: true, shiftKey: true } as never)).toBe(false)
    expect(api.updateThing).not.toHaveBeenCalled()
  })
})

describe('Ctrl+S in a document’s dialog', () => {
  const manual = { id: 'd1', name: 'Manual.pdf', kind: 'manual' }

  async function openDocument(document: Record<string, unknown> | null) {
    wrapper = mount(DocumentModal, {
      props: { thingId: 't-lamp', document: document as never, show: false },
      attachTo: globalThis.document.body,
    })
    await wrapper.setProps({ show: true })
    await flushPromises()
  }

  it('saves a renamed document as Save does, and nothing while unchanged', async () => {
    await openDocument(manual)
    const name = globalThis.document.querySelector<HTMLInputElement>(
      'dialog[open] input:not([type="file"])',
    )
    expect(await pressSave(name)).toBe(true)
    expect(api.updateDocument).not.toHaveBeenCalled()
    await type(name, 'Lamp manual.pdf')
    await pressSave(name)
    expect(api.updateDocument).toHaveBeenCalledExactlyOnceWith('t-lamp', 'd1', {
      name: 'Lamp manual.pdf',
      kind: 'manual',
    })
  })

  it('adds nothing when adding one, which has no Save, and does not save the page either', async () => {
    await openDocument(null)
    expect(await pressSave(globalThis.document.querySelector('dialog[open] input'))).toBe(true)
    expect(api.uploadDocument).not.toHaveBeenCalled()
  })
})

describe('Ctrl+S with no form on screen', () => {
  // As the app starts it: before any form is mounted.
  beforeEach(() => listenForSaveShortcut())

  it('does nothing in a dialog without a Save, the page not saved either', async () => {
    const dialog = document.createElement('dialog')
    dialog.setAttribute('open', '')
    const field = document.createElement('input')
    dialog.append(field)
    document.body.append(dialog)
    field.focus()
    expect(await pressSave(field)).toBe(true)
    expect(api.createThing).not.toHaveBeenCalled()
    expect(api.updateThing).not.toHaveBeenCalled()
  })

  it('leaves the key to the browser on a page without a form', async () => {
    const field = document.createElement('input')
    document.body.append(field)
    field.focus()
    expect(await pressSave(field)).toBe(false)
  })
})

describe('Ctrl+S in the class editor', () => {
  it('saves the class, as Save changes does', async () => {
    await openClassEditor()
    const name = inputNear('Name')
    await type(name, 'CPU')
    expect(await pressSave(name)).toBe(true)
    expect(api.updateClass).toHaveBeenCalledOnce()
    expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({ name: 'CPU' })
    expect(button('Save changes')?.getAttribute('title')).toMatch(/^Save changes \(/)
  })

  it('does not save the page behind a dialog the focus is in, nor the browser’s page', async () => {
    await openClassEditor()
    await type(inputNear('Name'), 'CPU')
    // Any dialog over the page with the focus in it, such as one with no Save.
    const dialog = document.createElement('dialog')
    dialog.setAttribute('open', '')
    const field = document.createElement('input')
    dialog.append(field)
    document.body.append(dialog)
    field.focus()
    expect(await pressSave(field)).toBe(true)
    expect(api.updateClass).not.toHaveBeenCalled()
  })
})
