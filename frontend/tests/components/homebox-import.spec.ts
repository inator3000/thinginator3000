// Things → Import…: the import types first, then Homebox's flow: upload, preview
// with the asset-id choice, start, progress polled until done; an unfinished
// import comes back when the dialog opens again; editors are told they cannot import.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { useDateTimePreferences } from '@inator/ui-kit/v2'
import type { ThingEvent, ThingImport } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  imports: vi.fn(),
  importStatus: vi.fn(),
  uploadHomeboxExport: vi.fn(),
  startImport: vi.fn(),
  deleteImport: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { ApiError } from '@inator/ui-kit/api'
import ImportFlow from '../../src/components/ImportFlow.vue'
import ImportModal from '../../src/components/ImportModal.vue'
import { countsText, progressPercent } from '../../src/lib/imports'
import { describeEvent } from '../../src/lib/thingEvents'
import { whenText } from '../../src/lib/things'
import { historyRows } from '../../src/lib/history'

const ID = '019f0000-0000-7000-8000-0000000000a1'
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
  warnings: [],
}

function job(overrides: Partial<ThingImport> = {}): ThingImport {
  return {
    id: ID,
    source: 'homebox',
    status: 'ready',
    file_name: 'export.zip',
    size_bytes: 108 * 1024 * 1024,
    conflict_policy: 'renumber',
    currency: null,
    tags: [],
    destination_id: null,
    preview: {
      counts: { places: 2, things: 5, photos: 4, documents: 1, tags: 2, maintenance: 1 },
      new_tags: 1,
      already_imported: 0,
      asset_id_conflicts: 3,
      known_things: 0,
      custom_fields: 2,
      skipped_thumbnails: 4,
      exported_at: '2026-10-19T14:47:37Z',
      warnings: [
        { code: 'custom_type', message: 'Homebox type “test” is not carried over', count: 1 },
      ],
    },
    result: { ...emptyResult },
    done: 0,
    total: 7,
    error: null,
    created_at: '2026-10-19T15:00:00Z',
    finished_at: null,
    ...overrides,
  }
}

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  api.tags.mockResolvedValue([{ id: 't1', name: 'Garage' }])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.clearAllMocks()
  vi.useRealTimers()
  document.body.innerHTML = ''
})

function button(label: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll('button')].find(
    (element) => element.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found as HTMLButtonElement
}

async function pick(file: File) {
  const input = document.body.querySelector('input[type="file"]') as HTMLInputElement
  Object.defineProperty(input, 'files', { value: [file], configurable: true })
  input.dispatchEvent(new Event('change'))
  await flushPromises()
}

