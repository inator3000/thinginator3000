// The import card from start to end, whichever export it holds: what each step
// keeps, forgets and says, and what a request that fails leaves on the screen.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ThingImport } from '../../src/api/contracts'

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
import { ID, emptyResult, job } from './import-job'

const PLACE = '019a0000-0000-7000-8000-000000000002'
// What a request that never arrived says.
const FAILED = 'Couldn’t reach the service'

function homebox(overrides: Partial<ThingImport> = {}): ThingImport {
  return job({ source: 'homebox', ...overrides })
}

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  api.imports.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([{ name: 'Гараж' }])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.placeTree.mockResolvedValue({ items: [{ id: PLACE, name: 'Сарай', parent_id: null }] })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.resetAllMocks()
  document.body.innerHTML = ''
})

function button(label: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll('button')].find(
    (element) => element.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found as HTMLButtonElement
}

const text = () => (document.body.textContent ?? '').replace(/\s+/g, ' ')

async function open(source: 'homebox' | 'thinginator' = 'thinginator') {
  wrapper = mount(ImportFlow, { props: { source }, attachTo: document.body })
  await flushPromises()
  return wrapper
}

async function pick() {
  const file = new File(['PK'], 'export.zip', { type: 'application/zip' })
  const input = document.body.querySelector('input[type="file"]') as HTMLInputElement
  Object.defineProperty(input, 'files', { value: [file], configurable: true })
  input.dispatchEvent(new Event('change'))
  await flushPromises()
}

async function click(label: string) {
  button(label).click()
  await flushPromises()
}

const selectNamed = (label: string) =>
  wrapper!
    .findAllComponents({ name: 'ComboBox' })
    .find((item) => item.find('input').attributes('aria-label') === label)
const tagSelect = () => selectNamed('Tag imported things')
/** The "Skip existing (by asset id)" checkbox, if offered. */
const skipBox = () =>
  [...document.body.querySelectorAll<HTMLInputElement>('input[type="checkbox"]')].find((box) =>
    box.closest('label')?.textContent?.includes('Skip existing (by asset id)'),
  ) ?? null

describe('a request that fails', () => {
  it('says the list could not be loaded', async () => {
    api.imports.mockRejectedValue(new Error('down'))
    await open()
    expect(text()).toContain(FAILED)
  })

  it('says the upload failed, and a second try clears it', async () => {
    api.uploadThinginatorExport.mockRejectedValueOnce(new Error('down'))
    await open()
    await pick()
    await click('Upload and preview')
    expect(text()).toContain(FAILED)
    // Not stuck uploading.
    expect(button('Upload and preview').disabled).toBe(false)

    api.uploadThinginatorExport.mockResolvedValue(job())
    await click('Upload and preview')
    expect(text()).not.toContain(FAILED)
    expect(text()).toContain('Сервер.zip')
  })

  it('says the start failed, and a second try clears it', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockRejectedValueOnce(new Error('down'))
    await open()
    await click('Import')
    expect(text()).toContain(FAILED)

    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    await click('Import')
    expect(text()).not.toContain(FAILED)
    expect(text()).toContain('Starting…')
  })

  it('says the discard failed and stays on the preview, and a second try goes back', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.deleteImport.mockRejectedValueOnce(new Error('down'))
    await open()
    await click('Discard')
    expect(api.deleteImport).toHaveBeenCalledExactlyOnceWith(ID)
    expect(text()).toContain(FAILED)
    expect(text()).toContain('Сервер.zip')
    expect(button('Discard').disabled).toBe(false)

    api.deleteImport.mockResolvedValue({ ok: true })
    await click('Discard')
    expect(text()).not.toContain(FAILED)
    expect(text()).toContain('Choose the export ZIP')
  })
})

