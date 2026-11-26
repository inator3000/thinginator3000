// The Things page selecting, painted: the bar stands at the foot of the
// window over the list, inside the page's column, every action whole on it
// (a phone's 390px included: the six actions two rows of three), and the
// page never scrolls sideways for it. On a phone a long press picks a row.
// Measured in Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { createMemoryHistory, createRouter } from 'vue-router'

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

async function openThings() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      { path: '/things/:id', component: { template: '<p />' } },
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
}

const button = (text: string, root: ParentNode = document) =>
  [...root.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.textContent?.trim() === text || one.getAttribute('aria-label') === text,
  )

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px the bar stands at the window's foot with every action whole`, async () => {
    await page.viewport(width, height)
    await openThings()
    button('Select')?.click()
    await settle()
    const bar = document.querySelector<HTMLElement>('.ik-selection-bar')
    expect(bar).not.toBeNull()
    button('Select all 312', bar!)?.click()
    await settle()
    expect(bar!.textContent).toContain('312 selected')
    expect(bar!.textContent).not.toContain('loaded')

    // At the foot of the window while the list goes on under it.
    const box = bar!.getBoundingClientRect()
    expect(box.bottom).toBeLessThanOrEqual(window.innerHeight)
    expect(box.bottom).toBeGreaterThan(window.innerHeight - 40)
    // A surface of its own, never as wide as the card under it (Misaka
    // 17/19): inside the page's column on a desktop, 8px from a phone's
    // edges. The kit teleports it to the body.
    const column = document.querySelector<HTMLElement>('.ik-page')!.getBoundingClientRect()
    if (width < 768) {
      expect(Math.round(box.left)).toBe(8)
      expect(Math.round(window.innerWidth - box.right)).toBe(8)
    } else {
      expect(box.left).toBeGreaterThan(column.left)
      expect(box.right).toBeLessThan(column.right)
    }
    expect(document.documentElement.scrollWidth).toBeLessThanOrEqual(window.innerWidth)
    // Every control inside the bar, none cut (the Status menu's rows are shut).
    const controls = [...bar!.querySelectorAll<HTMLElement>('button')].filter((one) =>
      one.checkVisibility(),
    )
    // The count's two (all, Done) and the eight actions, Edit among them.
    expect(controls.length).toBe(10)
    expect(controls.map((one) => one.textContent?.trim())).toContain('Edit')
    for (const control of controls) {
      const inner = control.getBoundingClientRect()
      expect(inner.left, control.textContent ?? '').toBeGreaterThanOrEqual(box.left)
      expect(inner.right, control.textContent ?? '').toBeLessThanOrEqual(box.right)
      expect(control.scrollWidth, control.textContent ?? '').toBeLessThanOrEqual(
        control.clientWidth + 1,
      )
      // Its words whole, not cut to "Add t…".
      const label = control.querySelector<HTMLElement>('.ik-button__label')
      if (label) {
        expect(label.scrollWidth, label.textContent ?? '').toBeLessThanOrEqual(
          label.clientWidth + 1,
        )
      }
    }
    // The six actions on one line, a phone's too (the kit's bar: icon over word).
    const top = (label: string) => Math.round(button(label, bar!)!.getBoundingClientRect().top)
    const line = ['Add to list', 'Add class', 'Move', 'Status', 'Export', 'Delete'].map(top)
    expect(new Set(line).size).toBe(1)
    // On a desktop the bar is one row (ui-kit 1.71.0, variant B): Select all,
    // the actions and ✕ (named Done) share the line.
    if (width >= 768) {
      const middle = (one: HTMLElement) => {
        const r = one.getBoundingClientRect()
        return Math.round(r.top + r.height / 2)
      }
      expect(new Set(controls.map(middle)).size).toBe(1)
      expect(bar!.getBoundingClientRect().height).toBeLessThan(50)
    }
    // Delete is red before it is touched, the others are not (the kit's tone="danger").
    const colour = (label: string) => getComputedStyle(button(label, bar!)!).color
    expect(colour('Delete')).not.toBe(colour('Move'))
    const done = bar!.querySelector<HTMLButtonElement>('button[aria-label="Done"]')
    expect(done?.textContent?.trim()).toBe('')
    // The floating Add thing makes room for it.
    expect(document.querySelector('.ik-page-action--floating')).toBeNull()
  })
}

it('on a phone a long press on a row picks it and enters selection', async () => {
  await page.viewport(390, 844)
  await openThings()
  const row = document.querySelector<HTMLElement>('.t-tree__row--match')!
  row.dispatchEvent(new PointerEvent('pointerdown', { bubbles: true, pointerType: 'touch' }))
  await new Promise((resolve) => setTimeout(resolve, 650))
  row.dispatchEvent(new PointerEvent('pointerup', { bubbles: true, pointerType: 'touch' }))
  // The click the finger's lift makes does not undo the pick.
  row.click()
  await settle()
  expect(row.getAttribute('aria-selected')).toBe('true')
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
})

for (const [width, height] of [
  [1280, 800],
  [390, 844],
]) {
  it(`at ${width}px Select is an icon at the end of the list's head; selecting, it is Done in the same place and nothing in the head or the toolbar moves`, async () => {
    await page.viewport(width, height)
    await openThings()
    const head = document.querySelector<HTMLElement>('.t-results__head')!
    const toolbar = document.querySelector<HTMLElement>('.ik-filter-toolbar')!
    // What the head and the toolbar show (a phone's filter sheet, shut, keeps its buttons in it).
    const places = () =>
      [
        ...head.querySelectorAll<HTMLElement>('button, a'),
        ...toolbar.querySelectorAll<HTMLElement>('button, input'),
      ]
        .map((one) => one.getBoundingClientRect())
        .filter((r) => r.width > 0)
        .map((r) => [Math.round(r.left), Math.round(r.top), Math.round(r.width)])
    expect(toolbar.querySelector('.t-select-toggle')).toBeNull()
    const toggle = head.querySelector<HTMLButtonElement>('.t-select-toggle')!
    expect(toggle).toBeTruthy()
    expect([...head.querySelectorAll('button')].at(-1)).toBe(toggle)
    // An icon, not a word, named by what it does; its tooltip says the keys.
    const named = () => [
      toggle.getAttribute('aria-label'),
      toggle.title,
      toggle.textContent?.trim(),
    ]
    expect(named()).toEqual(['Select', 'Select things (or shift-click one)', ''])
    expect(toggle.querySelector('svg')).toBeTruthy()
    const before = places()
    toggle.click()
    await settle()
    expect(named()).toEqual(['Done', 'Done selecting (Esc)', ''])
    expect(toggle.getAttribute('aria-pressed')).toBe('true')
    expect(document.querySelector('.ik-selection-bar')).not.toBeNull()
    expect(places()).toEqual(before)
    toggle.click()
    await settle()
    expect(named()).toEqual(['Select', 'Select things (or shift-click one)', ''])
    expect(document.querySelector('.ik-selection-bar')).toBeNull()
    expect(places()).toEqual(before)
  })
}
