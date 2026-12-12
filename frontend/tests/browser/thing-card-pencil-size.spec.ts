// A Thing card's pencil looks like the dashboard's Customize pencil (the
// cards' pencils were bigger than it): its glyph is as big, and its
// button as unframed and round. Turning edit mode on shows the pencils and
// moves nothing: each card's header is as tall in edit mode as in view mode.
// At 1280 and 390, in Chromium with the kit's stylesheet and the page's own.
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { cardsBody, dashboardsBody } from '../components/dashboard-support'
import { openThingPage, thing } from '../components/thing-page-support'
import { asRole } from '../components/workspace-role'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  purchases: vi.fn(async () => ({ items: [], stats: [] })),
  dashboard: vi.fn(),
  places: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import DashboardView from '../../src/views/dashboard/DashboardView.vue'

const LAMP_CLASS = {
  id: '019f0000-0000-7000-8000-0000000000c1',
  name: 'Lamp',
  description: null,
  fields: [
    {
      id: '019f0000-0000-7000-8000-0000000000f1',
      name: 'Wattage',
      type: 'number',
      unit: 'W',
      required: false,
      value: '40',
      missing: false,
      slot: null,
    },
  ],
}
const LAMP = thing({
  notes: 'On the desk',
  tags: ['homebox'],
  applied_classes: [LAMP_CLASS],
  classes: [{ id: LAMP_CLASS.id, name: 'Lamp' }],
})

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

const settle = () =>
  new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
const size = (el: Element) => {
  const box = el.getBoundingClientRect()
  return `${box.width}×${box.height}`
}
/** A button's look beside its glyph: its frame and whether it is a disc. */
const look = (button: HTMLElement) => {
  const style = getComputedStyle(button)
  return {
    glyph: size(button.querySelector('svg')!),
    framed: style.borderStyle !== 'none' && style.borderColor !== 'rgba(0, 0, 0, 0)',
    filled: style.backgroundColor !== 'rgba(0, 0, 0, 0)',
    round: parseFloat(style.borderTopLeftRadius) >= button.getBoundingClientRect().height / 2,
  }
}

/** The dashboard's Customize button, as the dashboard draws it. */
async function customizeButton() {
  asRole('owner')
  api.dashboard.mockResolvedValue({})
  api.places.mockResolvedValue({ items: [] })
  api.dashboards.mockResolvedValue(dashboardsBody())
  api.dashboardCards.mockResolvedValue(cardsBody([]))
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
  await settle()
  const button = document.querySelector<HTMLElement>('button[aria-label="Customize dashboard"]')
  expect(button).not.toBeNull()
  const seen = look(button!)
  wrapper.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  return seen
}

const headers = () =>
  [...document.querySelectorAll<HTMLElement>('.ik-card__header')].map(
    (el) =>
      `${el.querySelector('.ik-card__title')?.textContent?.trim()}: ${el.getBoundingClientRect().height}`,
  )
const pencils = () => [
  ...document.querySelectorAll<HTMLElement>('.ik-card__header .ik-action[aria-label^="Edit "]'),
]

describe("a Thing card's pencil", () => {
  for (const [width, height] of [
    [1280, 900],
    [390, 844],
  ] as const) {
    it(`at ${width} looks like the dashboard's Customize pencil and grows no header`, async () => {
      await page.viewport(width, height)
      const dashboard = await customizeButton()
      // The page in view mode, as the user left it.
      localStorage.setItem('thinginator.editMode', 'off')
      wrapper = await openThingPage(api, () => LAMP)
      await settle()
      expect(pencils()).toEqual([])
      // A card with nothing to show in view mode (no photos yet) is hidden: 0 tall.
      const view = headers().filter((one) => !one.endsWith(': 0'))
      expect(view.length).toBeGreaterThanOrEqual(3)
      document.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')!.click()
      await flushPromises()
      await settle()
      const shown = pencils()
      expect(shown.map((one) => one.getAttribute('aria-label'))).toEqual(
        expect.arrayContaining(['Edit details', 'Edit Lamp', 'Edit notes & tags']),
      )
      for (const pencil of shown) expect(look(pencil)).toEqual(dashboard)
      // The headers of the cards shown in view mode keep their height.
      const edit = new Map(headers().map((one) => [one.replace(/: [\d.]+$/, ''), one]))
      for (const one of view) expect(edit.get(one.replace(/: [\d.]+$/, ''))).toBe(one)
    })
  }
})
