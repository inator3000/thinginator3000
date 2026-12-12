// History's filter is three light text tabs, "All  Maintenance  Changes" in
// edit mode and "Important  Maintenance  Changes" outside it, like
// the kit's other text tabs: no frame or fill, the open one on the brand
// underline. "+ Log" stands on the title's line. A done entry's notes wrap
// inside the card, and in edit mode its pencil and bin stand inside it too. The
// Maintenance card's notes are one line, cut short. Measured in Chromium with
// the kit's stylesheet, in the Thing page's side card (340) and on a phone (362).
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { defineComponent, h, ref } from 'vue'
import type { HistoryKind, MaintenanceEntry, ThingEvent } from '../../src/api/contracts'
import { provideEditMode } from '../../src/lib/editMode'

const THING = '019f0000-0000-7000-8000-0000000000b1'
const LONG =
  'Pump hums for a minute, then stops; the display shows E04. Called the installer, who comes on Thursday morning with a new pump.'
const broke: MaintenanceEntry = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: THING,
  title: 'Broke',
  notes: LONG,
  cost: '1200.00',
  currency: 'UAH',
  scheduled_on: null,
  done_on: '2026-11-01',
  skipped_on: null,
  state: 'done',
  series_id: null,
  created_at: '2026-11-01T08:00:00Z',
  updated_at: '2026-11-01T08:00:00Z',
}
const planned: MaintenanceEntry = {
  ...broke,
  id: '019f0000-0000-7000-8000-0000000000e2',
  title: 'Descale',
  done_on: null,
  scheduled_on: '2027-01-10',
  state: 'planned',
  cost: null,
  currency: null,
}
const items: ThingEvent[] = [
  {
    id: broke.id,
    thing_id: THING,
    event_type: 'maintenance_record',
    payload: {},
    save_id: null,
    created_by_id: null,
    created_at: '2026-11-01T08:00:00Z',
    linkable_thing_ids: [],
    maintenance: broke,
  },
  {
    id: '019f0000-0000-7000-8000-0000000000e3',
    thing_id: THING,
    event_type: 'created',
    payload: {},
    save_id: null,
    created_by_id: null,
    created_at: '2026-10-01T08:00:00Z',
    linkable_thing_ids: [],
    maintenance: null,
  },
]

const api = vi.hoisted(() => ({ maintenance: vi.fn(), settings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingHistory from '../../src/components/ThingHistory.vue'
import ThingMaintenance from '../../src/components/ThingMaintenance.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
  api.maintenance.mockResolvedValue({ items: [planned, broke], series: [], spent: [], limit: 500 })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function cards(width: number, edit = true) {
  const Host = defineComponent({
    setup() {
      provideEditMode(ref(edit))
      const kind = ref<HistoryKind>('all')
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items, next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () =>
        h('div', { style: { width: `${width}px` } }, [
          h(ThingHistory, {
            thingId: THING,
            pager,
            kind: kind.value,
            'onUpdate:kind': (next: HistoryKind) => {
              kind.value = next
            },
          }),
          h(ThingMaintenance, { thingId: THING }),
        ])
    },
  })
  wrapper = mount(Host, { attachTo: document.body })
  await flushPromises()
}

const history = () => document.querySelector<HTMLElement>('.ik-card') as HTMLElement
const tabs = () => [...history().querySelectorAll<HTMLElement>('[role="tablist"] [role="tab"]')]
const box = (node: Element | null | undefined) => node?.getBoundingClientRect() as DOMRect

describe("History's filter and its done entries", () => {
  for (const width of [340, 362]) {
    it(`fit Important outside edit mode on one line of a ${width}px card`, async () => {
      await cards(width, false)
      expect(tabs().map((node) => node.textContent?.trim())).toEqual([
        'Important',
        'Maintenance',
        'Changes',
      ])
      const tops = tabs().map((node) => Math.round(box(node).top))
      expect(new Set(tops).size, 'one line').toBe(1)
      for (const node of tabs()) expect(box(node).right).toBeLessThanOrEqual(width + 0.5)
    })

    it(`fit a ${width}px card: light tabs, Log on the title's line, notes and actions inside`, async () => {
      await cards(width)
      expect(tabs().map((node) => node.textContent?.trim())).toEqual([
        'All',
        'Maintenance',
        'Changes',
      ])
      for (const node of tabs()) {
        const style = getComputedStyle(node)
        expect(style.backgroundColor, 'no fill').toBe('rgba(0, 0, 0, 0)')
        expect(style.borderTopWidth, 'no frame').toBe('0px')
        expect(box(node).right).toBeLessThanOrEqual(width + 0.5)
      }
      expect(getComputedStyle(tabs()[0] as HTMLElement, '::after').backgroundColor).not.toBe(
        'rgba(0, 0, 0, 0)',
      )
      // "+ Log" on the title's line, inside the card.
      const header = history().querySelector('.ik-card__header')
      const log = [...(header?.querySelectorAll('button') ?? [])].find(
        (node) => node.textContent?.trim() === 'Log',
      )
      const title = [...(header?.querySelectorAll('*') ?? [])].find(
        (node) => node.textContent?.trim() === 'History',
      )
      const middle = (rect: DOMRect) => rect.top + rect.height / 2
      expect(Math.abs(middle(box(log)) - middle(box(title)))).toBeLessThan(4)
      expect(box(log).right).toBeLessThanOrEqual(width + 0.5)
      // The whole note, wrapped inside the card.
      const note = history().querySelector<HTMLElement>('.t-timeline__note')
      expect(note?.textContent).toBe(LONG)
      expect(box(note).right).toBeLessThanOrEqual(width + 0.5)
      expect(box(note).height).toBeGreaterThan(30)
      // In edit mode the done entry's pencil and bin, after its time, inside the card.
      const actions = [
        ...history().querySelectorAll<HTMLElement>(
          '.t-timeline__item:first-child .t-timeline__actions button',
        ),
      ]
      expect(actions.map((node) => node.getAttribute('aria-label'))).toEqual([
        'Edit entry',
        'Delete entry',
      ])
      for (const node of actions) expect(box(node).right).toBeLessThanOrEqual(width + 0.5)
      // The Maintenance card's note: one line, cut short.
      const line = document.querySelector<HTMLElement>('.ik-row .t-note-line')
      expect(line?.textContent).toBe(LONG)
      expect(line?.scrollWidth).toBeGreaterThan(line?.clientWidth ?? 0)
      expect(box(line).height).toBeLessThan(22)
      expect(box(line).right).toBeLessThanOrEqual(width + 0.5)
    })
  }
})
