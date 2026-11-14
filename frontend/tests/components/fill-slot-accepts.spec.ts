// A slot that accepts several classes (Storage: SSD, HDD): the fill-slot
// sheet offers the Things of any of them as accepted, flags a pick of
// another class, and a new Thing becomes the class picked for it, with that
// class's fields.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const summary = (id: string, name: string, classId: string) => ({
  thing: { id, name, path: [], classes: [{ id: classId, name: classId }] },
  will_move: false,
})

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(),
  getClass: vi.fn(async (id: string) => ({
    id,
    name: id === 'c-hdd' ? 'HDD' : 'SSD',
    description: null,
    fields: [
      {
        id: `${id}-f`,
        name: id === 'c-hdd' ? 'Spindle speed' : 'TBW',
        type: 'number',
        unit: null,
        required: false,
      },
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

async function openStorage() {
  api.slotCandidates.mockResolvedValue({
    accepts_classes: [
      { id: 'c-ssd', name: 'SSD' },
      { id: 'c-hdd', name: 'HDD' },
    ],
    inside: [],
    accepted: [summary('t-mx', 'Crucial MX500', 'c-ssd'), summary('t-red', 'WD Red', 'c-hdd')],
    others: [summary('t-cable', 'Cable', 'c-cable')],
  })
  const show = ref(false)
  const Host = defineComponent({
    setup: () => () =>
      h(FillSlotModal, {
        show: show.value,
        thing: { id: 't-eva', name: 'eva-02' },
        field: {
          id: 'f-storage',
          name: 'Storage',
          type: 'item',
          slot: {
            accepts_classes: [
              { id: 'c-ssd', name: 'SSD' },
              { id: 'c-hdd', name: 'HDD' },
            ],
            min: 1,
            max: null,
            count: 0,
          },
        },
        className: 'Server',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

const button = (text: string) =>
  [...document.body.querySelectorAll('button')].findLast(
    (node) => node.textContent?.trim() === text,
  )
const group = (name: string) => document.body.querySelector(`[data-group="${name}"]`)

describe('the fill-slot sheet of a slot that accepts several classes', () => {
  it('lists the Things of every accepted class as accepted, and flags another', async () => {
    await openStorage()
    const accepted = group('accepted')
    expect(accepted?.textContent).toContain('SSDs and HDDs')
    expect(accepted?.textContent).toContain('Crucial MX500')
    expect(accepted?.textContent).toContain('WD Red')
    expect(group('others')?.textContent).toContain('Cable')
    ;[...(group('others')?.querySelectorAll('[role="option"], button') ?? [])]
      .find((node) => node.textContent?.includes('Cable'))
      ?.dispatchEvent(new MouseEvent('click', { bubbles: true }))
    await flushPromises()
    expect(document.body.textContent).toContain('Cable is not a SSD or HDD.')
  })

  it('makes a new Thing of the class picked for it, with that class’s fields', async () => {
    await openStorage()
    button('New thing')?.click()
    await flushPromises()
    const picker = document.body.querySelector<HTMLSelectElement>(
      'select[aria-label="Class of the new thing"]',
    )
    if (!picker) throw new Error('no class picker')
    expect([...picker.options].map((option) => option.text)).toEqual(['SSD', 'HDD'])
    expect(document.body.textContent).toContain('TBW')
    const hdd = [...picker.options].find((option) => option.text === 'HDD')
    picker.value = hdd?.value ?? ''
    picker.dispatchEvent(new Event('change'))
    await flushPromises()
    expect(document.body.textContent).toContain('Spindle speed')
    expect(document.body.textContent).not.toContain('TBW')

    const name = document.body.querySelector<HTMLInputElement>('input[placeholder="A hdd"]')
    if (!name) throw new Error('no name input')
    name.value = 'WD Red Plus'
    name.dispatchEvent(new Event('input'))
    button('Add to Storage')?.click()
    await flushPromises()
    expect(api.createThing).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'WD Red Plus', class_ids: ['c-hdd'] }),
    )
  })
})
