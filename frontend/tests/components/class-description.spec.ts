// A class's description is multi-line (thinginator #57): the class editor
// shows it in a growing text area, so a line break can be typed and seen, and
// saving sends it with its line breaks.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const SERVER = '019f0000-0000-7000-8000-0000000000d1'
const server = {
  id: SERVER,
  name: 'Server',
  description: 'Rack or tower machines\nin the server room',
  fields: [],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  classes: vi.fn(),
  getClass: vi.fn(),
  listThings: vi.fn(),
  updateClass: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  api.classes.mockResolvedValue({ items: [server] })
  api.getClass.mockResolvedValue({ ...server })
  api.listThings.mockResolvedValue({ items: [], next_cursor: null, has_more: false, total: 0 })
  api.updateClass.mockImplementation(async (_id: string, payload: Record<string, unknown>) => ({
    ...server,
    ...payload,
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${SERVER}`)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
}

function descriptionField(): HTMLTextAreaElement {
  const field = document.querySelector<HTMLTextAreaElement>(
    'textarea[placeholder="What things of this class are"]',
  )
  expect(field, 'the description is a multi-line text area').not.toBeNull()
  return field as HTMLTextAreaElement
}

it('shows a saved description with its line breaks', async () => {
  await open()
  expect(descriptionField().value).toBe('Rack or tower machines\nin the server room')
})

it('saves a typed line break in the description', async () => {
  await open()
  const field = descriptionField()
  field.value = 'Rack or tower machines\nin the server room\n\nPSU: redundant'
  field.dispatchEvent(new Event('input'))
  await flushPromises()
  const save = [...document.querySelectorAll('button')].find(
    (button) => button.textContent?.trim() === 'Save changes',
  )
  save?.click()
  await flushPromises()
  expect(api.updateClass).toHaveBeenCalledOnce()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({
    description: 'Rack or tower machines\nin the server room\n\nPSU: redundant',
  })
})
