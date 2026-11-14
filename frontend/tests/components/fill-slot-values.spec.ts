// A new Thing made in the fill-slot sheet fills its accepted class's fields
// with the Thing form's own inputs: a link field takes an address and says
// a bad one at the field, before the server would refuse it.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(async () => ({ inside: [], accepted: [], others: [] })),
  getClass: vi.fn(async () => ({
    id: 'c-lens',
    name: 'Lens',
    description: null,
    fields: [
      { id: 'f-mm', name: 'Focal length', type: 'number', unit: 'mm', required: false },
      { id: 'f-sheet', name: 'Datasheet', type: 'url', unit: null, required: false },
    ],
  })),
  createThing: vi.fn(),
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
  ;[...document.body.querySelectorAll('button')]
    .findLast((node) => node.textContent?.trim() === 'New thing')
    ?.click()
  await flushPromises()
}

const fieldNamed = (label: string) =>
  [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )

describe("the fill-slot sheet's value fields", () => {
  it('asks for a web address in a link field, and says a bad one there', async () => {
    await openNewThing()
    const sheet = fieldNamed('Datasheet')
    const input = sheet?.querySelector('input')
    expect(input?.type).toBe('url')
    expect(fieldNamed('Focal length (mm)')?.querySelector('input')?.inputMode).toBe('decimal')

    if (!input) throw new Error('no Datasheet input')
    input.value = 'datasheet.pdf'
    input.dispatchEvent(new Event('input'))
    input.dispatchEvent(new Event('change'))
    await flushPromises()

    expect(fieldNamed('Datasheet')?.textContent).toContain(
      'An address starting with http:// or https://',
    )
  })
})
