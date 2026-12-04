// Import lives in Settings → General → Contents. The Things page has no ⋮
// of its own; an owner gets "Import from a file" where things are added
// (the empty page, the Add thing dialog), which opens the same import, and
// an import the dialog follows to its end refreshes the list and its
// place/tag filters. Editors and viewers get no import entry.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  lists: vi.fn(async () => ({ items: [] })),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false })),
  placeTree: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  imports: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  nextAssetId: vi.fn(async () => ({ label: null })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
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
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const buttons = (label: string) =>
  [...document.body.querySelectorAll('button')].filter(
    (one) => one.textContent?.trim() === label || one.getAttribute('aria-label') === label,
  )
const header = () => document.body.querySelector('.ik-page-header') as HTMLElement
const openDialog = () => document.body.querySelector<HTMLElement>('dialog[open]')

async function press(button: HTMLButtonElement | undefined) {
  if (!button) throw new Error('no such button')
  button.click()
  await flushPromises()
}

describe('the Things page and import', () => {
  it.each(['owner', 'editor', 'viewer'] as const)(
    'has only Add thing in its header, no ⋮ (%s)',
    async (role) => {
      await openThings(role)
      expect(header().querySelector('[aria-haspopup="menu"]')).toBeNull()
      expect(header().textContent).not.toMatch(/Import|Export/)
    },
  )

  it('opens the import from "Import from a file" on the empty page, for an owner', async () => {
    await openThings('owner')
    expect(document.body.textContent).toContain('No things yet')
    await press(buttons('Import from a file')[0])
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    const shown = wrapper?.findAllComponents(ImportModal).filter((one) => one.props('show'))
    expect(shown).toHaveLength(1)
  })

  it('opens the import from the Add thing dialog, which closes first', async () => {
    await openThings('owner')
    await press(buttons('Add thing')[0])
    await vi.waitFor(() =>
      expect(openDialog()?.querySelector('[aria-label="Import from a file"]')).toBeTruthy(),
    )
    const inDialog =
      openDialog()?.querySelector<HTMLButtonElement>('button[aria-label="Import from a file"]') ??
      undefined
    await press(inDialog)
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    expect(document.body.querySelectorAll('dialog[open]')).toHaveLength(1)
    const shown = wrapper?.findAllComponents(ImportModal).filter((one) => one.props('show'))
    expect(shown).toHaveLength(1)
  })

  it('refreshes what a finished import brought, from the empty page or the Add thing dialog', async () => {
    await openThings('owner')
    const imports = wrapper?.findAllComponents(ImportModal) ?? []
    expect(imports).toHaveLength(2)
    for (const one of imports) {
      const lists = api.listThings.mock.calls.length
      const tags = api.tags.mock.calls.length
      const places = api.placeTree.mock.calls.length
      one.vm.$emit('imported')
      await flushPromises()
      expect(api.listThings.mock.calls.length).toBeGreaterThan(lists)
      expect(api.tags.mock.calls.length).toBeGreaterThan(tags)
      expect(api.placeTree.mock.calls.length).toBeGreaterThan(places)
    }
  })

  it.each(['editor', 'viewer'] as const)('gives no import entry anywhere (%s)', async (role) => {
    await openThings(role)
    expect(buttons('Import from a file')).toHaveLength(0)
    expect(wrapper?.findComponent(ImportModal).exists()).toBe(false)
    if (role === 'editor') {
      await press(buttons('Add thing')[0])
      await vi.waitFor(() => expect(openDialog()?.textContent).toContain('Cancel'))
      expect(openDialog()?.querySelector('[aria-label="Import from a file"]')).toBeNull()
    }
  })
})
