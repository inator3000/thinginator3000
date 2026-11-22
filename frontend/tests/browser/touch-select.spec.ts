// On a phone the Things page picks by fingers, in Cards, Rows and Table
// alike (the `chromium-touch` project: a touch screen at 390px, touches sent
// as the screen sends them). A long press picks a Thing and opens nothing;
// a phone sends no click as it lifts, and the next Thing then takes one tap,
// not two (Misaka: the second card wanted two). Two fingers tapping at once,
// one down before the other is up, pick a Thing each, once; down together
// they are no long press; a finger that scrolls picks nothing.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { cdp, page } from 'vitest/browser'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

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

/** A phone's browser: a touch screen, nothing that hovers. */
const touchScreen = matchMedia('(hover: none)').matches
const sleep = (ms: number) => new Promise((resolve) => setTimeout(resolve, ms))
// Longer than the half second a long press takes.
const HELD = 700

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: Array.from({ length: 12 }, (_, n) => thing(n + 1)),
    next_cursor: null,
    has_more: false,
    total: 12,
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
  await sleep(100)
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function openThings(view: string, width = 390, height = 844) {
  await page.viewport(width, height)
  // The runner's own page is a phone's in this project, and a phone's page
  // zooms: on a cold run (a fresh install, as CI's) it stood zoomed in five
  // times and scrolled, and every touch landed as far below its Thing as the
  // zoomed page was scrolled, a card or rows down. One to one, as the app is.
  await cdp().send('Emulation.setPageScaleFactor', { pageScaleFactor: 1 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things?view=${view}`)
  await router.isReady()
  const host = document.createElement('div')
  host.style.padding = '16px'
  document.body.append(host)
  wrapper = mount(ThingsView, { attachTo: host, global: { plugins: [createPinia(), router] } })
  await settle()
}

// Each view's Things, where a finger goes on one, and whether it is picked.
const VIEWS = {
  cards: {
    at: (n: number) => document.querySelectorAll<HTMLElement>('.t-tile')[n],
    picked: (n: number) =>
      document.querySelectorAll<HTMLElement>('.t-tile')[n].getAttribute('aria-pressed') === 'true',
  },
  // The tree: the Things are its matches (in Garage, the row above them).
  tree: {
    at: (n: number) => document.querySelectorAll<HTMLElement>('.t-tree__row--match')[n],
    picked: (n: number) =>
      document
        .querySelectorAll<HTMLElement>('.t-tree__row--match')
        [n].getAttribute('aria-selected') === 'true',
  },
  table: {
    at: (n: number) =>
      document
        .querySelectorAll<HTMLElement>('.ik-data-table tbody tr')
        [n].querySelector<HTMLElement>('.t-table__name, .t-table__pick')!,
    picked: (n: number) =>
      !!document
        .querySelectorAll<HTMLElement>('.ik-data-table tbody tr')
        [n].querySelector<HTMLInputElement>('input[type="checkbox"]')?.checked,
  },
}

// A finger on the screen: CDP's touch events, which the browser turns into
// pointer events and, for a tap, a click, as a phone's screen does. They
// land on the runner's window, where this page is a frame, scaled down
// when the runner shows several; a zoomed runner's page would move them.
function finger(element: HTMLElement, id: number) {
  const zoom = window.top?.visualViewport
  if (zoom && (zoom.scale !== 1 || zoom.offsetLeft || zoom.offsetTop)) {
    throw new Error(
      `the runner's page is zoomed (${zoom.scale}×, at ${zoom.offsetLeft},${zoom.offsetTop}): a touch would miss`,
    )
  }
  const frame = window.frameElement?.getBoundingClientRect()
  const scale = frame ? frame.width / window.innerWidth : 1
  const box = element.getBoundingClientRect()
  return {
    x: (frame?.left ?? 0) + (box.left + box.width / 2) * scale,
    y: (frame?.top ?? 0) + (box.top + box.height / 2) * scale,
    id,
  }
}
const touch = (type: string, touchPoints: object[]) =>
  cdp().send('Input.dispatchTouchEvent', { type, touchPoints })

async function tap(element: HTMLElement) {
  const point = finger(element, 1)
  await touch('touchStart', [point])
  await touch('touchEnd', [])
  await settle()
}

/**
 * A finger held on the Thing. A phone sends no click as it lifts (its long
 * press cancels the tap); `click` lifts it as an emulated screen does, with one.
 */
async function longPress(element: HTMLElement, { click = false } = {}) {
  await touch('touchStart', [finger(element, 1)])
  await sleep(HELD)
  // A touch's events stay with the element it went down on, out of the page
  // when the Thing was drawn anew under the finger (a card becomes a button).
  const noClick = (event: TouchEvent) => event.preventDefault()
  if (!click) {
    element.addEventListener('touchend', noClick)
    window.addEventListener('touchend', noClick, { capture: true })
  }
  await touch('touchEnd', [])
  element.removeEventListener('touchend', noClick)
  window.removeEventListener('touchend', noClick, { capture: true })
  await settle()
}

