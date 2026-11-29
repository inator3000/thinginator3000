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

    const name = [...document.body.querySelectorAll('.ik-field')]
      .find((node) => node.textContent?.trim().startsWith('Name'))
      ?.querySelector('input')
    if (!name) throw new Error('no name input')
    name.value = 'WD Red Plus'
    name.dispatchEvent(new Event('input'))
    button('Add to Storage')?.click()
    await flushPromises()
    expect(api.createThing).toHaveBeenCalledWith(
      expect.objectContaining({ name: 'WD Red Plus', class_ids: ['c-hdd'] }),
    )
  })

  it('makes the new Thing of the class picked even before its fields come', async () => {
    await openStorage()
    button('New thing')?.click()
    await flushPromises()
    const tbw = [...document.body.querySelectorAll('.ik-field')]
      .find((node) => node.textContent?.trim().startsWith('TBW'))
      ?.querySelector('input')
    if (!tbw) throw new Error('no TBW input')
    tbw.value = '600'
    tbw.dispatchEvent(new Event('input'))
    // HDD's class does not answer yet.
    let answer: (value: unknown) => void = () => {}
    api.getClass.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    const picker = document.body.querySelector<HTMLSelectElement>(
      'select[aria-label="Class of the new thing"]',
    )
    const hdd = [...(picker?.options ?? [])].find((option) => option.text === 'HDD')
    if (!picker || !hdd) throw new Error('no class picker')
    picker.value = hdd.value
    picker.dispatchEvent(new Event('change'))
    await flushPromises()
    const name = document.body.querySelector<HTMLInputElement>('input[maxlength="200"]')
    if (!name) throw new Error('no name input')
    name.value = 'WD Red Plus'
    name.dispatchEvent(new Event('input'))
    button('Add to Storage')?.click()
    await flushPromises()
    // HDD, and none of the SSD's values typed before.
    expect(api.createThing).toHaveBeenCalledWith(
      expect.objectContaining({ class_ids: ['c-hdd'], field_values: [] }),
    )
    answer(undefined)
  })

  it('loads the class again for another slot asking for it, after a sheet closed mid-load', async () => {
    let answer: (value: unknown) => void = () => {}
    api.getClass.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    api.slotCandidates.mockResolvedValue({
      accepts_classes: [],
      inside: [],
      accepted: [],
      others: [],
    })
    const show = ref(false)
    const ssdOnly = (id: string, name: string) => ({
      id,
      name,
      type: 'item',
      slot: { accepts_classes: [{ id: 'c-ssd', name: 'SSD' }], min: 0, max: null, count: 0 },
    })
    const field = ref(ssdOnly('f-boot', 'Boot drive'))
    const Host = defineComponent({
      setup: () => () =>
        h(FillSlotModal, {
          show: show.value,
          thing: { id: 't-eva', name: 'eva-02' },
          field: field.value,
          className: 'Server',
          'onUpdate:show': (value: boolean) => (show.value = value),
        }),
    })
    wrapper = mount(Host, { attachTo: document.body })
    show.value = true
    await flushPromises()
    // Closed while the SSD class is on its way, opened for another slot of SSDs.
    show.value = false
    await flushPromises()
    field.value = ssdOnly('f-cache', 'Cache')
    show.value = true
    await flushPromises()
    answer({ id: 'c-ssd', name: 'SSD', description: null, fields: [] })
    await flushPromises()
    button('New thing')?.click()
    await flushPromises()
    expect(api.getClass).toHaveBeenCalledTimes(2)
    expect(document.body.textContent).toContain('TBW')
  })
})
