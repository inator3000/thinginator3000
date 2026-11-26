// A page as text, from Customize: the open page's ⋮ has Edit as text (YAML,
// JSON a switch away; its name and cards saved at once, every problem the
// server finds named with its card, nothing saved then) and Export (a
// .dashboard.yaml file, or .json); Add page has Import YAML or JSON… (a new
// page, shared or just for me). A viewer exports a shared page and imports
// only for themselves. JSON pasted where YAML is edited reads as JSON.
import { readFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import { DefinitionTooLarge } from '../../src/api/client'
import { ConfirmHost, clearToasts, SegmentedPicker, Toaster } from '@inator/ui-kit/v2'
import type { DashboardCard, DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from './dashboard-support'
import { codeField, codeText, writeCode } from './code-field'
import { parseData } from '@inator/ui-kit/data-format'
import { pressSaveKey } from './save-key'
import { asRole, type Role } from './workspace-role'

// The cards are read as of the browser's calendar day.
const TODAY = { query: { today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) } }
// Edit as text and Edit all pages read what Export reads, with what their Save
// names it by and the longest body it takes.
const { api, readOf } = vi.hoisted(() => {
  const readOf = (definition: unknown) => ({ definition, digest: 'read-digest', maxBytes: 4e6 })
  const api = {
    dashboard: vi.fn(),
    places: vi.fn(),
    dashboards: vi.fn(),
    dashboardCards: vi.fn(),
    saveDashboardLayout: vi.fn(),
    rememberDashboard: vi.fn(),
    dashboardDefinition: vi.fn(),
    saveDashboardDefinition: vi.fn(),
    importDashboard: vi.fn(),
    dashboardsDefinition: vi.fn(),
    saveDashboardsDefinition: vi.fn(),
    importDashboards: vi.fn(),
    editDashboardDefinition: vi.fn(async (id: string) => readOf(await api.dashboardDefinition(id))),
    editDashboardsDefinition: vi.fn(async () => readOf(await api.dashboardsDefinition(true))),
  }
  return { api, readOf }
})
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
// The dialog's code field, as YAML or JSON (its label says which).
const editor = () =>
  codeField(
    `${text(dialog()).includes('Edit all pages as text') ? 'All pages' : 'Page'} as ${
      dialog()?.querySelector('.cm-content[aria-label$="as JSON"]') ? 'JSON' : 'YAML'
    }`,
    dialog() ?? document,
  )
const shown = async () => codeText(await editor())
/** The editor's text read as data (YAML, or JSON, which YAML reads). */
const shownData = async () => {
  const read = parseData(await shown(), 'yaml')
  if (!('value' in read)) throw new Error(read.problem)
  return read.value
}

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
  const trigger = button(menu)
  trigger.click()
  await flushPromises()
  // The rows of the menu it opened: each card on the page has a menu of its own.
  const list = document.getElementById(trigger.getAttribute('aria-controls') ?? '') ?? document
  const found = [...list.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === item,
  )
  if (!found) throw new Error(`No ${item} in ${menu}`)
  found.click()
  await flushPromises()
}

async function write(value: string) {
  writeCode(await editor(), value)
  await flushPromises()
}

const primary = (label: string) => button(label, dialog() ?? document)

/** The editor's YAML ⇄ JSON switch moved to `format`, as a press on its segment. */
async function switchTo(format: 'yaml' | 'json') {
  await editor()
  const segment = [
    ...(dialog()?.querySelectorAll<HTMLElement>(
      '[aria-label="Text format"] [role="radio"], [aria-label="Text format"] button',
    ) ?? []),
  ].find((one) => text(one) === format.toUpperCase())
  if (!segment) throw new Error(`No ${format} in the switch`)
  segment.click()
  await flushPromises()
}