describe('the Homebox import card', () => {
  it('uploads the export, previews it, imports it and follows the progress', async () => {
    vi.useFakeTimers()
    api.imports.mockResolvedValue({ items: [] })
    api.uploadHomeboxExport.mockResolvedValue(job())
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    api.importStatus
      .mockResolvedValueOnce(
        job({ status: 'running', done: 3, result: { ...emptyResult, things: 2 } }),
      )
      .mockResolvedValueOnce(
        job({
          status: 'done',
          done: 7,
          result: {
            ...emptyResult,
            places: 2,
            things: 5,
            photos: 3,
            documents: 1,
            renumbered: 3,
            files_skipped: 1,
            warnings: [{ code: 'file_skipped', message: 'Camera: “x.heic” — skipped', count: 1 }],
          },
        }),
      )
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()

    expect(button('Upload and preview').disabled).toBe(true)
    const file = new File(['PK'], 'export.zip', { type: 'application/zip' })
    await pick(file)
    button('Upload and preview').click()
    await flushPromises()
    expect(api.uploadHomeboxExport).toHaveBeenCalledExactlyOnceWith(file)

    const text = () => document.body.textContent ?? ''
    expect(text()).toContain('Skip existing (by asset id)')
    // Its numbers are Homebox's own: the same number is no sign of the same thing.
    expect(text()).toContain('7 new, 3 of them with new asset ids')
    expect(text()).toContain('Homebox type “test” is not carried over')
    expect(text()).toContain('the imported ones get the next free numbers')
    button('Import').click()
    await flushPromises()
    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(ID, {
      conflict_policy: 'renumber',
      currency: 'UAH',
      tags: ['homebox'],
    })
    // The first look comes at once, then one every 1.5 s.
    await vi.advanceTimersByTimeAsync(0)
    expect(text()).toContain('3 of 7')
    await vi.advanceTimersByTimeAsync(1500)
    expect(text()).toContain('Imported 2 places, 5 things, 3 photos, 1 document.')
    expect(text()).toContain('3 things got new asset ids')
    expect(text()).toContain('1 file skipped')
    expect(text()).toContain('Camera: “x.heic” — skipped')
    // Done: no more polling.
    await vi.advanceTimersByTimeAsync(5000)
    expect(api.importStatus).toHaveBeenCalledTimes(2)
  })

  it('stops polling with the card, even with a poll in flight', async () => {
    vi.useFakeTimers()
    let answer: (value: ThingImport) => void = () => {}
    api.imports.mockResolvedValue({ items: [job({ status: 'running', done: 1 })] })
    api.importStatus.mockImplementation(
      () => new Promise<ThingImport>((resolve) => (answer = resolve)),
    )
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(0)
    expect(api.importStatus).toHaveBeenCalledTimes(1)
    wrapper.unmount()
    wrapper = undefined
    answer(job({ status: 'running', done: 2 }))
    await vi.advanceTimersByTimeAsync(15_000)
    expect(api.importStatus).toHaveBeenCalledTimes(1)
  })

  it('sends the skip choice when the owner ticks Skip existing', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'done', done: 7 }))
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()
    const skip = [...document.body.querySelectorAll('label')]
      .find((element) => element.textContent?.includes('Skip existing (by asset id)'))
      ?.querySelector('input') as HTMLInputElement
    expect(skip.checked).toBe(false)
    skip.click()
    await flushPromises()
    button('Import').click()
    await flushPromises()
    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(
      ID,
      expect.objectContaining({ conflict_policy: 'skip' }),
    )
  })

  it('offers to carry on with an import that stopped', async () => {
    api.imports.mockResolvedValue({
      items: [
        job({ status: 'failed', done: 4, error: 'The import stopped on an unexpected error' }),
      ],
    })
    api.startImport.mockResolvedValue(job({ status: 'queued', done: 4 }))
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).toContain('stopped after 4 of 7')
    button('Carry on').click()
    await flushPromises()
    // The currency and tags it started with stay.
    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(ID, { conflict_policy: 'renumber' })
  })

  it('imports in the currency and with the tags the owner picks', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()
    const selects = wrapper.findAllComponents({ name: 'ComboBox' })
    const named = (label: string) =>
      selects.find((select) => select.find('input').attributes('aria-label') === label)
    const currency = named('Prices are in')
    expect(currency?.props('modelValue')).toBe('UAH')
    currency?.vm.$emit('update:modelValue', 'USD')
    const tags = named('Tag imported things')
    expect(tags?.props('modelValue')).toEqual(['homebox'])
    tags?.vm.$emit('update:modelValue', ['homebox', 'Garage'])
    await flushPromises()
    button('Import').click()
    await flushPromises()
    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(ID, {
      conflict_policy: 'renumber',
      currency: 'USD',
      tags: ['homebox', 'Garage'],
    })
  })

  it('stays away for members who may not import', async () => {
    api.imports.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 403 }),
        'Workspace role does not permit',
        {},
        'GET',
      ),
    )
    wrapper = mount(ImportFlow, { attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).toContain("Only the workspace's owners can import.")
    expect(document.body.querySelector('input[type="file"]')).toBeNull()
  })
})

