// The Thing form asks before it throws typed changes away (audit C2): Escape,
// the dim area, a swipe of the sheet or Cancel ask "Discard changes?" once
// something was changed, and close at once when nothing was.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider } from 'naive-ui'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'

const lamp = {
  id: 't-lamp',
  parent_id: null,
  name: 'Lamp',
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'IKEA',
  model: null,
  serial_number: null,
  purchased_at: '2026-01-10',
  price: '20.00',
  currency: 'EUR',
  vendor: null,
  warranty_until: null,
  tags: ['desk'],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}

const show = ref(false)
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(thing: Record<string, unknown> | null) {
  show.value = false
  const Host = defineComponent({
    setup: () => () =>
      h(NDialogProvider, null, () =>
        h(ThingFormModal, {
          show: show.value,
          thing,
          'onUpdate:show': (value: boolean) => (show.value = value),
        }),
      ),
  })
  wrapper = mount(Host, { attachTo: document.body })
  show.value = true
  await flushPromises()
}

function inputNear(label: string): HTMLInputElement | null | undefined {
  const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return field?.querySelector('input')
}

async function type(label: string, value: string) {
  const input = inputNear(label)
  if (!input) throw new Error(`no ${label} field`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

/** Escape on a native dialog: the browser fires `cancel` on it. */
async function pressEscape() {
  const dialog = document.querySelector('dialog.ik-modal[open]')
  if (!dialog) throw new Error('no open form')
  dialog.dispatchEvent(new Event('cancel', { cancelable: true }))
  await flushPromises()
}

function buttonNamed(label: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  return button
}

async function click(label: string) {
  buttonNamed(label).click()
  await flushPromises()
}

const question = () =>
  document.querySelector('.ik-confirm[open] .ik-confirm__title')?.textContent?.trim() ?? null

describe('unsaved changes in the Thing form', () => {
  it('closes at once on Escape when nothing was changed', async () => {
    await openForm(lamp)
    await pressEscape()
    expect(question()).toBeNull()
    expect(show.value).toBe(false)
  })

  it('asks on Escape after a field was typed into; Keep editing keeps what was typed', async () => {
    await openForm(lamp)
    await type('Name', 'Desk lamp')
    await pressEscape()
    expect(question()).toBe('Discard changes?')
    expect(show.value).toBe(true)

    await click('Keep editing')
    expect(show.value).toBe(true)
    expect(inputNear('Name')?.value).toBe('Desk lamp')
  })

  it('asks on Cancel too, and Discard closes the form without saving', async () => {
    await openForm(lamp)
    await type('Name', 'Desk lamp')
    await click('Cancel')
    expect(question()).toBe('Discard changes?')

    await click('Discard')
    expect(show.value).toBe(false)
    expect(api.updateThing).not.toHaveBeenCalled()
  })

  it('a field that was empty, typed into and emptied again is no change', async () => {
    const colour = { id: 'f-colour', name: 'Colour', type: 'text', unit: null, required: false }
    await openForm({
      ...lamp,
      builtin_fields: { details: [{ ...colour, value: null }], purchase: [] },
    })
    await type('Colour', 'Brass')
    await type('Colour', '')
    await pressEscape()
    expect(question()).toBeNull()
    expect(show.value).toBe(false)
  })

  it('a new Thing: the workspace currency arriving after the form opened is not a change', async () => {
    let answer: (value: { default_currency: string }) => void = () => {}
    api.settings.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    await openForm(null)
    answer({ default_currency: 'UAH' })
    await flushPromises()
    await click('Cancel')
    expect(question()).toBeNull()
    expect(show.value).toBe(false)
  })
})
