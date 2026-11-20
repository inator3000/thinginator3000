// The Things table's Columns, in Chromium with the kit's and the app's
// styles (Misaka 2026-11-20): each shown column is dragged by its grip
// (⋮⋮) to its place, a mouse past the dead zone or a finger at once, the
// arrows staying the keyboard's way. The table and the remembered columns
// take the new order; a press on a column's name drags nothing.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ConfirmHost } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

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

const hulk = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Supermicro',
  model: 'X11',
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  warranty_until: null,
  tags: [],
  path: [{ id: 'p', name: 'Rack', is_place: true }],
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

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(async () => {
  localStorage.clear()
  localStorage.setItem('thinginator.view', 'table')
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({ items: [hulk], next_cursor: null, has_more: false, total: 1 })
  api.placeTree.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: ThingsView }],
  })
  // All things: nothing fixes a column, so all five chosen show.
  await router.push('/things?q=&cols=name,class,place,status,quantity,maker')
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { global: { plugins: [router, createPinia()] }, attachTo: document.body },
  )
  await settled()
  const trigger = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === 'Columns',
  )
  trigger?.click()
  await settled()
})
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function settled(ms = 300) {
  await flushPromises()
  await new Promise((done) => setTimeout(done, ms))
  await flushPromises()
}
const headers = () =>
  [...document.querySelectorAll('.ik-data-table thead th')].map((th) => th.textContent?.trim())
const row = (key: string) => {
  const found = document.querySelector<HTMLElement>(`.ik-column-picker__row[data-key="${key}"]`)
  if (!found) throw new Error(`no row for ${key}`)
  return found
}
const middle = (el: Element) => {
  const box = el.getBoundingClientRect()
  return { x: box.left + box.width / 2, y: box.top + box.height / 2 }
}

/** A press on `from` at its middle, moved in steps to `to`, let go there; whether it was lifted into the open panel. */
async function drag(from: Element, to: { x: number; y: number }, pointerType: 'mouse' | 'touch') {
  const at = middle(from)
  const init = { pointerId: 7, pointerType, isPrimary: true, bubbles: true, button: 0 }
  from.dispatchEvent(new PointerEvent('pointerdown', { ...init, clientX: at.x, clientY: at.y }))
  await flushPromises()
  for (let step = 1; step <= 10; step += 1) {
    window.dispatchEvent(
      new PointerEvent('pointermove', {
        ...init,
        clientX: at.x,
        clientY: at.y + ((to.y - at.y) * step) / 10,
      }),
    )
    await new Promise((done) => requestAnimationFrame(done))
  }
  await settled(250)
  // Lifted inside the open panel: on the top layer with it, not under it in the page.
  const lifted = !!document
    .querySelector('.ik-reorder-lifted')
    ?.parentElement?.matches('.ik-column-picker__panel:popover-open')
  window.dispatchEvent(new PointerEvent('pointerup', { ...init, clientX: at.x, clientY: to.y }))
  await settled(400)
  return lifted
}

it('a column dragged by its grip with a mouse lands where it is let go, in the table and remembered', async () => {
  expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'Maker'])
  const target = middle(row('class'))
  const lifted = await drag(
    row('maker').querySelector('.ik-column-picker__grip') as Element,
    { x: target.x, y: target.y - 6 },
    'mouse',
  )
  expect(lifted).toBe(true)
  expect(headers()).toEqual(['Name', 'Maker', 'Class', 'Place', 'Status', 'Qty'])
  expect(localStorage.getItem('thinginator.columns:w1')).toBe(
    'name,maker,class,place,status,quantity',
  )
})

it('a finger on the grip drags at once; a press on the name drags nothing', async () => {
  const target = middle(row('place'))
  await drag(row('quantity').querySelector('.ik-column-picker__name') as Element, target, 'mouse')
  expect(headers()).toEqual(['Name', 'Class', 'Place', 'Status', 'Qty', 'Maker'])

  await drag(
    row('quantity').querySelector('.ik-column-picker__grip') as Element,
    { x: target.x, y: target.y - 6 },
    'touch',
  )
  expect(headers()).toEqual(['Name', 'Class', 'Qty', 'Place', 'Status', 'Maker'])
})