describe('moving between imports', () => {
  it('asks the page to stay open while a discard is out', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    let answer: (value: { ok: boolean }) => void = () => {}
    api.deleteImport.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    await open()
    // Nothing is out to begin with: said at once.
    expect(wrapper!.emitted('busy')![0]).toEqual([false])

    await click('Discard')
    expect(wrapper!.emitted('busy')!.at(-1)).toEqual([true])
    answer({ ok: true })
    await flushPromises()
    expect(wrapper!.emitted('busy')!.at(-1)).toEqual([false])
  })

  it('tags the import with a picked tag and one typed in and added with Enter', async () => {
    api.imports.mockResolvedValue({ items: [homebox()] })
    api.startImport.mockResolvedValue(homebox({ status: 'queued' }))
    await open('homebox')
    // Through the control itself, after the source's own tag: the first is in
    // the list, the second only
    // exists once it is typed and taken with Enter.
    const input = tagSelect()!.find('input')
    await input.setValue('Гараж')
    await input.trigger('keydown', { key: 'Enter' })
    await input.setValue('Зима')
    await input.trigger('keydown', { key: 'Enter' })
    await flushPromises()
    await click('Import')

    expect(api.startImport.mock.calls[0][1].tags).toEqual(['homebox', 'Гараж', 'Зима'])
  })

  it('forgets the last export’s choices with a new upload', async () => {
    api.imports.mockResolvedValue({ items: [homebox()] })
    api.uploadHomeboxExport.mockResolvedValue(homebox({ id: `${ID.slice(0, -1)}2` }))
    api.deleteImport.mockResolvedValue({ ok: true })
    api.startImport.mockResolvedValue(homebox({ status: 'queued' }))
    await open('homebox')
    selectNamed('Prices are in')!.vm.$emit('update:modelValue', 'USD')
    tagSelect()!.vm.$emit('update:modelValue', ['Гараж'])
    await flushPromises()
    skipBox()!.click()
    await flushPromises()
    expect(skipBox()!.checked).toBe(true)

    await click('Discard')
    expect(button('Upload and preview').disabled).toBe(true)
    await pick()
    await click('Upload and preview')
    await click('Import')

    expect(api.startImport.mock.calls[0][1]).toEqual({
      conflict_policy: 'renumber',
      currency: 'UAH',
      tags: ['homebox'],
    })
  })

  it('forgets the last place too, and the file it uploaded', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.uploadThinginatorExport.mockResolvedValue(job())
    api.deleteImport.mockResolvedValue({ ok: true })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    await open()
    selectNamed('Put it in')!.vm.$emit('update:modelValue', PLACE)
    await flushPromises()
    await click('Discard')
    await pick()
    await click('Upload and preview')
    await click('Discard')
    // The upload's file went with it: nothing to send a second time.
    expect(button('Upload and preview').disabled).toBe(true)
    await pick()
    await click('Upload and preview')
    await click('Import')

    expect(api.startImport.mock.calls[0][1].destination_id).toBeNull()
  })

  it('folds a long list of warnings back after a new upload', async () => {
    const warnings = Array.from({ length: 8 }, (_, n) => ({
      code: 'file_skipped',
      message: `Попередження ${n}`,
      count: 1,
    }))
    const finished = job({ status: 'done', result: { ...emptyResult, warnings } })
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(finished)
    api.uploadThinginatorExport.mockResolvedValue(job())
    await open()
    await click('Import')
    expect(text()).not.toContain('Попередження 7')
    await click('Show all 8')
    expect(text()).toContain('Попередження 7')

    await click('Import another')
    await pick()
    await click('Upload and preview')
    api.startImport.mockResolvedValue(finished)
    await click('Import')

    expect(text()).not.toContain('Попередження 7')
  })

  it('names the last import on the empty card, also after “Import another”', async () => {
    const earlier = job({
      status: 'done',
      finished_at: '2026-10-01T10:00:00Z',
      result: { ...emptyResult, things: 7 },
    })
    api.imports.mockResolvedValue({ items: [earlier] })
    await open()
    expect(text()).toContain('Last import')
    expect(text()).toContain('7 things')

    wrapper!.unmount()
    document.body.innerHTML = ''
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(
      job({
        status: 'done',
        finished_at: '2026-10-02T10:00:00Z',
        result: { ...emptyResult, things: 3 },
      }),
    )
    await open()
    await click('Import')
    await click('Import another')
    expect(text()).toContain('Last import')
    expect(text()).toContain('3 things')
    expect(text()).toContain('Choose the export ZIP')
  })

  it('reopens a stopped import with the choice it ran with', async () => {
    api.imports.mockResolvedValue({
      items: [homebox({ status: 'failed', done: 2, conflict_policy: 'renumber', error: 'x' })],
    })
    api.startImport.mockResolvedValue(homebox({ status: 'queued' }))
    await open('homebox')
    await click('Carry on')
    expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('renumber')
  })

  it('reopens a preview not started yet with Skip existing ticked when its things are known here', async () => {
    const known = homebox({ conflict_policy: 'renumber' })
    known.preview.known_things = 2
    api.imports.mockResolvedValue({ items: [known] })
    api.startImport.mockResolvedValue(homebox({ status: 'queued' }))
    await open('homebox')
    expect(skipBox()!.checked).toBe(true)
    await click('Import')
    expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('skip')
  })
})

