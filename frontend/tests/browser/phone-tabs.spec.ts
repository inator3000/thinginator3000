// On a phone the app's sections are a tab bar at the foot: Dashboard, Things,
// Lists and Maintenance are tabs, and More holds Classes with the account,
// Settings and Sign out; Things' selection bar stands over the tabs, not on
// them. More's profile lists the one workspace over Manage workspaces, and a
// pull down in the Settings sheet (drawn inside the pane) does not pull the
// page under it to refresh. On a desktop the sidebar still lists all five.
// In Chromium, with the kit's stylesheet; the API is answered here.
import '@inator3000/ui-kit/style/core.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { page } from 'vitest/browser'
import { h } from 'vue'
import { installModalRoutes, modalRoute } from '@inator3000/ui-kit/v2'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const mocks = vi.hoisted(() => {
  const fetcher = vi.fn()
  globalThis.fetch = (...args) => fetcher(...args)
  return { fetcher }
})

import App from '../../src/App.vue'
import { setTokensFromResponse, type User } from '../../src/api/client'
import type { ThingListItem } from '../../src/api/contracts'
import ThingsSelectionBar from '../../src/components/ThingsSelectionBar.vue'
import { useAuthStore } from '../../src/stores/auth'

const home = {
  id: '019f71aa-0000-7000-8000-0000000000a1',
  name: 'Home',
  kind: 'personal',
  role: 'owner',
}

let wrapper: ReturnType<typeof mount> | null = null

afterEach(() => {
  wrapper?.unmount()
  wrapper = null
  sessionStorage.clear()
  document.body.innerHTML = ''
})

async function openAt(path: string, selecting = false): Promise<Router> {
  mocks.fetcher.mockImplementation(async () => new Response(null, { status: 404 }))
  setActivePinia(createPinia())
  useAuthStore().applyUser({
    id: '019f71aa-0000-7000-8000-000000000001',
    username: 'jordan',
    email: 'jordan@example.test',
    avatar_url: null,
    locale: 'en',
    is_admin: false,
    workspaces: [home],
    default_workspace_id: home.id,
  } as unknown as User)
  setTokensFromResponse({ access_token: 'this-tab-access-token' })
  // Selecting: Things' selection bar up, one thing picked.
  const picked = [{ id: 't1', name: 'Drill' } as unknown as ThingListItem]
  const pageView = {
    render: () => [
      h('p', { id: 'the-page' }, 'a page'),
      selecting
        ? h(ThingsSelectionBar, {
            picked,
            allPicked: false,
            count: picked.length,
            allCount: picked.length,
            scope: { kind: 'ids', ids: picked.map((one) => one.id) },
            search: null,
            columns: [],
          })
        : null,
    ],
  }
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      ...['/', '/things', '/lists', '/maintenance', '/classes'].map((one) => ({
        path: one,
        component: pageView,
      })),
      // As router.ts has it: Settings a dialog over the page.
      modalRoute('/settings/:rest(.*)*', { fallback: '/' }),
    ],
  })
  installModalRoutes(router)
  await router.push(path)
  wrapper = mount(App, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 100))
  return router
}

const shown = (element: Element | null): element is HTMLElement => {
  if (!(element instanceof HTMLElement)) return false
  const box = element.getBoundingClientRect()
  return box.width > 0 && box.height > 0 && getComputedStyle(element).visibility !== 'hidden'
}
const words = (element: Element) => element.textContent?.replace(/\s+/g, ' ').trim()

// The bar at the screen's foot (a strip there, not a sidebar that runs
// down to it): the tabs and More as a thumb finds them.
function bar() {
  const nav = [...document.querySelectorAll('nav')].find(
    (one) => shown(one) && one.getBoundingClientRect().top > innerHeight - 150,
  )
  if (!nav) return null
  return {
    tabs: [...nav.querySelectorAll('a')].filter(shown).map(words),
    more: [...nav.querySelectorAll('button[aria-haspopup="dialog"]')].filter(shown).map(words),
    inScreen:
      nav.getBoundingClientRect().right <= innerWidth && nav.getBoundingClientRect().left >= 0,
  }
}

