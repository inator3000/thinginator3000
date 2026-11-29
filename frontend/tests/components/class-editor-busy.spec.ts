// The class editor's two confirmations stay open while their request is on
// its way: Escape on "Remove fields in use?" during the save, and on "Delete
// …?" during the delete, closes nothing; each closes once its answer lands.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  updateClass: vi.fn(),
  deleteClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

const CPU = '019f0000-0000-7000-8000-0000000000c1'
const processor = {
  id: CPU,
  name: 'Processor',
  description: null,
  fields: [
    {
      id: '019f0000-0000-7000-8000-0000000000f0',
      name: 'Cores',
      type: 'number',
      unit: null,
      required: false,
      min: 0,
      max: null,
      accepts_classes: [],
      values_count: 3,
      slotted_count: 0,
    },
  ],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

function deferred<T>() {
  let resolve: (value: T) => void = () => {}
  const promise = new Promise<T>((done) => {
    resolve = done
  })
  return { promise, resolve }
}

async function openEditor() {
  api.getClass.mockResolvedValue(processor)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${CPU}`)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

function openDialog() {
  return document.body.querySelector('dialog.ik-modal[open]')
}

// happy-dom never finishes a dialog's leave transition, so `[open]` outlives a
// close: whether the editor still shows a dialog is read from its `show`.
function shows(name: string) {
  const found = wrapper!
    .findAllComponents({ name: 'Modal' })
    .find((modal) => String(modal.props('title')).startsWith(name))
  if (!found) throw new Error(`no ${name} dialog`)
  return found.props('show') as boolean
}

async function press(name: string) {
  const button = [...document.body.querySelectorAll('dialog.ik-modal[open] button, button')].find(
    (node) => node.textContent?.trim() === name,
  )
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

// Escape on a native dialog: the browser fires `cancel` on it.
async function escape() {
  openDialog()?.dispatchEvent(new Event('cancel', { cancelable: true }))
  await flushPromises()
}

describe('the class editor while a request is on its way', () => {
  it('keeps "Remove fields in use?" open until the save lands', async () => {
    const saved = deferred<typeof processor>()
    api.updateClass.mockReturnValue(saved.promise)
    await openEditor()
    wrapper!.findComponent({ name: 'ClassFieldRow' }).vm.$emit('menu', 'delete')
    await flushPromises()
    await press('Save changes')
    expect(openDialog()?.textContent).toContain('Remove fields in use?')

    await press('Save and remove')
    await escape()
    expect(shows('Remove fields in use?')).toBe(true)
    expect(api.updateClass).toHaveBeenCalledTimes(1)

    saved.resolve({ ...processor, fields: [] })
    await flushPromises()
    expect(shows('Remove fields in use?')).toBe(false)
  })

  it('keeps "Delete …?" open until the delete lands', async () => {
    const removed = deferred<{ ok: boolean }>()
    api.deleteClass.mockReturnValue(removed.promise)
    const router = await openEditor()
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    expect(openDialog()?.textContent).toContain('Delete Processor?')

    await press('Delete')
    await escape()
    expect(shows('Delete Processor?')).toBe(true)

    removed.resolve({ ok: true })
    await flushPromises()
    expect(router.currentRoute.value.path).toBe('/classes')
    expect(openDialog()).toBeNull()
  })
})
