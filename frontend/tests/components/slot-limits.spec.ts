// The slots dialog: what it sends for a Required count that was cleared.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  setSlotLimits: vi.fn(async () => ({})),
  clearSlotLimits: vi.fn(async () => ({})),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import SlotLimitsModal from '../../src/components/SlotLimitsModal.vue'
import { pressSaveKey } from './save-key'

const BOARD = '019f0000-0000-7000-8000-0000000000b1'
const PSU = '019f0000-0000-7000-8000-0000000000e7'
const board = { id: BOARD, name: 'Board' }
const server = {
  id: '019f0000-0000-7000-8000-0000000000e5',
  name: 'Server',
  description: null,
  fields: [
    {
      id: PSU,
      name: 'PSU',
      type: 'item',
      unit: null,
      required: false,
      value: null,
      missing: false,
      slot: {
        min: 2,
        max: null,
        class_min: 1,
        class_max: null,
        overridden: true,
        count: 0,
        missing: 2,
        free: null,
        accepts_classes: [],
        children: [],
        off_class_ids: [],
      },
    },
  ],
}

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openDialog() {
  wrapper = mount(SlotLimitsModal, {
    props: { show: false, thing: board as never, block: server as never },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

async function press(label: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await flushPromises()
}

describe('the Required count', () => {
  it('cleared, stays empty in the field and saves as 0', async () => {
    await openDialog()
    const required = document.body.querySelector<HTMLInputElement>('[aria-label="Required count"]')
    if (!required) throw new Error('no Required count')
    expect(required.value).toBe('2')
    required.value = ''
    required.dispatchEvent(new Event('input'))
    await flushPromises()
    expect(required.value).toBe('')

    await press('Save')
    expect(api.setSlotLimits).toHaveBeenCalledExactlyOnceWith(BOARD, PSU, { min: 0, max: null })
    expect(api.clearSlotLimits).not.toHaveBeenCalled()
    expect(wrapper?.emitted('saved')).toHaveLength(1)
  })
})

describe('Ctrl+S', () => {
  it('saves a change as Save does, and saves nothing while nothing changed', async () => {
    await openDialog()
    const required = document.body.querySelector<HTMLInputElement>('[aria-label="Required count"]')
    expect(await pressSaveKey(required)).toBe(true)
    expect(api.setSlotLimits).not.toHaveBeenCalled()
    required!.value = '3'
    required!.dispatchEvent(new Event('input'))
    await flushPromises()
    await pressSaveKey(required)
    expect(api.setSlotLimits).toHaveBeenCalledExactlyOnceWith(BOARD, PSU, { min: 3, max: null })
  })
})