describe('what it says', () => {
  it('says a queued import is starting and can be closed', async () => {
    api.imports.mockResolvedValue({ items: [job({ status: 'queued' })] })
    api.importStatus.mockResolvedValue(job({ status: 'queued' }))
    await open()
    expect(text()).toContain('Starting…')
    expect(text()).toContain('0 of 4')
    button('Close').click()
    expect(wrapper!.emitted('close')).toHaveLength(1)
  })

  it('shows each count under its own name', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    await open()
    const cards = wrapper!
      .findAllComponents({ name: 'MetricCard' })
      .map((card) => [card.props('label'), card.props('value')])
    expect(cards).toEqual([
      ['Places', 1],
      ['Things', 3],
      ['Photos', 2],
      ['Documents', 1],
      ['Tags', 2],
      ['History', 9],
    ])
  })

  it('offers the workspace’s tags, the currencies and both ways with a taken number', async () => {
    api.imports.mockResolvedValue({ items: [homebox()] })
    await open('homebox')
    expect(tagSelect()!.props('options')).toEqual([{ label: 'Гараж', value: 'Гараж' }])
    expect(JSON.stringify(selectNamed('Prices are in')!.props('options'))).toContain('UAH')
    expect(skipBox()).not.toBeNull()
  })

  it.each([
    [{ classes_created: 1 }, '1 new class'],
    [{ classes_created: 2 }, '2 new classes'],
    [{ classes_matched: 1 }, '1 class was already here'],
    [{ classes_matched: 2 }, '2 classes were already here'],
    [{ tags_created: 2 }, '2 new tags'],
    [{ already_imported: 1 }, '1 thing was already here'],
    [{ already_imported: 2 }, '2 things were already here'],
    [{ renumbered: 1 }, '1 thing got a new asset id'],
    [{ renumbered: 2 }, '2 things got new asset ids'],
    [{ skipped_conflicts: 2 }, '2 things skipped: asset id taken'],
    [{ files_skipped: 2 }, '2 files skipped'],
  ])('reports %o as “%s”, and nothing else', async (counts, fact) => {
    api.imports.mockResolvedValue({ items: [job({ status: 'failed', error: 'x' })] })
    api.startImport.mockResolvedValue(
      job({ status: 'done', result: { ...emptyResult, ...counts } }),
    )
    await open()
    await click('Carry on')

    const facts = [...document.body.querySelectorAll('.t-import__facts li')].map((item) =>
      item.textContent?.trim(),
    )
    expect(facts).toEqual([fact])
  })

  it.each([
    [1, '1 thing from this export is already here and stay as they are.'],
    [2, '2 things from this export are already here and stay as they are.'],
  ])('says %i already here, and what is new can still be imported', async (count, sentence) => {
    const ready = job()
    ready.preview.already_imported = count
    api.imports.mockResolvedValue({ items: [ready] })
    await open()
    expect(text()).toContain(sentence)
    expect(text()).not.toContain('nothing new')
    expect(button('Import').disabled).toBe(false)
  })

  it('has nothing to start when all of it is already here', async () => {
    const ready = job()
    ready.preview.already_imported = 4
    ready.preview.counts = {
      places: 0,
      things: 0,
      photos: 0,
      documents: 0,
      tags: 0,
      maintenance: 0,
      history: 0,
    }
    api.imports.mockResolvedValue({ items: [ready] })
    await open()
    expect(text()).toContain('There is nothing new to import.')
    expect(button('Import').disabled).toBe(true)
  })

  it.each([
    [[false, false], 'Classes: 2 new classes.'],
    [[true, true], 'Classes: 2 classes are already here.'],
    [[true], 'Classes: 1 class is already here.'],
  ])('sums up classes %j', async (matched, sentence) => {
    const ready = job()
    ready.preview.classes = matched.map((item, n) => ({
      exported_name: `Клас ${n}`,
      name: `Клас ${n}`,
      matched: item,
    }))
    api.imports.mockResolvedValue({ items: [ready] })
    await open()
    expect(text()).toContain(sentence)
    expect(text()).not.toContain('other fields')
  })
})

