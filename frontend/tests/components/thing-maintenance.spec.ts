// The Maintenance card: planned entries carry how soon they are due, the
// header says what was spent, "Mark done" opens the form on today's date, an
// empty card is one "Add maintenance" row, and a delete asks once, in a dialog.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { MaintenanceEntry } from '../../src/api/contracts'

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
}

const api = vi.hoisted(() => ({
  maintenance: vi.fn(),
  addMaintenance: vi.fn(),
  updateMaintenance: vi.fn(),
  deleteMaintenance: vi.fn(),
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
    spent: [{ currency: 'UAH', total: '1500.00', entries: 1 }],
    limit: 500,
  })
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

it('shows how overdue a planned entry is and what was spent', async () => {
  await openCard()
  const text = document.body.textContent ?? ''
  expect(text).toContain('₴1,500 spent')
  expect(text).toContain('overdue 3 days')
  expect(text).toContain('Done 3 Feb 2026 · ₴1,500')
})

it('marks a planned entry done today', async () => {
  await openCard()
  await choose('Descale', 'Mark done')
  expect(document.body.textContent).toContain('Mark done')
  await press(button('Mark done'))

  expect(api.updateMaintenance).toHaveBeenCalledWith(BOILER, descale.id, {
    title: 'Descale',
    notes: null,
    cost: '40.00',
    currency: 'EUR',
    scheduled_on: '2026-10-30',
    done_on: '2026-11-02',
  })
  // The list is read again.
  expect(api.maintenance).toHaveBeenCalledTimes(2)
})

it('offers no "Mark done" on an entry already done', async () => {
  await openCard()
  const labels = (await openMenu('Чистка пальника')).map((option) => option.textContent?.trim())
  expect(labels).toEqual(['Edit', 'Delete'])
})

/** The open confirmation, and its answer that reads `label`. */
const question = () => document.body.querySelector('dialog.ik-confirm[open]')
const answer = (label: string) =>
  [...(question()?.querySelectorAll('button') ?? [])].find(
    (candidate) => candidate.textContent?.trim() === label,
  )
const titles = () =>
  [...document.body.querySelectorAll('.ik-row .t-strong')].map((el) => el.textContent)

describe('deleting an entry', () => {
  it('asks once, naming the entry, and deletes it on Delete', async () => {
    await openCard()
    await choose('Descale', 'Delete')

    expect(question()?.textContent).toContain('Delete “Descale”?')
    expect(question()?.textContent).toContain('30 Oct 2026 · €40')
    expect(api.deleteMaintenance).not.toHaveBeenCalled()

    api.maintenance.mockResolvedValue({ items: [burner], spent: [], limit: 500 })
    await press(answer('Delete'))

    expect(api.deleteMaintenance).toHaveBeenCalledTimes(1)
    expect(api.deleteMaintenance).toHaveBeenCalledWith(BOILER, descale.id)
    expect(titles()).toEqual(['Чистка пальника'])
  })

  it('deletes nothing on Cancel', async () => {
    await openCard()
    await choose('Descale', 'Delete')
    await press(answer('Cancel'))

    expect(api.deleteMaintenance).not.toHaveBeenCalled()
    expect(titles()).toEqual(['Descale', 'Чистка пальника'])
  })

  it('says on the card when the delete fails', async () => {
    api.deleteMaintenance.mockRejectedValue(new Error('Service unavailable'))
    await openCard()
    await choose('Descale', 'Delete')
    await press(answer('Delete'))

    expect(document.body.textContent).toMatch(/Service unavailable|The entry could not be deleted/)
    expect(titles()).toEqual(['Descale', 'Чистка пальника'])
  })
})

it('an empty card is one row that adds an entry', async () => {
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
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

it('counts the entries when none has a cost spent, and adds none past the limit', async () => {
  api.maintenance.mockResolvedValue({ items: [descale, burner], spent: [], limit: 2 })
  await openCard()
  const header = document.body.querySelector('.ik-card__header')
  expect(header?.textContent).toContain('Maintenance')
  expect(header?.textContent).toContain('2')
  expect(header?.textContent).not.toContain('spent')
  const add = document.body.querySelector('button[aria-label="Add maintenance"]')
  expect(add?.hasAttribute('disabled')).toBe(true)
})
