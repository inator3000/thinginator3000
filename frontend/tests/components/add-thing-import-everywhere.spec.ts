// An owner gets "Import from a file" wherever the Add thing dialog adds a
// Thing, not only on the Things page: on the dashboard, under Places and on
// a label's page it closes the dialog and opens the same import, and an
// import followed to its
// end there shows what it brought. Editors get no import; nor does "Add
// inside", whose place an import would not use.
import { flushPromises, mount } from '@vue/test-utils'
import { ApiError } from '@inator/ui-kit/api'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  places: vi.fn(async () => ({ items: [] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  imports: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  nextAssetId: vi.fn(async () => ({ label: null })),
  thingByAsset: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ImportModal from '../../src/components/ImportModal.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'
import PlacesView from '../../src/views/places/PlacesView.vue'
import AssetView from '../../src/views/things/AssetView.vue'
import { BUILTIN_KEYS, builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'

const board = () => ({
  things: 0,
  status_counts: { owned: 0, wanted: 0, gone: 0 },
  places: 0,
  top_level_places: 0,
  added_last_7_days: 0,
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

let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  router = undefined
  workspaceStore.clear()
  vi.clearAllMocks()
  document.body.innerHTML = ''
})

function signIn(role: 'owner' | 'editor') {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'shared', role }],
    default_workspace_id: 'w1',
  })
}

async function openPage(path: string, component: object, role: 'owner' | 'editor', visit = path) {
  signIn(role)
  api.dashboard.mockResolvedValue(board())
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([
      countsGroup({ things: 0, places: 0, wanted: 0, gone: 0 }),
      ...BUILTIN_KEYS.map((key) => builtin(key)),
    ]),
  )
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path, component },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(visit)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const openDialog = () => document.body.querySelector<HTMLElement>('dialog[open]')
const inDialog = (label: string) =>
  [...(openDialog()?.querySelectorAll('button') ?? [])].find(
    (one) => one.textContent?.trim() === label,
  )

async function press(label: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (one) => one.textContent?.trim() === label || one.getAttribute('aria-label') === label,
  )
  if (!button) throw new Error(`no ${label}`)
  button.click()
  await flushPromises()
  await vi.waitFor(() => expect(inDialog('Cancel')).toBeTruthy())
}

/** The import the Add thing dialog opens: the one ImportModal shown. */
const shownImport = () =>
  wrapper?.findAllComponents(ImportModal).find((one) => one.props('show') === true)

describe('"Import from a file" in the Add thing dialog', () => {
  it('on the dashboard, opens the import in place of the dialog, and a finished import reloads the board', async () => {
    await openPage('/', DashboardView, 'owner')
    await press('Add thing')
    const importing = inDialog('Import from a file')
    expect(importing).toBeTruthy()
    importing!.click()
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    expect(document.body.querySelectorAll('dialog[open]')).toHaveLength(1)
    const loads = api.dashboard.mock.calls.length
    shownImport()!.vm.$emit('imported')
    await flushPromises()
    expect(api.dashboard.mock.calls.length).toBeGreaterThan(loads)
  })

  it('under Places, opens the import too, and a finished import reloads the places', async () => {
    await openPage('/places', PlacesView, 'owner')
    await press('Add place')
    inDialog('Import from a file')!.click()
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    const loads = api.placeTree.mock.calls.length
    shownImport()!.vm.$emit('imported')
    await flushPromises()
    expect(api.placeTree.mock.calls.length).toBeGreaterThan(loads)
  })

  it("on a label's page, opens the import too, and once its summary is closed goes to the Thing it brought", async () => {
    api.thingByAsset.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 404 }),
        'Thing not found',
        { detail: { code: 'thing.not_found' } },
        'GET',
      ),
    )
    await openPage('/a/:asset', AssetView, 'owner', '/a/123')
    await press('Create a thing with this number')
    inDialog('Import from a file')!.click()
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    const lookups = api.thingByAsset.mock.calls.length
    api.thingByAsset.mockResolvedValue({ id: 't9' })
    const summary = shownImport()!
    summary.vm.$emit('imported')
    await flushPromises()
    // The summary of what came in stays to be read; the page does not leave under it.
    expect(shownImport()).toBeTruthy()
    expect(document.body.querySelectorAll('dialog[open]')).toHaveLength(1)
    expect(api.thingByAsset.mock.calls.length).toBe(lookups)
    summary.vm.$emit('update:show', false)
    await flushPromises()
    expect(api.thingByAsset.mock.calls.length).toBeGreaterThan(lookups)
    expect(router?.currentRoute.value.fullPath).toBe('/things/t9')
  })

  it("on a label's page, an import closed before it ran does not look the label up, even after one that ran", async () => {
    api.thingByAsset.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 404 }),
        'Thing not found',
        { detail: { code: 'thing.not_found' } },
        'GET',
      ),
    )
    await openPage('/a/:asset', AssetView, 'owner', '/a/123')
    await press('Create a thing with this number')
    inDialog('Import from a file')!.click()
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    // One import runs and does not bring the label's Thing: the page looks once, stays.
    shownImport()!.vm.$emit('imported')
    shownImport()!.vm.$emit('update:show', false)
    await flushPromises()
    expect(document.body.textContent).toContain('No thing has 000-123 yet')
    // A second one, opened and cancelled, looks no more.
    await press('Create a thing with this number')
    inDialog('Import from a file')!.click()
    await flushPromises()
    await vi.waitFor(() => expect(openDialog()?.textContent).toContain('What do you import?'))
    const lookups = api.thingByAsset.mock.calls.length
    shownImport()!.vm.$emit('update:show', false)
    await flushPromises()
    expect(api.thingByAsset.mock.calls.length).toBe(lookups)
    expect(document.body.textContent).toContain('No thing has 000-123 yet')
  })

  it('is not offered to an editor on the dashboard', async () => {
    await openPage('/', DashboardView, 'editor')
    await press('Add thing')
    expect(inDialog('Import from a file')).toBeUndefined()
    expect(wrapper?.findComponent(ImportModal).exists()).toBe(false)
  })

  it('is not offered in "Add inside", even to an owner', async () => {
    signIn('owner')
    wrapper = mount(ThingFormModal, {
      props: { show: true, parent: { id: 'p1', name: 'Garage', is_place: true } },
      attachTo: document.body,
      global: { plugins: [createPinia()] },
    })
    await flushPromises()
    await vi.waitFor(() => expect(inDialog('Cancel')).toBeTruthy())
    expect(inDialog('Import from a file')).toBeUndefined()
  })
})
