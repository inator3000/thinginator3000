// The /maintenance toolbar, as on Things: the search first, the filters behind
// the funnel, which says how many are set while its panel is closed. A filter
// narrows the list and stays in the address, so a reload of it opens on the
// same entries (the panel closed); the search works without opening the panel;
// Reset clears the filters and keeps what is typed. On a phone the search and
// the funnel share the first line. In Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'
import type { WorkspaceMaintenance, WorkspaceMaintenanceQuery } from '../../src/api/contracts'

const api = vi.hoisted(() => ({
  workspaceMaintenance: vi.fn(),
  maintenanceSummary: vi.fn(),
  places: vi.fn(),
  tags: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import MaintenanceView from '../../src/views/maintenance/MaintenanceView.vue'

const id = (n: number) => `019f0000-0000-7000-8000-${String(n).padStart(12, '0')}`
const entry = (n: number, title: string, thing: string, repeating: boolean) =>
  ({
    id: id(100 + n),
    thing_id: id(n),
    title,
    notes: null,
    cost: null,
    currency: null,
    scheduled_on: '2026-11-25',
    done_on: null,
    skipped_on: null,
    state: 'planned',
    series_id: repeating ? id(200 + n) : null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    days_left: 7,
    series: null,
    thing: { id: id(n), name: thing, is_place: false, cover: null },
  }) as unknown as WorkspaceMaintenance
const ENTRIES = [
  entry(1, 'Oil change', 'Car', false),
  entry(2, 'Descale', 'Coffee machine', true),
  entry(3, 'Yearly service', 'Boiler', true),
]

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  // The server's answer to what is asked: the search and Repeating narrow it.
  api.workspaceMaintenance.mockImplementation(async (query: WorkspaceMaintenanceQuery) => {
    const text = (query.q ?? '').toLowerCase()
    const items = ENTRIES.filter(
      (one) =>
        (!text || `${one.title} ${one.thing.name}`.toLowerCase().includes(text)) &&
        (query.repeating === undefined || !!one.series_id === query.repeating),
    )
    return { items, next_cursor: null, has_more: false, spent: null }
  })
  api.maintenanceSummary.mockResolvedValue({ overdue: 0, due_soon: 0, today: '2026-11-18' })
  api.places.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.settings.mockResolvedValue({ default_currency: 'EUR' })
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

/** The page at an address, mounted afresh: what a reload of it shows. */
async function openAt(address: string) {
  wrapper?.unmount()
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/maintenance', component: MaintenanceView },
      { path: '/things/:id', component: { render: () => null } },
    ],
  })
  await router.push(address)
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(RouterView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

const titles = () =>
  [...document.querySelectorAll('.t-strong')].map((node) => node.textContent?.trim())
const funnel = () => page.getByRole('button', { name: /^Filters/ })
const funnelName = () => funnel().element().getAttribute('aria-label')
const search = () => document.querySelector<HTMLInputElement>('input[aria-label="Search"]')
/** A filter's control, shown only while the panel is open. */
const repeating = () => page.getByRole('combobox', { name: 'Repeating' })

it('the funnel opens and closes the panel of filters; none of them is on the page while it is closed', async () => {
  await openAt('/maintenance')
  expect(titles()).toEqual(['Oil change', 'Descale', 'Yearly service'])
  expect(repeating().query()).toBeNull()
  expect(funnel().element().getAttribute('aria-expanded')).toBe('false')
  await funnel().click()
  await settle()
  await expect.element(repeating()).toBeVisible()
  await expect.element(page.getByRole('combobox', { name: 'Place' })).toBeVisible()
  await funnel().click()
  await settle()
  expect(repeating().query()).toBeNull()
})

it('a filter narrows the list, the closed funnel counts it, and a reload opens on it', async () => {
  await openAt('/maintenance')
  expect(funnelName()).toBe('Filters')
  await funnel().click()
  await settle()
  await repeating().click()
  await page.getByRole('option', { name: 'Repeating', exact: true }).click()
  await settle()
  expect(titles()).toEqual(['Descale', 'Yearly service'])
  await userEvent.keyboard('{Escape}')
  await settle()
  expect(repeating().query()).toBeNull()
  expect(funnelName()).toBe('Filters, 1 active')
  expect(router.currentRoute.value.query).toEqual({ repeating: 'yes' })

  await openAt(router.currentRoute.value.fullPath)
  expect(titles()).toEqual(['Descale', 'Yearly service'])
  expect(repeating().query()).toBeNull()
  expect(funnelName()).toBe('Filters, 1 active')
})

it('the search narrows the list with the panel closed, and Reset keeps it while clearing the filters', async () => {
  await openAt('/maintenance?repeating=yes')
  const box = search()
  if (!box) throw new Error('no search')
  await userEvent.type(box, 'boiler')
  await settle()
  expect(titles()).toEqual(['Yearly service'])
  expect(repeating().query()).toBeNull()
  expect(router.currentRoute.value.query).toEqual({ q: 'boiler', repeating: 'yes' })

  await funnel().click()
  await settle()
  await page.getByRole('button', { name: 'Reset filters' }).click()
  await settle()
  expect(funnelName()).toBe('Filters')
  expect(search()?.value).toBe('boiler')
  expect(router.currentRoute.value.query).toEqual({ q: 'boiler' })
})

it('in History the dates are filters too: counted while the panel is closed, cleared by Reset', async () => {
  await openAt('/maintenance?view=history&from=2026-10-01')
  expect(funnelName()).toBe('Filters, 1 active')
  expect(api.workspaceMaintenance.mock.calls.at(-1)?.[0]).toMatchObject({
    view: 'history',
    from: '2026-10-01',
  })
  await funnel().click()
  await settle()
  await page.getByRole('button', { name: 'Reset filters' }).click()
  await settle()
  expect(funnelName()).toBe('Filters')
  expect(router.currentRoute.value.query).toEqual({ view: 'history' })
})

it('on a phone the search and the funnel share the first line, as on Things, and nothing runs off it', async () => {
  await page.viewport(390, 844)
  await openAt('/maintenance')
  const box = search()?.getBoundingClientRect()
  const button = funnel().element().getBoundingClientRect()
  if (!box) throw new Error('no search')
  expect(Math.abs(box.top + box.height / 2 - (button.top + button.height / 2))).toBeLessThan(2)
  expect(box.width).toBeGreaterThan(250)
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(390)
})