/** Finger A down, finger B down, A up, B up (or B up first). */
async function twoFingers(a: HTMLElement, b: HTMLElement, { bFirst = false } = {}) {
  const pa = finger(a, 1)
  const pb = finger(b, 2)
  await touch('touchStart', [pa])
  await touch('touchStart', [pa, pb])
  await touch('touchEnd', [bFirst ? pb : pa])
  await touch('touchEnd', [])
  await settle()
}

describe.runIf(touchScreen)('on a phone', () => {
  for (const [view, { at, picked }] of Object.entries(VIEWS)) {
    const pickedOf = (n: number) => Array.from({ length: n }, (_, i) => picked(i))

    it(`${view}: a long press picks a Thing, and then one tap picks the next`, async () => {
      await openThings(view)
      await longPress(at(0))
      expect(pickedOf(3)).toEqual([true, false, false])
      await tap(at(1))
      expect(pickedOf(3), 'the first tap on the second Thing picks it').toEqual([true, true, false])
      await tap(at(1))
      expect(pickedOf(3), 'the next lets it go').toEqual([true, false, false])
      expect(router.currentRoute.value.path).toBe('/things')
    })

    it(`${view}: a long press lifted with a click opens nothing and keeps the pick`, async () => {
      await openThings(view)
      await longPress(at(0), { click: true })
      expect(pickedOf(2)).toEqual([true, false])
      expect(router.currentRoute.value.path).toBe('/things')
      expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
    })

    it(`${view}: two fingers tapping at once, one down before the other is up, pick a Thing each, once`, async () => {
      await openThings(view)
      await longPress(at(2))
      await twoFingers(at(0), at(1))
      await sleep(HELD)
      expect(pickedOf(4)).toEqual([true, true, true, false])
      await twoFingers(at(0), at(1), { bFirst: true })
      await sleep(HELD)
      expect(pickedOf(4), 'lifted in the other order they let go').toEqual([
        false,
        false,
        true,
        false,
      ])
      expect(router.currentRoute.value.path).toBe('/things')
    })

    it(`${view}: two fingers down at once are no long press`, async () => {
      await openThings(view)
      const pa = finger(at(0), 1)
      const pb = finger(at(1), 2)
      await touch('touchStart', [pa])
      await touch('touchStart', [pa, pb])
      await sleep(HELD)
      await touch('touchEnd', [])
      await settle()
      expect(pickedOf(2)).toEqual([false, false])
      expect(document.querySelector('.ik-selection-bar')).toBeNull()
      expect(router.currentRoute.value.path).toBe('/things')
    })

    it(`${view}: a finger that moves into a scroll picks nothing`, async () => {
      await openThings(view)
      const start = finger(at(0), 1)
      await touch('touchStart', [start])
      await touch('touchMove', [{ ...start, y: start.y - 40 }])
      await sleep(HELD)
      await touch('touchEnd', [])
      await settle()
      expect(document.querySelector('.ik-selection-bar')).toBeNull()
    })
  }
})

// A touch tablet is as wide as a desktop, but pressed by a finger: Select's
// 28px icon has the 36px square around it to press, as on a phone. Read from
// what the page puts under each corner, not by a tap: Chromium moves a tap
// that misses onto a button near it (touch adjustment), Safari on an iPad
// does not.
describe.runIf(touchScreen)('on a touch tablet', () => {
  it('Select and Done are pressed anywhere in the 36px square around the icon', async () => {
    await openThings('rows', 1024, 768)
    expect(matchMedia('(pointer: coarse)').matches, 'a finger is the pointer').toBe(true)
    const toggle = () => document.querySelector<HTMLElement>('.t-results__head .t-select-toggle')
    for (const name of ['Select', 'Done']) {
      const element = toggle()
      if (!element) throw new Error('no Select in the head')
      expect(element.getAttribute('aria-label')).toBe(name)
      const box = element.getBoundingClientRect()
      expect(box.width, "the icon's square").toBe(28)
      const [x, y] = [box.left + box.width / 2, box.top + box.height / 2]
      for (const [dx, dy] of [
        [-17, -17],
        [17, -17],
        [-17, 17],
        [17, 17],
      ]) {
        expect(
          element.contains(document.elementFromPoint(x + dx, y + dy)),
          `${name} at ${dx},${dy}`,
        ).toBe(true)
      }
      await tap(element)
    }
    expect(toggle()?.getAttribute('aria-label')).toBe('Select')
  })
})
