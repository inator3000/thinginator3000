// A page as JSON, from Customize: the open page's ⋮ has Edit JSON (its name
// and cards saved at once, every problem the server finds named with its
// card, nothing saved then) and Export (a .dashboard.json file); Add page has
// Import from JSON… (a new page, shared or just for me). A viewer exports a
// shared page and imports only for themselves.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import { ConfirmHost, clearToasts, Toaster } from '@inator/ui-kit/v2'
import type { DashboardCard, DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from './dashboard-support'
import { asRole, type Role } from './workspace-role'

// The cards are read as of the browser's calendar day.
const TODAY = { query: { today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) } }
const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  saveDashboardLayout: vi.fn(),
  rememberDashboard: vi.fn(),
  dashboardDefinition: vi.fn(),
  saveDashboardDefinition: vi.fn(),
  importDashboard: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})
const runtime = vi.hoisted(() => ({ downloadBlob: vi.fn() }))
vi.mock('@inator/ui-kit/runtime', async (original) => ({
  ...(await original<typeof import('@inator/ui-kit/runtime')>()),
  ...runtime,
}))

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const board = {
  things: 9,
  status_counts: { owned: 7, wanted: 2, gone: 0 },
  places: 1,
  top_level_places: 1,
  added_last_7_days: 0,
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

const page = (id: string, name: string, scope: 'shared' | 'personal', canEdit = true) =>
  ({ id, name, scope, can_edit: canEdit }) satisfies DashboardPage
const HOME = page('home', 'Home', 'shared')
const HOME_CARDS = [countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 }), builtin('places')]
const DEFINITION = {
  version: 2,
  name: 'Home',
  cards: [
    {
      kind: 'query',
      query: 'is:place !place sort:name',
      aggregate: 'places',
      field: null,
      top_n: 20,
      title: 'Places',
      column: 'wide',
      span: 'column',
      click_through: true,
      hidden: false,
    },
    {
      kind: 'query',
      query: 'list:"Servers"',
      aggregate: 'count',
      field: null,
      top_n: null,
      title: 'Servers',
      column: 'narrow',
      span: 'column',
      click_through: true,
      hidden: false,
    },
  ],
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(pages: DashboardPage[], role: Role = 'owner') {
  asRole(role)
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue({
    dashboards: pages,
    last_id: null,
    can_add_shared: role !== 'viewer',
  })
  api.dashboardCards.mockImplementation(async (id: string) => {
    const at = pages.find((one) => one.id === id)
    return { ...cardsBody(id === 'home' ? HOME_CARDS : [], at?.can_edit ?? false), dashboard: at }
  })
  api.rememberDashboard.mockResolvedValue(undefined)
  api.dashboardDefinition.mockResolvedValue(DEFINITION)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { components: { ConfirmHost, Toaster }, template: '<router-view /><ConfirmHost /><Toaster />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  button('Customize dashboard').click()
  await flushPromises()
}

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const tabs = () => [...document.querySelectorAll<HTMLElement>('[role="tab"]')].map(text)
const dialog = () =>
  document.querySelector<HTMLElement>('dialog[open], [role="dialog"]:not([hidden])')
const editor = () =>
  dialog()?.querySelector<HTMLTextAreaElement>('textarea[aria-label="Page as JSON"]')

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

async function items(menu: string) {
  button(menu).click()
  await flushPromises()
  return [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].map(text)
}

async function pick(menu: string, item: string) {
  button(menu).click()
  await flushPromises()
  const found = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === item,
  )
  if (!found) throw new Error(`No ${item} in ${menu}`)
  found.click()
  await flushPromises()
}

async function write(value: string) {
  const box = editor()
  if (!box) throw new Error('No editor')
  box.value = value
  box.dispatchEvent(new Event('input', { bubbles: true }))
  await flushPromises()
}

const primary = (label: string) => button(label, dialog() ?? document)

describe('Edit JSON', () => {
  it('shows the page as JSON and saves its name and cards at once', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit JSON')
    expect(api.dashboardDefinition).toHaveBeenCalledWith('home')
    expect(JSON.parse(editor()?.value ?? '')).toEqual(DEFINITION)

    const renamed = { ...HOME, name: 'Overview' }
    const query = { ...(DEFINITION.cards[1] as object), key: 'c1', id: 'c1', result: { things: 3 } }
    api.saveDashboardDefinition.mockResolvedValue({
      dashboard: renamed,
      cards: [query],
      can_edit: true,
    })
    const edited = { ...DEFINITION, name: 'Overview', cards: [DEFINITION.cards[1]] }
    await write(JSON.stringify(edited, null, 2))
    primary('Save').click()
    await flushPromises()

    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', DEFINITION, edited)
    expect(tabs()).toEqual(['Overview'])
    // The page is the saved one: the query card, and the built-ins gone.
    expect(document.querySelector('[data-card="c1"]')).not.toBeNull()
    expect(document.querySelector('[data-card="places"]')).toBeNull()
  })

  it('says where the text stops being JSON and sends nothing', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit JSON')
    await write('{\n  "version": 2,\n  "name": "Home",\n}')
    expect(text(dialog())).toMatch(/Not JSON.*Line 4/)
    expect(primary('Save').disabled).toBe(true)
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
  })

  it('names each problem the server finds with its card, and keeps the page', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit JSON')
    api.saveDashboardDefinition.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 422 }),
        'Unprocessable',
        {
          detail: [
            {
              type: 'value_error',
              loc: ['body', 'definition', 'cards', 1, 'query'],
              msg: 'Unclosed quote',
            },
            {
              type: 'extra_forbidden',
              loc: ['body', 'definition', 'cards', 0, 'colour'],
              msg: 'Extra inputs are not permitted',
            },
            {
              type: 'value_error',
              loc: ['body', 'definition', 'cards', 2, 'tiles', 0, 'note_query'],
              msg: 'Unclosed (',
            },
            {
              // pydantic puts the card's kind before its field
              type: 'literal_error',
              loc: ['body', 'definition', 'cards', 1, 'query', 'aggregate'],
              msg: "Input should be 'count', 'sum', 'avg' or 'top'",
            },
          ],
        },
        'PUT',
      ),
    )
    primary('Save').click()
    await flushPromises()

    const problems = [...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)
    expect(problems).toEqual([
      'Card 2 “Servers” · query: Unclosed quote',
      'Card 1 “Places” · colour: Extra inputs are not permitted',
      // A card the text does not have is named by its place.
      'Card 3 · tile 1 · note_query: Unclosed (',
      "Card 2 “Servers” · aggregate: Input should be 'count', 'sum', 'avg' or 'top'",
    ])
    expect(text(dialog())).toContain('4 problems, nothing saved')
    expect(document.querySelector('[data-card="places"]')).not.toBeNull()
  })

  it('does not overwrite a page changed since it was read, and reloads it', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit JSON')
    api.saveDashboardDefinition.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'Conflict',
        {
          detail: {
            code: 'dashboard.definition_stale',
            message: 'The dashboard changed meanwhile',
          },
        },
        'PUT',
      ),
    )
    await write(JSON.stringify({ ...DEFINITION, name: 'Overview' }))
    primary('Save').click()
    await flushPromises()

    expect(text(dialog())).toContain('The page changed, nothing saved')
    expect(primary('Save').disabled).toBe(true)
    expect(tabs()).toEqual(['Home'])

    const now = { ...DEFINITION, cards: [DEFINITION.cards[1]] }
    api.dashboardDefinition.mockResolvedValue(now)
    button('Reload', dialog() ?? document).click()
    await flushPromises()
    expect(JSON.parse(editor()?.value ?? '')).toEqual(now)
    expect(text(dialog())).not.toContain('The page changed')
    expect(primary('Save').disabled).toBe(false)
  })

  it('saves nothing, and imports nothing, until it has read the page', async () => {
    await open([HOME])
    api.dashboardDefinition.mockRejectedValueOnce(new Error('offline'))
    await pick('Home: page actions', 'Edit JSON')
    expect(text(dialog())).toContain('offline')
    await write(JSON.stringify(DEFINITION))
    expect(primary('Save').disabled).toBe(true)
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
    expect(api.importDashboard).not.toHaveBeenCalled()

    button('Reload', dialog() ?? document).click()
    await flushPromises()
    expect(JSON.parse(editor()?.value ?? '')).toEqual(DEFINITION)
    expect(primary('Save').disabled).toBe(false)
  })

  it('saves what Customize moved before reading the page', async () => {
    await open([HOME])
    api.saveDashboardLayout.mockImplementation(async () => cardsBody(HOME_CARDS))
    button('Hide Places').click()
    await flushPromises()
    await pick('Home: page actions', 'Edit JSON')
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(api.saveDashboardLayout.mock.invocationCallOrder[0]).toBeLessThan(
      api.dashboardDefinition.mock.invocationCallOrder[0] ?? 0,
    )
  })
})

