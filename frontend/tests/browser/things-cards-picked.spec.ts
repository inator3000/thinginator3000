// The Things page's cards while selecting: every picked card wears the
// selected border (the brand colour, as the table's checked box), whichever
// of them the pointer is over or the keys stand on. Hover and focus come on
// top of it and never take it away (Misaka: of five picked cards the one
// last clicked showed a tinted fill and no border). Measured in Chromium
// with the kit's and the app's styles, on a desktop and on a 390px phone.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'
import { installInputModality } from '@inator/ui-kit/v2'

const api = vi.hoisted(() => ({
  // The workspace's default search, as a workspace starts with it.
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
  name: `Server with a long name ${index}`,
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Supermicro',
  model: 'SYS-5019',
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Garage', is_place: true }],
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

beforeEach(() => {
  // As the app's frame (AppScaffold) does: <html> says whether the pointer or the keys moved last.
  installInputModality()
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: Array.from({ length: 30 }, (_, n) => thing(n + 1)),
    next_cursor: 'next',
    has_more: true,
    total: 312,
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

async function openThings(view: string) {
  localStorage.setItem('thinginator.view', view)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { render: () => null } },
    ],
  })
  await router.push('/things')
  await router.isReady()
  // The app's frame pads a phone's page by 16px (AppScaffold): the column is that much narrower.
  const host = document.createElement('div')
  host.style.padding = window.innerWidth < 768 ? '16px' : '0'
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
  return router
}

const tiles = () => [...document.querySelectorAll<HTMLElement>('.t-tiles .t-tile')]
const picked = () => tiles().filter((one) => one.getAttribute('aria-pressed') === 'true')

/** The brand colour as the browser computes it, to compare borders with. */
function brand() {
  const probe = document.createElement('span')
  probe.style.color = 'var(--color-brand)'
  document.body.append(probe)
  const colour = getComputedStyle(probe).color
  probe.remove()
  return colour
}

/** Every picked card's four sides are in the brand colour, with the transition let finish. */
async function everyPickedBordered(when: string) {
  await new Promise((resolve) => setTimeout(resolve, 250))
  const want = brand()
  for (const card of picked()) {
    const style = getComputedStyle(card)
    const name = card.querySelector('.t-tile__name')?.textContent
    for (const side of ['Top', 'Right', 'Bottom', 'Left'] as const) {
      expect(style.getPropertyValue(`border-${side.toLowerCase()}-color`), `${name}, ${when}`).toBe(
        want,
      )
    }
  }
}

describe('picked cards keep the selected border', () => {
  for (const [width, height] of [
    [1280, 800],
    [390, 844],
  ] as const) {
    it(`at ${width}: under the pointer, after a click, and under the keys`, async () => {
      await page.viewport(width, height)
      await openThings('cards')
      // A shift-click on a card starts selecting with it; two more clicked.
      await userEvent.keyboard('{Shift>}')
      await userEvent.click(tiles()[0])
      await userEvent.keyboard('{/Shift}')
      await settle()
      for (const index of [1, 2]) await userEvent.click(tiles()[index])
      await settle()
      expect(picked()).toEqual(tiles().slice(0, 3))
      // The pointer away on a card not picked, then over a picked one.
      await userEvent.hover(tiles()[8])
      await everyPickedBordered('the pointer on another card')
      await userEvent.hover(tiles()[1])
      await everyPickedBordered('the pointer on a picked card')
      // The keys pick the next card and stay on it.
      await userEvent.keyboard('{ArrowRight}')
      await userEvent.keyboard(' ')
      await settle()
      expect(document.activeElement?.closest('.t-tile')).toBe(tiles()[3])
      await everyPickedBordered('the keys on a picked card')
      // A shift-click with the pointer picks the run to the fifth; the keys'
      // card keeps the focus, and the pointer moves away.
      await userEvent.keyboard('{Shift>}')
      await userEvent.click(tiles()[4])
      await userEvent.keyboard('{/Shift}')
      await userEvent.hover(tiles()[8])
      await settle()
      expect(picked()).toEqual(tiles().slice(0, 5))
      expect(document.activeElement?.closest('.t-tile')).toBe(tiles()[3])
      await everyPickedBordered('the focused card after a click elsewhere')
      // A card not picked, nor under the pointer, keeps its plain border.
      expect(getComputedStyle(tiles()[9]).borderTopColor).not.toBe(brand())
    })
  }
})
