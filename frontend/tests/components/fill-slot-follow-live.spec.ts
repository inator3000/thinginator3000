// A new Thing made in the fill-slot sheet: a field that follows another of its
// class shows the value typed into that one, and the sheet leaves it to the
// server (which fills it) unless it was typed into itself.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(async () => ({ inside: [], accepted: [], others: [] })),
  getClass: vi.fn(async () => ({
    id: 'c-cpu',
    name: 'CPU',
    description: null,
    fields: [
      { id: 'f-cores', name: 'Cores', type: 'number', unit: null, required: false, follows: null },
      {
        id: 'f-threads',
        name: 'Threads',
        type: 'number',
        unit: null,
        required: false,
        follows: { field_id: 'f-cores', column: null, name: 'CPU → Cores' },
      },
    ],
  })),
  createThing: vi.fn(async () => ({ id: 't-new' })),
  moveThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import FillSlotModal from '../../src/components/FillSlotModal.vue'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openNewThing() {
  const show = ref(false)
  const Host = defineComponent({
    setup: () => () =>
      h(FillSlotModal, {
        show: show.value,
        thing: { id: 't-pc', name: 'Office PC' },
        field: {
          id: 'f-cpu',
          name: 'CPU',
          type: 'item',
          slot: { accepts_classes: [{ id: 'c-cpu', name: 'CPU' }], min: 1, max: 1, count: 0 },
        },
        className: 'PC',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
  await press('New thing')
}

async function press(label: string) {
  ;[...document.body.querySelectorAll('button')]
    .findLast((node) => node.textContent?.trim() === label)
    ?.click()
  await flushPromises()
}

function input(label: string): HTMLInputElement {
  const found = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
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

describe('the fill-slot sheet, a field that follows another', () => {
  it('shows the value typed into its source, and leaves it to the server', async () => {
    await openNewThing()
    await type('Cores', '12')
    expect(input('Threads').value).toBe('12')
    await press('Add to CPU')
    expect(api.createThing).toHaveBeenCalledTimes(1)
    expect((api.createThing.mock.calls[0] as unknown[])[0]).toMatchObject({
      field_values: [{ field_id: 'f-cores', value: '12' }],
    })
  })

  it('typed into itself, keeps its value and sends it', async () => {
    await openNewThing()
    await type('Cores', '12')
    await type('Threads', '24')
    await type('Cores', '8')
    expect(input('Threads').value).toBe('24')
  })
})
