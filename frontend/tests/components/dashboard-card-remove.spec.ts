// Customize's Remove deletes a card on the server (a group's tiles and
// searches with it), so it asks first, as deleting a page does; Cancel
// leaves the card where it was. It once deleted at once, one tap from Hide.
// In the card's ⋮ it stands apart from Hide and Duplicate, below a line.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import type { DashboardCard } from '../../src/api/contracts'
import { cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  deleteDashboardCard: vi.fn(),
  saveDashboardLayout: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = {
  things: 9,
  status_counts: { owned: 7, wanted: 2, gone: 0 },
  places: 1,
  top_level_places: 1,
  added_last_7_days: 3,
  recently_added: [],
  warranties_ending: [],
  warranty_soon_days: 30,
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [],
}

const servers: DashboardCard = {
  key: 'c1',
  id: 'c1',
  kind: 'query',
  title: 'Servers',
  query: 'class:Server',
  aggregate: 'count',
  field: null,
  top_n: null,
  column: 'narrow',
  span: 'column',
  click_through: true,
  hidden: false,
  result: { things: 4 },
} as DashboardCard

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

const settle = async () => {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}

async function customize() {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), servers]),
  )
  api.deleteDashboardCard.mockResolvedValue(undefined)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  // As the app's frame mounts a page: AppScaffold's ConfirmHost beside it.
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  button('Customize dashboard').click()
  await flushPromises()
}

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

/** The rows of the card's ⋮, in order, a line as "—". */
async function openMore(title: string) {
  const trigger = button(`More for ${title}`)
  trigger.click()
  await flushPromises()
  const list = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
  if (!list) throw new Error(`No menu for ${title}`)
  return list
}

async function remove(title: string) {
  const list = await openMore(title)
  const row = [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === 'Remove',
  )
  if (!row) throw new Error('No Remove')
  row.click()
  await settle()
}

const question = () => document.querySelector('dialog[open]')

describe('Remove in Customize', () => {
  it('asks before it deletes the card, and Cancel keeps it', async () => {
    await customize()
    await remove('Servers')

    expect(text(question())).toContain('Remove “Servers”?')
    expect(api.deleteDashboardCard).not.toHaveBeenCalled()
    button('Cancel', question()!).click()
    await settle()

    expect(api.deleteDashboardCard).not.toHaveBeenCalled()
    expect(document.querySelector('[data-card="c1"]')).not.toBeNull()
  })

  it('deletes it once the question is answered Remove', async () => {
    await customize()
    await remove('Servers')
    button('Remove', question()!).click()
    await settle()

    expect(api.deleteDashboardCard).toHaveBeenCalledWith('c1')
    expect(document.querySelector('[data-card="c1"]')).toBeNull()
  })

  it('stands apart from Hide, below a line', async () => {
    await customize()
    const list = await openMore('Servers')
    const rows = [
      ...list.querySelectorAll<HTMLElement>('[role="menuitem"], [role="separator"]'),
    ].map((el) => (el.getAttribute('role') === 'separator' ? '—' : text(el)))
    expect(rows.at(-1)).toBe('Remove')
    expect(rows.at(-2)).toBe('—')
    expect(rows).toContain('Hide')
  })
})