describe('Edit as text', () => {
  it('shows the page as YAML and saves its name and cards at once', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    expect(api.dashboardDefinition).toHaveBeenCalledWith('home')
    expect(await shownData()).toEqual(DEFINITION)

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

    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', readOf(DEFINITION), edited)
    expect(tabs()).toEqual(['Overview'])
    // The page is the saved one: the query card, and the built-ins gone.
    expect(document.querySelector('[data-card="c1"]')).not.toBeNull()
    expect(document.querySelector('[data-card="places"]')).toBeNull()
  })

  it('Ctrl+S in the editor saves the changed page as Save does, and nothing while unchanged', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    expect(await pressSaveKey((await editor()).contentDOM)).toBe(true)
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
    api.saveDashboardDefinition.mockResolvedValue({
      dashboard: { ...HOME, name: 'Overview' },
      cards: [],
      can_edit: true,
    })
    const edited = { ...DEFINITION, name: 'Overview' }
    await write(JSON.stringify(edited, null, 2))
    await pressSaveKey((await editor()).contentDOM)
    expect(api.saveDashboardDefinition).toHaveBeenCalledOnce()
    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', readOf(DEFINITION), edited)
  })

  it('says where the text stops being JSON, switched to JSON, and sends nothing', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    await switchTo('json')
    await write('{\n  "name": "Home",\n  "cards": [],\n}')
    expect(text(dialog())).toMatch(/Not JSON.*Line 4, column \d+/)
    expect(primary('Save').disabled).toBe(true)
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
  })

  it('names each problem the server finds with its card, and keeps the page', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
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
      'Card 1 “Places”: Unknown field "colour"',
      // A card the text does not have is named by its place.
      'Card 3 · tile 1 · note_query: Unclosed (',
      "Card 2 “Servers” · aggregate: Input should be 'count', 'sum', 'avg' or 'top'",
    ])
    expect(text(dialog())).toContain('4 problems, nothing saved')
    expect(document.querySelector('[data-card="places"]')).not.toBeNull()
  })

  it('does not overwrite a page changed since it was read, and reloads it', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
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
    expect(await shownData()).toEqual(now)
    expect(text(dialog())).not.toContain('The page changed')
    expect(primary('Save').disabled).toBe(false)
  })

  it('saves nothing, and imports nothing, until it has read the page', async () => {
    await open([HOME])
    api.dashboardDefinition.mockRejectedValueOnce(new Error('offline'))
    await pick('Home: page actions', 'Edit as text')
    expect(text(dialog())).toContain('offline')
    await write(JSON.stringify(DEFINITION))
    expect(primary('Save').disabled).toBe(true)
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
    expect(api.importDashboard).not.toHaveBeenCalled()

    button('Reload', dialog() ?? document).click()
    await flushPromises()
    expect(await shownData()).toEqual(DEFINITION)
    expect(primary('Save').disabled).toBe(false)
  })

  it('reads the page once the layout save on its way is done', async () => {
    await open([HOME])
    let answer!: (body: unknown) => void
    api.saveDashboardLayout.mockImplementation(() => new Promise((yes) => (answer = yes)))
    await pick('More for Places', 'Hide')
    await pick('Home: page actions', 'Edit as text')
    // Read now, it could still show Places.
    expect(api.dashboardDefinition).not.toHaveBeenCalled()
    answer(cardsBody(HOME_CARDS))
    await flushPromises()
    expect(api.saveDashboardLayout).toHaveBeenCalledTimes(1)
    expect(api.dashboardDefinition).toHaveBeenCalledTimes(1)
  })
})

describe('Export and Import', () => {
  it('offers Export in YAML only, for the page and for all pages', async () => {
    await open([HOME])
    const trigger = button('Home: page actions')
    trigger.click()
    await flushPromises()
    const menu = document.getElementById(trigger.getAttribute('aria-controls') ?? '')
    if (!menu) throw new Error('No page actions menu')
    const actions = [...menu.querySelectorAll<HTMLElement>('[role="menuitem"]')].map(text)
    expect(actions).toEqual(expect.arrayContaining(['Export', 'Export all pages']))
    expect(actions.filter((one) => /json/i.test(one))).toEqual([])
  })

  it('exports the open page as <name>.dashboard.yaml', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Export')
    expect(runtime.downloadBlob).toHaveBeenCalledTimes(1)
    const [blob, name] = runtime.downloadBlob.mock.calls[0] as [Blob, string]
    expect(name).toBe('Home.dashboard.yaml')
    expect(blob.type).toBe('application/yaml')
    const yaml = await blob.text()
    expect(yaml).toMatch(/^name: Home\ncards:\n {2}- kind: query\n/)
    expect(parseData(yaml, 'yaml')).toEqual({ value: DEFINITION })
  })

  it('imports a page as a new one, shared or just for me, and opens it', async () => {
    await open([HOME])
    const made = page('lab', 'Lab', 'shared')
    api.importDashboard.mockResolvedValue(made)
    await pick('Add page', 'Import YAML or JSON…')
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
    expect(actions).not.toContain('Edit as text')
    expect(actions).not.toContain('Rename')
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    api.importDashboard.mockResolvedValue(page('mine', 'Lab', 'personal'))
    await pick('Add page', 'Import YAML or JSON…')
    expect(dialog()?.querySelector('[aria-label="New page"]')).toBeNull()
    await write(JSON.stringify(DEFINITION))
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboard).toHaveBeenCalledWith({ scope: 'personal', definition: DEFINITION })
  })
})

