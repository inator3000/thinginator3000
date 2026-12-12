// Import, from Customize's Add page: two steps. The file (dropped, chosen or
// pasted YAML, a line saying what it reads as or where it stops), then
// Review: each page of the file with Add / Replace / Skip and who sees it.
// Import sends the file and each page's plan in one request; a problem the
// server finds is named with its line and page, and nothing is imported.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator3000/ui-kit/api'
import { ConfirmHost, clearToasts, SegmentedPicker, Toaster } from '@inator3000/ui-kit/v2'
import type { DashboardPage } from '../../src/api/contracts'
import { builtin, cardsBody, countsGroup } from './dashboard-support'
import { codeField, codeText, writeCode } from './code-field'
import { asRole, type Role } from './workspace-role'

const TODAY = { query: { today: expect.stringMatching(/^\d{4}-\d{2}-\d{2}$/) } }
const { api } = vi.hoisted(() => ({
  api: {
    dashboard: vi.fn(),
    places: vi.fn(),
    dashboards: vi.fn(),
    dashboardCards: vi.fn(),
    saveDashboardLayout: vi.fn(),
    rememberDashboard: vi.fn(),
    dashboardDefinition: vi.fn(),
    dashboardsDefinition: vi.fn(),
    importDashboard: vi.fn(),
    importDashboards: vi.fn(),
  },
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
const MINE = page('mine', 'Mine', 'personal')
const card = (title: string) => ({
  kind: 'query',
  query: `list:"${title}"`,
  aggregate: 'count',
  field: null,
  top_n: null,
  title,
  column: 'narrow',
  span: 'column',
  click_through: true,
  hidden: false,
})
// The pages there the member may change, as Review reads them.
const HELD = {
  pages: [
    { id: 'home', name: 'Home', scope: 'shared', cards: [card('Places'), card('Servers')] },
    { id: 'mine', name: 'Mine', scope: 'personal', cards: [] },
  ],
}
const listed = (pages: DashboardPage[], role: Role = 'owner') => ({
  dashboards: pages,
  last_id: null,
  can_add_shared: role !== 'viewer',
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openImport(pages: DashboardPage[], role: Role = 'owner') {
  asRole(role)
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(listed(pages, role))
  api.dashboardCards.mockImplementation(async (id: string) => {
    const at = pages.find((one) => one.id === id)
    const cards = id === 'home' ? [countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 })] : []
    return { ...cardsBody([...cards, builtin('places')], at?.can_edit ?? false), dashboard: at }
  })
  api.rememberDashboard.mockResolvedValue(undefined)
  api.dashboardsDefinition.mockResolvedValue(HELD)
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
  button('Add page').click()
  await flushPromises()
  const item = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (el) => text(el) === 'Import…',
  )
  if (!item) throw new Error('No Import… in Add page')
  item.click()
  await flushPromises()
}

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''
const tabs = () => [...document.querySelectorAll<HTMLElement>('[role="tab"]')].map(text)
const dialog = () =>
  document.querySelector<HTMLElement>('dialog[open], [role="dialog"]:not([hidden])')
const editor = () => codeField('Page or pages as YAML', dialog() ?? document)
const status = () => text(dialog()?.querySelector('[role="status"]'))
const subtitle = () => text(dialog())

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}
const inDialog = (label: string) => button(label, dialog() ?? document)

async function write(value: string) {
  writeCode(await editor(), value)
  await flushPromises()
}

/** Review pressed: the pages there read, each page of the file listed. */
async function review(label: string) {
  inDialog(label).click()
  await flushPromises()
}

// Each page Review lists: "Kitchen Replaces yours 2 cards · you have a page …".
const rows = () =>
  [...(dialog()?.querySelectorAll('[aria-label="Pages in the file"] .t-import__page') ?? [])].map(
    (row) =>
      [
        row.querySelector('strong'),
        row.querySelector('.t-import__name > :not(strong)'),
        row.querySelector('.t-import__meta'),
      ]
        .map(text)
        .join(' '),
  )
const picker = (label: string) => {
  const found = wrapper
    ?.findAllComponents(SegmentedPicker)
    .find((one) => one.props('ariaLabel') === label)
  if (!found) throw new Error(`No picker ${label}`)
  return found
}
const optionOf = (label: string, value: string) =>
  (picker(label).props('options') as { value: string; disabled?: boolean }[]).find(
    (one) => one.value === value,
  )
async function choose(label: string, value: string) {
  picker(label).vm.$emit('update:modelValue', value)
  await flushPromises()
}

const LAB_YAML = `# Lab, from the garage
name: Lab
cards:
  - kind: query
    query: list:"Tools"
    aggregate: count
    title: Tools
  - kind: query
    query: list:"Parts"
    aggregate: count
    title: Parts
`
const LAB = {
  name: 'Lab',
  cards: [
    { kind: 'query', query: 'list:"Tools"', aggregate: 'count', title: 'Tools' },
    { kind: 'query', query: 'list:"Parts"', aggregate: 'count', title: 'Parts' },
  ],
}

describe('Import, step 1: the file', () => {
  it('says what pasted YAML reads as, or where it stops, and reviews only a file that reads', async () => {
    await openImport([HOME])
    expect(subtitle()).toContain('Step 1 of 2')
    await vi.waitFor(() => expect(status()).toBe('Nothing to read yet'))
    expect(inDialog('Review').disabled).toBe(true)
    // YAML only, as the hint says: no format switch.
    expect(text(dialog())).toContain('.yaml or .yml')
    expect(text(dialog())).not.toContain('.json')
    expect(dialog()?.querySelector('[aria-label="Text format"]')).toBeNull()

    await write('name: Lab\ncards:\n  - kind: query\n     title: x\n')
    expect(status()).toMatch(/^Line 4, col \d+ · (?!Line)\S/)
    expect(inDialog('Review').disabled).toBe(true)

    await write(LAB_YAML)
    expect(status()).toBe('1 page, 2 cards')
    expect(inDialog('Review 1 page').disabled).toBe(false)

    await write('- just\n- a list\n')
    expect(status()).toContain('Not a page')
    expect(api.dashboardsDefinition).not.toHaveBeenCalled()
  })

  it('reads a chosen .yaml file into the editor as it is, comments and all', async () => {
    await openImport([HOME])
    const input = dialog()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('No file input')
    expect(input.accept).toContain('.yaml')
    Object.defineProperty(input, 'files', {
      value: [new File([LAB_YAML], 'Lab.dashboard.yaml')],
      configurable: true,
    })
    input.dispatchEvent(new Event('change'))
    await vi.waitFor(async () => expect(codeText(await editor())).toBe(LAB_YAML))
    await flushPromises()
    await review('Review 1 page')
    expect(subtitle()).toContain('Step 2 of 2 · Review · Lab.dashboard.yaml')
  })

  it('still imports an older all-pages .dashboard.json export chosen as a file', async () => {
    await openImport([HOME])
    const input = dialog()?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('No file input')
    const file = { pages: [{ name: 'Garage', scope: 'shared', cards: [card('Tools')] }] }
    Object.defineProperty(input, 'files', {
      value: [new File([JSON.stringify(file, null, 2)], 'Home.dashboard.json')],
      configurable: true,
    })
    input.dispatchEvent(new Event('change'))
    await vi.waitFor(() => expect(status()).toBe('1 page, 1 card'))
    await review('Review 1 page')
    api.importDashboards.mockResolvedValue(listed([HOME, page('g2', 'Garage', 'shared')]))
    inDialog('Import 1 page').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      definition: file,
      pages: [{ index: 0, mode: 'add', scope: 'shared' }],
    })
  })
})