describe('the import dialog', () => {
  function rows() {
    return [...document.body.querySelectorAll('[role="listitem"]')].map((row) =>
      row.textContent?.trim(),
    )
  }

  it("asks what is imported first, then runs that source's flow", async () => {
    api.imports.mockResolvedValue({ items: [] })
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).toContain('What do you import?')
    expect(rows()).toHaveLength(2)
    expect(rows()[0]).toContain('Homebox export (.zip)')
    ;(document.body.querySelector('[role="listitem"] button') as HTMLElement).click()
    await flushPromises()
    expect(document.body.textContent).toContain('Import from Homebox')
    expect(document.body.querySelector('input[type="file"]')).not.toBeNull()
    button('Back').click()
    await flushPromises()
    expect(document.body.textContent).toContain('What do you import?')
  })

  it('opens again on an import that is still running', async () => {
    vi.useFakeTimers()
    api.imports.mockResolvedValue({ items: [job({ status: 'running', done: 3 })] })
    api.importStatus.mockResolvedValue(job({ status: 'running', done: 5 }))
    wrapper = mount(ImportModal, { props: { show: false }, attachTo: document.body })
    await wrapper.setProps({ show: true })
    await flushPromises()
    expect(document.body.textContent).not.toContain('What do you import?')
    expect(document.body.textContent).toContain('Importing…')
    await vi.advanceTimersByTimeAsync(0)
    expect(document.body.textContent).toContain('5 of 7')
    expect(api.importStatus).toHaveBeenCalled()
  })

  it('opens again on a previewed import and on one that stopped', async () => {
    api.imports.mockResolvedValue({ items: [job({ status: 'ready' })] })
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).not.toContain('What do you import?')
    expect(document.body.textContent).toContain('Prices are in')
    wrapper.unmount()
    document.body.innerHTML = ''

    api.imports.mockResolvedValue({ items: [job({ status: 'failed', done: 4, error: 'Stopped' })] })
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    expect(document.body.textContent).not.toContain('What do you import?')
    expect(button('Carry on')).toBeTruthy()
  })

  it('keeps the flow’s actions in the dialog’s footer', async () => {
    api.imports.mockResolvedValue({ items: [job({ status: 'ready' })] })
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    expect(button('Import').closest('[id^="import-footer-"]')).not.toBeNull()
    expect(button('Discard').closest('[id^="import-footer-"]')).not.toBeNull()
  })

  it('cannot be dismissed while an upload or a start is out', async () => {
    api.imports.mockResolvedValue({ items: [] })
    let finish: (value: ThingImport) => void = () => {}
    api.uploadHomeboxExport.mockImplementation(
      () => new Promise<ThingImport>((resolve) => (finish = resolve)),
    )
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    ;(document.body.querySelector('[role="listitem"] button') as HTMLElement).click()
    await flushPromises()
    await pick(new File(['zip'], 'export.zip', { type: 'application/zip' }))
    // Escape (the browser's `cancel` on a native dialog) and the header's close
    // button, as a user tries them; counts the closes asked for. While busy the
    // × is disabled.
    const closes = () => (wrapper!.emitted('update:show') ?? []).filter(([value]) => !value).length
    const closeButton = () =>
      document.body.querySelector<HTMLElement>('.ik-modal__header .ik-modal__close:not([disabled])')
    async function tryToClose() {
      document.body
        .querySelector('dialog.ik-modal[open]')
        ?.dispatchEvent(new Event('cancel', { cancelable: true }))
      closeButton()?.click()
      await flushPromises()
    }
    expect(closeButton()).not.toBeNull()
    button('Upload and preview').click()
    await flushPromises()
    expect(closeButton()).toBeNull()
    await tryToClose()
    expect(closes()).toBe(0)
    finish(job())
    await flushPromises()
    expect(closeButton()).not.toBeNull()

    // Starting it holds the modal the same way until the answer comes.
    let started: (value: ThingImport) => void = () => {}
    api.startImport.mockImplementation(
      () => new Promise<ThingImport>((resolve) => (started = resolve)),
    )
    button('Import').click()
    await flushPromises()
    await tryToClose()
    expect(closes()).toBe(0)
    started(job({ status: 'queued' }))
    await flushPromises()
    await tryToClose()
    expect(closes()).toBe(1)
  })

  it('tells the page when an import it follows is done', async () => {
    vi.useFakeTimers()
    api.imports.mockResolvedValue({ items: [job({ status: 'running', done: 3 })] })
    api.importStatus.mockResolvedValue(job({ status: 'done', done: 7 }))
    wrapper = mount(ImportModal, { props: { show: true }, attachTo: document.body })
    await flushPromises()
    await vi.advanceTimersByTimeAsync(0)
    await flushPromises()
    expect(wrapper.emitted('imported')).toHaveLength(1)
  })
})

