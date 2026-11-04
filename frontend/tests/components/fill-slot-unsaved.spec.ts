// The fill-slot sheet's "New thing" form asks before it throws a typed new
// Thing away (Rei r1 on #61); picking an existing Thing loses nothing.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider } from 'naive-ui'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  slotCandidates: vi.fn(async () => ({ inside: [], accepted: [], others: [] })),
  getClass: vi.fn(),
  createThing: vi.fn(),
  moveThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import FillSlotModal from '../../src/components/FillSlotModal.vue'

const thing = { id: 't-server', name: 'eva-02' }
const field = {
  id: 'f-psu',
  name: 'PSU',
  type: 'item',
  slot: { accepts_class: null, min: 1, max: 1, count: 0 },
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
      h(NDialogProvider, null, () =>
        h(FillSlotModal, {
          show: show.value,
          thing,
          field,
          className: 'Server',
          'onUpdate:show': (value: boolean) => (show.value = value),
        }),
      ),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

function buttonNamed(label: string) {
  const button = [...document.body.querySelectorAll('button')].findLast(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  return button as HTMLButtonElement
}

async function click(label: string) {
  buttonNamed(label).click()
  await flushPromises()
}

async function typeName(value: string) {
  const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith('Name'),
  )
  const input = field?.querySelector('input')
  if (!input) throw new Error('no Name field')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

const question = () =>
  document.querySelector('.ik-confirm[open] .ik-confirm__title')?.textContent?.trim() ?? null

describe('unsaved changes in the fill-slot sheet', () => {
  it('closes at once while picking an existing thing', async () => {
    await open()
    await click('Cancel')
    expect(question()).toBeNull()
    expect(show.value).toBe(false)
  })

  it('asks once a new thing has a name; Keep editing keeps it', async () => {
    await open()
    await click('New thing')
    await typeName('Corsair SF750')
    await click('Cancel')
    expect(question()).toBe('Discard changes?')
    await click('Keep editing')
    expect(show.value).toBe(true)
    expect(
      [...document.body.querySelectorAll('input')].some((input) => input.value === 'Corsair SF750'),
    ).toBe(true)
  })

  // One ask per open here: happy-dom never ends the question's leave
  // transition, so a second ask on the same open stays with the kit's browser tests.
  it('Discard closes without adding the thing', async () => {
    await open()
    await click('New thing')
    await typeName('Corsair SF750')
    await click('Cancel')
    expect(question()).toBe('Discard changes?')
    await click('Discard')
    expect(show.value).toBe(false)
    expect(api.createThing).not.toHaveBeenCalled()
  })
})
