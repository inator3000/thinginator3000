// A saved search (a dynamic list) opened in the switcher or from the Lists
// page shows the table in its own columns, and they stay its own: opening one
// never changes the columns chosen for the Things page, which come back when
// the search is left (All things, its search cleared, the menu's Things,
// Back). A column changed while a search is open is a change of that search,
// as an edited query is: the switcher calls the page a Custom search and
// offers to update the search, which saves the columns into it. A list the
// page only happens to match is not opened. Its view (Tree, Cards, Table) is
// its own the same way.
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
  updateList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 2,
  manufacturer: 'Supermicro',
  model: 'X11',
  serial_number: 'S1',
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  fields: {},
}

// A saved search with its own table: Name, Serial, Added.
const SEARCH = {
  id: 'v1',
  kind: 'dynamic',
  item_count: null,
  name: 'Lab gear',
  q: 'tag:lab',
  status: null,
  place_id: null,
  tag: null,
  view: 'table',
  columns: ['name', 'serial', 'added'],
  sort: 'name',
  sort_field: null,
  direction: 'asc',
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
}
// The columns chosen for the Things page.
const OWN = 'name,maker,model'
const STORE = 'thinginator.columns:w1'

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  localStorage.setItem(STORE, OWN)
  localStorage.setItem('thinginator.view', 'table')
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [thing], next_cursor: null, has_more: false, total: 1 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [SEARCH] })
})
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
}
async function open(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      // The Lists page, where a saved search is opened from.
      { path: '/lists', component: { render: () => h('p', 'Lists') } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settle()
}
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const switcher = () =>
  document.querySelector<HTMLButtonElement>('.t-results__head [aria-haspopup="menu"]')
const menuRows = () => {
  const menu = document.getElementById(switcher()?.getAttribute('aria-controls') ?? '')
  return [
    ...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"], [role="menuitemradio"]') ?? []),
  ]
}
async function choose(label: string) {
  switcher()?.click()
  await flushPromises()
  const row = menuRows().find((one) => one.textContent?.trim().startsWith(label))
  expect(row, label).toBeDefined()
  row?.click()
  await settle()
}
async function offered(label: string) {
  switcher()?.click()
  await flushPromises()
  const found = menuRows().some((row) => row.textContent?.trim().startsWith(label))
  switcher()?.click()
  await flushPromises()
  return found
}
async function addColumn(label: string) {
  ;[...document.querySelectorAll<HTMLButtonElement>('button')]
    .find((one) => one.textContent?.trim() === 'Columns')
    ?.click()
  await flushPromises()
  const add = document.querySelector<HTMLButtonElement>(`[aria-label="Add ${label}"]`)
  expect(add, `Add ${label}`).not.toBeNull()
  add?.click()
  await settle()
}

const ways: [string, () => Promise<void>][] = [
  ['All things', () => choose('All things')],
  [
    "the menu's Things",
    async () => {
      await router.push('/things')
      await settle()
    },
  ],
]
for (const [way, leave] of ways) {
  it(`a saved search shows its own columns; left by ${way}, the Things page's come back, still remembered`, async () => {
    await open('/things')
    expect(headers()).toEqual(['Name', 'Maker', 'Model'])

    await choose('Lab gear')
    expect(headers()).toEqual(['Name', 'Serial', 'Added'])
    expect(localStorage.getItem(STORE)).toBe(OWN)

    await leave()
    expect({ headers: headers(), remembered: localStorage.getItem(STORE) }).toEqual({
      headers: ['Name', 'Maker', 'Model'],
      remembered: OWN,
    })

    // Out of the search, a column picked is the page's own again, and remembered.
    await addColumn('Status')
    expect(headers()).toEqual(['Name', 'Maker', 'Model', 'Status'])
    expect(localStorage.getItem(STORE)).toBe(`${OWN},status`)
  })
}

it('a saved search opened from the Lists page leaves the columns chosen here as they were, after Back', async () => {
  await open('/things')
  await router.push('/lists')
  await settle()
  await router.push('/things?list=v1')
  await settle()
  expect(headers()).toEqual(['Name', 'Serial', 'Added'])
  expect(localStorage.getItem(STORE)).toBe(OWN)

  router.back()
  await settle()
  router.back()
  await settle()
  expect(router.currentRoute.value.path).toBe('/things')
  expect({ headers: headers(), remembered: localStorage.getItem(STORE) }).toEqual({
    headers: ['Name', 'Maker', 'Model'],
    remembered: OWN,
  })
})

it("a column changed in a saved search changes the search, not the Things page's columns", async () => {
  await open('/things')
  await choose('Lab gear')
  expect(switcher()?.textContent?.trim()).toBe('Lab gear')

  await addColumn('Maker')
  expect(headers()).toEqual(['Name', 'Serial', 'Added', 'Maker'])
  // Modified, as an edited query makes it: a Custom search that offers to update the search.
  expect(switcher()?.textContent?.trim()).toBe('Custom search')
  expect(await offered('Update “Lab gear”')).toBe(true)
  expect(localStorage.getItem(STORE)).toBe(OWN)

  // Not saved into the search, the change is gone with it.
  await choose('All things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  expect(localStorage.getItem(STORE)).toBe(OWN)
})

it('Update saves the columns changed in a saved search into it', async () => {
  await open('/things')
  await choose('Lab gear')
  await addColumn('Maker')

  api.updateList.mockImplementation(async (id, body) => ({ ...SEARCH, ...body, id }))
  await choose('Update “Lab gear”')
  expect(api.updateList).toHaveBeenCalledExactlyOnceWith(
    'v1',
    expect.objectContaining({ columns: ['name', 'serial', 'added', 'maker'] }),
  )
  // The search shows what it saved again; the Things page's columns stay their own.
  expect(switcher()?.textContent?.trim()).toBe('Lab gear')
  expect(localStorage.getItem(STORE)).toBe(OWN)

  await choose('All things')
  await choose('Lab gear')
  expect(headers()).toEqual(['Name', 'Serial', 'Added', 'Maker'])
})

it("a list the page only matches is not opened: a column picked there is the page's own, remembered", async () => {
  // Saved with an empty search and the page's own columns: the plain page shows exactly it.
  api.lists.mockResolvedValue({
    items: [{ ...SEARCH, id: 'v2', name: 'Everything', q: '', columns: OWN.split(',') }],
  })
  await open('/things?q=')
  expect(switcher()?.textContent?.trim()).toBe('Everything')

  await addColumn('Status')
  expect(switcher()?.textContent?.trim()).toBe('All things')
  expect(localStorage.getItem(STORE)).toBe(`${OWN},status`)
})

it("a saved search's own search cleared from the box leaves it: the page's columns come back, a pick is remembered", async () => {
  await open('/things')
  await choose('Lab gear')
  const input = document.querySelector<HTMLInputElement>('input[aria-label="Search things"]')
  input!.value = ''
  input!.dispatchEvent(new Event('input'))
  await settle()

  expect(switcher()?.textContent?.trim()).toBe('All things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  await addColumn('Status')
  expect(localStorage.getItem(STORE)).toBe(`${OWN},status`)
})

it('a saved search with an empty search, opened and its columns changed, is a Custom search until All things', async () => {
  api.lists.mockResolvedValue({ items: [{ ...SEARCH, q: '' }] })
  await open('/things')
  await choose('Lab gear')
  expect(headers()).toEqual(['Name', 'Serial', 'Added'])

  await addColumn('Maker')
  expect(switcher()?.textContent?.trim()).toBe('Custom search')
  expect(await offered('Update “Lab gear”')).toBe(true)
  expect(localStorage.getItem(STORE)).toBe(OWN)

  await choose('All things')
  expect(switcher()?.textContent?.trim()).toBe('All things')
  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  expect(localStorage.getItem(STORE)).toBe(OWN)
})

/** The view switcher's segments (Tree, Cards, Table): its radiogroup is named for them, apart
 * from the Filters panel's (Photo). */
const viewRadios = () =>
  [...document.querySelectorAll<HTMLElement>('[role="radiogroup"]')]
    .filter((group) => /cards/u.test(group.getAttribute('aria-label') ?? ''))
    .flatMap((group) => [...group.querySelectorAll<HTMLElement>('[role="radio"]')])
/** The Tree / Cards / Table segment named `name`. */
async function pickView(name: string) {
  const segment = viewRadios().find(
    (node) => node.getAttribute('aria-label') === name || node.textContent?.trim() === name,
  )
  expect(segment, name).toBeDefined()
  segment?.click()
  await settle()
}
const viewShown = () =>
  viewRadios()
    .filter((node) => node.getAttribute('aria-checked') === 'true')
    .map((node) => node.getAttribute('aria-label') ?? node.textContent?.trim())

for (const [way, leave] of ways) {
  it(`a saved search shows its own view; left by ${way}, the Things page's comes back, still remembered`, async () => {
    localStorage.setItem('thinginator.view', 'cards')
    await open('/things')
    expect(viewShown()).toEqual(['Cards'])

    await choose('Lab gear')
    expect(viewShown()).toEqual(['Table'])
    expect(localStorage.getItem('thinginator.view')).toBe('cards')

    await leave()
    expect({ shown: viewShown(), remembered: localStorage.getItem('thinginator.view') }).toEqual({
      shown: ['Cards'],
      remembered: 'cards',
    })
  })
}

it('a saved search opened from the Lists page leaves the view chosen here as it was, after Back', async () => {
  localStorage.setItem('thinginator.view', 'cards')
  await open('/things')
  await router.push('/lists')
  await settle()
  await router.push('/things?list=v1')
  await settle()
  expect(viewShown()).toEqual(['Table'])
  expect(localStorage.getItem('thinginator.view')).toBe('cards')

  router.back()
  await settle()
  router.back()
  await settle()
  expect(router.currentRoute.value.path).toBe('/things')
  expect({ shown: viewShown(), remembered: localStorage.getItem('thinginator.view') }).toEqual({
    shown: ['Cards'],
    remembered: 'cards',
  })
})

it("a view picked in a saved search changes the search, not the Things page's view", async () => {
  localStorage.setItem('thinginator.view', 'rows')
  await open('/things')
  await choose('Lab gear')

  await pickView('Cards')
  expect(viewShown()).toEqual(['Cards'])
  expect(switcher()?.textContent?.trim()).toBe('Custom search')
  expect(await offered('Update “Lab gear”')).toBe(true)
  expect(localStorage.getItem('thinginator.view')).toBe('rows')

  await choose('All things')
  expect(viewShown()).toEqual(['Tree'])
  // Out of the search, a view picked is the page's own again, and remembered.
  await pickView('Cards')
  expect(localStorage.getItem('thinginator.view')).toBe('cards')
})

it('Tree picked in a saved search is shown, though the address leaves it out, and Update saves it as rows', async () => {
  localStorage.setItem('thinginator.view', 'cards')
  await open('/things')
  await choose('Lab gear')

  await pickView('Tree')
  expect(viewShown()).toEqual(['Tree'])
  expect(switcher()?.textContent?.trim()).toBe('Custom search')
  expect(localStorage.getItem('thinginator.view')).toBe('cards')

  api.updateList.mockImplementation(async (id, body) => ({ ...SEARCH, ...body, id }))
  await choose('Update “Lab gear”')
  expect(api.updateList).toHaveBeenCalledExactlyOnceWith(
    'v1',
    expect.objectContaining({ view: 'rows' }),
  )
  expect(viewShown()).toEqual(['Tree'])

  await choose('All things')
  expect(viewShown()).toEqual(['Cards'])
})

it("a saved search with an empty search is left by the menu's Things too: a pick after it is remembered", async () => {
  api.lists.mockResolvedValue({ items: [{ ...SEARCH, q: '' }] })
  await open('/things')
  await choose('Lab gear')
  // The address says the list's state: its search, its view a term in it
  // (not the page's default search), and its columns.
  expect(router.currentRoute.value.query).toMatchObject({
    q: 'layout:table',
    cols: 'name,serial,added',
  })
  expect(router.currentRoute.value.query.view).toBeUndefined()
  await router.push('/things')
  await settle()

  expect(headers()).toEqual(['Name', 'Maker', 'Model'])
  await addColumn('Status')
  expect(localStorage.getItem(STORE)).toBe(`${OWN},status`)
})
