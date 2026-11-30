// Import → Thinginator export: each class and field it would add is a row with
// what it carries and a choice (Add, Skip, Imported extras); the choices say
// what is left out and what moves, and go with the start.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { ImportAddition, ThingImport } from '../../src/api/contracts'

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
import { ID, job } from './import-job'

function row(overrides: Partial<ImportAddition>): ImportAddition {
  return {
    kind: 'field',
    ref: 'f',
    class_name: 'Server',
    field_name: null,
    builtin: false,
    can_add: true,
    why: null,
    values: 0,
    things: 0,
    fields: 0,
    extras_reused: 0,
    accepts: [],
    ...overrides,
  }
}

const ADDITIONS: ImportAddition[] = [
  row({ ref: 'f-rack', field_name: 'Rack unit', values: 2, things: 2 }),
  row({ ref: 'f-ram', field_name: 'RAM', can_add: false, why: 'type', values: 1, things: 1 }),
  row({ kind: 'class', ref: 'c-cable', class_name: 'Cable', values: 3, things: 2, fields: 1 }),
  row({
    kind: 'class',
    ref: 'c-patch',
    class_name: 'Patch panel',
    fields: 1,
    accepts: ['c-cable'],
  }),
  row({
    ref: 'f-firmware',
    class_name: 'Details',
    field_name: 'Firmware',
    builtin: true,
    values: 1,
    things: 1,
  }),
]

function withAdditions(additions = ADDITIONS, extras_fields_max = 64): ThingImport {
  const base = job()
  return job({
    preview: {
      ...base.preview,
      classes: [
        { exported_name: 'server', name: 'Server', matched: true },
        { exported_name: 'Cable', name: 'Cable', matched: false },
        { exported_name: 'Patch panel', name: 'Patch panel', matched: false },
      ],
      additions,
      extras_name: 'Imported extras (2)',
      extras_fields_max,
    },
  })
}

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.placeTree.mockResolvedValue({ items: [] })
  api.startImport.mockResolvedValue(job({ status: 'queued' }))
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

const text = () => document.body.textContent ?? ''

function button(label: string): HTMLButtonElement {
  const found = [...document.body.querySelectorAll('button')].find(
    (element) => element.textContent?.trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found as HTMLButtonElement
}

function options(group: string): string[] {
  const picker = document.body.querySelector(`[aria-label="${group}: what to do"]`)
  if (!picker) throw new Error(`no choice for ${group}`)
  return [...picker.querySelectorAll('[role="radio"]')].map((one) => one.textContent?.trim() ?? '')
}

function checked(group: string): string {
  const picker = document.body.querySelector(`[aria-label="${group}: what to do"]`)
  return picker?.querySelector('[role="radio"][aria-checked="true"]')?.textContent?.trim() ?? ''
}

async function choose(group: string, label: string) {
  const picker = document.body.querySelector(`[aria-label="${group}: what to do"]`)
  const wanted = [...(picker?.querySelectorAll<HTMLElement>('[role="radio"]') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )
  if (!wanted) throw new Error(`no ${label} for ${group}`)
  wanted.click()
  await flushPromises()
}

async function open(shown = withAdditions()) {
  api.imports.mockResolvedValue({ items: [shown] })
  wrapper = mount(ImportFlow, { props: { source: 'thinginator' }, attachTo: document.body })
  await flushPromises()
}

describe('what a Thinginator import adds', () => {
  it('lists each class and field with what it carries, Add first and chosen', async () => {
    await open()

    expect(options('Server · Rack unit')).toEqual(['Add', 'Skip', 'Imported extras'])
    expect(checked('Server · Rack unit')).toBe('Add')
    expect(text()).toContain('New field of your Server · 2 values in 2 things')
    expect(text()).toContain('New class, 1 field · 3 values in 2 things')
    expect(text()).toContain('New built-in field · 1 value in 1 thing')
    // A RAM of another type cannot be added: it is kept apart unless skipped.
    expect(options('Server · RAM')).toEqual(['Skip', 'Imported extras'])
    expect(checked('Server · RAM')).toBe('Imported extras')
    expect(text()).toContain('Your Server has a RAM of another type · 1 value in 1 thing')
    expect(text()).toContain('Goes to Imported extras (2)')
    expect(text()).toContain('To Imported extras (2): 1 field, 1 value')
    expect(text()).not.toContain('Left out:')
  })

  it('says which options a choice here lacks, not that its type differs', async () => {
    const mount = row({
      ref: 'f-mount',
      class_name: 'Lens',
      field_name: 'Mount',
      can_add: false,
      why: 'options',
      missing_options: ['E', 'M42'],
      values: 2,
      things: 2,
    })
    await open(withAdditions([mount]))

    expect(options('Lens · Mount')).toEqual(['Skip', 'Imported extras'])
    expect(text()).toContain('Your Lens has a choice Mount without E, M42 · 2 values in 2 things')
    expect(text()).not.toContain('of another type')
  })

  it('says what the choices leave out and move, and what a slot no longer takes', async () => {
    await open()

    await choose('Cable', 'Skip')
    await choose('Server · Rack unit', 'Imported extras')

    expect(text()).toContain('3 values left out')
    expect(text()).toContain('Its slots no longer take Cable')
    expect(text()).toContain(
      'Left out: 1 class, 3 values · To Imported extras (2): 2 fields, 3 values',
    )
    // A skipped class is no new class; Server is the one here, under its own name.
    expect(text()).toContain('Classes: 1 new class, 1 class is already here.')
    expect(text()).not.toContain('it comes as')
  })

  it('sends every choice with the start', async () => {
    await open()
    await choose('Cable', 'Imported extras')
    await choose('Details · Firmware', 'Skip')

    button('Import').click()
    await flushPromises()

    expect(api.startImport).toHaveBeenCalledExactlyOnceWith(ID, {
      conflict_policy: 'renumber',
      destination_id: null,
      tags: [],
      choices: {
        classes: { 'c-cable': 'extras', 'c-patch': 'add' },
        fields: { 'f-rack': 'add', 'f-ram': 'extras', 'f-firmware': 'skip' },
      },
    })
  })

  it('warns when Imported extras would get more fields than it has room for', async () => {
    await open(withAdditions(ADDITIONS, 2))
    expect(text()).not.toContain('has room for')

    await choose('Cable', 'Imported extras')
    await choose('Server · Rack unit', 'Imported extras')

    expect(text()).toContain(
      'Imported extras (2) has room for 2 more fields: the other 1 and their values are left out.',
    )
    // The room goes in the rows' order: RAM and Cable get it, Rack unit does not.
    expect(text()).toContain('Imported extras (2) has no room for it: left out')
  })

  it('says a field sent to a full Imported extras is left out, and one it holds goes there still', async () => {
    const rows = ADDITIONS.map((one) =>
      one.ref === 'f-firmware' ? { ...one, extras_reused: 1 } : one,
    )
    await open(withAdditions(rows, 0))

    // RAM cannot be added: it would go to Imported extras, which has no room.
    expect(checked('Server · RAM')).toBe('Imported extras')
    expect(text()).toContain('Imported extras (2) has no room for it: left out')
    expect(text()).not.toContain('Goes to Imported extras (2)')
    expect(text()).toContain(
      'Imported extras (2) has no room for another field: the 1 field sent there and their values are left out.',
    )

    // Firmware's field is in Imported extras already: it takes no room, it goes there.
    await choose('Details · Firmware', 'Imported extras')
    expect(text()).toContain('Goes to Imported extras (2)')
    expect(text()).toContain('the 1 field sent there')
  })
})
