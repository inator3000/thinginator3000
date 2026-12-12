// The Maintenance card: planned entries carry how soon they are due, the
// header counts them (what was spent goes to the page, for History), "Mark done" opens the form on today's date, an
// empty card is one "Add maintenance" row, and a delete asks once, in a dialog.
// It plans: what was done stands in the Thing's History, not here. A
// repeating entry can be skipped and its series edited or stopped.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { h, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MaintenanceEntry } from '../../src/api/contracts'
import { pressSaveKey } from './save-key'

const BOILER = '019f0000-0000-7000-8000-0000000000b1'
const descale: MaintenanceEntry = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: BOILER,
  title: 'Descale',
  notes: null,
  cost: '40.00',
  currency: 'EUR',
  scheduled_on: '2026-10-30',
  done_on: null,
  skipped_on: null,
  state: 'planned',
  series_id: null,
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
}
const burner: MaintenanceEntry = {
  ...descale,
  id: '019f0000-0000-7000-8000-0000000000e2',
  title: 'Чистка пальника',
  cost: '1500.00',
  currency: 'UAH',
  scheduled_on: null,
  done_on: '2026-02-03',
  state: 'done',
}
const OIL_SERIES = '019f0000-0000-7000-8000-0000000000f1'
const oil: MaintenanceEntry = {
  ...descale,
  id: '019f0000-0000-7000-8000-0000000000e3',
  title: 'Oil change',
  scheduled_on: '2026-11-17',
  series_id: OIL_SERIES,
}
const oilSeries = {
  id: OIL_SERIES,
  thing_id: BOILER,
  title: 'Oil change',
  notes: null,
  cost: '40.00',
  currency: 'EUR',
  every: 3,
  unit: 'month' as const,
  anchor: 'done' as const,
  starts_on: '2026-08-17',
  open_id: oil.id,
  created_at: '2026-08-01T10:00:00Z',
  updated_at: '2026-08-01T10:00:00Z',
}

const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  addMaintenance: vi.fn(),
  updateMaintenance: vi.fn(),
  deleteMaintenance: vi.fn(),
  markMaintenanceDone: vi.fn(),
  skipMaintenance: vi.fn(),
  updateMaintenanceSeries: vi.fn(),
  deleteMaintenanceSeries: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingMaintenance from '../../src/components/ThingMaintenance.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  setActivePinia(createPinia())
  api.maintenance.mockResolvedValue({
    items: [descale, burner],
    series: [],
    spent: [{ currency: 'UAH', total: '1500.00', entries: 1 }],
    limit: 500,
  })
  api.markMaintenanceDone.mockResolvedValue({ done: { ...descale, state: 'done' }, next: null })
  api.skipMaintenance.mockResolvedValue({ skipped: oil, next: null })
  api.deleteMaintenanceSeries.mockResolvedValue({ ok: true })
  api.updateMaintenance.mockResolvedValue({ ...descale, done_on: '2026-11-02' })
  api.addMaintenance.mockResolvedValue(descale)
  api.deleteMaintenance.mockResolvedValue({ ok: true })
  api.settings.mockResolvedValue({ default_currency: 'EUR' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.useRealTimers()
  document.body.innerHTML = ''
})

async function openCard() {
  wrapper = mount(
    {
      components: { ThingMaintenance, ConfirmHost },
      template: `<ThingMaintenance thing-id="${BOILER}" /><ConfirmHost />`,
    },
    { attachTo: document.body, global: { stubs: { transition: false } } },
  )
  await flushPromises()
}

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

/** Opens the entry's ⋮ menu and returns its rows, the ones the button controls. */
async function openMenu(title: string) {
  const trigger = document.body.querySelector(`[aria-label="${title} actions"]`)
  await press(trigger)
  const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  return [...(menu?.querySelectorAll('[role="menuitem"]') ?? [])]
}

async function choose(title: string, label: string) {
  const item = (await openMenu(title)).find((option) =>
    option.textContent?.trim().startsWith(label),
  )
  await press(item)
}

/** The button with these words on it; not a closed ⋮ menu's row, which is in the DOM too. */
function button(label: string) {
  return [...document.body.querySelectorAll('button:not([role="menuitem"])')].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
}

it('shows how overdue a planned entry is, and hands what was spent to the page', async () => {
  await openCard()
  expect(document.body.textContent).toContain('overdue 3 days')
  // What was spent is History's: the card counts the plan, the page gets the totals.
  expect(document.body.querySelector('.ik-card__header')?.textContent).not.toContain('spent')
  expect(wrapper?.findComponent(ThingMaintenance).emitted('spent')?.at(-1)).toEqual([
    [{ currency: 'UAH', total: '1500.00', entries: 1 }],
  ])
})

