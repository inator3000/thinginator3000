// The Things page's keys from anywhere on it (the kit's `useListKeys` with
// `page`), on the cards, the table and the tree alike: the first arrow only
// puts the focus on a Thing, the one worked on last if it is in view (Back
// from its page comes back to it), else the first in view, with no scroll;
// the next moves. ↓ from the search goes into the list, ↑ from the first
// Thing and Esc come back; typing in it is its own. "/" is the shell's (its
// global search), never the page's search.
// Space picks (entering selection), Shift with an arrow picks the run.
// Measured in Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { page, userEvent } from 'vitest/browser'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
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

const idOf = (index: number) => `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`
const thing = (index: number) => ({
  id: idOf(index),
  parent_id: null,
  name: `Server ${index}`,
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

beforeEach(() => {
  localStorage.clear()
  sessionStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.listThings.mockResolvedValue({
    items: Array.from({ length: 40 }, (_, n) => thing(n + 1)),
    next_cursor: null,
    has_more: false,
    total: 40,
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
  window.scrollTo(0, 0)
})

async function settle() {
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 300))
  await flushPromises()
  await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)))
}

// The page under a RouterView, so a Thing's page takes its place and Back brings it again.
async function openThings(view: string) {
  localStorage.setItem('thinginator.view', view)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things', component: ThingsView },
      {
        path: '/things/:id',
        component: { render: () => h('h1', { id: 'thing-page' }, 'A Thing') },
      },
    ],
  })
  await router.push('/things')
  await router.isReady()
  const host = document.createElement('div')
  document.body.append(host)
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: host, global: { plugins: [createPinia(), router] } },
  )
  await settle()
  return router
}

const key = async (name: string) => {
  await userEvent.keyboard(name.length === 1 && name !== ' ' ? name : `{${name}}`)
  await settle()
}
const tiles = () => [...document.querySelectorAll<HTMLElement>('.t-tiles .t-tile')]
const names = () => [...document.querySelectorAll<HTMLElement>('.t-table__name')]
const rows = () => [...document.querySelectorAll<HTMLElement>('[role="tree"] [role="treeitem"]')]
const search = () => document.querySelector<HTMLInputElement>('.t-query input')
const focusedKey = () =>
  (document.activeElement as HTMLElement | null)?.closest<HTMLElement>('[data-key]')?.dataset.key ??
  null
// The box a row scrolls in: the table's own while it holds its header, else the page.
const scrollerOf = (one: HTMLElement) => {
  for (let at = one.parentElement; at && at !== document.body; at = at.parentElement)
    if (/(auto|scroll)/.test(getComputedStyle(at).overflowY) && at.scrollHeight > at.clientHeight)
      return at
  return null
}
// What the eye sees of that box: the window, cut by the box, below a held table header.
const viewOf = (one: HTMLElement) => {
  let top = 0
  let bottom = window.innerHeight
  const box = scrollerOf(one)?.getBoundingClientRect()
  if (box) {
    top = Math.max(top, box.top)
    bottom = Math.min(bottom, box.bottom)
  }
  const head = one.closest('table')?.querySelector('thead')?.getBoundingClientRect()
  if (head) top = Math.max(top, head.bottom)
  return { top, bottom }
}
// The first of these whose top is in view, as the eye finds it.
const firstInView = (all: HTMLElement[]) =>
  all.find((one) => {
    const { top, bottom } = viewOf(one)
    const box = one.getBoundingClientRect()
    return box.top >= top && box.bottom <= bottom
  })
// Scroll so the row sits just below the top of what is seen.
const scrollToRow = (one: HTMLElement) => {
  const box = scrollerOf(one)
  const by = one.getBoundingClientRect().top - viewOf(one).top - 4
  if (box) box.scrollTop += by
  else window.scrollBy(0, by)
}
const blur = () => (document.activeElement as HTMLElement | null)?.blur()

it('cards: the first arrow puts the focus on the first tile in view, not the first, with no scroll; the next moves', async () => {
  await page.viewport(1280, 600)
  await openThings('cards')
  const columns = tiles().filter(
    (one) => one.getBoundingClientRect().top === tiles()[0].getBoundingClientRect().top,
  ).length
  scrollToRow(tiles()[columns * 2] as HTMLElement)
  await settle()
  const y = window.scrollY
  expect(y).toBeGreaterThan(0)
  blur()
  const first = firstInView(tiles()) as HTMLElement
  expect(first).not.toBe(tiles()[0])
  await key('ArrowDown')
  expect(focusedKey()).toBe(first.dataset.key)
  expect(window.scrollY).toBe(y)
  await key('ArrowDown')
  expect(focusedKey()).toBe(tiles()[tiles().indexOf(first) + columns]?.dataset.key)
})

it('the search: "/" leaves it to the shell, its keys are its own, ↓ goes into the cards, ↑ from the first and Esc come back', async () => {
  await page.viewport(1280, 800)
  await openThings('cards')
  blur()
  await key('/')
  expect(document.activeElement).not.toBe(search())
  expect(search()?.value).toBe('')
  await userEvent.click(search() as HTMLInputElement)
  await settle()
  expect(document.activeElement).toBe(search())
  await userEvent.keyboard('abc')
  await key('ArrowLeft')
  await key('Home')
  expect(document.activeElement).toBe(search())
  await userEvent.keyboard('{Control>}a{/Control}{Backspace}')
  await settle()
  await key('ArrowDown')
  expect(focusedKey()).toBe(idOf(1))
  await key('ArrowRight')
  expect(focusedKey()).toBe(idOf(2))
  await key('ArrowUp')
  expect(document.activeElement).toBe(search())
  await key('ArrowDown')
  await key('ArrowRight')
  await key('Escape')
  expect(document.activeElement).toBe(search())
})

