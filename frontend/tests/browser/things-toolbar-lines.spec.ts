// The Things toolbar on a phone is two lines: the search (its "?" inside the
// field, at its right end) and Filters, then the sort at the left and the
// view at the right, the view as its icons alone. Select is not in it: it
// acts on the list, so it ends the list's head, an icon there at every width,
// and the head stays one line. With Select in the toolbar a 360px screen took
// three lines of it. Every control on a phone is a finger's 36px. A desktop
// keeps its one line, the view in words. Measured in Chromium with the kit's
// and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  lists: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ThingsView from '../../src/views/things/ThingsView.vue'

const thing = (index: number) => ({
  id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
  parent_id: null,
  name: `Thing ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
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
  created_at: '2026-10-01T10:00:00Z',
  updated_at: '2026-10-01T10:00:00Z',
  fields: {},
})

let wrapper: ReturnType<typeof mount> | undefined
// The workspace's default search; a test can sort by the longest label.
let search = 'status:owned -is:place'

beforeEach(() => {
  search = 'status:owned -is:place'
  api.settings.mockImplementation(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: search,
  }))
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: [1, 2, 3].map(thing),
    next_cursor: null,
    has_more: false,
    total: 3,
  })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

// `inset`: the page's own margin around the toolbar in the app (16px a side
// on a phone), for a test that is about the room the toolbar has across.
async function openThings(width: number, height: number, inset = 0) {
  await page.viewport(width, height)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push('/things')
  await router.isReady()
  await Promise.all([
    document.fonts.load('13px Inter'),
    document.fonts.load('600 13px Inter'),
    document.fonts.load('700 12.5px "JetBrains Mono"'),
  ])
  const host = document.createElement('div')
  host.style.paddingInline = `${inset}px`
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

function box(selector: string) {
  const element = document.querySelector<HTMLElement>(selector)
  expect(element, selector).toBeTruthy()
  return (element as HTMLElement).getBoundingClientRect()
}

const middle = (rect: DOMRect) => rect.top + rect.height / 2

// The list's head is one line: the switcher, the count and Select share its
// middle, Select last, nothing past its edges; Select is named and titled.
function expectHeadOneLine(c: ReturnType<typeof controls>) {
  expect(document.querySelector('.ik-filter-toolbar .t-select-toggle')).toBeNull()
  const head = document.querySelector('.t-results__head') as HTMLElement
  const parts = [...head.children]
    .map((one) => one.getBoundingClientRect())
    .filter((r) => r.width > 0)
  expect(parts.length).toBeGreaterThanOrEqual(3)
  for (const one of parts) {
    expect(Math.abs(middle(one) - middle(c.head))).toBeLessThanOrEqual(1)
    expect(one.left).toBeGreaterThanOrEqual(c.head.left)
    expect(one.right).toBeLessThanOrEqual(c.head.right)
  }
  expect(c.head.height).toBeLessThanOrEqual(49)
  expect(Math.max(...parts.map((r) => r.right))).toBe(c.select.right)
  expect(c.head.right - c.select.right).toBeLessThanOrEqual(12)
  const toggle = head.querySelector('.t-select-toggle') as HTMLElement
  expect([toggle.getAttribute('aria-label'), toggle.title]).toEqual([
    'Select',
    'Select things (or shift-click one)',
  ])
  expect(toggle.textContent?.trim()).toBe('')
}

// A press anywhere in the square of this side around the control's middle lands on it.
function expectPressable(selector: string, side: number) {
  const element = document.querySelector(selector) as HTMLElement
  const rect = element.getBoundingClientRect()
  const [x, y] = [rect.left + rect.width / 2, middle(rect)]
  const reach = side / 2 - 1
  for (const [dx, dy] of [
    [-reach, -reach],
    [reach, -reach],
    [-reach, reach],
    [reach, reach],
  ]) {
    expect(element.contains(document.elementFromPoint(x + dx, y + dy)), `${dx},${dy}`).toBe(true)
  }
}

function controls() {
  return {
    toolbar: box('.ik-filter-toolbar'),
    search: box('.t-query__input'),
    help: box('button[aria-label="Search syntax"]'),
    filters: box('.ik-filter-toolbar__button'),
    sort: box('button[aria-label^="Sort by"]'),
    direction: box('button[aria-label^="Sort ascending"], button[aria-label^="Sort descending"]'),
    view: box('[aria-label="Tree, cards or table"]'),
    head: box('.t-results__head'),
    select: box('.t-results__head .t-select-toggle'),
    segments: [
      ...document.querySelectorAll<HTMLElement>(
        '[aria-label="Tree, cards or table"] [role="radio"]',
      ),
    ],
  }
}

// "Warranty" is the longest sort a chip shows.
it.each([
  [390, 'the default sort', ''],
  [390, 'Warranty', ' sort:warranty'],
  [360, 'the default sort', ''],
  [360, 'Warranty', ' sort:warranty'],
])(
  'at %i with %s the toolbar is two lines: search and Filters, then the sort at the left, the view at the right; Select ends the head, one line',
  async (width, _, sort) => {
    search += sort
    await openThings(width, 800)
    const c = controls()

    // The first line: the search and Filters, side by side.
    expect(Math.abs(middle(c.search) - middle(c.filters))).toBeLessThanOrEqual(1)
    expect(c.filters.left).toBeGreaterThanOrEqual(c.search.right)
    // The second line: the sort, its direction and the view, under it.
    for (const one of [c.direction, c.view]) {
      expect(Math.abs(middle(one) - middle(c.sort))).toBeLessThanOrEqual(1)
    }
    expect(Math.min(c.sort.top, c.view.top)).toBeGreaterThanOrEqual(c.search.bottom)
    expect(
      Math.abs(box('[role="group"][aria-label="Sort"]').left - c.toolbar.left),
    ).toBeLessThanOrEqual(1)
    expect(Math.abs(c.view.right - c.toolbar.right)).toBeLessThanOrEqual(1)
    expect(c.direction.right).toBeLessThanOrEqual(c.view.left)
    // Two lines of 36px controls and the gap between them.
    expect(c.toolbar.height).toBeLessThanOrEqual(84)
    expect(c.toolbar.bottom).toBeLessThanOrEqual(c.view.bottom + 1)

    // Select ends the head, which stays one line; a finger's 36px to press.
    expectHeadOneLine(c)
    expectPressable('.t-results__head .t-select-toggle', 36)

    expectOneSortPill(c)

    // The view: three icons, each a 36px square named and titled by its view.
    expect(c.segments.map((one) => [one.getAttribute('aria-label'), one.title])).toEqual([
      ['Tree', 'Tree'],
      ['Cards', 'Cards'],
      ['Table', 'Table'],
    ])
    for (const one of c.segments) {
      const rect = one.getBoundingClientRect()
      expect(rect.width).toBeGreaterThanOrEqual(36)
      expect(rect.height).toBeGreaterThanOrEqual(36)
    }
    expect(c.view.height).toBeGreaterThanOrEqual(36)
    expect(c.filters.width).toBeGreaterThanOrEqual(36)
    expect(c.filters.height).toBeGreaterThanOrEqual(36)
  },
)

// At 320 with the longest sort nothing runs past the card's edge: the kit's
// trailing group may wrap rather than overflow, and the head stays one line.
it('at 320 with the longest sort nothing runs past the toolbar', async () => {
  search += ' sort:warranty'
  await openThings(320, 640)
  const c = controls()
  expect(document.querySelector('button[aria-label^="Sort by"]')?.textContent).toContain('Warranty')
  for (const one of [c.search, c.help, c.filters, c.sort, c.direction, c.view]) {
    expect(one.left).toBeGreaterThanOrEqual(c.toolbar.left - 0.5)
    expect(one.right).toBeLessThanOrEqual(c.toolbar.right + 0.5)
  }
  const trailing = document.querySelector('.ik-filter-toolbar__trailing') as HTMLElement
  expect(trailing.scrollWidth).toBeLessThanOrEqual(trailing.clientWidth)
  expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(320)
  for (const one of c.segments) expect(one.getBoundingClientRect().width).toBeGreaterThanOrEqual(36)
  expectHeadOneLine(c)
  expectPressable('.t-results__head .t-select-toggle', 36)
})

it('at 390 the "?" is inside the search at its right end, a 36px square to press, and typed text stops before it', async () => {
  await openThings(390, 844)
  const c = controls()
  expect(c.help.left).toBeGreaterThanOrEqual(c.search.left)
  expect(c.help.right).toBeLessThanOrEqual(c.search.right)
  expect(c.help.top).toBeGreaterThanOrEqual(c.search.top)
  expect(c.help.bottom).toBeLessThanOrEqual(c.search.bottom)
  expect(c.search.right - c.help.right).toBeLessThanOrEqual(12)

  // A press anywhere in the 36px square around the icon lands on it.
  const trigger = document.querySelector('button[aria-label="Search syntax"]') as HTMLElement
  const [x, y] = [c.help.left + c.help.width / 2, middle(c.help)]
  for (const [dx, dy] of [
    [-17, -17],
    [17, -17],
    [-17, 17],
    [17, 17],
  ]) {
    expect(trigger.contains(document.elementFromPoint(x + dx, y + dy)), `${dx},${dy}`).toBe(true)
  }

  // A long query: the text and its clear × stand before the "?".
  const input = document.querySelector('input[aria-label="Search things"]') as HTMLInputElement
  input.value = 'class:server tag:rack place:garage status:owned sort:server.ram:desc'
  input.dispatchEvent(new Event('input', { bubbles: true }))
  await settle()
  const help = box('button[aria-label="Search syntax"]')
  expect(input.getBoundingClientRect().right).toBeLessThanOrEqual(help.left)
  const clear = document.querySelector<HTMLElement>('.t-query__input button[aria-label="Clear"]')
  if (clear) expect(clear.getBoundingClientRect().right).toBeLessThanOrEqual(help.left)
})

it('at 1280 the toolbar stays one line, the view in words; Select ends the head, an icon', async () => {
  await openThings(1280, 800)
  const c = controls()
  for (const one of [c.filters, c.sort, c.direction, c.view]) {
    expect(Math.abs(middle(one) - middle(c.search))).toBeLessThanOrEqual(2)
  }
  expect(c.toolbar.height).toBeLessThanOrEqual(36.5)
  expect(c.segments.map((one) => one.textContent?.trim())).toEqual(['Tree', 'Cards', 'Table'])
  for (const one of c.segments) {
    expect(
      one.querySelector<HTMLElement>('.ik-segments__label')?.getBoundingClientRect().width,
    ).toBeGreaterThan(20)
    expect(one.title).toBe('')
  }
  expect(c.help.right).toBeLessThanOrEqual(c.search.right)
  expectOneSortPill(c)
  expectHeadOneLine(c)
  expect(c.select.width).toBeGreaterThanOrEqual(24)
  expect(c.select.height).toBeGreaterThanOrEqual(24)
  expectPressable('.t-results__head .t-select-toggle', 24)
})

// The field and its direction are one control: a group named Sort whose one frame
// holds the chip and the arrow, the arrow last; no separate "Sort" caption.
function expectOneSortPill(c: ReturnType<typeof controls>) {
  const group = document.querySelector<HTMLElement>('[role="group"][aria-label="Sort"]')
  expect(group).toBeTruthy()
  const pill = (group as HTMLElement).getBoundingClientRect()
  expect(getComputedStyle(group as HTMLElement).borderTopWidth).toBe('1px')
  for (const one of [c.sort, c.direction]) {
    expect(one.left).toBeGreaterThanOrEqual(pill.left)
    expect(one.right).toBeLessThanOrEqual(pill.right + 0.5)
    expect(one.top).toBeGreaterThanOrEqual(pill.top)
    expect(one.bottom).toBeLessThanOrEqual(pill.bottom + 0.5)
  }
  expect(c.direction.left).toBeGreaterThanOrEqual(c.sort.right)
  expect(Math.abs(pill.right - c.direction.right)).toBeLessThanOrEqual(1.5)
  expect(
    [...(group as HTMLElement).childNodes].map((node) => node.textContent?.trim()).join(' '),
  ).not.toMatch(/^Sort\b/)
}

// The sort pill beside the view is as tall as it, its text the view's size:
// a pill a head shorter than its neighbour read as a lesser control. On a
// phone both are 36px, the pill's chip and arrow each a finger's target.
it.each([1280, 390, 360, 320])(
  'at %i the sort pill is as tall as the view beside it, its text the same size',
  async (width) => {
    await openThings(width, 800)
    const pill = document.querySelector<HTMLElement>('[role="group"][aria-label="Sort"]')
    const view = document.querySelector<HTMLElement>('[aria-label="Tree, cards or table"]')
    expect(pill && view).toBeTruthy()
    const [p, v] = [pill as HTMLElement, view as HTMLElement].map((one) =>
      one.getBoundingClientRect(),
    )
    expect(Math.abs(p.height - v.height), `pill ${p.height}, view ${v.height}`).toBeLessThanOrEqual(
      0.5,
    )
    const size = (root: HTMLElement | null, selector: string) =>
      getComputedStyle(root?.querySelector(selector) as HTMLElement).fontSize
    expect(size(pill, '.ik-select-chip__label')).toBe(size(view, '.ik-segments__label'))
    if (width < 768) {
      const targets = [...(pill as HTMLElement).querySelectorAll('button')].filter(
        (one) => one.offsetWidth > 0,
      )
      expect(targets.length).toBe(2)
      for (const one of targets) {
        expect(one.getBoundingClientRect().height).toBeGreaterThanOrEqual(36)
      }
    }
  },
)

// The head's count over a default search: whole at any width. From 390 up it
// reads "248 things · default search"; narrower, where that ran into Select
// as "248 things · default s…", it reads "248 · default". The words a screen
// reader gets and the link's name and title stay whole.
it.each([
  [1280, '248 things · default search'],
  [390, '248 things · default search'],
  [360, '248 · default'],
  [320, '248 · default'],
])('at %i the count reads "%s", nothing of it cut', async (width, shown) => {
  api.listThings.mockResolvedValue({
    items: [1, 2, 3].map(thing),
    next_cursor: 'c1',
    has_more: true,
    total: 248,
  })
  await openThings(width, 800)
  const count = document.querySelector<HTMLElement>('.t-results__count') as HTMLElement
  expect(count.textContent?.replace(/\s+/g, ' ').trim()).toBe('248 things · default search')
  const link = count.querySelector<HTMLElement>('a') as HTMLElement
  expect(link.getAttribute('aria-label')).toMatch(/^Default search: status:owned -is:place\./)
  expect(link.title).toBe('Default search: status:owned -is:place')

  // Nothing of it cut: neither the count nor its link runs past its box.
  for (const one of [count, link]) {
    expect(one.scrollWidth, one.className).toBeLessThanOrEqual(one.clientWidth)
  }

  // What the eye gets: each word group's own words, or, with those hidden
  // (kept for a screen reader), its short form drawn in their place.
  const drawn = (one: HTMLElement) => {
    const full = one.firstElementChild as HTMLElement
    const before = getComputedStyle(one, '::before').content
    const drawsShort = before !== 'none' && before !== 'normal'
    if (full.getBoundingClientRect().width > 1) {
      expect(drawsShort, 'only one form drawn').toBe(false)
      return full.textContent ?? ''
    }
    expect(drawsShort, 'the short form drawn').toBe(true)
    return one.dataset.short ?? ''
  }
  const groups = [...count.querySelectorAll<HTMLElement>('[data-short]')]
  expect(groups.length).toBe(2)
  const seen = [drawn(groups[0]), drawn(groups[1])].join(' · ')
  expect(seen).toBe(shown)
  expectHeadOneLine(controls())
})

// At 320 the sort, its arrow and the view's three icons still share a line
// under the search and Filters: the phone's 36px pill takes no more room
// across than the 28px one did, so the view does not drop to a fourth line.
it('at 320 with the default sort the pill and the view share one line', async () => {
  await openThings(320, 640, 16)
  const c = controls()
  const pill = box('[role="group"][aria-label="Sort"]')
  expect(Math.abs(middle(pill) - middle(c.view)), 'one line').toBeLessThanOrEqual(1)
  expect(c.view.left).toBeGreaterThanOrEqual(pill.right)
  expect(c.view.right).toBeLessThanOrEqual(c.toolbar.right + 0.5)
  for (const one of [c.sort, c.direction]) {
    expect(one.height).toBeGreaterThanOrEqual(36)
  }
  expect(c.direction.width).toBeGreaterThanOrEqual(36)
})

// The sort pill's two ends are alike: the glyph's before the field and the
// arrow's past the hairline the same width, each icon at its end's centre.
// On kit 1.82.3 the glyph's end was 24px against the arrow's 32 (38 on a
// phone), and the pill read lopsided.
it.each([1280, 390, 320])(
  "at %ipx the sort pill's glyph and arrow sit in ends of one width",
  async (width) => {
    await openThings(width, 800, width < 768 ? 16 : 0)
    const pill = document.querySelector<HTMLElement>('[role="group"][aria-label="Sort"]')!
    const rect = (el: Element) => el.getBoundingClientRect()
    const centre = (el: Element) => rect(el).left + rect(el).width / 2
    const p = rect(pill)
    const field = rect(pill.querySelector('button[aria-label^="Sort by"]')!)
    const glyphEnd = field.left - p.left
    const arrowEnd = p.right - field.right
    expect(
      Math.abs(glyphEnd - arrowEnd),
      `the glyph's end ${glyphEnd}px, the arrow's ${arrowEnd}px`,
    ).toBeLessThanOrEqual(0.5)
    expect(Math.abs(centre(pill.firstElementChild!) - p.left - glyphEnd / 2)).toBeLessThanOrEqual(
      0.75,
    )
    expect(
      Math.abs(
        p.right -
          centre(
            pill
              .querySelector(
                'button[aria-label^="Sort ascending"], button[aria-label^="Sort descending"]',
              )!
              .querySelector('svg')!,
          ) -
          arrowEnd / 2,
      ),
    ).toBeLessThanOrEqual(0.75)
  },
)
