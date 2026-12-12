// History's times and actions, as Chromium lays them out with the kit's
// stylesheet. Outside the page's edit mode a row has no actions at all, and
// every row's time ends on one right edge: a time of today ("21:22") beside
// dates ("1 Nov 2026"), a done maintenance entry, a change opened to its
// lines in edit mode. In edit mode every row ends in its actions after the time: a pencil
// and a bin on a done maintenance entry, a bin on any other; the times still
// end on one edge, and so do the bins. All of each button is the button,
// Tab goes through a row, then its pencil, then its bin, each ringed, and the
// pencil and the bin ask what they should. Widths: the Thing page's side card
// (340), a phone's (362) and the wide main column (720).
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { ConfirmHost, useCursorPager } from '@inator3000/ui-kit/v2'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import type { MaintenanceEntry, ThingEvent } from '../../src/api/contracts'
import { provideEditMode } from '../../src/lib/editMode'

const THING = '019f0000-0000-7000-8000-0000000000b1'
const pad = (n: number) => String(n).padStart(2, '0')
const now = new Date()
const today = `${now.getFullYear()}-${pad(now.getMonth() + 1)}-${pad(now.getDate())}`
// Logged a minute ago, today: its row shows the time, not a date.
const justNow = new Date(now.getTime() - 60_000).toISOString()

const repair: MaintenanceEntry = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: THING,
  title: 'Repair',
  notes: 'New pump.',
  cost: '1200.00',
  currency: 'UAH',
  scheduled_on: null,
  done_on: today,
  skipped_on: null,
  state: 'done',
  series_id: null,
  created_at: justNow,
  updated_at: justNow,
}
const event = (id: string, event_type: string, at: string, payload = {}): ThingEvent => ({
  id: `019f0000-0000-7000-8000-0000000000${id}`,
  thing_id: THING,
  event_type,
  payload,
  save_id: null,
  created_by_id: null,
  created_at: at,
  linkable_thing_ids: [],
  maintenance: null,
})
const items: ThingEvent[] = [
  { ...event('e1', 'maintenance_record', justNow), id: repair.id, maintenance: repair },
  event('e2', 'updated', '2026-11-13T08:30:00Z', {
    fields: ['quantity', 'shop'],
    changes: { quantity: { from: 1, to: 6 }, shop: { from: 'A', to: 'B' } },
  }),
  event('e3', 'status_changed', '2026-11-13T08:00:00Z', { from: 'wanted', to: 'owned' }),
  event('e4', 'created', '2025-10-20T08:00:00Z'),
]

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  deleteMaintenance: vi.fn(),
  deleteThingEvent: vi.fn(),
  maintenanceSummary: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHistory from '../../src/components/ThingHistory.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openHistory(width: number, edit: boolean) {
  // Something focusable before the card, where Tab starts from.
  const start = document.createElement('button')
  start.textContent = 'before'
  document.body.append(start)
  const host = document.createElement('div')
  document.body.append(host)
  const Host = defineComponent({
    setup() {
      provideEditMode(ref(edit))
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items, next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () =>
        h('div', { style: { width: `${width}px` } }, [
          h(ThingHistory, { thingId: THING, pager }),
          h(ConfirmHost),
        ])
    },
  })
  wrapper = mount(Host, { attachTo: host })
  await flushPromises()
  // The change of fields is an edit: edit mode's only.
  expect(rows()).toHaveLength(edit ? items.length : items.length - 1)
  start.focus()
}

const rows = () => [...document.querySelectorAll<HTMLElement>('.t-timeline__item')]
const times = () => rows().map((row) => row.querySelector<HTMLElement>('.t-timeline__when')!)
const bins = () => [...document.querySelectorAll<HTMLElement>('[aria-label="Delete entry"]')]
const pencils = () => [...document.querySelectorAll<HTMLElement>('[aria-label="Edit entry"]')]
const box = (node: Element) => node.getBoundingClientRect()
const openDialog = () => document.querySelector<HTMLElement>('dialog[open]')

/** Every edge within a pixel of the first. */
function oneEdge(edges: number[], what: string) {
  for (const edge of edges) expect(Math.abs(edge - edges[0]), `${what}: ${edges}`).toBeLessThan(1)
}

/** Opens the change with lines, so an opened entry is measured too. */
async function openChange() {
  await userEvent.click(document.querySelector<HTMLElement>('.t-timeline__toggle')!)
  await flushPromises()
  expect(document.querySelector('.t-timeline__lines')).not.toBeNull()
}

describe('History outside edit mode', () => {
  for (const width of [340, 362, 720]) {
    it(`has no actions, and every time on one right edge (${width}px)`, async () => {
      await openHistory(width, false)
      expect(bins()).toEqual([])
      expect(pencils()).toEqual([])
      expect(times()[0].textContent).toMatch(/^\d{1,2}:\d{2}/)
      expect(times().at(-1)?.textContent).toContain('2025')
      oneEdge(
        times().map((node) => box(node).right),
        'times',
      )
      for (const node of times())
        expect(getComputedStyle(node).fontVariantNumeric).toBe('tabular-nums')
      // A done entry opens to nothing: no Edit and no Delete in its text.
      const repairRow = rows()[0]
      expect(repairRow.querySelector('.t-timeline__toggle')).toBeNull()
      expect(repairRow.querySelectorAll('button')).toHaveLength(0)
      // Hovering a row brings no bin either.
      await userEvent.hover(rows()[1])
      expect(bins()).toEqual([])
    })
  }
})