// A Thing from Homebox keeps the day Homebox made it, and says the day it came here.
describe('an imported Thing in the history', () => {
  // The import wrote the entry on 10 Nov 2026: the server's UUIDv7 id holds that time.
  const written = Date.UTC(2026, 10, 10, 9, 15).toString(16).padStart(12, '0')
  const entry: ThingEvent = {
    id: `${written.slice(0, 8)}-${written.slice(8)}-7000-8000-000000000001`,
    thing_id: '019f0000-0000-7000-8000-0000000000b1',
    event_type: 'created',
    payload: { asset_id: 7, source: 'homebox', parent: { id: 'p', name: 'Garage' } },
    save_id: null,
    created_at: '2024-10-15T08:00:00Z',
    created_by_id: null,
  }

  it('says when it was created in Homebox and when it was imported', () => {
    const [row] = historyRows([entry], false).rows
    expect(row?.title).toBe('Created in Homebox as 000-007')
    expect(row?.meta).toBe('Imported 10 Nov 2026 · in Garage')
    // The row stands on the day Homebox made it.
    expect(whenText(row?.at ?? '', new Date(2026, 10, 10, 12))).toBe('15 Oct 2024')
  })

  it("says the day it was imported on the account's zone's clock", () => {
    // Written at 22:30 UTC on 10 Nov: the 11th in Kyiv, the tests' zone, still the 10th in UTC.
    const late = Date.UTC(2026, 10, 10, 22, 30).toString(16).padStart(12, '0')
    const id = `${late.slice(0, 8)}-${late.slice(8)}-7000-8000-000000000001`
    const prefs = useDateTimePreferences()
    expect(historyRows([{ ...entry, id }], false).rows[0]?.meta).toBe(
      'Imported 11 Nov 2026 · in Garage',
    )
    prefs.timeZone.value = 'UTC'
    try {
      expect(historyRows([{ ...entry, id }], false).rows[0]?.meta).toBe(
        'Imported 10 Nov 2026 · in Garage',
      )
    } finally {
      prefs.timeZone.value = null
    }
  })

  it('takes the day it came here from the entry, when the import wrote it there', () => {
    const [row] = historyRows(
      [{ ...entry, payload: { ...entry.payload, imported_at: '2026-03-02T08:00:00+00:00' } }],
      false,
    ).rows
    expect(row?.meta).toBe('Imported 2 Mar 2026 · in Garage')
  })

  // An import of a Thinginator export (a restore) writes the whole history
  // again: the ids then hold the day of the restore, not of the Homebox import.
  it('reads no day from the ids of a history an export import wrote again', () => {
    const restored: ThingEvent = {
      ...entry,
      id: '019f0000-0000-7000-8000-000000000009',
      event_type: 'imported',
      payload: { source: 'thinginator' },
      created_at: '2026-11-11T08:00:00Z',
    }
    const rows = historyRows([restored, entry], false).rows
    expect(rows[1]?.title).toBe('Created in Homebox as 000-007')
    expect(rows[1]?.meta).toBe('in Garage')
  })

  it('says only what it knows of an entry whose id holds no time', () => {
    const view = describeEvent({ ...entry, id: 'not-a-uuid' })
    expect(view.title).toBe('Created in Homebox as 000-007')
    expect(view.meta).toBe('in Garage')
  })

  it('leaves a Thing added here as it was', () => {
    expect(describeEvent({ ...entry, payload: { asset_id: 7 } }).title).toBe('Added as 000-007')
  })
})

describe('import texts', () => {
  it('names only what is there', () => {
    expect(countsText({ places: 1, things: 0, photos: 12 }, ['places', 'things', 'photos'])).toBe(
      '1 place, 12 photos',
    )
    expect(countsText({ places: 0 }, ['places'])).toBe('nothing')
    expect(progressPercent({ done: 2, total: 3 })).toBe(66)
    expect(progressPercent({ done: 0, total: 0 })).toBe(0)
  })

  it('tells imported Things and their maintenance in the history', () => {
    expect(
      describeEvent({ event_type: 'created', payload: { asset_id: 7, source: 'homebox' } }).title,
    ).toBe('Created in Homebox as 000-007')
    expect(
      describeEvent({
        event_type: 'maintenance',
        payload: { name: 'New brushes', description: 'Both sides', cost: '12.50', currency: 'EUR' },
      }),
    ).toEqual({
      kind: 'maintenance',
      title: 'Maintenance: New brushes',
      meta: 'Both sides, cost €12.50',
    })
    expect(
      describeEvent({ event_type: 'maintenance', payload: { name: 'Oil', scheduled: true } }).title,
    ).toBe('Planned maintenance: Oil')
  })
})
