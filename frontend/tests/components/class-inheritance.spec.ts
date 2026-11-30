// Class inheritance in the UI: the classes list shows a class under the one
// it extends; the class editor picks what it extends (never itself nor a class
// extending it), names the fields its things get from there, and asks before
// a change that moves its things, with how many; a Thing's page says which
// fields come from the class extended ("from Storage").
import { ConfirmHost } from '@inator/ui-kit/v2'
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass } from '../../src/api/contracts'
import { useStoredSort } from '../../src/lib/view'

const api = vi.hoisted(() => ({
  getClass: vi.fn(),
  classes: vi.fn(),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  updateClass: vi.fn(),
  listThings: vi.fn(async () => ({ items: [], next_cursor: null, has_more: false, total: 0 })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ClassBlock from '../../src/components/ClassBlock.vue'
import ClassEditorView from '../../src/views/classes/ClassEditorView.vue'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import { inWorkspaceAs } from './workspace-role'

inWorkspaceAs('owner')

// How deep the kit's Row indents a row (22px a level).
const INDENT = '--ik-row-indent'
const id = (n: number) => `019f0000-0000-7000-8000-${n.toString().padStart(12, '0')}`
const field = (n: number, name: string) => ({
  id: id(100 + n),
  name,
  type: 'number',
  unit: null,
  required: false,
  min: 0,
  max: null,
  options: [],
  accepts_classes: [],
  values_count: 0,
  slotted_count: 0,
})
const klass = (
  n: number,
  name: string,
  fields: ReturnType<typeof field>[],
  parent: { id: string; name: string } | null = null,
  inherited: unknown[] = [],
) => ({
  id: id(n),
  name,
  description: null,
  name_template: null,
  fields,
  parent,
  inherited_fields: inherited,
  things_count: 3,
  created_at: '2026-11-30T10:00:00Z',
  updated_at: '2026-11-30T10:00:00Z',
})
const storage = klass(1, 'Storage', [field(1, 'Capacity')])
const ref = { id: storage.id, name: 'Storage' }
const ssd = klass(2, 'SSD', [field(2, 'TBW')], ref, [{ ...storage.fields[0], from_class: ref }])
const nvme = klass(3, 'NVMe', [], { id: ssd.id, name: 'SSD' }, [])
const flash = klass(4, 'Flash', [field(4, 'Cells')])
// As the server lists them: by name.
const ALL = [flash, nvme, ssd, storage]

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  vi.clearAllMocks()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function at(path: string) {
  api.classes.mockResolvedValue({ items: ALL })
  api.getClass.mockImplementation(async (wanted: string) => ALL.find((cls) => cls.id === wanted))
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/classes', component: ClassesView },
      { path: '/classes/:id', component: ClassEditorView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { components: { ConfirmHost }, template: '<router-view /><ConfirmHost />' },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
}

async function press(name: string, within = '') {
  const button = [...document.body.querySelectorAll(`${within} button`)]
    .filter((node) => node.textContent?.trim() === name)
    .at(-1) as HTMLButtonElement | undefined
  if (!button) throw new Error(`no ${name} button`)
  button.click()
  await flushPromises()
}

const extendsSelect = () =>
  wrapper!.findAllComponents({ name: 'Select' }).find((s) => s.props('placeholder') === 'No class')!

describe('the classes list', () => {
  it('shows each class under the one it extends', async () => {
    await at('/classes')
    const rows = [...document.body.querySelectorAll('[data-depth]')].map((row) => [
      row.querySelector('.t-strong')?.textContent?.trim(),
      row.getAttribute('data-depth'),
    ])
    expect(rows).toEqual([
      ['Flash', '0'],
      ['Storage', '0'],
      ['SSD', '1'],
      ['NVMe', '2'],
    ])
    expect(document.body.textContent).toContain('Extends Storage')
    // Indented by the row itself, a level per class above it.
    const indent = (name: string) =>
      [...document.body.querySelectorAll<HTMLElement>('[data-depth]')]
        .find((row) => row.querySelector('.t-strong')?.textContent?.trim() === name)
        ?.style.getPropertyValue(INDENT)
    expect([indent('Storage'), indent('SSD'), indent('NVMe')]).toEqual(['0px', '22px', '44px'])
  })
})

describe('the class editor', () => {
  it('offers neither the class itself nor a class extending it', async () => {
    await at(`/classes/${ssd.id}`)
    const select = extendsSelect()
    expect(select.props('modelValue')).toBe(storage.id)
    const labels = (select.props('options') as { label: string }[]).map((o) => o.label)
    expect(labels).toEqual(['Flash', 'Storage'])
    expect(document.body.textContent).toContain('get Capacity')
  })

  it('asks before a new parent changes its things, saying how many', async () => {
    const refusal = new ApiError(
      new Response(null, { status: 409 }),
      'Changing the class it extends changes 3 Things: save again to confirm',
      {
        detail: {
          code: 'class.parent_change_unconfirmed',
          message: 'Changing the class it extends changes 3 Things: save again to confirm',
          params: { things: 3 },
        },
      },
      'PUT',
    )
    api.updateClass
      .mockRejectedValueOnce(refusal)
      .mockResolvedValueOnce({ ...ssd, parent: { id: flash.id, name: 'Flash' } })
    await at(`/classes/${ssd.id}`)
    extendsSelect().vm.$emit('update:modelValue', flash.id)
    await flushPromises()
    await press('Save changes')
    expect(api.updateClass.mock.calls[0][1]).toMatchObject({ parent_id: flash.id })
    expect(api.updateClass.mock.calls[0][1]).not.toHaveProperty('confirm_parent_change')
    expect(document.body.textContent).toContain('Change 3 things?')
    expect(document.body.textContent).toContain('will count as Flash')
    await press('Change and save', 'dialog[open]')
    expect(api.updateClass).toHaveBeenCalledTimes(2)
    expect(api.updateClass.mock.calls[1][1]).toMatchObject({
      parent_id: flash.id,
      confirm_parent_change: true,
    })
  })

  it('changes nothing when not agreed', async () => {
    api.updateClass.mockRejectedValueOnce(
      new ApiError(
        new Response(null, { status: 409 }),
        'x',
        { detail: { code: 'class.parent_change_unconfirmed', params: { things: 1 } } },
        'PUT',
      ),
    )
    await at(`/classes/${ssd.id}`)
    extendsSelect().vm.$emit('update:modelValue', null)
    await flushPromises()
    await press('Save changes')
    expect(document.body.textContent).toContain('Change 1 thing?')
    await press('Cancel', 'dialog[open]')
    expect(api.updateClass).toHaveBeenCalledTimes(1)
  })
})

describe('extending nothing again', () => {
  it('lets the editor set Extends back to none', async () => {
    api.updateClass.mockResolvedValueOnce({ ...ssd, parent: null, inherited_fields: [] })
    await at(`/classes/${ssd.id}`)
    const select = document.body.querySelector<HTMLSelectElement>('select[aria-label="Extends"]')!
    const none = [...select.options].find((option) => option.textContent?.trim() === 'No class')!
    expect(none.disabled).toBe(false)
    select.value = none.value
    select.dispatchEvent(new Event('change'))
    await flushPromises()
    await press('Save changes')
    expect(api.updateClass.mock.calls[0][1]).toMatchObject({ parent_id: null })
  })
})

describe("a Thing's class block", () => {
  it('says which fields come from the class it extends', async () => {
    const value = (n: number, name: string, from: typeof ref | null) => ({
      id: id(200 + n),
      name,
      type: 'number',
      unit: null,
      required: false,
      value: '1',
      missing: false,
      slot: null,
      from_class: from,
    })
    const block = {
      id: ssd.id,
      name: 'SSD',
      description: null,
      fields: [value(1, 'Capacity', ref), value(2, 'TBW', null)],
    } as unknown as AppliedClass
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
    })
    await router.push('/')
    wrapper = mount(ClassBlock, {
      props: { block, view: 'list', sort: useStoredSort('test.sort') },
      global: { plugins: [router] },
    })
    const labels = wrapper.findAll('.t-spec__label').map((label) => label.text())
    expect(labels).toEqual(['Capacity from Storage', 'TBW'])
  })
})
