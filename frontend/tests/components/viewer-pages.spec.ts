// A viewer of the workspace is offered nothing that writes: the server would
// refuse it, so the pages do not draw it. Things, Places, Classes and the
// Dashboard show no Add thing, Add place or New class to a viewer, and do to
// an owner or an editor. (Lists and the Thing page have their own specs.)
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import type { Component } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const api = vi.hoisted(() => ({
  lists: vi.fn(),
  listThings: vi.fn(),
  placeTree: vi.fn(),
  places: vi.fn(),
  tags: vi.fn(),
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  dashboard: vi.fn(),
  dashboards: vi.fn(),
  dashboardCards: vi.fn(),
  settings: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassesView from '../../src/views/classes/ClassesView.vue'
import DashboardView from '../../src/views/dashboard/DashboardView.vue'
import PlacesView from '../../src/views/places/PlacesView.vue'
import ThingsView from '../../src/views/things/ThingsView.vue'
import { asRole, type Role } from './workspace-role'
import { workspaceStore } from '../../src/api/client'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  api.listThings.mockResolvedValue(empty)
  api.placeTree.mockResolvedValue({ items: [] })
  api.places.mockResolvedValue({ items: [] })
  api.lists.mockResolvedValue({ items: [] })
  api.tags.mockResolvedValue([])
  api.builtinClasses.mockResolvedValue({ items: [] })
  api.classes.mockResolvedValue({ items: [] })
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: 'status:owned -is:place',
  })
  api.dashboard.mockResolvedValue({
    things: 0,
    status_counts: { owned: 0, wanted: 0, gone: 0 },
    places: 0,
    top_level_places: 0,
    added_last_7_days: 0,
    recently_added: [],
    needs_attention_count: 0,
    needs_attention: [],
    classes: [],
    paid_by_currency: [],
    maintenance_due: [],
    maintenance_due_count: 0,
    maintenance_overdue_count: 0,
    warranties_ending: [],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function open(page: Component, path: string, role: Role) {
  asRole(role)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path, component: page },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

/** The names of what a user could press or follow to make something. */
const offered = () =>
  [...document.body.querySelectorAll<HTMLElement>('button, a[href]')]
    // A closed dialog's own buttons are not on the page.
    .filter((node) => !node.closest('dialog:not([open])'))
    .map((node) => (node.getAttribute('aria-label') ?? node.textContent ?? '').trim())
    .filter((name) => /^(Add thing|Add place|New class)$/.test(name))

describe.each([
  ['Things', ThingsView, '/things', 'Add thing'],
  ['Places', PlacesView, '/places', 'Add place'],
  ['Classes', ClassesView, '/classes', 'New class'],
  ['the Dashboard', DashboardView, '/', 'Add thing'],
] as const)('%s', (_name, page, path, create) => {
  it(`offers ${create} to an editor`, async () => {
    await open(page, path, 'editor')
    expect(offered()).toContain(create)
  })

  it('offers a viewer nothing to make', async () => {
    await open(page, path, 'viewer')
    expect(offered()).toEqual([])
  })
})
