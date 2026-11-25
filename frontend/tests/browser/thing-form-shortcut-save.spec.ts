// The Thing form saved with Ctrl+Enter, as a user does from a field: on
// success the dialog closes and the focus is back on the button that opened
// it, with no ring (a Tab after it rings); a number field holding no number
// keeps the dialog open with the focus in that field and its error under it,
// named in the notice under the form, whether the form or the server found
// it. Run in Chromium, where focus, `:focus-visible` and the native <dialog>
// behave as they do for the user.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { ApiError } from '@inator/ui-kit/api'
import { installInputModality, installSubmitShortcut } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent, h, ref } from 'vue'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { userEvent } from 'vitest/browser'

const api = vi.hoisted(() => ({
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'UAH' })),
  // The Edit form lists the Thing's photos.
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import ThingFormModal from '../../src/components/ThingFormModal.vue'

const CAPACITY = 'f-capacity'
const disk = {
  id: 't-disk',
  parent_id: null,
  name: 'WD Red NAS 4TB',
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: null,
  model: null,
  serial_number: null,
  purchased_at: null,
  price: null,
  currency: null,
  vendor: null,
  warranty_until: null,
  tags: [],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [{ id: 'c-hdd', name: 'HDD' }],
  missing_required: [],
  applied_classes: [
    {
      id: 'c-hdd',
      name: 'HDD',
      description: null,
      fields: [
        {
          id: CAPACITY,
          name: 'Capacity',
          type: 'number',
          unit: 'GB',
          required: true,
          value: '4096',
          missing: false,
          slot: null,
        },
      ],
    },
  ],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: false,
  slot: null,
  created_at: '2026-11-18T10:00:00Z',
  updated_at: '2026-11-18T10:00:00Z',
} as unknown as Thing

// The Thing page as far as it matters here: the part's pencil opens the form.
const Page = defineComponent({
  setup() {
    const show = ref(false)
    return () => [
      h(
        'button',
        {
          id: 'pencil',
          type: 'button',
          'aria-label': 'Edit HDD',
          onClick: () => (show.value = true),
        },
        '✎',
      ),
      // The next control on the page, for a Tab to go to and back from.
      h('button', { id: 'next', type: 'button' }, 'Next'),
      h(ThingFormModal, {
        show: show.value,
        'onUpdate:show': (v: boolean) => (show.value = v),
        thing: disk,
      }),
    ]
  },
})

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  // The frame (AppScaffold) installs these for every page.
  installInputModality()
  installSubmitShortcut()
  api.updateThing.mockReset()
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const capacity = () =>
  document.querySelector<HTMLInputElement>(`[data-focus="field:${CAPACITY}"] input`)!
const active = () => document.activeElement as HTMLElement
const fieldError = () =>
  document.querySelector(`[data-focus="field:${CAPACITY}"]`)?.textContent ?? ''
const notice = () => document.querySelector<HTMLElement>('dialog[open] .ik-notice')
// Saved from another field than the one in error: the Name.
const saveFromName = async () => {
  await userEvent.click(document.querySelector<HTMLInputElement>('[data-focus="name"] input')!)
  await userEvent.keyboard('{Control>}{Enter}{/Control}')
}

async function openAndType(text: string) {
  wrapper = mount(Page, { attachTo: document.body, global: { plugins: [createPinia()] } })
  await userEvent.click(document.querySelector('#pencil')!)
  await expect.poll(() => document.querySelector('dialog[open]') && capacity()).toBeTruthy()
  await flushPromises()
  await userEvent.click(capacity())
  await userEvent.keyboard('{Control>}a{/Control}{Backspace}')
  await userEvent.keyboard(text)
}

it('saved with Ctrl+Enter, gives the focus back to the pencil unringed; a Tab after it rings', async () => {
  api.updateThing.mockResolvedValue(disk)
  await openAndType('8192')
  await userEvent.keyboard('{Control>}{Enter}{/Control}')
  await expect.poll(() => !document.querySelector('dialog[open]') && active().id).toBe('pencil')
  expect(api.updateThing).toHaveBeenCalledTimes(1)
  expect(active().matches(':focus-visible')).toBe(false)
  await userEvent.keyboard('{Tab}{Shift>}{Tab}{/Shift}')
  expect(active().id).toBe('pencil')
  expect(active().matches(':focus-visible')).toBe(true)
})

it('a number that is no number: focus in that field, its error under it and named in the notice; nothing sent', async () => {
  await openAndType('4096s')
  await saveFromName()
  await expect.poll(() => fieldError()).toContain('Capacity (GB) must be a number')
  await expect.poll(() => active()).toBe(capacity())
  expect(capacity().getAttribute('aria-invalid')).toBe('true')
  expect(notice()?.textContent).toContain('Capacity (GB) must be a number')
  expect(notice()?.contains(active())).toBe(false)
  expect(api.updateThing).not.toHaveBeenCalled()
  // Corrected, the error goes as it is typed.
  await userEvent.keyboard('{Backspace}')
  await expect.poll(() => fieldError()).not.toContain('must be a number')
})

it('a number the server refuses (its 422 names the field by id) is said and focused at that field', async () => {
  api.updateThing.mockRejectedValueOnce(
    new ApiError(
      new Response(null, { status: 422 }),
      'Unprocessable',
      {
        detail: {
          code: 'thing.invalid_number',
          message: 'The value of a number field must be a number',
          params: { field: 'Capacity', field_id: CAPACITY },
        },
      },
      'PATCH',
    ),
  )
  await openAndType('1e30')
  await saveFromName()
  await expect.poll(() => fieldError()).toContain('Capacity (GB) must be a number')
  await expect.poll(() => active()).toBe(capacity())
  expect(notice()?.textContent).toContain('Capacity (GB) must be a number')
  expect(notice()?.textContent).not.toContain('The value of a number field')
  // A new value is the server's to judge again: its error goes.
  await userEvent.keyboard('{Backspace}')
  await expect.poll(() => fieldError()).not.toContain('must be a number')
})