describe('Import, step 2: Review', () => {
  it('adds a page of its own file as a new shared page and opens it', async () => {
    await openImport([HOME])
    await write(LAB_YAML)
    await review('Review 1 page')

    expect(api.dashboardsDefinition).toHaveBeenCalledWith(true)
    expect(rows()).toEqual([
      expect.stringMatching(/^Lab New page 2 cards · no page of this name yet/),
    ])
    expect(optionOf('What to do with Lab', 'replace')?.disabled).toBe(true)
    expect(text(dialog())).toContain('1 of 1 page')
    const made = page('lab', 'Lab', 'shared')
    api.importDashboards.mockResolvedValue(listed([HOME, made]))
    inDialog('Import 1 page').click()
    await flushPromises()

    expect(api.importDashboards).toHaveBeenCalledWith({
      definition: { pages: [{ ...LAB, scope: 'shared' }] },
      pages: [{ index: 0, mode: 'add', scope: 'shared' }],
    })
    expect(api.importDashboard).not.toHaveBeenCalled()
    expect(tabs()).toEqual(['Home', 'Lab'])
    expect(api.dashboardCards).toHaveBeenLastCalledWith('lab', TODAY)
  })

  it('plans each page of all pages: Replace where a page has its name, Skip, and who sees it', async () => {
    await openImport([HOME, MINE])
    const file = {
      pages: [
        { name: 'home', scope: 'shared', cards: [card('Rooms')] },
        { name: 'Garage', scope: 'shared', cards: [card('Tools'), card('Parts')] },
        { name: 'Mine', scope: 'personal', cards: [card('Books')] },
      ],
    }
    await write(JSON.stringify(file))
    expect(status()).toBe('3 pages, 4 cards')
    await review('Review 3 pages')

    expect(rows()).toEqual([
      expect.stringMatching(/^home Replaces yours 1 card · you have a page “Home” \(2 cards\)/),
      expect.stringMatching(/^Garage New page 2 cards · no page of this name yet/),
      expect.stringMatching(/^Mine Replaces yours 1 card · you have a page “Mine” \(0 cards\)/),
    ])
    // Replace only where a page of the name is there.
    expect(optionOf('What to do with home', 'replace')?.disabled).toBe(false)
    expect(optionOf('What to do with Garage', 'replace')?.disabled).toBe(true)

    await choose('What to do with Garage', 'skip')
    expect(rows()[1]).toMatch(/^Garage Skipped/)
    expect(picker('Who sees Garage').props('disabled')).toBe(true)
    // Mine shared: no shared Mine to replace, so it is added beside hers.
    await choose('Who sees Mine', 'shared')
    expect(rows()[2]).toMatch(/^Mine New page 1 card · you have a page “Mine” just for you/)
    expect(optionOf('What to do with Mine', 'replace')?.disabled).toBe(true)
    expect(text(dialog())).toContain('2 of 3 pages')

    api.importDashboards.mockResolvedValue(listed([HOME, page('m2', 'Mine', 'shared'), MINE]))
    inDialog('Import 2 pages').click()
    await flushPromises()
    // Garage, skipped, is not sent: not read at all.
    expect(api.importDashboards).toHaveBeenCalledWith({
      definition: { pages: [file.pages[0], file.pages[2]] },
      pages: [
        { index: 0, mode: 'replace', scope: 'shared' },
        { index: 1, mode: 'add', scope: 'shared' },
      ],
    })
    expect(tabs()).toEqual(['Home', 'Mine', 'Mine'])
  })

  it('offers Replace to one page of the file per page there, the first', async () => {
    await openImport([HOME, MINE])
    const file = {
      pages: [
        { name: 'Mine', scope: 'personal', cards: [] },
        { name: ' mine ', scope: 'personal', cards: [card('Books')] },
      ],
    }
    await write(JSON.stringify(file))
    await review('Review 2 pages')
    expect(rows().map((row) => row.split(' · ')[0])).toEqual([
      'Mine Replaces yours 0 cards',
      'mine New page 1 card',
    ])
    expect(optionOf('What to do with  mine ', 'replace')?.disabled).toBe(true)
    // The first one added instead: the second may replace Mine.
    await choose('What to do with Mine', 'add')
    expect(optionOf('What to do with  mine ', 'replace')?.disabled).toBe(false)
  })

  it('turns a Replace into Add when its scope moves onto a page another one replaces', async () => {
    await openImport([HOME, page('ms', 'Mine', 'shared'), MINE])
    api.dashboardsDefinition.mockResolvedValue({
      pages: [...HELD.pages, { id: 'ms', name: 'Mine', scope: 'shared', cards: [] }],
    })
    const file = {
      pages: [
        { name: 'Mine', scope: 'personal', cards: [] },
        { name: ' mine ', scope: 'shared', cards: [] },
      ],
    }
    await write(JSON.stringify(file))
    await review('Review 2 pages')
    expect(rows().map((row) => row.split(' · ')[0])).toEqual([
      'Mine Replaces yours 0 cards',
      'mine Replaces yours 0 cards',
    ])
    // The second onto the page the first replaces: added instead.
    await choose('Who sees  mine ', 'personal')
    expect(rows()[1]).toMatch(/^mine New page/)
    expect(optionOf('What to do with  mine ', 'replace')?.disabled).toBe(true)
  })

  it('imports nothing while every page is skipped, and Back keeps the text', async () => {
    await openImport([HOME])
    await write(LAB_YAML)
    await review('Review 1 page')
    await choose('What to do with Lab', 'skip')
    expect(text(dialog())).toContain('0 of 1 page')
    expect(inDialog('Import 0 pages').disabled).toBe(true)

    inDialog('Back').click()
    await flushPromises()
    expect(subtitle()).toContain('Step 1 of 2')
    expect(codeText(await editor())).toBe(LAB_YAML)
    expect(api.importDashboards).not.toHaveBeenCalled()
  })

  it('brings a viewer’s pages in as their own, with no Shared choice', async () => {
    await openImport([page('home', 'Home', 'shared', false)], 'viewer')
    api.dashboardsDefinition.mockResolvedValue({ pages: [] })
    const file = { pages: [{ name: 'Garage', scope: 'shared', cards: [] }] }
    await write(JSON.stringify(file))
    await review('Review 1 page')
    expect(() => picker('Who sees Garage')).toThrow()
    api.importDashboards.mockResolvedValue(
      listed([page('home', 'Home', 'shared', false), page('g', 'Garage', 'personal')], 'viewer'),
    )
    inDialog('Import 1 page').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith({
      definition: file,
      pages: [{ index: 0, mode: 'add', scope: 'personal' }],
    })
  })

  it('names a problem in a page sent after a skipped one, or in its plan, by the file’s page and line', async () => {
    await openImport([HOME])
    const yaml = `pages:
  - name: Old
    scope: shared
    cards: []
  - name: Garage
    scope: shared
    colour: red
    cards:
${'      - kind: query\n        query: list:"Tools"\n        title: Tools\n'}`
    await write(yaml)
    await review('Review 2 pages')
    await choose('What to do with Old', 'skip')
    api.importDashboards.mockRejectedValue(
      new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
        detail: [
          {
            type: 'extra_forbidden',
            loc: ['body', 'definition', 'pages', 0, 'colour'],
            msg: 'Extra inputs are not permitted',
          },
          {
            type: 'value_error',
            loc: ['body', 'definition', 'pages', 0, 'cards', 0, 'query'],
            msg: 'No list is named “Tools”',
          },
          {
            type: 'value_error',
            loc: ['body', 'pages', 0, 'mode'],
            msg: 'There is no shared page “Garage” to replace: add it',
          },
        ],
      }),
    )
    inDialog('Import 1 page').click()
    await flushPromises()
    expect(api.importDashboards).toHaveBeenCalledWith(
      expect.objectContaining({ pages: [{ index: 0, mode: 'add', scope: 'shared' }] }),
    )
    const shown = [...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)
    expect(shown).toEqual([
      'Line 7 · Page 2 “Garage”: Unknown field "colour"',
      'Page 2 “Garage” · Card 1 “Tools” · query: No list is named “Tools”',
      'Page 2 “Garage”: There is no shared page “Garage” to replace: add it',
    ])
  })

  it('names a problem the server finds at its line and page, and keeps the dialog', async () => {
    await openImport([HOME])
    await write(LAB_YAML.replace('name: Lab\n', 'name: Lab\nversion: 2\n'))
    await review('Review 1 page')
    api.importDashboards.mockRejectedValue(
      new ApiError(new Response(null, { status: 422 }), 'Unprocessable', {
        detail: [
          {
            type: 'extra_forbidden',
            loc: ['body', 'definition', 'version'],
            msg: 'Extra inputs are not permitted',
          },
          {
            type: 'value_error',
            loc: ['body', 'definition', 'pages', 0, 'cards', 1, 'query'],
            msg: 'No list is named “Parts”',
          },
          {
            type: 'value_error',
            loc: ['body', 'pages', 0, 'mode'],
            msg: 'There is no shared page “Lab” to replace: add it',
          },
        ],
      }),
    )
    inDialog('Import 1 page').click()
    await flushPromises()
    const shown = [...(dialog()?.querySelectorAll('[aria-label="Problems"] li') ?? [])].map(text)
    expect(shown).toEqual([
      'Line 3: Unknown field "version"',
      'Page 1 “Lab” · Card 2 “Parts” · query: No list is named “Parts”',
      'Page 1 “Lab”: There is no shared page “Lab” to replace: add it',
    ])
    expect(text(dialog())).toContain('3 problems, nothing imported')
    expect(tabs()).toEqual(['Home'])
  })
})