describe('History in edit mode', () => {
  for (const width of [340, 362, 720]) {
    it(`ends every row in its actions: times, pencils and bins each on one edge (${width}px)`, async () => {
      await openHistory(width, true)
      expect(bins()).toHaveLength(rows().length)
      expect(pencils()).toHaveLength(1)
      expect(rows()[0].contains(pencils()[0])).toBe(true)
      const right = (nodes: HTMLElement[]) => nodes.map((node) => box(node).right)
      oneEdge(right(times()), 'times')
      oneEdge(right(bins()), 'bins')
      for (const [index, row] of rows().entries()) {
        // After the time, inside the card.
        expect(box(row.querySelector('[aria-label="Delete entry"]')!).left).toBeGreaterThanOrEqual(
          box(times()[index]).right,
        )
        expect(box(bins()[index]).right).toBeLessThanOrEqual(width + 0.5)
      }
      expect(box(pencils()[0]).left).toBeGreaterThanOrEqual(box(times()[0]).right)
      expect(box(pencils()[0]).right).toBeLessThanOrEqual(box(bins()[0]).left + 0.5)
      await openChange()
      oneEdge(right(times()), 'times, a change opened')
      oneEdge(right(bins()), 'bins, a change opened')
      // The kit's ghost buttons: no frame and no fill at rest; the pointer
      // gets the button's name as its tooltip.
      for (const button of [...pencils(), ...bins()]) {
        expect(button.className).toMatch(/ik-button--ghost/)
        expect(getComputedStyle(button).backgroundColor).toBe('rgba(0, 0, 0, 0)')
        expect(button.title).toBe(button.getAttribute('aria-label'))
      }
      // Nothing in the done entry's text: the pencil and the bin replace Edit and Delete.
      expect(rows()[0].querySelector('.t-timeline__body button')).toBeNull()
    })
  }

  it('is each button all over: the pointer anywhere on it is the button', async () => {
    await openHistory(340, true)
    for (const button of [pencils()[0], ...bins()]) {
      const rect = box(button)
      const [midX, midY] = [rect.left + rect.width / 2, rect.top + rect.height / 2]
      for (const [x, y] of [
        [midX, midY],
        [rect.left + 5, midY],
        [rect.right - 5, midY],
        [midX, rect.top + 5],
        [midX, rect.bottom - 5],
      ] as const) {
        const hit = document.elementFromPoint(x, y)
        expect(hit && button.contains(hit), `${x},${y}: ${hit?.className}`).toBe(true)
        expect(getComputedStyle(hit!).cursor).toBe('pointer')
      }
    }
  })

  it('goes row, pencil, bin with the keyboard, each ringed', async () => {
    await openHistory(340, true)
    const ringed = () => {
      const style = getComputedStyle(document.activeElement!)
      return style.outlineStyle === 'solid' && Number.parseFloat(style.outlineWidth) >= 2
    }
    // Past the card's header (+ Log, the filter) to the first row: the done
    // entry has nothing of its own to focus, so its pencil, then its bin.
    for (let step = 0; step < 4 && document.activeElement !== pencils()[0]; step++)
      await userEvent.tab()
    expect(document.activeElement).toBe(pencils()[0])
    expect(ringed()).toBe(true)
    await userEvent.tab()
    expect(document.activeElement).toBe(bins()[0])
    expect(ringed()).toBe(true)
    // The change: its own toggle, then its bin, before the next row.
    await userEvent.tab()
    expect(document.activeElement?.className).toContain('t-timeline__toggle')
    await userEvent.tab()
    expect(document.activeElement).toBe(bins()[1])
    expect(ringed()).toBe(true)
    await userEvent.tab()
    expect(document.activeElement).toBe(bins()[2])
  })

  it("opens the done entry's form from the pencil", async () => {
    await openHistory(720, true)
    await userEvent.click(pencils()[0])
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('Edit maintenance'))
  })

  it('asks before deleting, from the bin: a done entry by name, another as an entry', async () => {
    await openHistory(720, true)
    // A click on what is at its centre (the glyph, maybe), as the pointer's would be.
    const clickCentre = (button: HTMLElement) => {
      const rect = box(button)
      document
        .elementFromPoint(rect.left + rect.width / 2, rect.top + rect.height / 2)
        ?.dispatchEvent(new MouseEvent('click', { bubbles: true, cancelable: true }))
    }
    clickCentre(bins()[0])
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('Delete “Repair”?'))
    await userEvent.keyboard('{Escape}')
    await vi.waitFor(() => expect(openDialog()).toBeNull())
    clickCentre(bins()[2])
    await flushPromises()
    await vi.waitFor(() =>
      expect(openDialog()?.textContent).toContain('Delete this history entry?'),
    )
    expect(api.deleteMaintenance).not.toHaveBeenCalled()
    expect(api.deleteThingEvent).not.toHaveBeenCalled()
  })
})
