// Import → Thinginator export: where it differs from Homebox's flow, and how a
// history brought along reads.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const PLACE = '019a0000-0000-7000-8000-000000000002'

const api = vi.hoisted(() => ({
  imports: vi.fn(),
  importStatus: vi.fn(),
  uploadHomeboxExport: vi.fn(),
  uploadThinginatorExport: vi.fn(),
  startImport: vi.fn(),
  deleteImport: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
  placeTree: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ImportFlow from '../../src/components/ImportFlow.vue'
import ImportModal from '../../src/components/ImportModal.vue'
import { ID, emptyResult, job } from './import-job'
import { describeEvent } from '../../src/lib/thingEvents'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.placeTree.mockResolvedValue({
    items: [{ id: PLACE, name: 'Сарай', parent_id: null }],
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

function button(label: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll('button')].find(
    (element) => element.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found as HTMLButtonElement
}

const text = () => document.body.textContent ?? ''

describe('the Thinginator import', () => {
  it('uploads to its own route and says what the export becomes here', async () => {
    api.imports.mockResolvedValue({ items: [] })
    api.uploadThinginatorExport.mockResolvedValue(job())
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()
    expect(text()).toContain('In another Thinginator')

    const file = new File(['PK'], 'gift.zip', { type: 'application/zip' })
    const input = document.body.querySelector('input[type="file"]') as HTMLInputElement
    Object.defineProperty(input, 'files', { value: [file], configurable: true })
    input.dispatchEvent(new Event('change'))
    await flushPromises()
    button('Upload and preview').click()
    await flushPromises()

    expect(api.uploadThinginatorExport).toHaveBeenCalledExactlyOnceWith(file)
    expect(api.uploadHomeboxExport).not.toHaveBeenCalled()
    expect(text()).toContain('History')
    expect(text()).toContain('2 new classes, 1 class is already here')
    expect(text()).toContain('Сервер has other fields than yours: it comes as Сервер (2)')
    // Offered as for Homebox; another workspace's numbers say nothing of what is here.
    expect(text()).toContain('Skip existing (by asset id)')
    expect(text()).toContain('4 new, 2 of them with new asset ids')
    // Homebox's questions do not apply: its prices name their currency.
    expect(text()).not.toContain('Prices are in')
    expect(text()).toContain('Put it in')
  })

  it('starts at the top level, with no currency or suggested tags', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    button('Import').click()
    await flushPromises()

    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(ID, {
      conflict_policy: 'renumber',
      destination_id: null,
      tags: [],
    })
  })

  it('suggests no run tag after an upload either', async () => {
    api.imports.mockResolvedValue({ items: [] })
    api.uploadThinginatorExport.mockResolvedValue(job())
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()
    const file = new File(['PK'], 'gift.zip', { type: 'application/zip' })
    const input = document.body.querySelector('input[type="file"]') as HTMLInputElement
    Object.defineProperty(input, 'files', { value: [file], configurable: true })
    input.dispatchEvent(new Event('change'))
    await flushPromises()
    button('Upload and preview').click()
    await flushPromises()

    button('Import').click()
    await flushPromises()

    expect(api.startImport.mock.calls[0][1].tags).toEqual([])
  })

  it('opens again on its own import, named as it is, with no run tag', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('Import a Thinginator export')
    button('Import').click()
    await flushPromises()

    expect(api.startImport.mock.calls[0][1].tags).toEqual([])
    expect(api.startImport.mock.calls[0][1].destination_id).toBeNull()
  })

  it('asks for the export by its own name', async () => {
    api.imports.mockResolvedValue({ items: [] })
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    const rows = [...document.body.querySelectorAll('[role="listitem"] button')] as HTMLElement[]
    expect(rows[1].textContent).toContain('Thinginator export (.zip)')

    rows[1].click()
    await flushPromises()

    expect(text()).toContain('Import a Thinginator export')
    expect(text()).toContain('In another Thinginator')
  })

  it('says what changes in the built-in fields, only when something does', async () => {
    const ready = job()
    ready.preview.builtin = [
      { block: 'Details', fields: ['Прошивка', 'Вага'], hidden: ['Model'] },
      { block: 'Purchase & warranty', fields: [], hidden: ['Shop'] },
      { block: 'Other', fields: ['Колір'], hidden: [] },
    ]
    api.imports.mockResolvedValue({ items: [ready] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    const facts = [...document.body.querySelectorAll('.t-import__facts li')].map((item) =>
      item.textContent?.trim(),
    )
    expect(facts).toEqual([
      'Сервер has other fields than yours: it comes as Сервер (2)',
      'Details: adds Прошивка, Вага; hides Model',
      'Purchase & warranty: hides Shop',
      'Other: adds Колір',
    ])
    expect(text()).toContain("This workspace's built-in fields change")
  })

  it('says what changes in the built-in fields of an export with no classes', async () => {
    const ready = job()
    ready.preview.classes = []
    ready.preview.builtin = [{ block: 'Details', fields: ['Вага'], hidden: [] }]
    api.imports.mockResolvedValue({ items: [ready] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('Details: adds Вага')
    expect(text()).not.toContain('Classes:')
  })

  it('has no word on built-in fields when none change', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('Classes:')
    expect(text()).not.toContain('built-in fields')
  })

  it('stays silent on built-in fields, and on classes when an export has none', async () => {
    const ready = job()
    ready.preview.classes = []
    api.imports.mockResolvedValue({ items: [ready] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).not.toContain('built-in fields')
    expect(text()).not.toContain('Classes:')
  })

  it('counts the history while it runs and when it is done', async () => {
    const result = { ...emptyResult, things: 2, history: 5 }
    api.imports.mockResolvedValue({ items: [job({ status: 'running', done: 2, result })] })
    api.importStatus.mockResolvedValue(job({ status: 'running', done: 2, result }))
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()
    expect(text()).toContain('2 things, 5 history entries so far')
    wrapper.unmount()
    document.body.innerHTML = ''

    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'done', result }))
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()
    button('Import').click()
    await flushPromises()
    expect(text()).toContain('2 things, 5 history entries')
  })

  it('offers the places to put it in', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    const select = wrapper.findComponent({ name: 'ComboBox' })
    expect(select.props('options')).toEqual([
      { label: 'Top level', value: '' },
      { label: 'Сарай', value: PLACE },
    ])
    select.vm.$emit('update:modelValue', PLACE)
    await flushPromises()
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    button('Import').click()
    await flushPromises()

    expect(api.startImport.mock.calls[0][1].destination_id).toBe(PLACE)
  })

  it('reports classes and history when it is done', async () => {
    api.imports.mockResolvedValue({
      items: [
        job({
          status: 'failed',
          error: 'x',
          result: { ...emptyResult, things: 2, history: 5, classes_created: 2, classes_matched: 1 },
        }),
      ],
    })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('2 new classes')
    expect(text()).toContain('1 class was already here')
  })

  it('says how many lists come with a workspace export, and what became of them', async () => {
    const ready = job()
    ready.preview.counts = { ...ready.preview.counts, lists: 3 }
    api.imports.mockResolvedValue({ items: [ready] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('Lists: 3 lists.')
    expect(text()).toContain('another one of a taken name gets a number after it')
    wrapper.unmount()

    api.imports.mockResolvedValue({
      items: [
        job({
          status: 'failed',
          error: 'x',
          result: { ...emptyResult, things: 2, lists_created: 2, lists_matched: 1 },
        }),
      ],
    })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).toContain('2 new lists')
    expect(text()).toContain('1 list was already here')
  })

  it('says nothing of lists for an export without them', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    expect(text()).not.toContain('Lists:')
  })
})

describe('a history brought along', () => {
  it('names the import, and the number the Thing had there', () => {
    const view = describeEvent({
      event_type: 'imported',
      payload: { source: 'thinginator', from_asset_id: 5, asset_id: 7 },
    })
    expect(view.title).toBe('Imported from an export')
    expect(view.meta).toBe('was 000-005 there')
    expect(describeEvent({ event_type: 'imported', payload: {} }).meta).toBe('')
  })

  it('reads whatever an entry holds, instead of breaking the page', () => {
    const hostile = [
      { event_type: 'updated', payload: { fields: 5, changes: 'x' } },
      { event_type: 'updated', payload: { tags: 5 } },
      { event_type: 'fields_changed', payload: { changes: 5 } },
      { event_type: 'moved', payload: { from: 5, to: ['x'], slot: 3 } },
      { event_type: 'class_fields_removed', payload: { dropped_values: 5 } },
      { event_type: 'no_such_type', payload: {} },
    ]
    for (const event of hostile) {
      expect(typeof describeEvent(event as never).title).toBe('string')
    }
  })
})
