// A new Thing made in the fill-slot sheet may go without a name: its class's
// template names it (docs/reference/name-templates.md), and the Name field shows that
// name as it will be, kept up to date as its values are typed.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(async () => ({ inside: [], accepted: [], others: [] })),
  getClass: vi.fn(async () => ({
    id: 'c-lens',
    name: 'Lens',
    description: null,
    name_template: '{class} {Focal length}',
    fields: [{ id: 'f-mm', name: 'Focal length', type: 'number', unit: 'mm', required: false }],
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

const show = ref(false)
async function openNewThing() {
  const Host = defineComponent({
    setup: () => () =>
      h(FillSlotModal, {
        show: show.value,
        thing: { id: 't-camera', name: 'A7 III' },
        field: {
          id: 'f-lens',
          name: 'Lens',
          type: 'item',
          slot: { accepts_classes: [{ id: 'c-lens', name: 'Lens' }], min: 1, max: 1, count: 0 },
        },
        className: 'Camera',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
  button('New thing')?.click()
  await flushPromises()
}

const button = (label: string) =>
  [...document.body.querySelectorAll('button')].findLast(
    (node) => node.textContent?.trim() === label,
  )
const fieldNamed = (label: string) =>
  [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
const nameInput = () => fieldNamed('Name')?.querySelector('input')

it('shows the name its class gives it, and adds it with no name typed', async () => {
  await openNewThing()
  expect(nameInput()?.placeholder).toBe('Untitled Lens')
  const focal = fieldNamed('Focal length')?.querySelector('input')
  if (!focal) throw new Error('no Focal length input')
  focal.value = '50'
  focal.dispatchEvent(new Event('input'))
  await flushPromises()
  expect(nameInput()?.placeholder).toBe('Lens 50 mm')
  button('Add to Lens')?.click()
  await flushPromises()
  expect(fieldNamed('Name')?.textContent).not.toContain('Give it a name')
  expect(api.createThing).toHaveBeenCalledWith(
    expect.objectContaining({ name: null, class_ids: ['c-lens'] }),
  )
  expect(show.value).toBe(false)
})

it('keeps a name typed', async () => {
  await openNewThing()
  const name = nameInput()
  if (!name) throw new Error('no Name input')
  name.value = '  Sigma 50  '
  name.dispatchEvent(new Event('input'))
  await flushPromises()
  button('Add to Lens')?.click()
  await flushPromises()
  expect(api.createThing).toHaveBeenCalledWith(expect.objectContaining({ name: 'Sigma 50' }))
})
