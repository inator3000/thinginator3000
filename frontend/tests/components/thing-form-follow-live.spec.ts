// A field that follows another shows, in the Thing form, the value Save leaves
// in it: typing 12 into CPU → Cores shows 12 in Threads (which follows Cores)
// right away, as a value, not a grey hint. Save leaves Threads to the server,
// which fills it while it follows; typing into Threads itself stops it
// following (Save sends what was typed), and only typing does, not a focus.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { thing } from './thing-page-support'

const CORES = { field_id: 'f-cores', column: null, name: 'CPU → Cores' }
const PRICE = { field_id: null, column: 'price', name: 'Purchase & warranty → Price' }

const classField = (id: string, name: string, follows: unknown, value: string | null = null) => ({
  id,
  name,
  type: 'number',
  unit: null,
  required: false,
  min: 0,
  max: null,
  accepts_classes: [],
  default: value,
  follows,
  values_count: 0,
  slotted_count: 0,
})
const thingField = (
  id: string,
  name: string,
  value: string | null,
  follows: unknown,
  unfollowed = false,
) => ({
  id,
  name,
  type: 'number',
  unit: null,
  required: false,
  value,
  missing: false,
  slot: null,
  follows,
  unfollowed,
})

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR', default_classes: [] })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't1', ...body })),
  updateThing: vi.fn(async (id: string, body: Record<string, unknown>) => ({ id, ...body })),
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
  api.classes.mockResolvedValue({
    items: [
      {
        id: 'c-cpu',
        name: 'CPU',
        description: null,
        things_count: 0,
        created_at: '2026-11-25T10:00:00Z',
        updated_at: '2026-11-25T10:00:00Z',
        fields: [classField('f-cores', 'Cores', null), classField('f-threads', 'Threads', CORES)],
      },
    ],
  })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(props: Record<string, unknown>) {
  wrapper = mount(ThingFormModal, {
    props: { show: false, thing: null, ...props },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

function input(label: string): HTMLInputElement {
  const found = [...document.body.querySelectorAll<HTMLElement>('.ik-field')].find((node) =>
    node.querySelector('.ik-field__label')?.textContent?.trim().startsWith(label),
  )
  const control = found?.querySelector('input')
  if (!control) throw new Error(`no field ${label}`)
  return control
}

async function type(label: string, value: string) {
  const control = input(label)
  control.value = value
  control.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function press(label: string) {
  ;[...document.body.querySelectorAll('button')]
    .find((node) => node.textContent?.trim() === label)
    ?.click()
  await flushPromises()
}

const cpu = (threads: string | null, unfollowed = false) =>
  thing({
    classes: [{ id: 'c-cpu', name: 'CPU' }],
    applied_classes: [
      {
        id: 'c-cpu',
        name: 'CPU',
        description: null,
        fields: [
          thingField('f-cores', 'Cores', '4', null),
          thingField('f-threads', 'Threads', threads, CORES, unfollowed),
        ],
      },
    ],
  })

describe('a field that follows another, as its source is typed', () => {
  it('on a new thing: shows the value typed into its source, and Save leaves it to the server', async () => {
    await openForm({ initialClasses: ['c-cpu'] })
    // Empty, with no grey 0 that looks like a value.
    expect(input('Threads').value).toBe('')
    expect(input('Threads').placeholder).toBe('')

    await type('Cores', '12')
    expect(input('Threads').value).toBe('12')

    await type('Name', 'Ryzen 5')
    await press('Add thing')
    const sent = api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
    // Threads still follows: the server fills it with Cores' 12.
    expect(sent.field_values).toEqual([{ field_id: 'f-cores', value: '12' }])
  })

  it('on a new thing: shows the default its source starts with, as the server applies the class', async () => {
    const [cls] = (await api.classes()).items as { fields: unknown[] }[]
    // Threads listed above its source: the server fills sources first.
    cls!.fields = [
      classField('f-threads', 'Threads', CORES),
      classField('f-cores', 'Cores', null, '4'),
    ]
    api.classes.mockResolvedValue({ items: [cls] })
    await openForm({ initialClasses: ['c-cpu'] })
    expect(input('Cores').value).toBe('4')
    expect(input('Threads').value).toBe('4')
    // That is where the form starts, not a change: Cancel does not ask.
    await press('Cancel')
    expect(document.querySelector('.ik-confirm[open]')).toBeNull()
    expect(wrapper?.emitted('update:show')?.at(-1)).toEqual([false])
    wrapper?.unmount()
    await openForm({ initialClasses: ['c-cpu'] })

    await type('Cores', '12')
    expect(input('Threads').value).toBe('12')
    await type('Cores', '4')
    expect(input('Threads').value).toBe('4')
    await type('Cores', '')
    expect(input('Threads').value).toBe('')

    await type('Cores', '4')
    await type('Name', 'Ryzen 3')
    await press('Add thing')
    const sent = api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
    // Nothing differs from the defaults: the server gives Threads Cores' 4.
    expect(sent.field_values).toEqual([])
  })

  it('on a new thing: a Details field following a class field shows the default the class gives it', async () => {
    const [cls] = (await api.classes()).items as { fields: unknown[] }[]
    cls!.fields = [classField('f-cores', 'Cores', null, '4')]
    api.classes.mockResolvedValue({ items: [cls] })
    api.builtinClasses.mockResolvedValueOnce({
      items: [
        {
          key: 'details',
          name: 'Details',
          things_count: 0,
          updated_at: null,
          fields: [],
          custom_fields: [classField('f-batch', 'Batch', CORES)],
          order: ['f-batch'],
        },
      ],
    })
    await openForm({ initialClasses: ['c-cpu'] })
    expect(input('Cores').value).toBe('4')
    // The server fills Cores with 4 and passes it on to Batch.
    expect(input('Batch').value).toBe('4')
    await type('Cores', '12')
    expect(input('Batch').value).toBe('12')
    await type('Cores', '')
    expect(input('Batch').value).toBe('')

    await type('Cores', '4')
    await type('Name', 'Ryzen 9')
    await press('Add thing')
    const sent = api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
    expect(sent.field_values).toEqual([])
  })

  it('on a thing: a field of a class it has shows the default of a source in a class added here', async () => {
    const [cls] = (await api.classes()).items as Record<string, unknown>[]
    const board = {
      ...cls,
      id: 'c-board',
      name: 'Board',
      fields: [classField('f-board-cores', 'CPU cores', CORES)],
    }
    api.classes.mockResolvedValue({
      items: [{ ...cls, fields: [classField('f-cores', 'Cores', null, '4')] }, board],
    })
    await openForm({
      thing: thing({
        classes: [{ id: 'c-board', name: 'Board' }],
        applied_classes: [
          {
            id: 'c-board',
            name: 'Board',
            description: null,
            fields: [thingField('f-board-cores', 'CPU cores', null, CORES)],
          },
        ],
      }),
    })
    expect(input('CPU cores').value).toBe('')
    wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => String(node.props('placeholder') ?? '').startsWith('Server'))
      ?.vm.$emit('update:modelValue', ['c-board', 'c-cpu'])
    await flushPromises()
    // The server fills the added Cores with 4 and passes it on to CPU cores.
    expect(input('Cores').value).toBe('4')
    expect(input('CPU cores').value).toBe('4')

    await press('Save')
    const body = api.updateThing.mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.add_class_ids).toEqual(['c-cpu'])
    expect(body.field_values ?? []).toEqual([])
  })

  it('on a new thing: a field following one its class has from a class it extends', async () => {
    const CAPACITY = { field_id: 'f-cap', column: null, name: 'Storage → Capacity' }
    const ref = { id: 'c-storage', name: 'Storage' }
    const meta = {
      description: null,
      things_count: 0,
      created_at: '2026-11-25T10:00:00Z',
      updated_at: '2026-11-25T10:00:00Z',
    }
    const capacity = classField('f-cap', 'Capacity', null, '4')
    const storage = { ...ref, ...meta, parent: null, inherited_fields: [], fields: [capacity] }
    const ssd = {
      ...meta,
      id: 'c-ssd',
      name: 'SSD',
      parent: ref,
      // SSD extends Storage: Storage's Capacity comes first, as on the Thing once saved.
      inherited_fields: [{ ...capacity, from_class: ref }],
      fields: [classField('f-usable', 'Usable', CAPACITY)],
    }
    api.classes.mockResolvedValue({ items: [storage, ssd] })
    const capacities = () =>
      [...document.body.querySelectorAll('.ik-field__label')].filter((node) =>
        node.textContent?.trim().startsWith('Capacity'),
      ).length
    // Storage picked too, either side of SSD: the server shows it under SSD, Capacity once.
    for (const [index, classes] of [
      ['c-ssd'],
      ['c-ssd', 'c-storage'],
      ['c-storage', 'c-ssd'],
    ].entries()) {
      await openForm({ initialClasses: classes })
      expect(capacities(), classes.join()).toBe(1)
      expect(input('Capacity').value).toBe('4')
      expect(input('Usable').value).toBe('4')

      await type('Capacity', '8')
      expect(input('Usable').value).toBe('8')
      await type('Name', 'Spare SSD')
      await press('Add thing')
      const sent = api.createThing.mock.calls[index]?.[0] as Record<string, unknown>
      // Usable still follows: the server fills it with Capacity's 8.
      expect(sent.field_values, classes.join()).toEqual([{ field_id: 'f-cap', value: '8' }])
      wrapper?.unmount()
      document.body.innerHTML = ''
    }
  })

  it('stops following once typed into, not when only focused', async () => {
    await openForm({ initialClasses: ['c-cpu'] })
    await type('Cores', '12')
    input('Threads').focus()
    input('Threads').dispatchEvent(new FocusEvent('focus'))
    input('Threads').blur()
    await flushPromises()
    await type('Cores', '16')
    expect(input('Threads').value).toBe('16')

    await type('Threads', '24')
    await type('Cores', '8')
    expect(input('Threads').value).toBe('24')

    await type('Name', 'Ryzen 7')
    await press('Add thing')
    const sent = api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
    expect(sent.field_values).toEqual([
      { field_id: 'f-cores', value: '8' },
      { field_id: 'f-threads', value: '24' },
    ])
  })

  it('on a thing still following: shows the new value and sends only the source', async () => {
    await openForm({ thing: cpu('4') })
    expect(input('Threads').value).toBe('4')
    await type('Cores', '12')
    expect(input('Threads').value).toBe('12')
    await press('Save')
    const body = api.updateThing.mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.field_values).toEqual([{ field_id: 'f-cores', value: '12' }])
  })

  it('on a thing where it was changed by hand: keeps its own value', async () => {
    await openForm({ thing: cpu('6', true) })
    await type('Cores', '12')
    expect(input('Threads').value).toBe('6')
  })

  it('a custom field following a built-in field shows the value typed there', async () => {
    await openForm({
      thing: thing({
        price: '10.00',
        currency: 'EUR',
        builtin_fields: { details: [], purchase: [thingField('f-paid', 'Paid', '10', PRICE)] },
        builtin_order: { details: [], purchase: [] },
      }),
    })
    expect(input('Paid').value).toBe('10')
    await type('Price', '25')
    expect(input('Paid').value).toBe('25')
  })
})
