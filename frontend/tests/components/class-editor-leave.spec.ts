// The class editor asks before its unsaved changes are left behind (audit
// C5): leaving the page, opening another class's editor in the same page, and
// a reload or a closed tab; not when nothing was changed.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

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

const api = vi.hoisted(() => ({
  classes: vi.fn(),
  getClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], total: 0, limit: 12, offset: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open(path: string) {
  api.classes.mockResolvedValue({ items: [lens, tripod] })
  api.getClass.mockImplementation(async (id: string) => (id === tripod.id ? tripod : lens))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { render: () => h('p', 'elsewhere') } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    {
      render: () => h(NMessageProvider, null, () => h(NDialogProvider, null, () => h(RouterView))),
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

async function rename(value: string) {
  const field = [...document.querySelectorAll('.inator-form-field')].find((node) =>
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

async function answer(label: string) {
  // The newest question: an answered one may still be leaving.
  const button = [...document.querySelectorAll('.inator-confirm-dialog button')].findLast(
    (node) => node.textContent?.trim() === label,
  ) as HTMLButtonElement | undefined
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await flushPromises()
}

const question = () =>
  document.querySelector('.inator-confirm-dialog__title')?.textContent?.trim() ?? null

function unloadCancelled() {
  const event = new Event('beforeunload', { cancelable: true })
  window.dispatchEvent(event)
  return event.defaultPrevented
}

describe('unsaved changes in the class editor', () => {
  it('leaves without a question when nothing was changed', async () => {
    const router = await open('/classes/c-lens')
    await go(router, '/things')
    expect(question()).toBeNull()
    expect(router.currentRoute.value.path).toBe('/things')
  })

  it('asks before opening another class in the same page; Keep editing stays, Leave goes', async () => {
    const router = await open('/classes/c-lens')
    await rename('Lens, prime')
    await go(router, '/classes/c-tripod')
    expect(question()).toBe('Leave without saving?')
    await answer('Keep editing')
    expect(router.currentRoute.value.path).toBe('/classes/c-lens')

    await go(router, '/classes/c-tripod')
    await answer('Leave')
    expect(router.currentRoute.value.path).toBe('/classes/c-tripod')
  })

  it('asks the browser before a reload or a closed tab only while there are changes', async () => {
    await open('/classes/c-lens')
    expect(unloadCancelled()).toBe(false)
    await rename('Lens, prime')
    expect(unloadCancelled()).toBe(true)
  })
})
