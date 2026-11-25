// Edit all pages as text on a phone (390) and a desktop (1280), in Chromium
// with the kit's stylesheet and the page's own: the kit's code field loads
// in the dialog as YAML (JSON at the switch), colours it, folds a page's
// block from the gutter, and scrolls inside itself, so a long search never
// widens the page.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { cardsBody, countsGroup, dashboardsBody } from '../components/dashboard-support'
import { asRole } from '../components/workspace-role'
import { transitionsEnded } from './transitions'

const api = vi.hoisted(() => {
  const api = {
    dashboard: vi.fn(),
    places: vi.fn(),
    dashboards: vi.fn(),
    dashboardCards: vi.fn(),
    saveDashboardLayout: vi.fn(),
    rememberDashboard: vi.fn(),
    dashboardsDefinition: vi.fn(),
    // Edit all pages reads what Export reads, with its digest and cap.
    editDashboardsDefinition: vi.fn(async () => ({
      definition: await api.dashboardsDefinition(true),
      digest: 'read-digest',
      maxBytes: 4e6,
    })),
    lists: vi.fn(),
    classes: vi.fn(),
  }
  return api
})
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

const LONG = `list:"Tools" ${'tag:workshop '.repeat(30)}sort:added:desc`
const card = (title: string, query: string) => ({
  kind: 'query',
  query,
  aggregate: 'rows',
  field: null,
  top_n: 8,
  title,
  column: 'wide',
  span: 'column',
  click_through: true,
  hidden: false,
})
const ALL = {
  pages: [
    { id: 'home', name: 'Home', scope: 'shared', cards: [card('Tools', LONG)] },
    { id: 'garage', name: 'Garage', scope: 'shared', cards: [card('Garage', 'place:garage')] },
  ],
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))

function button(label: string) {
  const found = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => (one.getAttribute('aria-label') ?? one.textContent ?? '').trim() === label,
  )
  if (!found) throw new Error(`no button ${label}`)
  return found
}