describe('importing what is already here', () => {
  // job(): 1 place and 3 Things new to this workspace, 2 of them with an asset id taken here.
  function known(source: 'homebox' | 'thinginator', count: number) {
    const ready = job({ source })
    ready.preview.known_things = count
    return ready
  }

  it('ticks Skip existing (by asset id) when the export’s things are known here, and counts what is skipped and what is new', async () => {
    api.imports.mockResolvedValue({ items: [known('thinginator', 2)] })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    await open('thinginator')
    expect(skipBox()?.checked).toBe(true)
    expect(text()).toContain('2 skipped · 2 new')
    expect(text()).toContain('2 things in this export are already here')

    await click('Import')
    expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('skip')
  })

  it.each(['homebox', 'thinginator'] as const)(
    'offers it unticked for a %s export whose things are not known here: a taken number is no sign of the same thing',
    async (source) => {
      api.imports.mockResolvedValue({ items: [known(source, 0)] })
      api.startImport.mockResolvedValue(job({ source, status: 'queued' }))
      await open(source)
      expect(skipBox()?.checked).toBe(false)
      expect(text()).toContain('4 new, 2 of them with new asset ids')
      expect(text()).not.toContain('skipped ·')

      await click('Import')
      expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('renumber')
    },
  )

  it('leaves it unticked when only some taken numbers are on a thing of the same name', async () => {
    api.imports.mockResolvedValue({ items: [known('thinginator', 1)] })
    await open('thinginator')
    expect(skipBox()?.checked).toBe(false)
    expect(text()).toContain('1 of the 2 taken asset ids is on a thing of the same name here.')
  })

  it('counts what an earlier import brought among the skipped', async () => {
    const ready = known('thinginator', 2)
    ready.preview.already_imported = 3
    api.imports.mockResolvedValue({ items: [ready] })
    await open()
    expect(text()).toContain('5 skipped · 2 new')
  })

  it('ticked by the owner, the taken ones are left out, and the count says so', async () => {
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    await open()
    skipBox()!.click()
    await flushPromises()
    expect(text()).toContain('2 skipped · 2 new')

    await click('Import')
    expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('skip')
  })

  it('ticks it for an export just uploaded whose taken numbers are all on things of the same name', async () => {
    api.uploadThinginatorExport.mockResolvedValue(known('thinginator', 2))
    api.startImport.mockResolvedValue(job({ status: 'queued' }))
    await open('thinginator')
    await pick()
    await click('Upload and preview')
    expect(skipBox()?.checked).toBe(true)
    expect(text()).toContain('2 skipped · 2 new')

    await click('Import')
    expect(api.startImport.mock.calls[0][1].conflict_policy).toBe('skip')
  })

  it('offers no choice when no asset id is taken', async () => {
    const ready = job()
    ready.preview.asset_id_conflicts = 0
    api.imports.mockResolvedValue({ items: [ready] })
    await open()
    expect(skipBox()).toBeNull()
    expect(text()).not.toContain('skipped ·')
  })
})

describe('starting', () => {
  it('sends one start however often Import is pressed while it is out', async () => {
    let answer: (value: ThingImport) => void = () => {}
    api.imports.mockResolvedValue({ items: [job()] })
    api.startImport.mockReturnValue(new Promise<ThingImport>((done) => (answer = done)))
    await open()
    // A double click: the second press lands before the page has redrawn.
    const importButton = button('Import')
    importButton.click()
    importButton.click()
    await flushPromises()
    expect(button('Import').disabled).toBe(true)
    button('Import').click()
    answer(job({ status: 'queued' }))
    await flushPromises()
    expect(api.startImport).toHaveBeenCalledTimes(1)
    expect(text()).toContain('Starting…')
  })
})