describe('All pages as text', () => {
  const GARAGE = page('garage', 'Garage', 'shared')
  const MINE = page('mine', 'Mine', 'personal')
  const TOOLS = { ...(DEFINITION.cards[1] as object), title: 'Tools', query: 'list:"Tools"' }
  const ALL = {
    pages: [
      { id: 'home', name: 'Home', scope: 'shared', cards: DEFINITION.cards },
      { id: 'garage', name: 'Garage', scope: 'shared', cards: [TOOLS] },
      { id: 'mine', name: 'Mine', scope: 'personal', cards: [] },
    ],
  }
  const listed = (pages: DashboardPage[]) => ({
    dashboards: pages,
    last_id: null,
    can_add_shared: true,
  })
  // The newest question: one answered stays in the DOM until its leave transition ends.
  const confirmBox = () =>
    [...document.querySelectorAll<HTMLElement>('dialog.ik-confirm[open]')].at(-1) ?? null
  const editing = () =>
    [...document.querySelectorAll('dialog[open]')].some((one) =>
      text(one).includes('Edit all pages as text'),
    )

  it('shows every page in one YAML and saves names, order, cards and a new page at once', async () => {
    await open([HOME, GARAGE, MINE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    expect(api.dashboardsDefinition).toHaveBeenCalledWith(true)
    expect(text(dialog())).toContain('Edit all pages as text')
    expect(await shownData()).toEqual(ALL)

    const edited = {
      pages: [
        { ...ALL.pages[1], name: 'Workshop' },
        ALL.pages[0],
        ALL.pages[2],
        { name: 'Wishes', scope: 'personal', cards: [] },
      ],
    }
    const after = [
      page('garage', 'Workshop', 'shared'),
      HOME,
      MINE,
      page('wish', 'Wishes', 'personal'),
    ]
    api.saveDashboardsDefinition.mockResolvedValue(listed(after))
    api.dashboards.mockResolvedValue(listed(after))
    await write(JSON.stringify(edited, null, 2))
    primary('Save').click()
    await flushPromises()

    // Nothing left out: no question, nothing deleted.
    expect(confirmBox()).toBeNull()
    expect(api.saveDashboardsDefinition).toHaveBeenCalledWith(readOf(ALL), edited, [])
    expect(tabs()).toEqual(['Workshop', 'Home', 'Mine', 'Wishes'])
  })

  it('asks before deleting the pages left out, naming each; Cancel saves nothing', async () => {
    await open([HOME, GARAGE, MINE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    const kept = { pages: [ALL.pages[0]] }
    await write(JSON.stringify(kept))
    primary('Save').click()
    await flushPromises()

    expect(text(confirmBox())).toContain('Delete 2 pages?')
    const gone = [...document.querySelectorAll('[aria-label="Pages"] li')].map(text)
    expect(gone).toEqual(['Garage · shared · deleted', 'Mine · just for me · deleted'])
    button('Cancel', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardsDefinition).not.toHaveBeenCalled()
    expect(editing()).toBe(true)

    api.saveDashboardsDefinition.mockResolvedValue(listed([HOME]))
    api.dashboards.mockResolvedValue(listed([HOME]))
    primary('Save').click()
    await flushPromises()
    button('Delete 2 and save', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardsDefinition).toHaveBeenCalledWith(readOf(ALL), kept, ['garage', 'mine'])
  })

  it('asks about one page left out in the singular', async () => {
    await open([HOME, GARAGE, MINE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    await write(JSON.stringify({ pages: [ALL.pages[0], ALL.pages[2]] }))
    primary('Save').click()
    await flushPromises()

    const box = text(confirmBox())
    expect(box).toContain('Delete “Garage”?')
    expect(box).toContain('Saving deletes this page and its cards.')
    expect(button('Delete and save', confirmBox() ?? document)).toBeTruthy()
  })

  it('names each problem with its page and card, and keeps the pages', async () => {
    await open([HOME, GARAGE, MINE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    api.saveDashboardsDefinition.mockRejectedValue(
      new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
        detail: [
          {
            loc: ['body', 'definition', 'pages', 1, 'cards', 0, 'query'],
            msg: 'There is no list "Tools"',
          },
          {
            loc: ['body', 'definition', 'pages', 2, 'scope'],
            msg: 'Only owners and editors add shared pages',
          },
        ],
      }),
    )
    await write(JSON.stringify(ALL))
    primary('Save').click()
    await flushPromises()
    const listedProblems = [
      ...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? []),
    ].map(text)
    expect(listedProblems).toEqual([
      'Page 2 “Garage” · Card 1 “Tools” · query: There is no list "Tools"',
      'Page 3 “Mine” · scope: Only owners and editors add shared pages',
    ])
    expect(tabs()).toEqual(['Home', 'Garage', 'Mine'])
  })

  it('refuses to overwrite pages changed meanwhile and reads them again on Reload', async () => {
    await open([HOME, GARAGE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    api.saveDashboardsDefinition.mockRejectedValue(
      new ApiError(new Response(null, { status: 409 }), 'Conflict', {}),
    )
    await write(JSON.stringify({ ...ALL, pages: ALL.pages.slice(0, 2).concat(ALL.pages[2]) }))
    primary('Save').click()
    await flushPromises()
    expect(text(dialog())).toContain('The pages changed, nothing saved')
    expect(primary('Save').disabled).toBe(true)
    const now = { ...ALL, pages: [{ ...ALL.pages[0], name: 'Overview' }, ...ALL.pages.slice(1)] }
    api.dashboardsDefinition.mockResolvedValue(now)
    button('Reload', dialog() ?? document).click()
    await flushPromises()
    expect(await shownData()).toEqual(now)
    expect(primary('Save').disabled).toBe(false)
  })

  it.each([
    ['measured before it is sent', new DefinitionTooLarge(5e6, 4e6)],
    [
      'refused by the server',
      new ApiError(new Response(null, { status: 413 }), 'Request body is too large', {}),
    ],
  ])(
    'says to edit a page at a time when the pages are too large to save, %s',
    async (_, refusal) => {
      await open([HOME, GARAGE])
      api.dashboardsDefinition.mockResolvedValue(ALL)
      await pick('Home: page actions', 'Edit all pages as text')
      api.saveDashboardsDefinition.mockRejectedValue(refusal)
      await write(JSON.stringify(ALL))
      primary('Save').click()
      await flushPromises()
      expect(text(dialog())).toContain(
        'These pages are too large to save in one go: edit a page at a time, with Edit as text on its page',
      )
      expect(tabs()).toEqual(['Home', 'Garage'])
    },
  )

  it('lays pasted JSON out with Format, switched to JSON', async () => {
    await open([HOME])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Edit all pages as text')
    await switchTo('json')
    await write(JSON.stringify(ALL))
    button('Format', dialog() ?? document).click()
    await flushPromises()
    expect(await shown()).toBe(`${JSON.stringify(ALL, null, 2)}\n`)
  })

  it('exports every page without ids as <workspace>.dashboard.yaml', async () => {
    await open([HOME, GARAGE, MINE])
    api.dashboardsDefinition.mockResolvedValue(ALL)
    await pick('Home: page actions', 'Export all pages')
    expect(api.dashboardsDefinition).toHaveBeenCalledWith()
    const [blob, name] = runtime.downloadBlob.mock.calls[0] as [Blob, string]
    expect(name).toBe('Home.dashboard.yaml')
    const pages = { pages: ALL.pages.map(({ id: _id, ...rest }) => rest) }
    expect(blob.type).toBe('application/yaml')
    expect(parseData(await blob.text(), 'yaml')).toEqual({ value: pages })
  })

  it('imports a file of all pages as new pages, as in the file or all just for me', async () => {
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    const file = { pages: ALL.pages.map(({ id: _id, ...rest }) => rest) }
    await write(JSON.stringify(file))
    expect(dialog()?.querySelector('[aria-label="New pages"]')).not.toBeNull()
    expect(dialog()?.querySelector('[aria-label="New page"]')).toBeNull()
    const made = [
      HOME,
      page('h2', 'Home', 'shared'),
      page('g2', 'Garage', 'shared'),
      page('m2', 'Mine', 'personal'),
    ]
    api.importDashboards.mockResolvedValue(listed(made))
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      scope: 'file',
      mode: 'add',
      definition: file,
    })
    expect(api.importDashboard).not.toHaveBeenCalled()
    expect(tabs()).toEqual(['Home', 'Home', 'Garage', 'Mine'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('h2', TODAY)
  })

  it('imports an older all-pages .dashboard.json export chosen as a file', async () => {
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    const input = dialog()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('No file input')
    const file = { pages: ALL.pages.map(({ id: _id, ...rest }) => rest) }
    Object.defineProperty(input, 'files', {
      value: [new File([JSON.stringify(file, null, 2)], 'Home.dashboard.json')],
      configurable: true,
    })
    input.dispatchEvent(new Event('change'))
    await vi.waitFor(async () => expect(await shown()).not.toBe(''))
    await flushPromises()
    api.importDashboards.mockResolvedValue(listed([HOME, page('g2', 'Garage', 'shared')]))
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      scope: 'file',
      mode: 'add',
      definition: file,
    })
  })

  // Export all pages of a workspace with Home and Buy it: a file without ids.
  const EXPORTED = JSON.parse(
    readFileSync(
      resolve(__dirname, '../../../backend/tests/fixtures/all-pages.dashboard.json'),
      'utf8',
    ),
  )
  const listedPages = () => [...document.querySelectorAll('[aria-label="Pages"] li')].map(text)
  // A segment picked (the picker sits in a Field's label, whose click
  // happy-dom passes on to the first segment).
  async function choose(group: string, value: string) {
    const picker = wrapper
      ?.findAllComponents(SegmentedPicker)
      .find((one) => one.props('ariaLabel') === group)
    if (!picker) throw new Error(`No picker ${group}`)
    picker.vm.$emit('update:modelValue', value)
    await flushPromises()
  }

  it('takes a page of an exported file by its name: Home updated, not deleted and added', async () => {
    await open([HOME, GARAGE])
    const read = { pages: ALL.pages.slice(0, 2) }
    api.dashboardsDefinition.mockResolvedValue(read)
    await pick('Home: page actions', 'Edit all pages as text')
    await write(JSON.stringify(EXPORTED))
    primary('Save').click()
    await flushPromises()

    // Home is the Home there; Buy it is new; Garage, in no page of the file, goes.
    expect(text(confirmBox())).toContain('Delete “Garage”?')
    expect(listedPages()).toEqual([
      'Home · shared · updated (matched by name)',
      'Buy it · shared · new',
      'Garage · shared · deleted',
    ])
    const after = [HOME, page('buy', 'Buy it', 'shared')]
    api.saveDashboardsDefinition.mockResolvedValue(listed(after))
    api.dashboards.mockResolvedValue(listed(after))
    button('Delete and save', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardsDefinition).toHaveBeenCalledWith(readOf(read), EXPORTED, ['garage'])
    expect(tabs()).toEqual(['Home', 'Buy it'])
  })

  it('says which page it takes by its name before saving, even when none is deleted', async () => {
    await open([HOME])
    const read = { pages: [ALL.pages[0]] }
    api.dashboardsDefinition.mockResolvedValue(read)
    await pick('Home: page actions', 'Edit all pages as text')
    await write(JSON.stringify(EXPORTED))
    primary('Save').click()
    await flushPromises()
    expect(text(confirmBox())).toContain('Update “Home” by its name?')
    expect(listedPages()).toEqual([
      'Home · shared · updated (matched by name)',
      'Buy it · shared · new',
    ])
    button('Cancel', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardsDefinition).not.toHaveBeenCalled()

    api.saveDashboardsDefinition.mockResolvedValue(listed([HOME, page('buy', 'Buy it', 'shared')]))
    primary('Save').click()
    await flushPromises()
    button('Save', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardsDefinition).toHaveBeenCalledWith(readOf(read), EXPORTED, [])
  })

  it('leaves a name two pages have to the server, which asks for the id', async () => {
    await open([HOME, GARAGE])
    const twins = {
      pages: [ALL.pages[0], ALL.pages[1], { ...ALL.pages[1], id: 'garage2', name: 'garage' }],
    }
    api.dashboardsDefinition.mockResolvedValue(twins)
    await pick('Home: page actions', 'Edit all pages as text')
    api.saveDashboardsDefinition.mockRejectedValue(
      new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
        detail: [
          {
            loc: ['body', 'definition', 'pages', 1, 'name'],
            msg: '2 pages are named “GARAGE”: add the "id" of the page this is',
          },
        ],
      }),
    )
    const edited = {
      pages: [ALL.pages[0], { name: 'GARAGE', scope: 'shared', cards: [] }],
    }
    await write(JSON.stringify(edited))
    primary('Save').click()
    await flushPromises()
    // Nothing to ask: the server refuses it, and nothing is saved.
    expect(confirmBox()).toBeNull()
    expect(api.saveDashboardsDefinition).toHaveBeenCalledWith(readOf(twins), edited, [
      'garage',
      'garage2',
    ])
    expect([...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)).toEqual(
      ['Page 2 “GARAGE” · name: 2 pages are named “GARAGE”: add the "id" of the page this is'],
    )
  })

  it('imports a file replacing the pages of the same name, after saying which', async () => {
    await open([HOME, GARAGE])
    await pick('Add page', 'Import YAML or JSON…')
    await write(JSON.stringify(EXPORTED))
    await choose('Pages of the same name', 'replace')
    api.dashboardsDefinition.mockResolvedValue({ pages: ALL.pages })
    primary('Import').click()
    await flushPromises()

    // Pages not in the file stay: none is deleted.
    expect(api.dashboardsDefinition).toHaveBeenCalledWith(true)
    expect(text(confirmBox())).toContain('Replace “Home”?')
    expect(listedPages()).toEqual(['Home · shared · replaced (same name)', 'Buy it · shared · new'])
    const made = [HOME, GARAGE, page('buy', 'Buy it', 'shared')]
    api.importDashboards.mockResolvedValue(listed(made))
    api.dashboards.mockResolvedValue(listed(made))
    button('Replace and import', confirmBox() ?? document).click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      scope: 'file',
      mode: 'replace',
      definition: EXPORTED,
    })
    expect(tabs()).toEqual(['Home', 'Garage', 'Buy it'])
  })

  it('replaces one’s own pages of the names when a file comes in all just for me', async () => {
    await open([HOME, MINE])
    await pick('Add page', 'Import YAML or JSON…')
    const file = { pages: [{ name: 'Mine', scope: 'shared', cards: [] }] }
    await write(JSON.stringify(file))
    await choose('Pages of the same name', 'replace')
    await choose('New pages', 'personal')
    api.dashboardsDefinition.mockResolvedValue({ pages: ALL.pages })
    primary('Import').click()
    await flushPromises()
    // The file's shared Mine is alice's own Mine, as the server takes it.
    expect(listedPages()).toEqual(['Mine · just for me · replaced (same name)'])
  })

  it('imports one page’s file over the page of its name, in the scope picked', async () => {
    await open([HOME, MINE])
    await pick('Add page', 'Import YAML or JSON…')
    await write(JSON.stringify({ name: 'mine', cards: [] }))
    await choose('Pages of the same name', 'replace')
    await choose('New page', 'personal')
    api.dashboardsDefinition.mockResolvedValue({ pages: ALL.pages })
    api.importDashboards.mockResolvedValue(listed([HOME, MINE]))
    primary('Import').click()
    await flushPromises()
    expect(listedPages()).toEqual(['mine · just for me · replaced (same name)'])
    const read = api.dashboardCards.mock.calls.length
    button('Replace and import', confirmBox() ?? document).click()
    await flushPromises()
    // No page new: the open one stays, its cards read again (the file may have replaced them).
    expect(api.dashboardCards.mock.calls.length).toBeGreaterThan(read)
    expect(api.dashboardCards).toHaveBeenLastCalledWith('home', TODAY)
    expect(api.importDashboards).toHaveBeenCalledWith({
      scope: 'file',
      mode: 'replace',
      definition: { pages: [{ name: 'mine', cards: [], scope: 'personal' }] },
    })
    expect(api.importDashboard).not.toHaveBeenCalled()
  })

  // The 422 a key the format does not have gets, at that key.
  const unknown = (...loc: (string | number)[]) =>
    new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
      detail: [
        {
          type: 'extra_forbidden',
          loc: ['body', 'definition', ...loc],
          msg: 'Extra inputs are not permitted',
        },
      ],
    })
  const problemsShown = () =>
    [...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)

  it('names a "version" left in an older export as an unknown field at its line', async () => {
    await open([HOME])
    api.dashboardsDefinition.mockResolvedValue({ pages: [ALL.pages[0]] })
    await pick('Home: page actions', 'Edit all pages as text')
    api.saveDashboardsDefinition.mockRejectedValue(unknown('version'))
    // Misaka's export as it was: "version" on its second line.
    const older = `{\n  "version": 2,\n${JSON.stringify(EXPORTED, null, 2).slice(2)}`
    await write(older)
    primary('Save').click()
    await flushPromises()
    button('Save', confirmBox() ?? document).click()
    await flushPromises()
    expect(problemsShown()).toEqual(['Line 2: Unknown field "version"'])
  })

  it('names an unknown field inside a card with its line, page and card', async () => {
    await open([HOME])
    api.dashboardsDefinition.mockResolvedValue({ pages: [ALL.pages[0]] })
    await pick('Home: page actions', 'Edit all pages as text')
    const edited = {
      pages: [{ ...ALL.pages[0], cards: [{ ...ALL.pages[0].cards[0], colour: 'red' }] }],
    }
    const written = JSON.stringify(edited, null, 2)
    api.saveDashboardsDefinition.mockRejectedValue(unknown('pages', 0, 'cards', 0, 'colour'))
    await write(written)
    primary('Save').click()
    await flushPromises()
    const line = written.split('\n').findIndex((one) => one.includes('"colour"')) + 1
    expect(problemsShown()).toEqual([
      `Line ${line} · Page 1 “Home” · Card 1 “Places”: Unknown field "colour"`,
    ])
  })

  it('finds a page file’s unknown field at its line when it replaces by name', async () => {
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    await write('{\n  "name": "Home",\n  "version": 2,\n  "cards": []\n}')
    await choose('Pages of the same name', 'replace')
    api.dashboardsDefinition.mockResolvedValue({ pages: ALL.pages })
    api.importDashboards.mockRejectedValue(unknown('version'))
    primary('Import').click()
    await flushPromises()
    button('Replace and import', confirmBox() ?? document).click()
    await flushPromises()
    // The key stays where it was written, not moved into the page.
    expect(api.importDashboards).toHaveBeenCalledWith(
      expect.objectContaining({
        definition: { version: 2, pages: [{ name: 'Home', cards: [], scope: 'shared' }] },
      }),
    )
    expect(problemsShown()).toEqual(['Line 3: Unknown field "version"'])
  })

  it('finds an unknown field in a page file’s card at its line when it replaces by name', async () => {
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    const written = JSON.stringify(
      { name: 'Home', cards: [{ ...ALL.pages[0].cards[0], colour: 'red' }] },
      null,
      2,
    )
    await write(written)
    await choose('Pages of the same name', 'replace')
    api.dashboardsDefinition.mockResolvedValue({ pages: ALL.pages })
    // Sent as a file of that one page: the server names it in pages[0].
    api.importDashboards.mockRejectedValue(unknown('pages', 0, 'cards', 0, 'colour'))
    primary('Import').click()
    await flushPromises()
    button('Replace and import', confirmBox() ?? document).click()
    await flushPromises()
    const line = written.split('\n').findIndex((one) => one.includes('"colour"')) + 1
    expect(problemsShown()).toEqual([
      `Line ${line} · Page 1 “Home” · Card 1 “Places”: Unknown field "colour"`,
    ])
  })

  it('reads an exported file without "version", and writes none', async () => {
    expect(EXPORTED).not.toHaveProperty('version')
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    await write(JSON.stringify(EXPORTED))
    api.importDashboards.mockResolvedValue(listed([HOME, page('h2', 'Home', 'shared')]))
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      scope: 'file',
      mode: 'add',
      definition: EXPORTED,
    })
    expect(tabs()).toEqual(['Home', 'Home'])
  })

  it('lets a viewer edit only their own pages', async () => {
    await open([page('home', 'Home', 'shared', false), MINE], 'viewer')
    const actions = await items('Home: page actions')
    const changes = ['Rename', 'Edit as text', 'Delete page']
    expect(actions.filter((one) => changes.includes(one))).toEqual([])
    expect(actions).toEqual(
      expect.arrayContaining(['Export', 'Edit all pages as text', 'Export all pages']),
    )
    document.body.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape', bubbles: true }))
    await flushPromises()
    api.dashboardsDefinition.mockResolvedValue({ pages: [ALL.pages[2]] })
    await pick('Home: page actions', 'Edit all pages as text')
    expect(api.dashboardsDefinition).toHaveBeenCalledWith(true)
    expect(text(dialog())).toContain('shared pages are read-only for viewers')
    expect(((await shownData()) as { pages: { id: string }[] }).pages.map((one) => one.id)).toEqual(
      ['mine'],
    )
  })

  it('lets a viewer import all pages only as their own', async () => {
    await open([page('home', 'Home', 'shared', false), MINE], 'viewer')
    await pick('Add page', 'Import YAML or JSON…')
    await write(JSON.stringify({ pages: [{ name: 'Lab', scope: 'shared', cards: [] }] }))
    expect(dialog()?.querySelector('[aria-label="New pages"]')).toBeNull()
    api.importDashboards.mockResolvedValue(
      listed([page('home', 'Home', 'shared', false), MINE, page('lab', 'Lab', 'personal')]),
    )
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith(
      expect.objectContaining({ scope: 'personal' }),
    )
  })
})

