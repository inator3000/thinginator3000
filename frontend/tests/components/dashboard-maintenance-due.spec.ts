// The dashboard's "Maintenance due": planned entries due within 30 days or
// overdue, each with its Thing, day and cost; overdue ones say so in red and
// the header counts them; more than it names are counted below; nothing due,
// no card.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Dashboard, ThingSummary } from '../../src/api/contracts'

const api = vi.hoisted(() => ({ dashboard: vi.fn(), places: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const boiler = {
  id: '019f0000-0000-7000-8000-0000000000b1',
  name: 'Газовий котел',
  cover: null,
} as unknown as ThingSummary

function board(due: Dashboard['maintenance_due'], count = due.length): Dashboard {
  return {
    things: 1,
    status_counts: { owned: 1, wanted: 0, gone: 0 },
    places: 0,
    top_level_places: 0,
    added_last_7_days: 1,
    recently_added: [],
    warranties_ending: [],
    maintenance_due: due,
    maintenance_due_count: count,
    needs_attention_count: 0,
    needs_attention: [],
    classes: [],
    paid_by_currency: [],
  }
}

const entry = (title: string, days: number, scheduled: string, cost: string | null = null) => ({
  id: `019f0000-0000-7000-8000-0000000000e${days + 5}`,
  title,
  scheduled_on: scheduled,
  cost,
  currency: cost ? 'UAH' : null,
  days_left: days,
  thing: boiler,
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.restoreAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function pageText() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return document.body.textContent?.replace(/\s+/g, ' ') ?? ''
}

it('names each due entry with its thing, day and cost', async () => {
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockResolvedValue(
    board(
      [
        entry('Чистка пальника', -3, '2026-10-30', '1800.00'),
        entry('Annual service', 0, '2026-11-02'),
        entry('Filter', 5, '2026-11-07'),
      ],
      5,
    ),
  )

  const text = await pageText()

  expect(text).toContain('Maintenance due')
  expect(text).toContain('1 overdue')
  expect(text).toContain('Чистка пальника')
  expect(text).toContain('30 Oct 2026 · ₴1,800 · Газовий котел')
  expect(text).toContain('overdue 3 days')
  expect(text).toContain('today')
  expect(text).toContain('in 5 days')
  expect(text).toContain('2 more due')
  const overdueChip = [...document.body.querySelectorAll('.inator-tone-chip')].find((chip) =>
    chip.textContent?.includes('overdue 3 days'),
  )
  expect(overdueChip?.className).toContain('inator-tone-chip--danger')
})

it('shows no card when nothing is due', async () => {
  api.places.mockResolvedValue({ items: [] })
  api.dashboard.mockResolvedValue(board([]))

  const text = await pageText()

  expect(text).toContain('Warranties ending')
  expect(text).not.toContain('Maintenance due')
})