describe('Export and Import', () => {
  it('exports the open page as <name>.dashboard.json', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Export')
    expect(runtime.downloadBlob).toHaveBeenCalledTimes(1)
    const [blob, name] = runtime.downloadBlob.mock.calls[0] as [Blob, string]
    expect(name).toBe('Home.dashboard.json')
    expect(JSON.parse(await blob.text())).toEqual(DEFINITION)
  })

  it('imports a page as a new one, shared or just for me, and opens it', async () => {
    await open([HOME])
    const made = page('lab', 'Lab', 'shared')
    api.importDashboard.mockResolvedValue(made)
    await pick('Add page', 'Import from JSON…')
    const definition = { ...DEFINITION, name: 'Lab' }
    await write(JSON.stringify(definition))
    primary('Import').click()
    await flushPromises()

    expect(api.importDashboard).toHaveBeenCalledWith({ scope: 'shared', definition })
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
    expect(tabs()).toEqual(['Home', 'Lab'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('lab', TODAY)
  })

  it('lets a viewer export a shared page and import one just for them', async () => {
    await open([page('home', 'Home', 'shared', false)], 'viewer')
    const actions = await items('Home: page actions')
    expect(actions).toContain('Export')
    expect(actions).not.toContain('Edit JSON')
    expect(actions).not.toContain('Rename')
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    api.importDashboard.mockResolvedValue(page('mine', 'Lab', 'personal'))
    await pick('Add page', 'Import from JSON…')
    expect(dialog()?.querySelector('[aria-label="New page"]')).toBeNull()
    await write(JSON.stringify(DEFINITION))
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboard).toHaveBeenCalledWith({ scope: 'personal', definition: DEFINITION })
  })
})
