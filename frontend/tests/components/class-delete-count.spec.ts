// "Delete …?" in the class editor sends the number of things it says carry
// the class. When another number carries it by then the server refuses (409
// class.use_changed): the dialog then says the new number, and the next
// Delete sends it, instead of being refused again on the old one.
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  // Copy or follow's sources: the built-in classes' custom fields.
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  deleteClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

const CPU = '019f0000-0000-7000-8000-0000000000c1'
const processor = {
  id: CPU,
  name: 'Processor',
  description: null,
  fields: [],
  things_count: 2,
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

async function press(name: string) {
  const button = [...document.body.querySelectorAll('dialog.ik-modal[open] button')].find(
    (node) => node.textContent?.trim() === name,
  )
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

it('after a refusal for a count that changed, says the new one and sends it next', async () => {
  api.getClass
    .mockResolvedValueOnce(processor)
    .mockResolvedValueOnce({ ...processor, things_count: 4 })
  api.deleteClass
    .mockRejectedValueOnce(
      new ApiError(
        new Response(null, { status: 409 }),
        'Another number carries it',
        { detail: { code: 'class.use_changed', message: 'Another number carries it' } },
        'DELETE',
      ),
    )
    .mockResolvedValueOnce(undefined)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${CPU}`)
  wrapper = mount(
    { template: '<router-view />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  wrapper.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
  await flushPromises()

  await press('Remove from things and delete')
  expect(api.deleteClass).toHaveBeenLastCalledWith(CPU, 2, false)
  expect(router.currentRoute.value.path).toBe(`/classes/${CPU}`)
  expect(document.body.querySelector('dialog.ik-modal[open]')?.textContent).toContain(
    '4 things carry',
  )

  await press('Remove from things and delete')
  expect(api.deleteClass).toHaveBeenLastCalledWith(CPU, 4, false)
  expect(router.currentRoute.value.path).toBe('/classes')
})