async function editAll(format: 'yaml' | 'json' = 'yaml') {
  asRole('owner')
  api.dashboard.mockResolvedValue(board)
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(
    cardsBody([countsGroup({ things: 9, places: 1, wanted: 2, gone: 0 })]),
  )
  api.rememberDashboard.mockResolvedValue(undefined)
  api.dashboardsDefinition.mockResolvedValue(ALL)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: DashboardView }],
  })
  await router.push('/')
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  button('Customize dashboard').click()
  await flushPromises()
  await settle()
  const menu = document.querySelector<HTMLButtonElement>('button[aria-label$=": page actions"]')
  menu?.click()
  await flushPromises()
  const item = [...document.querySelectorAll<HTMLElement>('[role="menuitem"]')].find(
    (one) => one.textContent?.trim() === 'Edit all pages as text',
  )
  item?.click()
  const field = (name: string) =>
    vi.waitFor(() => {
      if (!document.querySelector(`[aria-label="All pages as ${name}"].cm-content`))
        throw new Error('no editor yet')
    })
  await field('YAML')
  if (format === 'json') {
    const json = [
      ...document.querySelectorAll<HTMLElement>('[aria-label="Text format"] [role="radio"]'),
    ].find((one) => one.textContent?.trim() === 'JSON')
    json?.click()
    await field('JSON')
  }
  // A member presses what they see once the dialog stands still; the field
  // may have been drawn while it grew, and must place presses as it is now.
  await transitionsEnded()
  // CodeMirror parses the text a moment after it shows it, when the page is
  // idle; the colours and the fold arrows come with the parse. On a busy
  // machine the field could still be plain, no arrow beside any line.
  await vi.waitFor(
    () => {
      // A line that opens a block: `{` or `[` at its end in JSON; a key
      // ending its line, or a list's item, in YAML.
      const opens = format === 'json' ? /[[{]\s*$/ : /:\s*$|^\s*- /
      const blocks = [...document.querySelectorAll('.cm-line')].filter((line) =>
        opens.test(line.textContent ?? ''),
      ).length
      const arrows = [...document.querySelectorAll('.cm-foldGutter .cm-gutterElement')].filter(
        (one) => one.textContent === '⌄',
      ).length
      if (!blocks || arrows < blocks) throw new Error(`${arrows} fold arrows for ${blocks} blocks`)
    },
    { timeout: 5000 },
  )
  await settle()
}

const shown = () => document.querySelector('.cm-content')?.textContent ?? ''

/** The colour the text `token` is drawn in, the first place it shows. */
function colour(token: string) {
  const content = document.querySelector('.cm-content') as HTMLElement
  const walker = document.createTreeWalker(content, NodeFilter.SHOW_TEXT)
  for (let node = walker.nextNode(); node; node = walker.nextNode()) {
    if (node.textContent?.includes(token))
      return getComputedStyle(node.parentElement as Element).color
  }
  return null
}

describe.each([
  [390, 844],
  [1280, 900],
])('Edit all pages as text at %i', (width, height) => {
  it('colours the YAML and scrolls a long line inside the field, not the page', async () => {
    await page.viewport(width, height)
    await editAll()
    const colours = ['name', 'Home', '8', 'true'].map(colour)
    expect(new Set(colours).size).toBe(4)
    const scroller = document.querySelector('.cm-scroller') as HTMLElement
    expect(scroller.scrollWidth).toBeGreaterThan(scroller.clientWidth)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    const field = (document.querySelector('.cm-editor') as HTMLElement).getBoundingClientRect()
    expect(field.right).toBeLessThanOrEqual(window.innerWidth)
  })

  it('folds a page of the YAML from the gutter by its indentation', async () => {
    await page.viewport(width, height)
    await editAll()
    expect(shown()).toContain('place:garage')
    const lines = [...document.querySelectorAll<HTMLElement>('.cm-line')]
    const opening = lines.find((line) => line.textContent?.includes('- id: garage')) as HTMLElement
    const top = opening.getBoundingClientRect().top
    const marker = [
      ...document.querySelectorAll<HTMLElement>('.cm-foldGutter .cm-gutterElement'),
    ].find((one) => Math.abs(one.getBoundingClientRect().top - top) < 2)
    if (!marker) throw new Error('no fold marker')
    await userEvent.click(marker)
    await vi.waitFor(() => expect(document.querySelector('.cm-foldPlaceholder')).not.toBeNull())
    expect(shown()).not.toContain('place:garage')
    expect(shown()).toContain('name: Home')
    await userEvent.click(document.querySelector('.cm-foldPlaceholder') as HTMLElement)
    await vi.waitFor(() => expect(shown()).toContain('place:garage'))
  })

  it('colours the JSON at the switch and scrolls a long line inside the field', async () => {
    await page.viewport(width, height)
    await editAll('json')
    const colours = ['"name"', '"Home"', '8', 'true'].map(colour)
    expect(new Set(colours).size).toBe(4)
    const scroller = document.querySelector('.cm-scroller') as HTMLElement
    expect(scroller.scrollWidth).toBeGreaterThan(scroller.clientWidth)
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    const field = (document.querySelector('.cm-editor') as HTMLElement).getBoundingClientRect()
    expect(field.right).toBeLessThanOrEqual(window.innerWidth)
  })

  it('folds a page of the JSON from the gutter and opens it again', async () => {
    await page.viewport(width, height)
    await editAll('json')
    expect(shown()).toContain('place:garage')
    // The marker on the line that opens the second page: `{` before "id": "garage".
    const lines = [...document.querySelectorAll<HTMLElement>('.cm-line')]
    const opening = lines[lines.findIndex((line) => line.textContent?.includes('"garage"')) - 1]
    const top = opening.getBoundingClientRect().top
    const marker = [
      ...document.querySelectorAll<HTMLElement>('.cm-foldGutter .cm-gutterElement'),
    ].find((one) => Math.abs(one.getBoundingClientRect().top - top) < 2)
    if (!marker) throw new Error('no fold marker')
    await userEvent.click(marker)
    await vi.waitFor(() => expect(document.querySelector('.cm-foldPlaceholder')).not.toBeNull())
    expect(shown()).not.toContain('place:garage')
    expect(shown()).toContain('"Home"')
    // Not focused first, as a member opening the dialog: the press on the
    // "…" focuses the field, and the text may move under it; the kit opens
    // the block pressed when the press is let go where it went down.
    expect(document.activeElement).not.toBe(document.querySelector('.cm-content'))
    await userEvent.click(document.querySelector('.cm-foldPlaceholder') as HTMLElement)
    await vi.waitFor(() => expect(shown()).toContain('place:garage'))
  })
})