it('lists only what is planned: what was done is in History', async () => {
  await openCard()
  expect(titles()).toEqual(['Descale'])
  expect(document.body.querySelector('[role="tablist"]')).toBeNull()
  expect(document.body.textContent).not.toContain('Чистка пальника')
})

it('lists nothing when all was done, and still hands its spend to the page', async () => {
  api.maintenance.mockResolvedValue({
    items: [burner],
    series: [],
    spent: [{ currency: 'UAH', total: '1500.00', entries: 1 }],
    limit: 500,
  })
  await openCard()
  expect(titles()).toEqual([])
  expect(document.body.textContent).not.toContain('Чистка пальника')
  expect(document.body.textContent).not.toContain('spent')
  expect(wrapper?.findComponent(ThingMaintenance).emitted('spent')?.at(-1)).toEqual([
    [{ currency: 'UAH', total: '1500.00', entries: 1 }],
  ])
})

it('shows a planned entry’s notes on one line under it', async () => {
  api.maintenance.mockResolvedValue({
    items: [{ ...descale, notes: 'Citric acid\nnot vinegar' }],
    series: [],
    spent: [],
    limit: 500,
  })
  await openCard()
  const note = document.body.querySelector('.ik-row .t-note-line')
  expect(note?.textContent).toBe('Citric acid\nnot vinegar')
  expect(note?.classList.contains('t-line')).toBe(true)
})

