// The Thing page's History holds what was done to the Thing as well as what
// changed: a done maintenance entry reads as its title, its cost and its whole
// notes, on the day it was done. "+ Log" writes one (done, no plan), a filter
// keeps the maintenance or the changes, and an editor edits or deletes a done
// entry as maintenance (the entry's own routes), not as a history entry.
import { ConfirmHost, clearToasts, Toaster, useCursorPager } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { defineComponent, h, ref } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { HistoryKind, MaintenanceEntry, ThingEvent } from '../../src/api/contracts'
import { provideCanEdit, provideEditMode } from '../../src/lib/editMode'
import { historyRows, rowWhen } from '../../src/lib/history'

const BOILER = '019f0000-0000-7000-8000-0000000000b1'
const ALICE = '019f0000-0000-7000-8000-0000000000a1'

const broke: MaintenanceEntry = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: BOILER,
  title: 'Broke',
  notes: 'Pump hums, then stops.\nCalled the installer.',
  cost: '1200.00',
  currency: 'UAH',
  scheduled_on: null,
  done_on: '2026-11-01',
  skipped_on: null,
  state: 'done',
  series_id: null,
  created_at: '2026-11-02T08:00:00Z',
  updated_at: '2026-11-02T08:00:00Z',
}

function record(entry: MaintenanceEntry, at: string): ThingEvent {
  return {
    id: entry.id,
    thing_id: BOILER,
    event_type: 'maintenance_record',
    payload: {},
    save_id: null,
    created_by_id: ALICE,
    created_at: at,
    linkable_thing_ids: [],
    maintenance: entry,
  }
}

const brokeRow = record(broke, '2026-11-01T23:59:59.999999Z')
const quantity: ThingEvent = {
  id: '019f0000-0000-7000-8000-0000000000e2',
  thing_id: BOILER,
  event_type: 'updated',
  payload: { fields: ['quantity'], changes: { quantity: { from: 1, to: 6 } } },
  save_id: null,
  created_by_id: ALICE,
  created_at: '2026-11-02T08:30:00Z',
  linkable_thing_ids: [],
  maintenance: null,
}

const api = vi.hoisted(() => ({
  addMaintenance: vi.fn(),
  updateMaintenance: vi.fn(),
  deleteMaintenance: vi.fn(),
  deleteThingEvent: vi.fn(),
  maintenanceSummary: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHistory from '../../src/components/ThingHistory.vue'

let wrapper: ReturnType<typeof mount> | undefined
const fetches: (HistoryKind | undefined)[] = []
const changed = vi.fn()

beforeEach(() => {
  vi.clearAllMocks()
  fetches.length = 0
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 2, 9, 0))
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.addMaintenance.mockResolvedValue(broke)
  api.updateMaintenance.mockResolvedValue(broke)
  api.deleteMaintenance.mockResolvedValue({ ok: true })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-02' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.useRealTimers()
  clearToasts()
  document.body.innerHTML = ''
  localStorage.clear()
})

async function openHistory(
  items: ThingEvent[] = [quantity, brokeRow],
  { canEdit = true, edit = true } = {},
) {
  const Host = defineComponent({
    setup() {
      provideCanEdit(canEdit)
      provideEditMode(ref(edit))
      const kind = ref<HistoryKind>('all')
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => {
          fetches.push(kind.value)
          return { items, next_cursor: null, has_more: false }
        },
      })
      void pager.reset()
      return () =>
        h(ThingHistory, {
          thingId: BOILER,
          pager,
          kind: kind.value,
          'onUpdate:kind': (next: HistoryKind) => {
            kind.value = next
            void pager.reset()
          },
          onMaintenanceChanged: changed,
        })
    },
  })
  wrapper = mount(() => [h(Host), h(Toaster), h(ConfirmHost)], {
    attachTo: document.body,
    global: { stubs: { transition: false } },
  })
  await flushPromises()
}

const rows = () => [...document.body.querySelectorAll('.t-timeline__item')]
const openDialog = () => document.body.querySelector('dialog[open]')
const button = (label: string, within: ParentNode = document.body) =>
  [...within.querySelectorAll<HTMLElement>('button')].find(
    (node) => node.textContent?.trim() === label && !node.closest('dialog:not([open])'),
  )
async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}
function fill(selector: string, value: string) {
  const input = openDialog()?.querySelector<HTMLInputElement | HTMLTextAreaElement>(selector)
  if (!input) throw new Error(`no ${selector}`)
  input.value = value
  input.dispatchEvent(new Event('input'))
}

