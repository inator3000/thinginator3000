// The add form and the workspace's defaults: a new Thing starts with the
// workspace's default classes picked, each class's fields with their
// defaults; Save sends what differs from those, a default emptied as null
// (the server would write it), and nothing the user did not change makes the
// form ask before closing.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const field = (id: string, name: string, type: string, value: string | null) => ({
  id,
  name,
  type,
  unit: null,
  required: false,
  min: 0,
  max: type === 'item' ? 1 : null,
  accepts_classes: [],
  default: value,
  follows: null,
  values_count: 0,
  slotted_count: 0,
})
const klass = (id: string, name: string, fields: unknown[]) => ({
  id,
  name,
  description: null,
  things_count: 0,
  created_at: '2026-11-25T10:00:00Z',
  updated_at: '2026-11-25T10:00:00Z',
  fields,
})

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't1', ...body })),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
}))

vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.settings.mockResolvedValue({
    default_currency: 'EUR',
    warranty_soon_days: 30,
    warranty_ended_days: 7,
    default_search: '',
    default_classes: [{ id: 'c-box', name: 'Box' }],
  })
  api.classes.mockResolvedValue({
    items: [
      klass('c-box', 'Box', [
        field('f-height', 'Height', 'number', '10'),
        field('f-colour', 'Colour', 'text', null),
        field('f-lid', 'Lid', 'item', null),
      ]),
      klass('c-shelf', 'Shelf', [field('f-depth', 'Depth', 'number', '30')]),
    ],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(props: Record<string, unknown> = {}) {
  wrapper = mount(ThingFormModal, {
    props: { show: false, thing: null, ...props },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

async function type(input: HTMLInputElement | null | undefined, value: string) {
  if (!input) throw new Error('no such input')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

function inputNear(label: string): HTMLInputElement | null | undefined {
  const found = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return found?.querySelector('input')
}

function button(label: string): HTMLButtonElement | undefined {
  return [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
}

async function save() {
  button('Add thing')?.click()
  await flushPromises()
}

const sent = () => api.createThing.mock.calls[0]?.[0] as Record<string, unknown>

describe('a new thing and the workspace’s defaults', () => {
  it('starts with the default classes picked and their fields’ defaults, and sends no change', async () => {
    await openForm()
    expect(inputNear('Height')?.value).toBe('10')
    expect(inputNear('Colour')?.value).toBe('')
    // Nothing typed yet: Cancel closes without asking.
    button('Cancel')?.click()
    await flushPromises()
    expect(document.querySelector('.ik-confirm[open]')).toBeNull()
    expect(wrapper?.emitted('update:show')?.at(-1)).toEqual([false])

    // Opened again: a fresh form, not the closed one still in the page.
    wrapper?.unmount()
    await openForm()
    expect(document.querySelectorAll('form.t-form')).toHaveLength(1)
    await type(inputNear('Name'), 'Shoe box')
    await save()
    expect(sent()).toMatchObject({ name: 'Shoe box', class_ids: ['c-box'], field_values: [] })
  })

  it('sends a default emptied as null and one changed as typed', async () => {
    await openForm()
    await type(inputNear('Name'), 'Crate')
    await type(inputNear('Height'), '')
    await type(inputNear('Colour'), 'red')
    await save()
    expect(sent().field_values).toEqual([
      { field_id: 'f-height', value: null },
      { field_id: 'f-colour', value: 'red' },
    ])
  })

  it('gives a class picked in the form its defaults', async () => {
    await openForm()
    const picker = wrapper
      ?.findComponent(ThingFormModal)
      .findAllComponents({ name: 'ComboBox' })
      .find((node) => String(node.props('placeholder') ?? '').startsWith('Server'))
    picker?.vm.$emit('update:modelValue', ['c-box', 'c-shelf'])
    await flushPromises()
    expect(inputNear('Depth')?.value).toBe('30')
  })

  it('starts a place, or a thing opened with classes of its own, without the default classes', async () => {
    await openForm({ initial: { is_place: true } })
    expect(inputNear('Height')).toBeUndefined()
    wrapper?.unmount()
    await openForm({ initialClasses: ['c-shelf'] })
    expect(inputNear('Height')).toBeUndefined()
    expect(inputNear('Depth')?.value).toBe('30')
  })
})
