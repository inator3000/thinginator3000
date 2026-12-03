// The fill-slot sheet fills a slot with a Thing that exists already: one
// search-and-pick list, with no second "New thing" mode and no form for one.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const drive = {
  id: 't-drive',
  name: 'Samsung 870 EVO',
  quantity: 1,
  path: [{ id: 'p-shelf', name: 'Shelf' }],
  classes: [{ id: 'c-drive', name: 'Drive' }],
}
const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(),
  getClass: vi.fn(),
  createThing: vi.fn(),
  moveThing: vi.fn(async () => ({})),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import FillSlotModal from '../../src/components/FillSlotModal.vue'

const thing = { id: 't-laptop', name: 'ThinkPad X1' }
const field = {
  id: 'f-storage',
  name: 'Storage',
  type: 'item',
  slot: { accepts_classes: [{ id: 'c-drive', name: 'Drive' }], min: 0, max: 2, count: 0 },
}

const show = ref(false)
const filled = vi.fn()
let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function open() {
  api.slotCandidates.mockResolvedValue({
    inside: [],
    accepted: [{ thing: drive, will_move: true }],
    others: [],
  })
  show.value = false
  const Host = defineComponent({
    setup: () => () =>
      h(FillSlotModal, {
        show: show.value,
        thing,
        field,
        className: 'Laptop',
        'onUpdate:show': (value: boolean) => (show.value = value),
        onFilled: filled,
      }),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

const sheet = () => document.body.querySelector('.f-sheet') as HTMLElement
const buttons = () => [...document.body.querySelectorAll('button')]
const labels = () => buttons().map((node) => node.textContent?.trim() ?? '')

function buttonNamed(label: string) {
  const button = buttons().findLast((node) => node.textContent?.trim() === label)
  if (!button) throw new Error(`no ${label} button among ${labels().join(' | ')}`)
  return button as HTMLButtonElement
}

async function click(label: string) {
  buttonNamed(label).click()
  await flushPromises()
}

describe('the fill-slot sheet', () => {
  it('offers only picking an existing Thing: no New thing mode, no form for one', async () => {
    await open()

    expect(labels()).not.toContain('New thing')
    expect(labels()).not.toContain('Pick a thing')
    expect(sheet().querySelector('[role="radiogroup"], [role="tablist"]')).toBeNull()
    expect(sheet().textContent).not.toMatch(/It becomes a|Untitled/)
    // The one text box is the search.
    const inputs = [...sheet().querySelectorAll('input')]
    expect(inputs.map((input) => input.getAttribute('aria-label'))).toEqual(['Search things'])
    expect(sheet().textContent).toContain('Samsung 870 EVO')
    expect(labels()).toContain('Install into ThinkPad X1')
  })

  it('fills the slot with the Thing picked, and only by moving it', async () => {
    await open()
    sheet().querySelector<HTMLElement>('[data-group="accepted"] button')!.click()
    await flushPromises()
    await click('Install into ThinkPad X1')

    expect(api.moveThing).toHaveBeenCalledWith('t-drive', 't-laptop', 'f-storage')
    expect(api.createThing).not.toHaveBeenCalled()
    expect(api.getClass).not.toHaveBeenCalled()
    expect(filled).toHaveBeenCalledTimes(1)
    expect(show.value).toBe(false)
  })

  it('asks to pick one first, and closes at once without asking', async () => {
    await open()
    await click('Install into ThinkPad X1')
    expect(sheet().textContent).toContain('Pick a thing first')
    expect(api.moveThing).not.toHaveBeenCalled()

    await click('Cancel')
    expect(document.querySelector('.ik-confirm[open]')).toBeNull()
    expect(show.value).toBe(false)
  })
})