it('reads its entries again when History changed them', async () => {
  const version = ref(0)
  wrapper = mount(() => h(ThingMaintenance, { thingId: BOILER, version: version.value }), {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
  await flushPromises()
  expect(api.maintenance).toHaveBeenCalledTimes(1)
  version.value += 1
  await flushPromises()
  expect(api.maintenance).toHaveBeenCalledTimes(2)
})

it('marks a planned entry done today', async () => {
  await openCard()
  await choose('Descale', 'Mark done')
  expect(document.body.textContent).toContain('Mark done')
  // Mark done is no Save: Ctrl+S does not press it, nor save the page from the dialog.
  expect(await pressSaveKey(document.body.querySelector('dialog[open] input'))).toBe(true)
  expect(api.markMaintenanceDone).not.toHaveBeenCalled()
  await press(button('Mark done'))

  expect(api.markMaintenanceDone).toHaveBeenCalledWith(BOILER, descale.id, {
    done_on: '2026-11-02',
    notes: null,
    cost: '40.00',
    currency: 'EUR',
  })
  expect(api.updateMaintenance).not.toHaveBeenCalled()
  // The list is read again.
  expect(api.maintenance).toHaveBeenCalledTimes(2)
})

describe('a repeating entry', () => {
  beforeEach(() => {
    api.maintenance.mockResolvedValue({
      items: [descale, oil, burner],
      series: [oilSeries],
      spent: [],
      limit: 500,
    })
  })

  it('says how often it repeats and offers what a series can do', async () => {
    await openCard()
    expect(document.body.textContent).toContain('↻ every 3 months')
    const labels = (await openMenu('Oil change')).map((option) => option.textContent?.trim())
    expect(labels).toEqual([
      'Mark done',
      'Skip',
      'Postpone',
      'Edit',
      'Edit repeat',
      'Stop repeating',
      'Delete',
    ])
    const oneOff = (await openMenu('Descale')).map((option) => option.textContent?.trim())
    expect(oneOff).toEqual(['Mark done', 'Postpone', 'Edit', 'Delete'])
  })

  it('shows where Mark done puts the next one', async () => {
    await openCard()
    await choose('Oil change', 'Mark done')
    expect(document.body.querySelector('[data-test="next-preview"]')?.textContent).toBe(
      'Next: 2 Feb 2027',
    )
  })

  it('skips today after asking', async () => {
    await openCard()
    await choose('Oil change', 'Skip')
    expect(question()?.textContent).toContain('Skip “Oil change”?')
    await press(answer('Skip'))
    expect(api.skipMaintenance).toHaveBeenCalledWith(BOILER, oil.id, '2026-11-02')
  })

  it('skips nothing on Cancel', async () => {
    await openCard()
    await choose('Oil change', 'Skip')
    await press(answer('Cancel'))
    expect(api.skipMaintenance).not.toHaveBeenCalled()
  })

  it('stops repeating after asking, naming the series', async () => {
    await openCard()
    await choose('Oil change', 'Stop repeating')
    expect(question()?.textContent).toContain('Stop repeating “Oil change”?')
    await press(answer('Stop repeating'))
    expect(api.deleteMaintenanceSeries).toHaveBeenCalledWith(BOILER, OIL_SERIES)
  })

  /** The open dialog's date field, set to `day`. */
  async function pickDay(day: string) {
    const input = document.body.querySelector<HTMLInputElement>('dialog.ik-modal[open] input')
    if (!input) throw new Error('no date field')
    input.value = day
    input.dispatchEvent(new Event('input'))
    input.dispatchEvent(new Event('change'))
    input.dispatchEvent(new Event('blur'))
    await flushPromises()
  }

  it('Postpone moves only this entry’s day', async () => {
    await openCard()
    await choose('Oil change', 'Postpone')
    expect(document.body.textContent).toContain('Postpone')
    await pickDay('2026-12-01')
    await press(button('Save'))
    expect(api.updateMaintenance).toHaveBeenCalledWith(BOILER, oil.id, {
      scheduled_on: '2026-12-01',
    })
    expect(api.updateMaintenanceSeries).not.toHaveBeenCalled()
  })

  it('Ctrl+S saves a postponed day as Save does, and nothing before a day is picked', async () => {
    await openCard()
    await choose('Oil change', 'Postpone')
    const dialog = () => document.body.querySelector('dialog[open]')
    expect(await pressSaveKey(dialog()?.querySelector('input'))).toBe(true)
    expect(api.updateMaintenance).not.toHaveBeenCalled()
    await pickDay('2026-12-01')
    await pressSaveKey(dialog()?.querySelector('input'))
    expect(api.updateMaintenance).toHaveBeenCalledExactlyOnceWith(BOILER, oil.id, {
      scheduled_on: '2026-12-01',
    })
  })

  it.each([
    ['Edit', () => api.updateMaintenance],
    ['Edit repeat', () => api.updateMaintenanceSeries],
  ])(
    '%s: Ctrl+S saves a changed title as Save does, and nothing while unchanged',
    async (action, sent) => {
      api.maintenance.mockResolvedValue({
        items: [oil],
        series: [{ ...oilSeries, anchor: 'calendar' }],
        spent: [],
        limit: 500,
      })
      api.updateMaintenanceSeries.mockResolvedValue({ ...oilSeries, anchor: 'calendar' })
      api.updateMaintenance.mockResolvedValue({ ...oil, title: 'Oil and filter' })
      await openCard()
      await choose('Oil change', action)
      const what = () =>
        [...document.querySelectorAll('dialog[open] .ik-field')]
          .find((field) => field.textContent?.trim().startsWith('What'))
          ?.querySelector<HTMLInputElement>('input')
      expect(await pressSaveKey(what())).toBe(true)
      expect(sent()).not.toHaveBeenCalled()
      what()!.value = 'Oil and filter'
      what()!.dispatchEvent(new Event('input'))
      await flushPromises()
      await pressSaveKey(what())
      expect(sent()).toHaveBeenCalledOnce()
      expect(sent().mock.calls[0]?.at(-1)).toMatchObject({ title: 'Oil and filter' })
    },
  )

  it('Edit repeat saves a series counted on the calendar, rule and template', async () => {
    api.maintenance.mockResolvedValue({
      items: [oil],
      series: [{ ...oilSeries, anchor: 'calendar' }],
      spent: [],
      limit: 500,
    })
    api.updateMaintenanceSeries.mockResolvedValue({ ...oilSeries, anchor: 'calendar' })
    await openCard()
    await choose('Oil change', 'Edit repeat')
    await press(button('Save'))
    expect(document.body.textContent).not.toContain('Pick a day to count from')
    expect(api.updateMaintenanceSeries).toHaveBeenCalledWith(BOILER, OIL_SERIES, {
      title: 'Oil change',
      notes: null,
      cost: '40.00',
      currency: 'EUR',
      every: 3,
      unit: 'month',
      anchor: 'calendar',
    })
  })

  it('a series with nothing planned plans its next one on the day picked', async () => {
    api.maintenance.mockResolvedValue({
      items: [burner],
      series: [{ ...oilSeries, open_id: null }],
      spent: [],
      limit: 500,
    })
    api.updateMaintenanceSeries.mockResolvedValue(oilSeries)
    await openCard()
    await choose('Oil change', 'Plan the next one')
    // No day yet: nothing is sent.
    await press(button('Save'))
    expect(api.updateMaintenanceSeries).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('Pick a date')
    await pickDay('2026-12-01')
    await press(button('Save'))
    expect(api.updateMaintenanceSeries).toHaveBeenCalledWith(BOILER, OIL_SERIES, {
      next_on: '2026-12-01',
    })
  })

  it('lists a series with nothing planned, which can plan its next one', async () => {
    api.maintenance.mockResolvedValue({
      items: [burner],
      series: [{ ...oilSeries, open_id: null }],
      spent: [],
      limit: 500,
    })
    await openCard()
    expect(titles()).toEqual(['Oil change'])
    expect(document.body.textContent).toContain('Nothing planned')
    const labels = (await openMenu('Oil change')).map((option) => option.textContent?.trim())
    expect(labels).toEqual(['Plan the next one', 'Edit repeat', 'Stop repeating'])
  })
})

/** The open confirmation, and its answer that reads `label`. */
const question = () => document.body.querySelector('dialog.ik-confirm[open]')
const answer = (label: string) =>
  [...(question()?.querySelectorAll('button') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
const titles = () =>
  [...document.body.querySelectorAll('.ik-row .t-strong')].map((el) => el.textContent)

describe('an entry’s ⋮', () => {
  it('is a frameless button: quiet, at the row’s end (the kit’s button rule)', async () => {
    await openCard()
    const trigger = document.body.querySelector('[aria-label="Descale actions"]')
    expect(trigger?.classList.contains('ik-button--quiet')).toBe(true)
    expect(trigger?.classList.contains('ik-button--soft')).toBe(false)
  })
})

describe('deleting an entry', () => {
  it('asks once, naming the entry, and deletes it on Delete', async () => {
    await openCard()
    await choose('Descale', 'Delete')

    expect(question()?.textContent).toContain('Delete “Descale”?')
    expect(question()?.textContent).toContain('30 Oct 2026 · €40')
    expect(api.deleteMaintenance).not.toHaveBeenCalled()

    api.maintenance.mockResolvedValue({ items: [burner], series: [], spent: [], limit: 500 })
    await press(answer('Delete'))

    expect(api.deleteMaintenance).toHaveBeenCalledTimes(1)
    expect(api.deleteMaintenance).toHaveBeenCalledWith(BOILER, descale.id)
    expect(titles()).toEqual([])
  })

  it('deletes nothing on Cancel', async () => {
    await openCard()
    await choose('Descale', 'Delete')
    await press(answer('Cancel'))

    expect(api.deleteMaintenance).not.toHaveBeenCalled()
    expect(titles()).toEqual(['Descale'])
  })

  it('says on the card when the delete fails', async () => {
    api.deleteMaintenance.mockRejectedValue(new Error('Service unavailable'))
    await openCard()
    await choose('Descale', 'Delete')
    await press(answer('Delete'))

    expect(document.body.textContent).toMatch(/Service unavailable|The entry could not be deleted/)
    expect(titles()).toEqual(['Descale'])
  })
})

it('an empty card is one row that adds an entry', async () => {
  api.maintenance.mockResolvedValue({ items: [], series: [], spent: [], limit: 500 })
  await openCard()
  const row = document.body.querySelector('.ik-card__empty')
  expect(row?.textContent?.trim()).toBe('Add maintenance')
  await press(row)
  // The form is open, its "What" field empty and inviting.
  const what = document.body.querySelector<HTMLInputElement>(
    'dialog.ik-modal[open] input[placeholder="Oil change, new filter, descaling"]',
  )
  expect(what?.value).toBe('')
  // Nothing typed: the form does not save.
  await press(button('Add'))
  expect(api.addMaintenance).not.toHaveBeenCalled()
  expect(document.body.textContent).toContain('Give it a name')
})

it('counts what is planned, and adds none past the limit', async () => {
  // The limit counts every entry, the done ones too.
  api.maintenance.mockResolvedValue({ items: [descale, burner], series: [], spent: [], limit: 2 })
  await openCard()
  const header = document.body.querySelector('.ik-card__header')
  expect(header?.textContent).toContain('Maintenance')
  expect(header?.textContent).toContain('1')
  expect(header?.textContent).not.toContain('2')
  expect(header?.textContent).not.toContain('spent')
  const add = document.body.querySelector('button[aria-label="Add maintenance"]')
  expect(add?.hasAttribute('disabled')).toBe(true)
})
