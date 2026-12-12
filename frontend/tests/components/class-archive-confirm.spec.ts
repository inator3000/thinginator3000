// The class editor and archived values: a save refused for values a field's
// new type cannot hold asks to archive them and, agreed, saves again saying
// so; removing a field in use or deleting the class keeps the values archived
// unless "Delete archived values" is ticked.
import { ConfirmHost } from '@inator3000/ui-kit/v2'
import { ApiError } from '@inator3000/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  getClass: vi.fn(),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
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

inWorkspaceAs('owner')

const LENS = '019f0000-0000-7000-8000-0000000000c1'
const field = (n: number, name: string, values_count: number) => ({
  id: `019f0000-0000-7000-8000-0000000000f${n}`,
  name,
  type: 'text',
  unit: null,
  required: false,
  min: 0,
  max: null,
  options: [],
  accepts_classes: [],
  values_count,
  slotted_count: 0,
})
const lens = {
  id: LENS,
  name: 'Lens',
  description: null,
  fields: [field(1, 'Serviced', 2), field(2, 'Mount', 1)],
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

async function openEditor() {
  api.getClass.mockResolvedValue(lens)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/classes/${LENS}`)
  wrapper = mount(
    { components: { ConfirmHost }, template: '<router-view /><ConfirmHost />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return router
}

async function press(name: string, within = '') {
  const button = [...document.body.querySelectorAll(`${within} button`)]
    .filter((node) => node.textContent?.trim() === name)
    .at(-1) as HTMLButtonElement | undefined
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

async function rename(label: string, value: string) {
  const target = document.body.querySelector<HTMLInputElement>(`input[aria-label="${label}"]`)!
  target.value = value
  target.dispatchEvent(new Event('input'))
  await flushPromises()
}

function tick(label: string) {
  const box = [...document.body.querySelectorAll('dialog[open] label')].find((node) =>
    node.textContent?.includes(label),
  )
  const input = box?.querySelector<HTMLInputElement>('input[type="checkbox"]')
  if (!input) throw new Error(`no ${label} checkbox`)
  input.click()
}

const refusal = () =>
  new ApiError(
    new Response(null, { status: 409 }),
    'Serviced cannot become a date: 1 of 2 things hold a value that is not.',
    {
      detail: {
        code: 'class.field_type_in_use',
        message:
          'Serviced cannot become a date: 1 of 2 things hold a value that is not. Change or clear those values first, or keep them as archived values',
        params: { field: 'Serviced', values_count: 2, unconverted_count: 1, archivable: true },
      },
    },
    'PUT',
  )

describe('a type change the values do not fit', () => {
  it('asks to archive them and, agreed, saves again archiving them', async () => {
    api.updateClass.mockRejectedValueOnce(refusal()).mockResolvedValueOnce(lens)
    await openEditor()
    await rename('Field 1 name', 'Serviced on')
    await press('Save changes')
    expect(document.body.textContent).toContain('Archive the values that do not fit?')
    expect(document.body.textContent).toContain(
      'Serviced cannot become a date: 1 value does not fit.',
    )
    await press('Archive and save', 'dialog[open]')
    expect(api.updateClass).toHaveBeenCalledTimes(2)
    expect(api.updateClass.mock.calls[0][1]).not.toHaveProperty('archive_unconverted')
    expect(api.updateClass.mock.calls[1][1]).toMatchObject({ archive_unconverted: true })
  })

  it('saves nothing when not agreed', async () => {
    api.updateClass.mockRejectedValueOnce(refusal())
    await openEditor()
    await rename('Field 1 name', 'Serviced on')
    await press('Save changes')
    await press('Cancel', 'dialog[open]')
    expect(api.updateClass).toHaveBeenCalledTimes(1)
  })
})

describe('options left out of a choice', () => {
  it('asks to archive every value of them, counted once', async () => {
    api.updateClass
      .mockRejectedValueOnce(
        new ApiError(
          new Response(null, { status: 409 }),
          '2 things hold A in Mount',
          {
            detail: {
              code: 'class.option_in_use',
              message:
                '2 things hold A in Mount: rename the option, change those things first, or keep their values as archived values',
              params: {
                field: 'Mount',
                option: 'A',
                values_count: 2,
                unconverted_count: 3,
                archivable: true,
              },
            },
          },
          'PUT',
        ),
      )
      .mockResolvedValueOnce(lens)
    await openEditor()
    await rename('Field 1 name', 'Serviced on')
    await press('Save changes')
    expect(document.body.textContent).toContain(
      'Mount: 3 values are options no longer in the list.',
    )
    await press('Archive and save', 'dialog[open]')
    expect(api.updateClass.mock.calls[1][1]).toMatchObject({ archive_unconverted: true })
  })
})

describe('Delete archived values', () => {
  it('keeps a removed field’s values archived unless ticked', async () => {
    api.updateClass.mockResolvedValue(lens)
    await openEditor()
    // Mount's row menu: Delete field.
    wrapper!
      .findAllComponents({ name: 'ClassFieldRow' })[1]
      .findComponent({ name: 'ActionMenu' })
      .vm.$emit('select', 'delete')
    await flushPromises()
    await press('Save changes')
    expect(document.body.textContent).toContain('1 value is archived')
    tick('Delete archived values')
    await flushPromises()
    expect(document.body.textContent).toContain('1 value goes')
    await press('Save and remove', 'dialog[open]')
    expect(api.updateClass.mock.calls[0][1]).toMatchObject({ discard_values: true })
  })

  it('sends a class delete with them only when ticked', async () => {
    api.deleteClass.mockResolvedValue({ ok: true, detached_things: 2 })
    await openEditor()
    wrapper!.findComponent({ name: 'ActionMenu' }).vm.$emit('select', 'delete')
    await flushPromises()
    expect(document.body.textContent).toContain('kept on them under Archived fields')
    tick('Delete archived values')
    await press('Remove from things and delete', 'dialog[open]')
    expect(api.deleteClass).toHaveBeenLastCalledWith(LENS, 2, true)
  })
})
