// A workspace that holds places but no things yet: the dashboard counts the
// places as places (not as things) and shows them, not the "No things yet"
// welcome meant for an empty workspace.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({ dashboard: vi.fn(), places: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = (things: number, places: number) => ({
  things,
  status_counts: { owned: things, wanted: 0, gone: 0 },
  places,
  top_level_places: places,
  added_last_7_days: things,
  recently_added: [],
  warranties_ending: [],
  maintenance_due: [],
  maintenance_due_count: 0,
  maintenance_overdue_count: 0,
  needs_attention_count: 0,
  needs_attention: [],
  classes: [],
  paid_by_currency: [],
})

const place = (id: string, name: string) => ({
  id: `019f0000-0000-7000-8000-0000000000${id}`,
  name,
  children_count: 0,
  descendants_count: 0,
  preview: [],
  cover: null,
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

describe('dashboard with places only', () => {
  it('shows the places, not the empty-workspace welcome', async () => {
    api.dashboard.mockResolvedValue(board(0, 2))
    api.places.mockResolvedValue({ items: [place('01', 'Garage'), place('02', 'Office')] })

    const text = await pageText()

    expect(text).not.toContain('No things yet')
    expect(text).toContain('Only places so far.')
    expect(text).toContain('Garage')
  })

  it('welcomes an empty workspace', async () => {
    api.dashboard.mockResolvedValue(board(0, 0))
    api.places.mockResolvedValue({ items: [] })

    expect(await pageText()).toContain('No things yet')
  })
})
