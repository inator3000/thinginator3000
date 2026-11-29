// A class's name template in the class editor (docs/name-templates.md): typed
// with suggestions after a `{`, a token naming no field of the class said at
// once (and Save refused), a renamed field followed, and an example of the
// name it gives, from a thing of the class or from sample values.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const SERVER = '019f0000-0000-7000-8000-0000000000d1'
const field = (id: string, name: string, type: string, unit: string | null = null) => ({
  id,
  name,
  type,
  unit,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: null,
  follows: null,
  values_count: 0,
  slotted_count: 0,
})
const server = {
  id: SERVER,
  name: 'HDD',
  description: null,
  name_template: '{class} {maker} {Capacity}',
  name_template_unknown: [],
  fields: [field('f-size', 'Capacity', 'number', 'TB'), field('f-speed', 'Speed', 'text')],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  classes: vi.fn(),
  getClass: vi.fn(),
  getThing: vi.fn(),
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

function templateInput(): HTMLInputElement {
  return document.querySelector<HTMLInputElement>('[data-testid="name-template"] input')!
}
const preview = () => document.querySelector('[data-testid="template-preview"]')?.textContent
const options = () =>
  [...document.querySelectorAll('[data-testid="name-template"] [role="option"]')].map((node) =>
    node.textContent?.trim(),
  )
const saveButton = () =>
  [...document.querySelectorAll('button')].find((b) => b.textContent?.trim() === 'Save changes')

async function typeTemplate(value: string, caret = value.length) {
  const input = templateInput()
  input.focus()
  input.value = value
  input.setSelectionRange(caret, caret)
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

it('shows the saved template and names a thing of the class with it', async () => {
  api.listThings.mockResolvedValue({
    items: [
      { id: 't1', name: 'Backup disk', missing_required: [], tags: [], classes: [], path: [] },
    ],
    next_cursor: null,
    has_more: false,
    total: 1,
  })
  api.getThing.mockResolvedValue({
    id: 't1',
    name: 'Backup disk',
    manufacturer: 'Seagate',
    model: null,
    serial_number: null,
    applied_classes: [{ id: SERVER, fields: [{ id: 'f-size', value: '8' }] }],
  })
  await open()
  expect(templateInput().value).toBe('{class} {maker} {Capacity}')
  expect(preview()).toBe('HDD Seagate 8 TB')
  await typeTemplate('{Capacity} {class}')
  expect(preview()).toBe('8 TB HDD')
})

it('suggests the tokens after a {, and puts the picked one in', async () => {
  await open()
  await typeTemplate('{class} {')
  expect(options()).toEqual(['{class}', '{maker}', '{model}', '{serial}', '{Capacity}', '{Speed}'])
  await typeTemplate('{class} {sp')
  expect(options()).toEqual(['{Speed}'])
  templateInput().dispatchEvent(new KeyboardEvent('keydown', { key: 'Enter', bubbles: true }))
  await flushPromises()
  expect(templateInput().value).toBe('{class} {Speed}')
  expect(options()).toEqual([])
})

it('says at once which tokens name no field, and does not save them', async () => {
  await open()
  await typeTemplate('{class} {Rpm}')
  const field = templateInput().closest('.ik-field')
  expect(field?.textContent).toContain('{Rpm} is not a field of this class')
  expect(templateInput().getAttribute('aria-invalid')).toBe('true')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass).not.toHaveBeenCalled()
})

it('follows a renamed field and saves the template with the class', async () => {
  await open()
  const capacity = [...document.querySelectorAll<HTMLInputElement>('input')].find(
    (input) => input.value === 'Capacity',
  )!
  capacity.value = 'Size'
  capacity.dispatchEvent(new Event('input'))
  await flushPromises()
  expect(templateInput().value).toBe('{class} {maker} {Size}')
  saveButton()?.click()
  await flushPromises()
  expect(api.updateClass.mock.calls[0]?.[1]).toMatchObject({
    name_template: '{class} {maker} {Size}',
  })
})

it('with no thing of the class, names sample values', async () => {
  await open()
  expect(preview()).toBe('HDD Acme 2 TB')
  await typeTemplate('')
  // Empty: the default template.
  expect(templateInput().placeholder).toBe('{class} {maker} {model}')
  expect(preview()).toBe('HDD Acme X100')
})
