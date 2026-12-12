// A list's page: its sort and its Tree / Cards / Table switch are one line at
// any width, the sort at the left, the view at the right. On a phone the view
// is its icons alone (36px squares, named and titled by their views), as on
// the Things page; in words it dropped under the sort at 390 and 360. The
// sort pill stands as tall as the view beside it, its text that view's size.
// Measured in Chromium with the kit's and the app's styles.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { item, WISHLIST } from '../components/lists-support'

const api = vi.hoisted(() => ({
  getList: vi.fn(),
  listItems: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import ListView from '../../src/views/lists/ListView.vue'

let wrapper: ReturnType<typeof mount> | undefined
const ITEMS = [item('Lens', 0), item('Amp', 1), item('Tripod', 2)]

beforeEach(() => {
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listItems.mockResolvedValue({ items: ITEMS, total: ITEMS.length })
  api.classes.mockResolvedValue({ items: [] })
  api.builtinClasses.mockResolvedValue({ items: [] })
})

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

// Sorted by Added, newest first: the pill with its field and its arrow.
async function open(width: number) {
  await page.viewport(width, 844)
  api.getList.mockResolvedValue({
    ...WISHLIST,
    sort: 'added',
    direction: 'desc',
    item_count: ITEMS.length,
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/lists/:id', component: ListView },
      { path: '/:rest(.*)*', component: { render: () => h('p', 'elsewhere') } },
    ],
  })
  await router.push('/lists/l-wish')
  await Promise.all([document.fonts.load('13px Inter'), document.fonts.load('600 13px Inter')])
  wrapper = mount(
    { render: () => h(RouterView) },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

function parts() {
  const pill = document.querySelector<HTMLElement>('[role="group"][aria-label="Sort"]')
  const view = document.querySelector<HTMLElement>('[aria-label="Tree, cards or table"]')
  const toolbar = pill?.parentElement
  expect(pill && view && toolbar).toBeTruthy()
  return { pill: pill as HTMLElement, view: view as HTMLElement, toolbar: toolbar as HTMLElement }
}
const middle = (rect: DOMRect) => rect.top + rect.height / 2

it.each([390, 360, 320, 1280])(
  'at %i the sort and the view are one line, the pill as tall as the view and its text the same size',
  async (width) => {
    await open(width)
    const { pill, view, toolbar } = parts()
    const [p, v, t] = [pill, view, toolbar].map((one) => one.getBoundingClientRect())
    expect(Math.abs(middle(p) - middle(v)), 'one line').toBeLessThanOrEqual(1)
    expect(v.left).toBeGreaterThanOrEqual(p.right)
    expect(Math.abs(p.left - t.left)).toBeLessThanOrEqual(1)
    expect(Math.abs(v.right - t.right)).toBeLessThanOrEqual(1)
    expect(Math.abs(p.height - v.height), `pill ${p.height}, view ${v.height}`).toBeLessThanOrEqual(
      0.5,
    )
    const label = (root: HTMLElement, selector: string) =>
      getComputedStyle(root.querySelector(selector) as HTMLElement).fontSize
    expect(label(pill, '.ik-select-chip__label')).toBe(label(view, '.ik-segments__label'))
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(width)

    const segments = [...view.querySelectorAll<HTMLElement>('[role="radio"]')]
    if (width < 768) {
      // Icons alone: each a 36px square, named and titled by its view; the
      // pill's chip and arrow are 36px targets too.
      expect(segments.map((one) => [one.getAttribute('aria-label'), one.title])).toEqual([
        ['Tree', 'Tree'],
        ['Cards', 'Cards'],
        ['Table', 'Table'],
      ])
      for (const one of segments) {
        const rect = one.getBoundingClientRect()
        expect(Math.min(rect.width, rect.height)).toBeGreaterThanOrEqual(36)
      }
      const targets = [...pill.querySelectorAll('button')].filter((one) => one.offsetWidth > 0)
      expect(targets.length).toBe(2)
      for (const one of targets) {
        expect(one.getBoundingClientRect().height).toBeGreaterThanOrEqual(36)
      }
    } else {
      expect(segments.map((one) => one.textContent?.trim())).toEqual(['Tree', 'Cards', 'Table'])
    }
  },
)
