// Mark done and Buy more opened before the workspace's settings have answered:
// what is typed meanwhile stays, and only the currency follows the settings.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  settings: vi.fn(),
  documents: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { workspaceStore } from '../../src/api/client'
import MaintenanceModal from '../../src/components/MaintenanceModal.vue'
import PurchaseModal from '../../src/components/PurchaseModal.vue'
import { LAMP } from './thing-page-support'

const later = <T>() => {
  let done = (_: T) => {}
  let fail = (_: unknown) => {}
  const p = new Promise<T>((yes, no) => {
    done = yes
    fail = no
  })
  return { p, done, fail }
}
const SETTINGS = {
  default_currency: 'PLN',
  warranty_soon_days: 30,
  warranty_ended_days: 7,
  default_search: '',
  default_classes: [],
}
let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  setActivePinia(createPinia())
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  } as never)
  api.documents.mockResolvedValue({ items: [] })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it('Mark done keeps what is typed while the workspace settings are still loading', async () => {
  const slow = later<unknown>()
  api.settings.mockReturnValue(slow.p)
  wrapper = mount(MaintenanceModal, {
    props: {
      thingId: LAMP,
      mode: 'done',
      show: false,
      entry: {
        id: 'e',
        title: 'Oil',
        scheduled_on: '2026-12-01',
        done_on: null,
        cost: null,
        currency: null,
        notes: null,
      } as never,
    },
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  })
  await wrapper.setProps({ show: true })
  await flushPromises()
  const notes = document.querySelector<HTMLTextAreaElement>('textarea')!
  notes.value = 'Used 5W-30'
  notes.dispatchEvent(new Event('input'))
  await flushPromises()
  slow.done(SETTINGS)
  await flushPromises()
  expect(document.querySelector<HTMLTextAreaElement>('textarea')!.value).toBe('Used 5W-30')
})

it('Buy more keeps what is typed while the workspace settings are still loading', async () => {
  const slow = later<unknown>()
  api.settings.mockReturnValue(slow.p)
  wrapper = mount(PurchaseModal, {
    props: { thingId: LAMP, thingQuantity: 1, show: true },
    global: { plugins: [createPinia()] },
    attachTo: document.body,
  })
  await flushPromises()
  const input = [...document.querySelectorAll<HTMLInputElement>('input')].find(
    (one) => one.inputMode === 'decimal' || /price/i.test(one.getAttribute('aria-label') ?? ''),
  )!
  input.value = '12.50'
  input.dispatchEvent(new Event('input'))
  await flushPromises()
  slow.done(SETTINGS)
  await flushPromises()
  expect(input.value).toBe('12.50')
  // The workspace's currency, late, is the form's.
  expect(document.querySelector('dialog')?.innerHTML).toContain('PLN')
})