describe('As YAML, JSON a switch away', () => {
  const unknownKey = (...loc: (string | number)[]) =>
    new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
      detail: [
        {
          type: 'extra_forbidden',
          loc: ['body', 'definition', ...loc],
          msg: 'Extra inputs are not permitted',
        },
      ],
    })
  const problemsShown = () =>
    [...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)
  const switchDisabled = () =>
    dialog()?.querySelector('[aria-label="Text format"]')?.getAttribute('aria-disabled') === 'true'
  // A page whose words YAML 1.1 (or a YAML core reader) would take for
  // something else: they are text, and stay text.
  const WORDS = {
    name: 'no',
    cards: [{ ...DEFINITION.cards[0], title: '1.10', query: 'on' }, DEFINITION.cards[1]],
  }

  it('round-trips the page YAML → JSON → YAML unchanged, and saves the same page', async () => {
    await open([HOME])
    api.dashboardDefinition.mockResolvedValue(WORDS)
    await pick('Home: page actions', 'Edit as text')
    const yaml = await shown()
    expect(yaml).toMatch(/^name: 'no'\ncards:\n/)
    expect(yaml).toContain("title: '1.10'")
    expect(text(dialog())).toContain('Comments (#) are not kept')

    await switchTo('json')
    expect(JSON.parse(await shown())).toEqual(WORDS)
    expect(text(dialog())).not.toContain('Comments (#) are not kept')
    await switchTo('yaml')
    expect(await shown()).toBe(yaml)

    api.saveDashboardDefinition.mockResolvedValue({ dashboard: HOME, cards: [], can_edit: true })
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', readOf(WORDS), WORDS)
  })

  it('reads JSON pasted where YAML is edited, as JSON reads it', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    const edited = {
      ...DEFINITION,
      name: 'Overview',
      cards: [{ ...DEFINITION.cards[1], top_n: 1.5 }],
    }
    await write(JSON.stringify(edited, null, '\t'))
    expect(text(dialog())).not.toContain('Not YAML')
    api.saveDashboardDefinition.mockResolvedValue({ dashboard: HOME, cards: [], can_edit: true })
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', readOf(DEFINITION), edited)
  })

  it('keeps no, on and 1.10 typed unquoted as text', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    await write(
      [
        'name: no',
        'cards:',
        '  - kind: query',
        '    query: on',
        '    aggregate: count',
        '    top_n: 8',
        '    title: 1.10',
        '    hidden: false',
        '',
      ].join('\n'),
    )
    api.saveDashboardDefinition.mockResolvedValue({ dashboard: HOME, cards: [], can_edit: true })
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).toHaveBeenCalledWith('home', readOf(DEFINITION), {
      name: 'no',
      cards: [
        { kind: 'query', query: 'on', aggregate: 'count', top_n: 8, title: '1.10', hidden: false },
      ],
    })
  })

  it('says the line and column where the YAML stops, sends nothing, and holds the switch', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    await write('name: Home\ncards:\n  - kind: query\n   title: RAM\n')
    expect(text(dialog())).toMatch(/Not YAML.*Line 4, column \d+: bad indentation/)
    expect(primary('Save').disabled).toBe(true)
    expect(switchDisabled()).toBe(true)
    expect(dialog()?.querySelector('.cm-content[aria-label="Page as YAML"]')).not.toBeNull()
    primary('Save').click()
    await flushPromises()
    expect(api.saveDashboardDefinition).not.toHaveBeenCalled()
  })

  it('names an unknown field at its line in YAML, with its card', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    const yaml = (await shown()).replace(
      '    title: Servers\n',
      '    title: Servers\n    colour: red\n',
    )
    await write(yaml)
    api.saveDashboardDefinition.mockRejectedValue(unknownKey('cards', 1, 'colour'))
    primary('Save').click()
    await flushPromises()
    const line = yaml.split('\n').findIndex((one) => one.includes('colour: red')) + 1
    expect(line).toBeGreaterThan(1)
    expect(problemsShown()).toEqual([`Line ${line} · Card 2 “Servers”: Unknown field "colour"`])
  })

  it('imports a YAML file, comments and all, and an older JSON export as JSON', async () => {
    await open([HOME])
    api.importDashboard.mockResolvedValue(page('lab', 'Lab', 'shared'))
    await pick('Add page', 'Import YAML or JSON…')
    const input = dialog()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('No file input')
    expect(input.accept).toContain('.yaml')
    expect(input.accept).toContain('.json')
    const choose = async (name: string, body: string) => {
      Object.defineProperty(input, 'files', { value: [new File([body], name)], configurable: true })
      input.dispatchEvent(new Event('change'))
      await vi.waitFor(async () => expect(await shown()).not.toBe(''))
      await flushPromises()
    }
    const yaml = '# Lab, from the garage\nname: Lab\ncards: []\n'
    await choose('Lab.dashboard.yaml', yaml)
    expect(await shown()).toBe(yaml)
    await choose('Lab.dashboard.json', JSON.stringify({ name: 'Lab', cards: [] }))
    expect(await shown()).toBe('{\n  "name": "Lab",\n  "cards": []\n}\n')
    expect(dialog()?.querySelector('.cm-content[aria-label="Page as JSON"]')).not.toBeNull()
    primary('Import').click()
    await flushPromises()
    expect(api.importDashboard).toHaveBeenCalledWith({
      scope: 'shared',
      definition: { name: 'Lab', cards: [] },
    })
  })

  it('opens a file that does not read as JSON when it is named so or starts so, a YAML flow file as YAML', async () => {
    await open([HOME])
    await pick('Add page', 'Import YAML or JSON…')
    const input = dialog()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('No file input')
    // The field by the label it should have, so nothing is read before the file has relabelled it.
    const choose = async (name: string, body: string, as: 'JSON' | 'YAML') => {
      Object.defineProperty(input, 'files', { value: [new File([body], name)], configurable: true })
      input.dispatchEvent(new Event('change'))
      await vi.waitFor(async () =>
        expect(codeText(await codeField(`Page as ${as}`, dialog() ?? document))).toBe(body),
      )
      await flushPromises()
    }
    const broken = '{\n  "name": "Lab",\n  "cards": [}\n}\n'
    // Named .json, whatever it starts with.
    await choose('Lab.dashboard.json', '"name": "Lab",\n"cards": []\n', 'JSON')
    expect(text(dialog())).toMatch(/Not JSON/)
    // Named otherwise, by how it starts.
    await choose('Lab.txt', broken, 'JSON')
    expect(text(dialog())).toMatch(/Not JSON.*Line 3, column \d+/)
    expect(text(dialog())).not.toContain('Not YAML')
    // The field is JSON, not YAML reading JSON: no YAML label, no note about comments.
    expect(dialog()?.querySelector('.cm-content[aria-label="Page as YAML"]')).toBeNull()
    expect(text(dialog())).not.toContain('Comments (#) are not kept')
    // An empty file is nothing yet, not JSON: it opens as YAML.
    await choose('Lab.dashboard.yaml', '', 'YAML')
    // YAML's own flow style starts with { too, and reads as YAML.
    await choose('Lab.dashboard.yaml', '{name: Lab, cards: []}\n', 'YAML')
    expect(text(dialog())).not.toMatch(/Not (JSON|YAML)/)
    // Named .yaml, a broken flow file is YAML's problem, where YAML stops.
    await choose('Lab.dashboard.yaml', '{name: Lab, cards: [}\n', 'YAML')
    expect(text(dialog())).toMatch(/Not YAML.*Line 1, column (?!2:)\d+/)
    // Named otherwise and not starting as JSON, a broken file is YAML's.
    await choose('Lab.txt', 'name: Lab\ncards:\n  - kind: query\n   title: RAM\n', 'YAML')
    expect(text(dialog())).toMatch(/Not YAML.*Line 4, column \d+/)
  })

  it('titles a broken JSON paste in the YAML field as JSON’s problem', async () => {
    await open([HOME])
    await pick('Home: page actions', 'Edit as text')
    await write('{\n  "name": "Home",\n  "cards": [}\n}\n')
    expect(text(dialog())).toMatch(/Not JSON.*Line 3, column \d+/)
    expect(text(dialog())).not.toContain('Not YAML')
    expect(dialog()?.querySelector('.cm-content[aria-label="Page as YAML"]')).not.toBeNull()
  })
})
