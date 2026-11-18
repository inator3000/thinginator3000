// The dashboard's Classes card ranks the classes by how many things they
// hold; each row is a link to that class's editor (the root RankedBarRow
// could not link), its rail a meter named by the class and valued by the
// count against the top class's count.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { builtin, cardsBody, dashboardsBody } from './dashboard-support'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const SERVER = '019f0000-0000-7000-8000-000000000a01'
const PHONE = '019f0000-0000-7000-8000-000000000a02'

const board = () => ({
  things: 7,
  status_counts: { owned: 7, wanted: 0, gone: 0 },
  places: 1,
  top_level_places: 1,
  added_last_7_days: 0,
  recently_added: [],
  warranties_ending: [],
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [
    { id: SERVER, name: 'Server', things_count: 5 },
    { id: PHONE, name: 'Phone', things_count: 2 },
  ],
  paid_by_currency: [],
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  api.dashboard.mockResolvedValue(board())
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      builtin('classes', false, {
        things: 7,
        classes: board().classes.map((one) => ({
          id: one.id,
          name: one.name,
          things: one.things_count,
        })),
        class_count: 2,
      }),
    ]),
  )
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

function rowOf(name: string): HTMLElement {
  const meter = [...document.querySelectorAll<HTMLElement>('[role="meter"]')].find((rail) => {
    const label = document.getElementById(rail.getAttribute('aria-labelledby') ?? '')
    return label?.textContent?.trim() === name
  })
  if (!meter) throw new Error(`no ranked row named ${name}`)
  return meter
}

describe('dashboard classes card', () => {
  it('links every class row to its editor', async () => {
    await open()

    const server = rowOf('Server').closest('a')
    const phone = rowOf('Phone').closest('a')
    expect(server?.getAttribute('href')).toBe(`/classes/${SERVER}`)
    expect(phone?.getAttribute('href')).toBe(`/classes/${PHONE}`)
  })

  it('reports each count against the top class', async () => {
    await open()

    const phone = rowOf('Phone')
    expect(phone.getAttribute('aria-valuenow')).toBe('2')
    expect(phone.getAttribute('aria-valuemax')).toBe('5')
    expect(phone.getAttribute('aria-valuetext')).toBe('2')
    expect(rowOf('Server').getAttribute('aria-valuenow')).toBe('5')
  })

  it('navigates to the class on click', async () => {
    const router = await open()

    rowOf('Phone').closest('a')!.click()
    await flushPromises()

    expect(router.currentRoute.value.path).toBe(`/classes/${PHONE}`)
  })
})
