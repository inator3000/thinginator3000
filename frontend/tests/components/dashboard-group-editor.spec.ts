// A group card's editor (Counts is one): its pencil in Customize opens its
// tiles, which are relabelled, moved, removed and added, and Save sends the
// title, click-through and every tile at once; "Add card" adds a new group.
// A tile whose search the server refuses says so on that tile's box.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import { ApiError } from '@inator/ui-kit/api'
import type { DashboardCard } from '../../src/api/contracts'
import { BUILTIN_KEYS, builtin, cardsBody, countsGroup, dashboardsBody } from './dashboard-support'
import { pressSaveKey } from './save-key'
import { asRole } from './workspace-role'

const api = vi.hoisted(() => ({
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  previewDashboardCard: vi.fn(),
  previewDashboardGroup: vi.fn(),
  createDashboardGroup: vi.fn(),
  saveDashboardGroup: vi.fn(),
  lists: vi.fn(),
  classes: vi.fn(),
  tags: vi.fn(),
  placeTree: vi.fn(),
  builtinClasses: vi.fn(),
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
  added_last_7_days: 3,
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

const counts = () => countsGroup({ things: 9, places: 1, wanted: 2, gone: 0, week: 3, top: 1 })

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
  vi.useRealTimers()
})

async function open(cards: DashboardCard[] = [counts(), builtin(BUILTIN_KEYS[0])]) {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody(true))
  api.dashboardCards.mockResolvedValue(cardsBody(cards, true))
  api.lists.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.placeTree.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.previewDashboardCard.mockResolvedValue({ title: 'Things', result: { things: 0 } })
  // The preview answers each tile with its count: 7.
  api.previewDashboardGroup.mockImplementation(async (body) => ({
    title: body.title,
    tiles: body.tiles.map((tile: object) => ({ ...tile, result: { things: 7 } })),
  }))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

const dialog = () => document.querySelector('dialog[open], [role="dialog"]')
const text = (el: Element | null) => el?.textContent?.replace(/\s+/g, ' ').trim() ?? ''

function button(label: string, within: ParentNode = document) {
  const found = [...within.querySelectorAll<HTMLButtonElement>('button, [role="radio"]')].find(
    (el) =>
      !el.closest('dialog:not([open])') &&
      (el.getAttribute('aria-label') ?? el.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`No button ${label}`)
  return found
}

function tileItems() {
  return [...(dialog()?.querySelectorAll<HTMLElement>('ol[aria-label="Tiles"] > li') ?? [])]
}

function type(input: HTMLInputElement | null | undefined, value: string) {
  if (!input) throw new Error('No input')
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}

/** Lets the preview's 300 ms pass and its answer arrive. */
async function settle() {
  await flushPromises()
  await vi.advanceTimersByTimeAsync(300)
  await flushPromises()
}

async function editCounts() {
  button('Customize dashboard').click()
  await flushPromises()
  button('Edit Things · Places · Wanted · Gone').click()
  await settle()
}

describe('the group editor', () => {
  it('opens Counts with its tiles; Save sends the title, click-through and the tiles in their new order', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open()
    await editCounts()
    expect(
      tileItems().map(
        (li) => li.querySelector<HTMLInputElement>('input[aria-label="Label"]')?.value,
      ),
    ).toEqual(['Things', 'Places', 'Wanted', 'Gone'])
    // Its preview is the group as the server computes it.
    expect(api.previewDashboardGroup).toHaveBeenCalled()
    expect(text(dialog())).toContain('Preview')

    // A tile's × is a row's destructive action: quiet and red, beside the quiet moves.
    const removeGone = button('Remove Gone', dialog() ?? document)
    expect(removeGone.classList.contains('ik-button--quiet')).toBe(true)
    expect(removeGone.classList.contains('ik-button--danger')).toBe(true)
    expect(
      button('Move Gone up', dialog() ?? document).classList.contains('ik-button--danger'),
    ).toBe(false)

    // Gone goes; Wanted moves to the top; Things is relabelled; a title is given.
    removeGone.click()
    await flushPromises()
    button('Move Wanted up', dialog() ?? document).click()
    await flushPromises()
    button('Move Wanted up', dialog() ?? document).click()
    await flushPromises()
    const things = tileItems().find((li) => li.getAttribute('aria-label') === 'Things')
    type(things?.querySelector<HTMLInputElement>('input[aria-label="Label"]'), 'Owned')
    type(dialog()?.querySelector<HTMLInputElement>('input[aria-label="Title"]'), 'At home')
    await settle()

    const saved = { ...counts(), title: 'At home' }
    api.saveDashboardGroup.mockResolvedValue(saved)
    button('Save', dialog() ?? document).click()
    await flushPromises()
    expect(api.saveDashboardGroup).toHaveBeenCalledTimes(1)
    const [id, body] = api.saveDashboardGroup.mock.calls[0] ?? []
    expect(id).toBe('counts-id')
    expect(body.title).toBe('At home')
    expect(body.click_through).toBe(true)
    expect(body.tiles.map((tile: { label: string }) => tile.label)).toEqual([
      'Wanted',
      'Owned',
      'Places',
    ])
    // A tile keeps what it had: Wanted its brand colour, Owned its counted note.
    expect(body.tiles[0]).toMatchObject({ query: 'status:wanted -is:place', tone: 'brand' })
    expect(body.tiles[1]).toMatchObject({
      aggregate: 'count',
      field: null,
      note: '+{n} this week',
      note_query: '-is:place added>-7d',
    })
  })

  it('Ctrl+S saves an edited group as Save does, and nothing while it is unchanged', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open()
    await editCounts()
    const title = () => dialog()?.querySelector<HTMLInputElement>('input[aria-label="Title"]')
    expect(await pressSaveKey(title())).toBe(true)
    expect(api.saveDashboardGroup).not.toHaveBeenCalled()
    type(title(), 'At home')
    await settle()
    api.saveDashboardGroup.mockResolvedValue({ ...counts(), title: 'At home' })
    await pressSaveKey(title())
    expect(api.saveDashboardGroup).toHaveBeenCalledTimes(1)
    expect(api.saveDashboardGroup.mock.calls[0]?.[1].title).toBe('At home')
  })

  it('adds a group from "Add card", a tile at a time', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open()
    button('Customize dashboard').click()
    await flushPromises()
    button('Add card').click()
    await flushPromises()
    button('Group of tiles', dialog() ?? document).click()
    await settle()
    expect(text(dialog())).toContain('Add tile')
    // One empty tile: Add waits for its label.
    expect(button('Add', dialog() ?? document).disabled).toBe(true)
    const [first] = tileItems()
    type(first?.querySelector<HTMLInputElement>('input[aria-label="Label"]'), 'Tools')
    type(first?.querySelector<HTMLInputElement>('input[aria-label="Search"]'), 'tag:tools')
    button('Add tile', dialog() ?? document).click()
    await flushPromises()
    const second = tileItems()[1]
    type(second?.querySelector<HTMLInputElement>('input[aria-label="Label"]'), 'Wanted')
    await settle()
    expect(text(dialog())).toContain('7')

    const added: DashboardCard = { ...counts(), key: 'g2', id: 'g2', title: null }
    api.createDashboardGroup.mockResolvedValue(added)
    button('Add', dialog() ?? document).click()
    await flushPromises()
    expect(api.createDashboardGroup).toHaveBeenCalledWith('home', {
      kind: 'group',
      title: null,
      icon: null,
      click_through: true,
      tiles: [
        {
          label: 'Tools',
          query: 'tag:tools',
          aggregate: 'count',
          field: null,
          tone: null,
          note: null,
          note_query: null,
        },
        {
          label: 'Wanted',
          query: '',
          aggregate: 'count',
          field: null,
          tone: null,
          note: null,
          note_query: null,
        },
      ],
    })
    expect(document.querySelector('[data-card="g2"]')).not.toBeNull()
  })

  it('holds eight tiles at most, and a note’s {n} only with the search it counts', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open()
    await editCounts()
    for (let n = 0; n < 4; n += 1) button('Add tile', dialog() ?? document).click()
    await flushPromises()
    expect(tileItems()).toHaveLength(8)
    expect(button('Add tile', dialog() ?? document).disabled).toBe(true)
    for (let n = 5; n <= 8; n += 1) {
      type(
        tileItems()[n - 1]?.querySelector<HTMLInputElement>('input[aria-label="Label"]'),
        `T${n}`,
      )
    }
    // Places counts its top level for {n}; with the {n} gone the count has nowhere to show.
    const places = tileItems()[1]
    type(places?.querySelector<HTMLInputElement>('input[aria-label="Note"]'), 'top level')
    await settle()
    expect(button('Save', dialog() ?? document).disabled).toBe(true)
    expect(text(dialog())).toContain('Places: its note shows the count where it says {n}.')
    // And the other way: a note that says {n} without the search it counts.
    type(places?.querySelector<HTMLInputElement>('input[aria-label="Note"]'), '{n} top level')
    type(places?.querySelector<HTMLInputElement>('input[aria-label="Counted for {n}"]'), '')
    await settle()
    expect(button('Save', dialog() ?? document).disabled).toBe(true)
    expect(text(dialog())).toContain('Places: its note says {n}; give the search it counts.')
    // The live preview still asks: the {n} shows as … and no empty search goes with it.
    const asked = api.previewDashboardGroup.mock.calls.at(-1)?.[0]
    expect(asked.tiles[1]).toMatchObject({ label: 'Places', note: '… top level', note_query: null })
  })

  it('shows a search the server refused on the box of the tile it is in', async () => {
    vi.useFakeTimers({ toFake: ['setTimeout', 'clearTimeout'] })
    await open()
    await editCounts()
    api.saveDashboardGroup.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 422 }),
        'Places: An unknown key: nowhere',
        {
          detail: {
            code: 'thing.query_invalid',
            message: 'Places: An unknown key: nowhere',
            params: { tile: 1, part: 'note_query', start: 9, end: 16 },
          },
        },
        'PUT',
      ),
    )
    button('Save', dialog() ?? document).click()
    await flushPromises()
    expect(text(dialog())).toContain('Places: An unknown key: nowhere')
    const places = tileItems()[1]
    const noteBox = places?.querySelector('input[aria-label="Counted for {n}"]')
    const describedBy = noteBox?.getAttribute('aria-describedby') ?? ''
    const described = describedBy
      .split(' ')
      .map((id) => document.getElementById(id)?.textContent ?? '')
      .join(' ')
    expect(described).toContain('An unknown key')
    // The other tiles' boxes say nothing.
    expect(
      tileItems()[0]
        ?.querySelector('input[aria-label="Counted for {n}"]')
        ?.getAttribute('aria-invalid'),
    ).not.toBe('true')
  })
})
