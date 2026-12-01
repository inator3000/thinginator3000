// Maintenance → Rules on a phone (390×844) and a desktop (1280×800): each
// rule's card, its name and search, its view picker, and every row's thing,
// chip and menu stay on screen without a sideways scroll; a long thing
// name wraps inside its row. New rule is the page header's action (floating
// on a phone); the rule's ⋮ ends its title's line, and on a phone the
// "N things · M expired" summary has a line of its own under the title. A rule with
// nothing snoozed or ignored has no view picker. The rule's dialog, with the search box and what
// it finds, fits the phone too. Everything in a rule's card (search, tabs, summary, rows) starts on
// the title's left edge, half the card's step under its header, and the tabs keep the rows' step
// above the first row. In Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import type { MaintenanceRule, MaintenanceRuleThing } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  maintenanceRules: vi.fn(),
  maintenanceRuleThings: vi.fn(),
  maintenanceSummary: vi.fn(),
  workspaceMaintenance: vi.fn(),
  listThings: vi.fn(),
  classes: vi.fn(),
  tags: vi.fn(),
  placeTree: vi.fn(),
  builtinClasses: vi.fn(),
  places: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import { dayKey } from '../../src/lib/maintenance'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const rule = {
  id: id(1),
  name: 'SIM cards expiring within the next two months',
  q: 'class:sim_card sim_card.expiry_date<+60d status:owned',
  due_key: 'sim_card.expiry_date',
  due_name: 'Expiry date',
  matching: 3,
  overdue: 1,
  snoozed: 2,
  ignored: 1,
  problem: null,
  created_at: '2026-11-01T10:00:00Z',
  updated_at: '2026-11-01T10:00:00Z',
} as unknown as MaintenanceRule
/** The day `days` from today on the page's calendar, `YYYY-MM-DD`. */
const dayFrom = (days: number) => {
  const day = new Date()
  day.setDate(day.getDate() + days)
  return dayKey(day)
}
const item = (n: number, name: string, due: string, overdue: boolean) =>
  ({
    thing: { id: id(100 + n), name, is_place: false, cover: null },
    due_on: due,
    act_on: dayFrom(-10 - n),
    overdue,
    snoozed_until: null,
    ignored: false,
  }) as unknown as MaintenanceRuleThing
const ITEMS = [
  item(1, 'SIM 1', dayFrom(-10), true),
  item(
    2,
    'Prepaid travel SIM card from the airport kiosk, the blue one in the drawer',
    dayFrom(5),
    false,
  ),
  item(3, 'SIM 3', dayFrom(30), false),
]

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.maintenanceRules.mockResolvedValue({ items: [rule], today: '2026-11-30' })
  api.maintenanceRuleThings.mockResolvedValue({ items: ITEMS, total: 3, today: '2026-11-30' })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-30' })
  api.workspaceMaintenance.mockResolvedValue({
    items: [],
    next_cursor: null,
    has_more: false,
    spent: null,
  })
  api.listThings.mockResolvedValue({ items: ITEMS.map((one) => one.thing), total: 3 })
  api.classes.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.placeTree.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.places.mockResolvedValue({ items: [] })
})

