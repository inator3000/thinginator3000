// The class editor asks before its unsaved changes are left behind (audit
// C5): leaving the page, opening another class's editor in the same page, and
// a reload or a closed tab; not when nothing was changed. The built-in class
// page asks the same question.
import { flushPromises, mount } from '@vue/test-utils'
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'
import { answerLeave, stopAnswering } from './leave-question'

function cls(id: string, name: string) {
  return {
    id,
    name,
    description: null,
    things_count: 0,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    fields: [],
  }
}
const lens = cls('c-lens', 'Lens')
const tripod = cls('c-tripod', 'Tripod')

const details = {
  key: 'details',
  name: 'Details',
  things_count: 0,
  fields: [
    { key: 'manufacturer', name: 'Manufacturer', type: 'text', hideable: true, hidden: false },
  ],
  custom_fields: [],
}

const api = vi.hoisted(() => ({
  builtinClasses: vi.fn(),
  classes: vi.fn(),
  getClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], total: 0, limit: 12, offset: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import BuiltinClassView from '../../src/views/classes/BuiltinClassView.vue'
import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  stopAnswering()
  vi.unstubAllGlobals()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(path: string) {
  api.classes.mockResolvedValue({ items: [lens, tripod] })
  api.getClass.mockImplementation(async (id: string) => (id === tripod.id ? tripod : lens))
  api.builtinClasses.mockResolvedValue({ items: [details] })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/built-in/:block', component: BuiltinClassView },
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { render: () => h('p', 'elsewhere') } },
    ],
  })
  await router.push(path)
  // As the app's frame mounts a page: AppScaffold's ConfirmHost beside it, no naive provider.
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost)] },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

async function rename(value: string) {
  const field = [...document.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith('Name'),
  )
  const input = field?.querySelector('input')
  if (!input) throw new Error('no Name field')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function go(router: ReturnType<typeof createRouter>, path: string) {
  void router.push(path)
  await flushPromises()
}

function unloadCancelled() {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

describe('unsaved changes in the class editor', () => {
  it('leaves without a question when nothing was changed', async () => {
    const router = await open('/classes/c-lens')
    const asked = answerLeave(false)
    await go(router, '/things')
    expect(asked()).toEqual([])
    expect(router.currentRoute.value.path).toBe('/things')
  })

  it('asks before opening another class in the same page; Keep editing stays, Leave goes', async () => {
    const router = await open('/classes/c-lens')
    await rename('Lens, prime')
    const keep = answerLeave(false)
    await go(router, '/classes/c-tripod')
    expect(keep()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.path).toBe('/classes/c-lens')
    expect([...document.querySelectorAll('input')].map((input) => input.value)).toContain(
      'Lens, prime',
    )

    const leave = answerLeave(true)
    await go(router, '/classes/c-tripod')
    expect(leave()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.path).toBe('/classes/c-tripod')
  })

  it('asks before a nav link leaves the page', async () => {
    const router = await open('/classes/c-lens')
    await rename('Lens, prime')
    const keep = answerLeave(false)
    await go(router, '/things')
    expect(keep()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.path).toBe('/classes/c-lens')
  })

  it('asks the browser before a reload or a closed tab only while there are changes', async () => {
    await open('/classes/c-lens')
    expect(unloadCancelled()).toBe(false)
    await rename('Lens, prime')
    expect(unloadCancelled()).toBe(true)
  })

  it('the built-in class page asks too, with the same question', async () => {
    const router = await open('/classes/built-in/details')
    const toggle = document.querySelector<HTMLElement>('.ik-toggle-field [role="switch"]')
    if (!toggle) throw new Error('no Manufacturer switch')
    toggle.click()
    await flushPromises()

    const keep = answerLeave(false)
    await go(router, '/things')
    expect(keep()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.path).toBe('/classes/built-in/details')

    const leave = answerLeave(true)
    await go(router, '/things')
    expect(leave()).toEqual(['Leave without saving?'])
    expect(router.currentRoute.value.path).toBe('/things')
  })
})