describe('on a phone (390px)', () => {
  it('shows Dashboard, Things, Lists and Maintenance as tabs and More; Classes is in More', async () => {
    await page.viewport(390, 844)
    const router = await openAt('/things')
    const tabs = bar()
    expect(tabs?.tabs).toEqual(['Dashboard', 'Things', 'Lists', 'Maintenance'])
    expect(tabs?.more).toEqual(['More'])
    expect(tabs?.inScreen).toBe(true)
    expect(document.querySelector('button[aria-label="Open menu"]')).toBeNull()

    const more = document.querySelector<HTMLButtonElement>('nav button[aria-haspopup="dialog"]')
    more?.click()
    await new Promise((resolve) => setTimeout(resolve, 400))
    const sheet = document.querySelector<HTMLDialogElement>('dialog[open]')
    expect(sheet).not.toBeNull()
    const rows = [...(sheet?.querySelectorAll<HTMLElement>('a, button') ?? [])].filter(shown)
    const classes = rows.find((one) => words(one) === 'Classes')
    expect(classes).toBeDefined()
    expect(rows.some((one) => words(one) === 'Settings')).toBe(true)
    expect(rows.some((one) => words(one) === 'Sign out')).toBe(true)

    classes?.click()
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 400))
    expect(router.currentRoute.value.path).toBe('/classes')
  })

  it('keeps every tab in reach while Things has a selection bar up', async () => {
    await page.viewport(390, 844)
    await openAt('/things', true)
    const selection = document.querySelector('.ik-selection-bar')?.getBoundingClientRect()
    const nav = [...document.querySelectorAll('nav')].find(
      (one) => shown(one) && one.getBoundingClientRect().top > innerHeight - 150,
    )
    expect(selection).toBeDefined()
    expect(nav).toBeDefined()
    expect(selection?.bottom).toBeLessThanOrEqual(nav?.getBoundingClientRect().top ?? 0)
    const reachable = [...(nav?.querySelectorAll<HTMLElement>('a, button') ?? [])].map((tab) => {
      const box = tab.getBoundingClientRect()
      return tab.contains(
        document.elementFromPoint(box.left + box.width / 2, box.top + box.height / 2),
      )
    })
    expect(reachable).toEqual([true, true, true, true, true])
  })
})

// A finger down at (x, from) and moved to `to` as touch events at the
// target there, as the pull to refresh listens for them (on the document).
// Read `during` before it lifts: a pull let go past the line reloads.
async function pull(x: number, from: number, to: number, during: () => number) {
  const target = document.elementFromPoint(x, from) ?? document.body
  const touch = (y: number) =>
    new Touch({ identifier: 1, target, clientX: x, clientY: y, pageX: x, pageY: y })
  const send = (type: string, y: number | null) =>
    target.dispatchEvent(
      new TouchEvent(type, {
        bubbles: true,
        cancelable: true,
        touches: y === null ? [] : [touch(y)],
        changedTouches: [touch(y ?? to)],
      }),
    )
  send('touchstart', from)
  for (let step = 1; step <= 10; step++) {
    send('touchmove', from + ((to - from) * step) / 10)
    await new Promise((resolve) => requestAnimationFrame(resolve))
  }
  const seen = during()
  send('touchcancel', null)
  return seen
}

const pagePulled = () => {
  const content = document.querySelector('.ik-pull-refresh__content')
  return content ? new DOMMatrix(getComputedStyle(content).transform).m42 : Number.NaN
}

describe('on a phone, More and Settings (390px)', () => {
  it('lists the one workspace, checked, over Manage workspaces in More', async () => {
    await page.viewport(390, 844)
    await openAt('/things')
    document.querySelector<HTMLButtonElement>('nav button[aria-haspopup="dialog"]')?.click()
    await new Promise((resolve) => setTimeout(resolve, 400))
    const sheet = document.querySelector<HTMLDialogElement>('dialog[open]')
    sheet?.querySelector<HTMLButtonElement>('button[aria-expanded]')?.click()
    await new Promise((resolve) => setTimeout(resolve, 400))
    const rows = [...(sheet?.querySelectorAll<HTMLElement>('button') ?? [])].filter(shown)
    // A workspace's row: its initial's badge, then its name.
    const home = rows.findIndex(
      (one) => one.getAttribute('role') === 'radio' && words(one)?.endsWith('Home'),
    )
    const manage = rows.findIndex((one) => words(one) === 'Manage workspaces')
    expect(home).toBeGreaterThanOrEqual(0)
    expect(rows[home]?.getAttribute('aria-checked')).toBe('true')
    expect(manage).toBeGreaterThan(home)
  })

  it('does not pull the page to refresh from a pull in the Settings sheet', async () => {
    await page.viewport(390, 844)
    const router = await openAt('/things')
    // The page itself pulls (let go short of a reload).
    expect(await pull(195, 300, 360, pagePulled)).toBeGreaterThan(30)
    await new Promise((resolve) => setTimeout(resolve, 300))
    await router.push('/settings')
    await flushPromises()
    await new Promise((resolve) => setTimeout(resolve, 500))
    expect(document.querySelector('dialog.ik-settings-dialog[open]')).not.toBeNull()
    expect(await pull(195, 300, 600, pagePulled)).toBe(0)
  })
})

describe('on a desktop', () => {
  it('keeps the sidebar with all five sections and no tab bar', async () => {
    await page.viewport(1280, 800)
    await openAt('/')
    expect(bar()).toBeNull()
    const sidebar = [...document.querySelectorAll('nav a')].filter(shown).map(words)
    expect(sidebar).toEqual(
      expect.arrayContaining(['Dashboard', 'Things', 'Lists', 'Maintenance', 'Classes']),
    )
  })
})
