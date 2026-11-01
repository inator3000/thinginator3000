// Import → Thinginator export: where it differs from Homebox's flow, and how a
// history brought along reads.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ThingImport } from '../../src/api/contracts'

const ID = '019a0000-0000-7000-8000-000000000001'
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
import { describeEvent } from '../../src/lib/things'

const emptyResult = {
  places: 0,
  things: 0,
  photos: 0,
  documents: 0,
  maintenance: 0,
  history: 0,
  classes_created: 0,
  classes_matched: 0,
  tags_created: 0,
  already_imported: 0,
  renumbered: 0,
  skipped_conflicts: 0,
  files_skipped: 0,
  stored_bytes: 0,
  warnings: [],
}

function job(overrides: Partial<ThingImport> = {}): ThingImport {
  return {
    id: ID,
    source: 'thinginator',
    status: 'ready',
    file_name: 'Сервер.zip',
    size_bytes: 1024 * 1024,
    conflict_policy: 'renumber',
    currency: null,
    tags: [],
    destination_id: null,
    preview: {
      counts: {
        places: 1,
        things: 3,
        photos: 2,
        documents: 1,
        tags: 2,
        maintenance: 0,
        history: 9,
      },
      new_tags: 1,
      already_imported: 0,
      asset_id_conflicts: 2,
      custom_fields: 0,
      skipped_thumbnails: 0,
      exported_at: '2026-11-01T10:00:00+00:00',
      warnings: [],
      classes: [
        { exported_name: 'Сервер', name: 'Сервер (2)', matched: false },
        { exported_name: 'Лампа', name: 'Лампа', matched: false },
        { exported_name: 'Пам’ять', name: 'Пам’ять', matched: true },
      ],
      app_version: '0.1.0+1.gabc',
    },
    result: { ...emptyResult },
    done: 0,
    total: 4,
    error: null,
    created_at: '2026-11-01T11:00:00Z',
    finished_at: null,
    ...overrides,
  }
}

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
    expect(text()).toContain('2 asset ids are already taken: those things get the next free')
    // Homebox's questions do not apply: its prices name their currency.
    expect(text()).not.toContain('Prices are in')
    expect(text()).not.toContain('Skip them')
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

  it('offers the places to put it in', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
    await flushPromises()

    const select = wrapper.findComponent({ name: 'FormSelect' })
    expect(select.props('options')).toEqual([
      { label: 'Top level', value: '' },
      { label: 'Сарай', value: PLACE },
    ])
    select.vm.$emit('update:value', PLACE)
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
