// A counted thing's − and + in a list: the count shows at once, one request
// at a time per thing, the last count pressed is the one saved; a refusal
// puts back what the server holds and says why, naming the thing.
import { clearToasts, toasts as toastQueue } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, shallowRef } from 'vue'

const api = vi.hoisted(() => ({ updateThing: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { ApiError } from '@inator3000/ui-kit/api'
import QuantitySteps from '../../src/components/QuantitySteps.vue'
import { useQuantitySteps } from '../../src/lib/quantitySteps'

const FUSE = { id: '019f0000-0000-7000-8000-0000000000f1', name: 'Fuse', quantity: 2 }

let wrapper: ReturnType<typeof mount> | undefined
// The rows as a list holds them: not deeply reactive.
const rows = shallowRef([{ ...FUSE }])

function open() {
  wrapper = mount(
    defineComponent({
      setup() {
        const steps = useQuantitySteps()
        return () =>
          rows.value.map((row) =>
            h(QuantitySteps, {
              quantity: steps.count(row),
              name: row.name,
              onStep: (next: number) => steps.step(row, next),
            }),
          )
      },
    }),
    { attachTo: document.body },
  )
}

const press = async (label: string) => {
  document.body.querySelector<HTMLButtonElement>(`button[aria-label="${label}"]`)?.click()
  await flushPromises()
}
const shown = () => document.body.querySelector('.t-steps__count')?.textContent?.trim()

beforeEach(() => {
  rows.value = [{ ...FUSE }]
  api.updateThing.mockReset()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  clearToasts()
  document.body.innerHTML = ''
})

describe('a counted thing stepped in a list', () => {
  it('shows each press at once and sends the last count once the first is answered', async () => {
    const answers: Array<() => void> = []
    api.updateThing.mockImplementation(
      (id: string, patch: { quantity: number }) =>
        new Promise((done) => answers.push(() => done({ ...FUSE, id, quantity: patch.quantity }))),
    )
    open()
    await press('One more Fuse')
    await press('One more Fuse')
    await press('One more Fuse')

    expect(shown()).toBe('5')
    expect(api.updateThing.mock.calls.map((call) => call[1])).toEqual([{ quantity: 3 }])
    answers.shift()?.()
    await flushPromises()
    expect(api.updateThing.mock.calls.map((call) => call[1])).toEqual([
      { quantity: 3 },
      { quantity: 5 },
    ])
    answers.shift()?.()
    await flushPromises()
    expect(shown()).toBe('5')
  })

  it('puts back the count the server holds and says why, naming the thing', async () => {
    api.updateThing.mockRejectedValue(
      new ApiError(403, 'Forbidden', {
        detail: {
          code: 'workspace.forbidden',
          message: 'Workspace role does not permit this operation',
        },
      }),
    )
    open()
    await press('One fewer Fuse')

    expect(shown()).toBe('2')
    expect(toastQueue.map((toast) => toast.text).join(' ')).toContain('Fuse: ')
  })

  it('shows a row read again with its own count', async () => {
    api.updateThing.mockImplementation(async (id: string, patch: { quantity: number }) => ({
      ...FUSE,
      id,
      quantity: patch.quantity,
    }))
    open()
    await press('One fewer Fuse')
    expect(shown()).toBe('1')

    rows.value = [{ ...FUSE, quantity: 9 }]
    await flushPromises()
    expect(shown()).toBe('9')
  })

  it('goes down to 0 and no further', async () => {
    rows.value = [{ ...FUSE, quantity: 0 }]
    open()
    const fewer = document.body.querySelector<HTMLButtonElement>(
      'button[aria-label="One fewer Fuse"]',
    )
    expect(fewer?.disabled).toBe(true)
  })
})
