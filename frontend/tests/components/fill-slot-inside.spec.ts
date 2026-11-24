// The fill-slot sheet lists what is loose inside the Thing already before
// everything else: on an older record the parts were put inside before it had
// slots, and finding them again in a search is no fun. Installing one only
// sets its slot, through the same move as any pick.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const MEMORY = { id: 'c-memory', name: 'Memory module' }

function candidate(
  id: string,
  name: string,
  classes: { id: string; name: string }[] = [],
  quantity = 1,
) {
  return {
    thing: {
      id,
      name,
      quantity,
      path: [{ id: 't-server', name: 'eva-02', is_place: false }],
      slot_field_id: null,
      classes,
      status: 'owned',
      is_place: false,
      cover: null,
    },
    will_move: false,
  }
}

const found = {
  accepts_classes: [MEMORY],
  inside: [candidate('t-loose', 'Loose DIMM', [MEMORY]), candidate('t-cable', 'Cable')],
  accepted: [candidate('t-spare', 'Spare DIMM', [MEMORY])],
  others: [],
}

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(),
  getClass: vi.fn(async () => ({ id: 'c-memory', name: 'Memory module', fields: [] })),
  createThing: vi.fn(),
  moveThing: vi.fn(async () => ({})),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import FillSlotModal from '../../src/components/FillSlotModal.vue'

const thing = { id: 't-server', name: 'eva-02' }
const field = {
  id: 'f-ram',
  name: 'RAM',
  type: 'item',
  slot: { accepts_classes: [MEMORY], min: 0, max: 4, count: 1 },
}

const show = ref(false)
let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open() {
  show.value = false
  const Host = defineComponent({
    setup: () => () =>
      h(FillSlotModal, {
        show: show.value,
        thing,
        field,
        className: 'Server',
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

const groups = () =>
  [...document.body.querySelectorAll('[data-group]')].map((node) => ({
    group: node.getAttribute('data-group'),
    names: [...node.querySelectorAll('.t-strong')].map((name) => name.textContent?.trim()),
  }))

function rowNamed(name: string) {
  const row = [...document.body.querySelectorAll('button')].find((node) =>
    node.textContent?.includes(name),
  )
  if (!row) throw new Error(`no ${name} row`)
  return row as HTMLButtonElement
}

describe('what is inside already, in the fill-slot sheet', () => {
  it('lists it first, of the accepted class or not, before the search results', async () => {
    api.slotCandidates.mockResolvedValue(found)
    await open()
    expect(groups()).toEqual([
      { group: 'inside', names: ['Loose DIMM', 'Cable'] },
      { group: 'accepted', names: ['Spare DIMM'] },
      { group: 'others', names: [] },
    ])
    const inside = document.body.querySelector('[data-group="inside"]')
    expect(inside?.textContent).toContain('Already inside')
    expect(inside?.textContent).not.toContain('will move')
  })

  it('installs one with the same move as any pick, flagged only when not of the class', async () => {
    api.slotCandidates.mockResolvedValue(found)
    await open()
    rowNamed('Cable').click()
    await flushPromises()
    expect(document.body.textContent).toContain('Cable is not a Memory module')
    rowNamed('Loose DIMM').click()
    await flushPromises()
    expect(document.body.textContent).not.toContain('is not a Memory module')
    rowNamed('Install into eva-02').click()
    await flushPromises()
    expect(api.moveThing).toHaveBeenCalledWith('t-loose', 't-server', 'f-ram')
    expect(show.value).toBe(false)
  })

  it('shows no such group when nothing loose is inside', async () => {
    api.slotCandidates.mockResolvedValue({ ...found, inside: [] })
    await open()
    expect(groups().map((group) => group.group)).toEqual(['accepted', 'others'])
  })

  it('says so in a group with nothing to pick, with no empty list above the line', async () => {
    api.slotCandidates.mockResolvedValue({ ...found, accepted: [], others: [] })
    await open()
    const accepted = document.body.querySelector('[data-group="accepted"]')
    const others = document.body.querySelector('[data-group="others"]')
    expect(accepted?.textContent).toContain('No Memory module yet. Add a new one.')
    expect(others?.textContent).toContain('Nothing else matches.')
    expect(accepted?.querySelector('.ik-card__rows')).toBeNull()
    expect(others?.querySelector('.ik-card__rows')).toBeNull()
    expect(groups()).toEqual([
      { group: 'inside', names: ['Loose DIMM', 'Cable'] },
      { group: 'accepted', names: [] },
      { group: 'others', names: [] },
    ])
  })

  it('installs one of a Thing of several: the rest stay where they are, and it says so', async () => {
    api.slotCandidates.mockResolvedValue({
      ...found,
      inside: [candidate('t-dimms', 'Spare DIMMs', [MEMORY], 3)],
      accepted: [{ ...candidate('t-box', 'Boxed DIMMs', [MEMORY], 4), will_move: true }],
    })
    await open()

    rowNamed('Spare DIMMs').click()
    await flushPromises()
    expect(document.body.textContent).toContain('One of the 3 goes into RAM; 2 stay')
    rowNamed('Boxed DIMMs').click()
    await flushPromises()
    expect(document.body.textContent).toContain('One of the 4 goes into RAM; 3 stay in eva-02')
    rowNamed('Install into eva-02').click()
    await flushPromises()

    expect(api.moveThing).toHaveBeenCalledWith('t-box', 't-server', 'f-ram', 1)
    expect(show.value).toBe(false)
  })
})