it('table: the first arrow puts the focus on the first row in view, ↑/↓ from there', async () => {
  await page.viewport(1280, 600)
  await openThings('table')
  scrollToRow(names()[10] as HTMLElement)
  await settle()
  blur()
  const first = firstInView(names()) as HTMLElement
  expect(first).not.toBe(names()[0])
  await key('ArrowUp')
  expect(document.activeElement).toBe(first)
  await key('ArrowDown')
  expect(document.activeElement).toBe(names()[names().indexOf(first) + 1])
})

it('table: an ↑ or Page Up that scrolls leaves the focused row below the held header, not under it', async () => {
  await page.viewport(1280, 600)
  await openThings('table')
  scrollToRow(names()[10] as HTMLElement)
  await settle()
  blur()
  // The header cells hold (sticky), not the thead box.
  const headBottom = () =>
    document.querySelector<HTMLElement>('thead th')!.getBoundingClientRect().bottom
  const rowTop = () =>
    (document.activeElement as HTMLElement).closest('tr')!.getBoundingClientRect().top
  await key('ArrowUp')
  const first = document.activeElement as HTMLElement
  expect(names().indexOf(first)).toBeGreaterThan(0)
  await key('ArrowUp')
  expect(document.activeElement).toBe(names()[names().indexOf(first) - 1])
  expect(rowTop()).toBeGreaterThanOrEqual(headBottom() - 0.5)
  scrollToRow(names()[20] as HTMLElement)
  await settle()
  ;(names()[20] as HTMLElement).focus({ preventScroll: true })
  await key('PageUp')
  expect(names().indexOf(document.activeElement as HTMLElement)).toBeLessThan(20)
  expect(rowTop()).toBeGreaterThanOrEqual(headBottom() - 0.5)
})

it('tree: the first arrow puts the focus on a row, ↓ and ↑ walk the rows', async () => {
  await page.viewport(1280, 800)
  await openThings('tree')
  expect(rows().length).toBeGreaterThan(3)
  blur()
  await key('ArrowDown')
  expect(document.activeElement).toBe(rows()[0])
  await key('ArrowDown')
  expect(document.activeElement).toBe(rows()[1])
  await key('ArrowUp')
  await key('ArrowUp')
  expect(document.activeElement).toBe(search())
})

it('Space picks a tile and enters selection; Shift with an arrow picks the run', async () => {
  await page.viewport(1280, 800)
  await openThings('cards')
  blur()
  await key('ArrowDown')
  await key(' ')
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
  await userEvent.keyboard('{Shift>}{ArrowRight}{ArrowRight}{/Shift}')
  await settle()
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('3 selected')
  expect(focusedKey()).toBe(idOf(3))
  expect(window.scrollY).toBe(0)
})

it('table: Space picks a row and enters selection; Shift with an arrow picks the run', async () => {
  await page.viewport(1280, 800)
  await openThings('table')
  blur()
  await key('ArrowDown')
  expect(document.activeElement).toBe(names()[0])
  await key(' ')
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
  await userEvent.keyboard('{Shift>}{ArrowDown}{ArrowDown}{/Shift}')
  await settle()
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('3 selected')
})

it('tree: Space picks a row and enters selection; Shift with an arrow picks the run', async () => {
  await page.viewport(1280, 800)
  await openThings('tree')
  blur()
  await key('ArrowDown')
  expect(document.activeElement).toBe(rows()[0])
  await key(' ')
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('1 selected')
  await userEvent.keyboard('{Shift>}{ArrowDown}{ArrowDown}{/Shift}')
  await settle()
  expect(document.querySelector('.ik-selection-bar')?.textContent).toContain('3 selected')
})

it('back from a Thing opened with Enter, the first arrow comes back to it', async () => {
  await page.viewport(1280, 800)
  const router = await openThings('cards')
  blur()
  await key('ArrowDown')
  await key('ArrowRight')
  await key('ArrowRight')
  expect(focusedKey()).toBe(idOf(3))
  await key('Enter')
  expect(router.currentRoute.value.path).toBe(`/things/${idOf(3)}`)
  expect(document.querySelector('#thing-page')).not.toBeNull()
  router.back()
  await settle()
  await settle()
  expect(tiles().length).toBe(40)
  blur()
  await key('ArrowDown')
  expect(focusedKey()).toBe(idOf(3))
})

it("a tile picked with a click shows no ring; the keyboard's next move does", async () => {
  await page.viewport(1280, 800)
  await openThings('cards')
  const select = [...document.querySelectorAll<HTMLButtonElement>('button')].find(
    (one) => one.getAttribute('aria-label') === 'Select',
  )
  select?.click()
  await settle()
  await userEvent.click(tiles()[1] as HTMLElement)
  await settle()
  // A tile's ring is its border in the brand colour, drawn for `:focus-visible` only.
  expect(document.activeElement).toBe(tiles()[1])
  expect(tiles()[1]?.matches(':focus-visible')).toBe(false)
  await key('ArrowRight')
  expect(document.activeElement).toBe(tiles()[2])
  expect(tiles()[2]?.matches(':focus-visible')).toBe(true)
})
