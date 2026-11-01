// Things → ⋮ → Import…: only the workspace's owners get it, and an import the
// dialog follows to its end refreshes the list and its place/tag filters.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false })),
  placeTree: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  imports: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ExportModal from '../../src/components/ExportModal.vue'
import ImportModal from '../../src/components/ImportModal.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

async function openThings(role: 'owner' | 'editor' | 'viewer') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role }],
    default_workspace_id: 'w1',
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push('/things')
  wrapper = mount(
    {
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

function menuButtons() {
  return document.body.querySelectorAll('button[aria-label="More actions"]')
}

describe('the Things page import entry', () => {
  it('offers Import… to owners and refreshes what a finished import brought', async () => {
    await openThings('owner')
    expect(menuButtons().length).toBeGreaterThan(0)
    const lists = api.listThings.mock.calls.length
    const tags = api.tags.mock.calls.length
    const places = api.placeTree.mock.calls.length
    wrapper?.findComponent(ImportModal).vm.$emit('imported')
    await flushPromises()
    expect(api.listThings.mock.calls.length).toBeGreaterThan(lists)
    expect(api.tags.mock.calls.length).toBeGreaterThan(tags)
    expect(api.placeTree.mock.calls.length).toBeGreaterThan(places)
  })

  it('leaves editors without an import entry, with Export… in the menu', async () => {
    await openThings('editor')
    expect(menuButtons().length).toBeGreaterThan(0)
    expect(wrapper?.findComponent(ImportModal).exists()).toBe(false)
    expect(wrapper?.findComponent(ExportModal).exists()).toBe(true)
  })

  it('shows viewers no menu at all', async () => {
    await openThings('viewer')
    expect(menuButtons()).toHaveLength(0)
    expect(wrapper?.findComponent(ExportModal).exists()).toBe(false)
  })
})