describe('a done maintenance entry in History', () => {
  it('reads as its title and cost, with its whole notes, on the day it was done', async () => {
    await openHistory()
    expect(rows()).toHaveLength(2)
    const row = rows()[1]
    expect(row?.querySelector('.t-timeline__title')?.textContent?.trim()).toBe('Broke')
    expect(row?.querySelector('.t-timeline__meta')?.textContent).toBe('₴1,200')
    expect(row?.querySelector('.t-timeline__note')?.textContent).toBe(
      'Pump hums, then stops.\nCalled the installer.',
    )
    // Done yesterday: the day, not the moment it stands at in the feed.
    expect(row?.querySelector('.t-timeline__when')?.textContent).toBe('Yesterday')
    expect(row?.classList.contains('t-timeline__item--done')).toBe(true)
  })

  it('says the day it was done, whatever moment it stands at', () => {
    const done = (done_on: string, at: string) =>
      rowWhen({ at, maintenance: { ...broke, done_on } })
    // (The tests' clock is Kyiv's, UTC+2.) Logged today at 08:30: the time,
    // as any entry of today.
    expect(done('2026-11-02', '2026-11-02T06:30:00Z')).toBe('08:30')
    // Done today, standing late on the evening before (another time zone's day).
    expect(done('2026-11-02', '2026-11-01T21:00:00Z')).toBe('Today')
    // Logged for a past day, standing at its end (UTC): that day, not the moment.
    expect(done('2026-11-01', '2026-11-01T23:59:59.999999Z')).toBe('Yesterday')
    expect(done('2026-10-03', '2026-10-03T23:59:59.999999Z')).toBe('3 Oct 2026')
  })

  it('is never an edit: it shows outside edit mode, where field edits are counted', () => {
    const { rows: listed, hiddenEdits } = historyRows([quantity, brokeRow], false)
    expect(listed.map((row) => row.id)).toEqual([broke.id])
    expect(listed[0]?.maintenance).toEqual(broke)
    expect(hiddenEdits).toBe(1)
  })

  it('in edit mode, offers a pencil and a bin on its row, nothing in its text', async () => {
    await openHistory()
    const row = rows()[1] as Element
    expect(row.querySelector('[aria-label="Edit entry"]')?.className).toMatch(/ghost/)
    expect(row.querySelector('[aria-label="Delete entry"]')?.className).toMatch(/danger/)
    expect(row.querySelector('.t-timeline__toggle')).toBeNull()
    expect(button('Edit', row)).toBeUndefined()
    expect(button('Delete', row)).toBeUndefined()
  })

  it('outside edit mode, offers nothing to change on its row', async () => {
    await openHistory(undefined, { edit: false })
    const row = rows().find((node) => node.textContent?.includes('Broke')) as Element
    expect(row.querySelector('button')).toBeNull()
  })

  it('edits through the maintenance form and tells the page', async () => {
    await openHistory()
    await press(rows()[1]?.querySelector('[aria-label="Edit entry"]'))
    expect(openDialog()?.textContent).toContain('Edit maintenance')
    fill('textarea', 'Pump replaced')
    await press(button('Save', openDialog() as Element))
    expect(api.updateMaintenance).toHaveBeenCalledWith(
      BOILER,
      broke.id,
      expect.objectContaining({ notes: 'Pump replaced', done_on: '2026-11-01' }),
    )
    expect(changed).toHaveBeenCalledTimes(1)
    // History is read again.
    expect(fetches.length).toBe(2)
  })

  it('deletes as maintenance after asking, naming it', async () => {
    await openHistory()
    await press(rows()[1]?.querySelector('[aria-label="Delete entry"]'))
    expect(openDialog()?.textContent).toContain('Delete “Broke”?')
    await press(button('Delete', openDialog() as Element))
    expect(api.deleteMaintenance).toHaveBeenCalledWith(BOILER, broke.id)
    expect(api.deleteThingEvent).not.toHaveBeenCalled()
    expect(changed).toHaveBeenCalledTimes(1)
  })

  it('offers a viewer nothing to change', async () => {
    await openHistory(undefined, { canEdit: false })
    expect(rows()[1]?.querySelector('button')).toBeNull()
    expect(button('Log')).toBeUndefined()
  })
})

describe('+ Log', () => {
  // Something that happened is logged while reading the page, not only in
  // edit mode; in the header it is a frameless (ghost) button, small as before.
  it('stands in the header outside edit mode too, a small ghost button', async () => {
    for (const edit of [false, true]) {
      await openHistory(undefined, { edit })
      const log = button('Log')
      expect(log, `edit mode ${edit}`).toBeDefined()
      expect(log?.classList.contains('ik-button--ghost')).toBe(true)
      expect(log?.classList.contains('ik-button--small')).toBe(true)
      wrapper?.unmount()
      wrapper = undefined
      document.body.innerHTML = ''
    }
  })

  it('writes a done entry, today unless another day is picked, with no plan', async () => {
    await openHistory()
    const log = button('Log')
    await press(log)
    expect(openDialog()?.textContent).toContain('Log')
    // Done, on today's date: no state or repeat to choose.
    expect(openDialog()?.textContent).not.toContain('Planned')
    expect(openDialog()?.textContent).not.toContain('Repeat')
    fill('input[placeholder="Broke, repaired, cleaned"]', 'Repaired')
    fill('input[inputmode="decimal"]', '300')
    fill('textarea', 'New pump')
    await press(button('Log', openDialog() as Element))
    expect(api.addMaintenance).toHaveBeenCalledWith(BOILER, {
      title: 'Repaired',
      notes: 'New pump',
      cost: '300',
      currency: 'UAH',
      scheduled_on: null,
      done_on: '2026-11-02',
    })
    expect(changed).toHaveBeenCalledTimes(1)
    expect(fetches.length).toBe(2)
  })

  it('needs a name before it logs', async () => {
    await openHistory()
    await press(button('Log'))
    await press(button('Log', openDialog() as Element))
    expect(api.addMaintenance).not.toHaveBeenCalled()
    expect(openDialog()?.textContent).toContain('Give it a name')
  })
})

describe('the filter', () => {
  it('asks for all, the maintenance or the changes', async () => {
    await openHistory()
    const tabs = [...document.body.querySelectorAll<HTMLElement>('[role="tab"]')]
    expect(tabs.map((tab) => tab.textContent?.trim())).toEqual(['All', 'Maintenance', 'Changes'])
    await press(tabs[1])
    await press(tabs[2])
    await press(tabs[0])
    expect(fetches).toEqual(['all', 'maintenance', 'changes', 'all'])
  })

  it('says nothing was done yet when the maintenance is empty', async () => {
    await openHistory([])
    await press([...document.body.querySelectorAll<HTMLElement>('[role="tab"]')][1])
    expect(document.body.textContent).toContain('Nothing done yet')
  })
})
