// The Maintenance card's Scheduled / History switch is two light text tabs,
// "Scheduled  History 2", not a boxed segmented control: no frame or fill,
// the open tab on the brand underline, a muted count after a label and no
// count on an empty tab, the spend still beside the title. A press and the
// arrow keys switch the rows. Measured in Chromium with the kit's stylesheet
// and the card's own, in the Thing page's side card (340) and on a phone (362).
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'
import { h } from 'vue'
import type { MaintenanceEntry } from '../../src/api/contracts'

const THING = '019f0000-0000-7000-8000-0000000000b1'
const base = {
  thing_id: THING,
  notes: null,
  series_id: null,
  skipped_on: null,
  created_at: '2026-01-01T10:00:00Z',
  updated_at: '2026-01-01T10:00:00Z',
} as const
const done = (id: string, title: string, on: string, cost: string): MaintenanceEntry => ({
  ...base,
  id,
  title,
  scheduled_on: null,
  done_on: on,
  cost,
  currency: 'UAH',
  state: 'done',
})
const planned = (id: string, title: string, on: string): MaintenanceEntry => ({
  ...base,
  id,
  title,
  scheduled_on: on,
  done_on: null,
  cost: null,
  currency: null,
  state: 'planned',
})

const history = [
  done('019f0000-0000-7000-8000-0000000000e1', 'Чистка пальника', '2026-10-03', '1500.00'),
  done('019f0000-0000-7000-8000-0000000000e2', 'Descale', '2026-06-12', '700.00'),
]
const spent = [{ currency: 'UAH', total: '2200.00', entries: 2 }]

const api = vi.hoisted(() => ({ maintenance: vi.fn(), settings: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingMaintenance from '../../src/components/ThingMaintenance.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({ default_currency: 'UAH' })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function card(width: number, items: MaintenanceEntry[]) {
  api.maintenance.mockResolvedValue({ items, series: [], spent, limit: 500 })
  wrapper = mount(
    {
      render: () =>
        h('div', { style: { width: `${width}px` } }, [h(ThingMaintenance, { thingId: THING })]),
    },
    { attachTo: document.body },
  )
  await flushPromises()
}

const tabs = () => [...document.querySelectorAll<HTMLElement>('[role="tablist"] [role="tab"]')]
const tab = (word: string) => {
  const found = tabs().find((node) => node.textContent?.trim().startsWith(word))
  if (!found) throw new Error(`no ${word} tab`)
  return found
}
const titles = () =>
  [...document.querySelectorAll('[role="tabpanel"] .t-strong')].map((node) =>
    node.textContent?.trim(),
  )

describe("the Maintenance card's tabs", () => {
  for (const width of [340, 362]) {
    it(`are light text tabs with a muted count and no 0 in a ${width}px card`, async () => {
      await card(width, history)
      // Nothing scheduled: it opens on History; Scheduled shows only its word.
      expect(tabs().map((node) => node.textContent?.trim())).toEqual(['Scheduled', 'History2'])
      expect(tabs().map((node) => node.getAttribute('aria-label'))).toEqual([
        'Scheduled, 0',
        'History, 2',
      ])
      expect(tab('History').getAttribute('aria-selected')).toBe('true')
      expect(titles()).toEqual(['Чистка пальника', 'Descale'])
      for (const node of tabs()) {
        const style = getComputedStyle(node)
        expect(style.backgroundColor, 'no fill').toBe('rgba(0, 0, 0, 0)')
        expect(style.borderTopWidth, 'no frame').toBe('0px')
        expect(node.getBoundingClientRect().height).toBe(32)
      }
      const open = getComputedStyle(tab('History'), '::after')
      expect(parseFloat(open.height)).toBe(2)
      expect(open.backgroundColor).not.toBe('rgba(0, 0, 0, 0)')
      expect(getComputedStyle(tab('Scheduled'), '::after').backgroundColor).toBe('rgba(0, 0, 0, 0)')
      const count = tab('History').lastElementChild as HTMLElement
      expect(getComputedStyle(count).color).not.toBe(getComputedStyle(tab('History')).color)
      // The spend stays on the title's line, the tabs and the card inside its width.
      const header = document.querySelector<HTMLElement>('.ik-card__header')
      expect(header?.textContent).toContain('₴2,200 spent')
      const title = [...(header?.querySelectorAll('*') ?? [])].find(
        (node) => node.textContent?.trim() === 'Maintenance',
      )
      const hint = [...(header?.querySelectorAll('*') ?? [])].find(
        (node) => node.textContent?.trim() === '₴2,200 spent',
      )
      const titleBox = title?.getBoundingClientRect()
      const hintBox = hint?.getBoundingClientRect()
      expect(
        Math.abs(
          (titleBox?.top ?? 0) +
            (titleBox?.height ?? 0) / 2 -
            (hintBox?.top ?? 99) -
            (hintBox?.height ?? 0) / 2,
        ),
      ).toBeLessThan(4)
      const list = document.querySelector<HTMLElement>('[role="tablist"]')
      expect(list?.getBoundingClientRect().right).toBeLessThanOrEqual(width + 0.5)
    })
  }

  it('switch the rows on a press and with the arrow keys', async () => {
    await card(340, [
      planned('019f0000-0000-7000-8000-0000000000e3', 'Change the filter', '2026-12-31'),
      ...history,
    ])
    expect(tabs().map((node) => node.textContent?.trim())).toEqual(['Scheduled1', 'History2'])
    expect(tab('Scheduled').getAttribute('aria-selected')).toBe('true')
    expect(titles()).toEqual(['Change the filter'])
    await userEvent.click(tab('History'))
    await flushPromises()
    expect(titles()).toEqual(['Чистка пальника', 'Descale'])
    // The panel is the one the open tab controls.
    expect(
      document
        .getElementById(tab('History').getAttribute('aria-controls') ?? '')
        ?.getAttribute('role'),
    ).toBe('tabpanel')
    await userEvent.keyboard('{ArrowLeft}')
    await flushPromises()
    expect(document.activeElement).toBe(tab('Scheduled'))
    expect(tab('Scheduled').getAttribute('aria-selected')).toBe('true')
    expect(titles()).toEqual(['Change the filter'])
    await userEvent.keyboard('{ArrowLeft}')
    await flushPromises()
    expect(document.activeElement).toBe(tab('History'))
    expect(titles()).toEqual(['Чистка пальника', 'Descale'])
    // Only the open tab is a Tab stop.
    expect(tabs().map((node) => node.tabIndex)).toEqual([-1, 0])
    // A press 3px under a tab's line is the tab's; 6px under it, the first row's.
    const at = (node: HTMLElement, below: number) => {
      const r = node.getBoundingClientRect()
      return document.elementFromPoint(r.left + r.width / 2, r.bottom + below)
    }
    for (const node of tabs()) expect(at(node, 3)?.closest('[role="tab"]')).toBe(node)
    expect(at(tab('Scheduled'), 6)?.closest('.ik-row')).not.toBeNull()
  })
})
