// The example classes (Server, Phone, Lens…) are read-only classes of their
// own on the Classes page, folded into an Examples group, and each one is
// duplicated into a new class: the editor opens prefilled from it, its slots
// accepting the workspace's classes of the names the example asks for. The
// new-class editor no longer has a "Start from" card.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const MEMORY = '019f0000-0000-7000-8000-0000000000a1'
const stored = (id: string, name: string) => ({
  id,
  name,
  description: null,
  fields: [],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
})

const api = vi.hoisted(() => ({
  classes: vi.fn(),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  createClass: vi.fn(),
  getClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import { asRole, inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
let router: Router
beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  api.classes.mockResolvedValue({ items: [stored(MEMORY, 'Memory module')] })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function open(path: string) {
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes', component: ClassesView },
      {
        path: '/classes/examples/:slug',
        component: () => import('../../src/views/classes/ExampleClassView.vue'),
      },
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  // The views are loaded lazily.
  await new Promise((resolve) => setTimeout(resolve, 0))
  await flushPromises()
}

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 0))
  await flushPromises()
}

const button = (text: string) =>
  [...document.body.querySelectorAll<HTMLElement>('button, a')].find(
    (node) => node.textContent?.trim() === text,
  )
const examplesToggle = () =>
  document.body.querySelector<HTMLElement>('button[aria-label$="example classes"]')
const rowNamed = (name: string) =>
  [...document.body.querySelectorAll<HTMLElement>('.ik-row')].find(
    (row) => row.querySelector('.t-strong')?.textContent?.trim() === name,
  )
const inputValue = (label: string) =>
  document.body.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)?.value

describe('the example classes', () => {
  it('are a folded group on the Classes page, each opening as a class of its own', async () => {
    await open('/classes')
    expect(examplesToggle()?.getAttribute('aria-expanded')).toBe('false')
    expect(rowNamed('Server')).toBeUndefined()

    await press(examplesToggle())
    expect(examplesToggle()?.getAttribute('aria-expanded')).toBe('true')
    const row = rowNamed('Server')
    expect(row?.textContent).toContain('Example')
    // What it has, as a custom class's row says it.
    expect(row?.textContent).toContain('Motherboard')

    await press(row?.querySelector('.ik-row__main') ?? row)
    await vi.waitFor(() => expect(router.currentRoute.value.path).toBe('/classes/examples/server'))
    await vi.waitFor(() =>
      expect(document.body.querySelector('h1')?.textContent).toContain('Server'),
    )
    expect(document.body.textContent).toContain('Rack or tower machines')
    // Read, not changed: its fields' inputs are shut.
    expect(inputValue('Field 1 name')).toBe('Motherboard')
    expect(
      document.body
        .querySelector<HTMLInputElement>('input[aria-label="Field 1 name"]')
        ?.closest('fieldset')?.disabled,
    ).toBe(true)
    expect(button('Save changes')).toBeUndefined()
    // A slot names every class it asks for, as the duplicate looks for them.
    const storage = [...document.body.querySelectorAll('[data-field-row]')].find(
      (node) => node.querySelector<HTMLInputElement>('input')?.value === 'Storage',
    )
    expect(storage?.textContent).toContain('Drive, SSD, HDD or NVMe')
  })

  it('duplicates an example into a new class, its slots accepting the classes it names', async () => {
    await open('/classes/examples/server')
    await press(button('Duplicate'))
    expect(router.currentRoute.value.path).toBe('/classes/new')
    expect(document.body.querySelector<HTMLInputElement>('input[maxlength="120"]')?.value).toBe(
      'Server',
    )
    expect(inputValue('Field 1 name')).toBe('Motherboard')

    api.createClass.mockImplementation(async (body: { name: string }) => ({
      ...stored('019f0000-0000-7000-8000-0000000000c9', body.name),
    }))
    await press(button('Create class'))
    const [body] = api.createClass.mock.calls[0] as [
      {
        name: string
        description: string
        fields: { name: string; accepts_class_ids: string[] }[]
      },
    ]
    expect(body.name).toBe('Server')
    expect(body.description).toBe('Rack or tower machines')
    expect(body.fields[0]?.name).toBe('Motherboard')
    // RAM accepts the workspace's Memory module.
    expect(body.fields.find((field) => field.name === 'RAM')?.accepts_class_ids).toEqual([MEMORY])
  })

  it('names the duplicate as a copy when the workspace has a class of that name', async () => {
    api.classes.mockResolvedValue({
      items: [
        stored(MEMORY, 'Memory module'),
        stored('019f0000-0000-7000-8000-0000000000b1', 'server'),
      ],
    })
    await open('/classes/examples/server')
    await press(button('Duplicate'))
    expect(document.body.querySelector<HTMLInputElement>('input[maxlength="120"]')?.value).toBe(
      'Server (copy)',
    )
  })

  it('offers a viewer no Duplicate', async () => {
    asRole('viewer')
    await open('/classes/examples/server')
    expect(document.body.querySelector('h1')?.textContent).toContain('Server')
    expect(button('Duplicate')).toBeUndefined()
  })

  it('starts a new class blank, with no "Start from" card', async () => {
    await open('/classes/new')
    expect(document.body.textContent).not.toContain('Start from')
    expect(document.body.querySelector<HTMLInputElement>('input[maxlength="120"]')?.value).toBe('')
    expect(document.body.querySelector('input[aria-label="Field 1 name"]')).toBeNull()
  })

  it('says an unknown example is not there', async () => {
    await open('/classes/examples/toaster')
    expect(document.body.textContent).toContain('No such example')
    expect(button('Duplicate')).toBeUndefined()
  })
})