afterEach(async () => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
  await page.viewport(800, 600)
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 350))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openAt(address: string) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/maintenance', component: MaintenanceView },
      { path: '/things/:id', component: { render: () => null } },
      { path: '/things', component: { render: () => null } },
    ],
  })
  await router.push(address)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(RouterView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

function inside(node: Element | null | undefined, width: number) {
  expect(node).toBeTruthy()
  const box = (node as Element).getBoundingClientRect()
  expect(box.width).toBeGreaterThan(0)
  expect(box.left).toBeGreaterThanOrEqual(0)
  expect(box.right).toBeLessThanOrEqual(width)
}

for (const [width, height] of [
  [390, 844],
  [1280, 800],
] as const) {
  it(`the rules fit ${width}x${height}: no sideways scroll, every row's menu on screen`, async () => {
    await page.viewport(width, height)
    await openAt('/maintenance?view=rules')
    const root = document.scrollingElement ?? document.documentElement
    expect(root.scrollWidth).toBeLessThanOrEqual(width)
    const card = document.querySelector('[data-testid^="rule-"]')
    inside(card, width)
    expect(card?.textContent).toContain('3 things · 1 expired')
    inside(card?.querySelector('[role="tablist"]'), width)
    for (const one of ITEMS) {
      inside(document.querySelector(`button[aria-label="${one.thing.name}: rule actions"]`), width)
    }
    expect(document.body.textContent).toContain('11 days late')
    expect(document.body.textContent).toContain('expired 10 days ago')
    expect(document.body.textContent).toContain('Expiry date')
    // New rule: the header's action, on the title's line on a desktop.
    const make = [...document.querySelectorAll('button')].find(
      (node) => node.textContent?.trim() === 'New rule',
    )
    inside(make, width)
    const title = document.querySelector('h1')?.getBoundingClientRect()
    const made = make?.getBoundingClientRect()
    if (width > 767) expect(Math.abs((made?.top ?? 0) - (title?.top ?? 99))).toBeLessThan(12)
    else expect(made?.bottom ?? 0).toBeLessThanOrEqual(height)
    // The rule's ⋮ ends its title's line; on a phone the summary is under the title.
    const heading = card?.querySelector('h2')?.getBoundingClientRect()
    const menu = card?.querySelector('button[aria-label$=": actions"]')
    inside(menu, width)
    const menuBox = menu?.getBoundingClientRect()
    expect(
      Math.abs(
        (menuBox?.top ?? 0) +
          (menuBox?.height ?? 0) / 2 -
          ((heading?.top ?? 0) + (heading?.height ?? 0) / 2),
      ),
    ).toBeLessThan(8)
    const summary = card?.querySelector('[data-testid="rule-summary"]')?.getBoundingClientRect()
    if (width > 767) expect(Math.abs((summary?.top ?? 0) - (heading?.top ?? 99))).toBeLessThan(12)
    else expect(summary?.top ?? 0).toBeGreaterThanOrEqual(heading?.bottom ?? 999)
  })

  it(`a rule's card keeps one left edge, the kit's step under its header and the row step under its tabs at ${width}x${height}`, async () => {
    await page.viewport(width, height)
    await openAt('/maintenance?view=rules')
    const card = document.querySelector('[data-testid^="rule-"]')
    const edge = card?.querySelector('h2')?.getBoundingClientRect().left ?? -1
    // The search (and on a phone the summary) starts where the title does, as do the tabs when
    // they wrap under the search, and every row's thing.
    const code = card?.querySelector('code')?.getBoundingClientRect()
    const tabs = card?.querySelector('[role="tablist"]')?.getBoundingClientRect()
    const starts = [code?.left ?? -1]
    if ((tabs?.top ?? 0) >= (code?.bottom ?? 0)) starts.push(tabs?.left ?? -1)
    if (width <= 767) {
      starts.push(
        card?.querySelector('[data-testid="rule-summary"]')?.getBoundingClientRect().left ?? -1,
      )
    }
    const rows = [...(card?.querySelectorAll('a[href^="/things/"]') ?? [])]
    expect(rows.length).toBe(ITEMS.length)
    const content = (row: Element) => {
      const box = row.getBoundingClientRect()
      const style = getComputedStyle(row)
      return {
        left: box.left + parseFloat(style.paddingLeft),
        top: box.top + parseFloat(style.paddingTop),
        bottom: box.bottom - parseFloat(style.paddingBottom),
      }
    }
    const lefts = [...starts, ...rows.map((row) => content(row).left)]
    for (const left of lefts) expect(Math.abs(left - edge)).toBeLessThan(1)
    // From the tabs' underline to the first row's thing: the same step as between two rows.
    const above = Math.max(tabs?.bottom ?? 0, code?.bottom ?? 0)
    // Under the header strip, the first line (summary on a phone, else search and tabs) sits half
    // the card's step below it, as the kit places any CardContent under a CardHeader.
    const step = parseFloat(getComputedStyle(card as Element).getPropertyValue('--ik-card-step'))
    expect(step).toBeGreaterThan(0)
    const strip = card?.querySelector('header')?.getBoundingClientRect().bottom ?? -99
    const lines = [
      code,
      tabs,
      card?.querySelector('[data-testid="rule-summary"]')?.getBoundingClientRect(),
    ]
    const firstLine = Math.min(
      ...lines.filter((box) => box && box.bottom > strip).map((box) => box?.top ?? 999),
    )
    expect(Math.abs(firstLine - strip - step / 2)).toBeLessThan(1)
    const first = content(rows[0] as Element)
    const second = content(rows[1] as Element)
    expect(Math.abs(first.top - above - (second.top - first.bottom))).toBeLessThan(1)
  })

  it(`a rule with nothing snoozed or ignored has no view picker at ${width}x${height}`, async () => {
    await page.viewport(width, height)
    api.maintenanceRules.mockResolvedValue({
      items: [{ ...rule, snoozed: 0, ignored: 0 }],
      today: '2026-11-30',
    })
    await openAt('/maintenance?view=rules')
    const card = document.querySelector('[data-testid^="rule-"]')
    inside(card, width)
    expect(card?.querySelector('[role="tablist"]')).toBeNull()
  })

  it(`the rule's dialog fits ${width}x${height} with what its search finds`, async () => {
    await page.viewport(width, height)
    await openAt(
      '/maintenance?view=rules&new_rule=class%3Asim_card%20sim_card.expiry_date%3C%2B60d',
    )
    await settle()
    const dialog = document.querySelector('dialog[open]')
    inside(dialog?.querySelector('[aria-label="Search"]'), width)
    const preview = dialog?.querySelector('[data-testid="rule-preview"]')
    expect(preview?.textContent).toContain('3 things match now')
    const create = [...(dialog?.querySelectorAll('button') ?? [])].find(
      (node) => node.textContent?.trim() === 'Create rule',
    )
    inside(create, width)
    expect(create?.getBoundingClientRect().bottom ?? 0).toBeLessThanOrEqual(height)
  })
}
