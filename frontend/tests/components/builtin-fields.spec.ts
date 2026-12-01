// What a workspace changes in Details and Purchase & warranty: custom fields
// after the built-in ones, on the Thing page and in the Edit form; hidden
// built-in fields, gone from both (their values stay); and the built-in
// class page that edits them.
import { clearToasts, Toaster } from '@inator/ui-kit/v2'
import { ApiError } from '@inator/ui-kit/api'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const CAMERA = '019f0000-0000-7000-8000-0000000000c1'
const firmware = {
  id: 'f-firmware',
  name: 'Firmware',
  type: 'text',
  unit: null,
  required: false,
  value: '2.10',
  missing: false,
  slot: null,
}
const weight = {
  id: 'f-weight',
  name: 'Weight',
  type: 'number',
  unit: 'kg',
  required: false,
  value: null,
  missing: false,
  slot: null,
}
const camera = {
  id: CAMERA,
  parent_id: null,
  name: 'Camera',
  asset_id: null,
  asset_label: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Sony',
  model: 'A7 III',
  serial_number: 'SN-42',
  purchased_at: '2024-03-02',
  price: '1299.00',
  currency: 'USD',
  vendor: 'Rozetka',
  warranty_until: '2099-03-02',
  tags: [],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  purchase_shown: true,
  hidden_fields: ['serial_number'],
  builtin_fields: { details: [firmware], purchase: [weight] },
  slot: null,
  cover: null,
  contents_value: { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 },
  photos_count: 0,
  documents_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const stored = (field: typeof firmware, values_count: number) => ({
  id: field.id,
  name: field.name,
  type: field.type,
  unit: field.unit,
  required: field.required,
  min: 0,
  max: null,
  accepts_classes: [],
  values_count,
  slotted_count: 0,
})
const details = {
  key: 'details',
  name: 'Details',
  things_count: 12,
  fields: [
    { key: 'manufacturer', name: 'Manufacturer', type: 'text', hideable: true, hidden: false },
    { key: 'model', name: 'Model', type: 'text', hideable: true, hidden: false },
    { key: 'serial_number', name: 'Serial number', type: 'text', hideable: true, hidden: false },
    { key: 'quantity', name: 'Quantity', type: 'number', hideable: false, hidden: false },
  ],
  custom_fields: [stored(firmware, 3)],
}

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  builtinClasses: vi.fn(),
  updateBuiltinClass: vi.fn(),
  updateThing: vi.fn(),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  placeTree: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import BuiltinClassView from '../../src/views/classes/BuiltinClassView.vue'
import ThingView from '../../src/views/things/ThingView.vue'
import { pressSaveKey } from './save-key'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  vi.clearAllMocks()
  api.builtinClasses.mockResolvedValue({ items: [details] })
})

afterEach(() => {
  clearToasts()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** Turns the page's "Edit mode" switch on: the cards' pencils and empty fields show in it. */
async function editMode() {
  const toggle = document.body.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')
  if (!toggle) return
  if (toggle.getAttribute('aria-checked') !== 'true') {
    toggle.click()
    await flushPromises()
  }
}

async function open(path: string, thing: Record<string, unknown> = camera) {
  api.getThing.mockResolvedValue({ ...thing })
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/classes/built-in/:block', component: BuiltinClassView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    { components: { Toaster }, template: '<router-view /><Toaster />' },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  await editMode()
}

async function click(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

const button = (label: string) =>
  [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === label)

/** A card of the page by its title, as text. */
function card(title: string): string {
  const found = [...document.body.querySelectorAll('.ik-card')].find(
    (node) => node.querySelector('.ik-card__title')?.textContent?.trim() === title,
  )
  return (found?.textContent ?? '').replace(/\s+/g, ' ')
}

async function type(label: string, value: string) {
  const field = [...document.body.querySelectorAll('.inator-form-field, .ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  const input = field?.querySelector('input')
  if (!input) throw new Error(`no ${label} input`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

/** The input of the `n`th custom field's name on the built-in class page. */
const fieldName = (n: number) => {
  const found = document.body.querySelector(`[aria-label="Field ${n} name"]`)
  const input = found instanceof HTMLInputElement ? found : found?.querySelector('input')
  if (!input) throw new Error(`no field ${n}`)
  return input
}

async function rename(n: number, value: string) {
  const input = fieldName(n)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

const labels = () =>
  [...document.body.querySelectorAll('.inator-form-field__label, .ik-field__label')].map(
    (node) => node.textContent?.trim() ?? '',
  )

describe('the Thing page', () => {
  it('shows custom fields in their built-in card and leaves hidden fields out', async () => {
    await open(`/things/${CAMERA}`)
    expect(card('Details')).toMatch(/Firmware\s*2\.10/)
    expect(card('Details')).toMatch(/Manufacturer\s*Sony/)
    // The hidden serial number is nowhere, though the Thing has one.
    expect(document.body.textContent).not.toContain('SN-42')
    expect(document.body.textContent).not.toContain('Serial number')
    // Weight has no value: in edit mode it shows as a tap to set.
    expect(card('Purchase & warranty')).toMatch(/Weight\s*tap to set/)
    expect(card('Purchase & warranty')).toContain('Warranty')
    expect(document.body.querySelector('.t-warranty')).not.toBeNull()
  })

  it('follows a price with its line total when there is more than one', async () => {
    await open(`/things/${CAMERA}`, { ...camera, quantity: 3 })
    expect(card('Purchase & warranty')).toMatch(/Price\s*\$1,299 × 3 = \$3,897/)
  })

  it("shows a single piece's price alone", async () => {
    await open(`/things/${CAMERA}`)
    expect(card('Purchase & warranty')).toMatch(/Price\s*\$1,299(?! ×)/)
  })

  it('drops hidden maker and warranty from Details and the warranty badge', async () => {
    await open(`/things/${CAMERA}`, {
      ...camera,
      hidden_fields: ['manufacturer', 'warranty_until'],
    })
    expect(card('Details')).toMatch(/Model\s*A7 III/)
    expect(card('Details')).not.toContain('Manufacturer')
    expect(card('Purchase & warranty')).not.toContain('Warranty')
    expect(document.body.querySelector('.t-warranty')).toBeNull()
  })
})

describe('the Edit form', () => {
  async function openForm(thing: Record<string, unknown> = camera) {
    wrapper = mount(ThingFormModal, {
      props: { show: false, thing },
      attachTo: document.body,
      global: { plugins: [createPinia()], stubs: { transition: false } },
    })
    await wrapper.setProps({ show: true })
    await flushPromises()
  }

  it('fills custom fields after the built-in ones and saves what changed', async () => {
    api.updateThing.mockResolvedValue({ ...camera })
    await openForm()
    expect(labels()).toEqual(
      expect.arrayContaining([
        'Manufacturer optional',
        'Firmware optional',
        'Weight (kg) optional',
      ]),
    )
    expect(labels().indexOf('Firmware optional')).toBeGreaterThan(labels().indexOf('Quantity'))
    expect(labels().some((label) => label.startsWith('Serial number'))).toBe(false)

    await type('Weight', '1.5')
    await click(button('Save'))
    const body = api.updateThing.mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.field_values).toEqual([{ field_id: 'f-weight', value: '1.5' }])
    // The hidden serial number is not sent: it stays as it is.
    expect(body).not.toHaveProperty('serial_number')
  })

  it("counts a removed block's custom values and does not send them", async () => {
    api.updateThing.mockResolvedValue({ ...camera, details_shown: false })
    await openForm()
    await type('Firmware', '3.0')
    const details = [...document.body.querySelectorAll('form .ik-form-section')].find(
      (node) => node.querySelector('.ik-form-section__title')?.textContent === 'Details',
    )
    await click(details?.querySelector('[aria-label="Remove from this thing"]'))
    // Manufacturer, model, the hidden serial number and the firmware.
    expect(document.body.textContent).toContain('Details will be removed · 4 values cleared')

    await click(button('Save'))
    const body = api.updateThing.mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.details_shown).toBe(false)
    expect(body).not.toHaveProperty('field_values')
  })

  it("gives a new Thing the workspace's custom fields and hides what it hides", async () => {
    api.builtinClasses.mockResolvedValue({
      items: [
        {
          ...details,
          fields: details.fields.map((field) => ({ ...field, hidden: field.key === 'model' })),
        },
      ],
    })
    await openForm(null)
    expect(labels()).toContain('Firmware optional')
    expect(labels().some((label) => label.startsWith('Model'))).toBe(false)
  })
})

describe('the built-in class page', () => {
  // The switch named by its label, as a user finds it.
  const switchOf = (name: string) => {
    const label = [...document.body.querySelectorAll('label')].find(
      (node) => node.textContent?.trim() === name,
    )
    const control = label && document.getElementById(label.htmlFor)
    return control?.getAttribute('role') === 'switch' ? control : undefined
  }

  it('hides a field and adds one in one save', async () => {
    api.updateBuiltinClass.mockImplementation(async () => details)
    await open('/classes/built-in/details')
    expect(button('Save changes')?.hasAttribute('disabled')).toBe(true)
    // Quantity counts: it cannot be switched off.
    expect(switchOf('Quantity')?.hasAttribute('disabled')).toBe(true)
    expect(document.body.textContent).toContain('Always shown: counts use it')
    await click(switchOf('Quantity'))

    await click(switchOf('Serial number'))
    expect(document.body.textContent).toContain('Hidden · values kept')
    await click(document.body.querySelector('.c-add .ik-row__main'))
    await rename(2, 'Colour')
    await click(button('Save changes'))

    expect(api.updateBuiltinClass).toHaveBeenCalledWith('details', {
      hidden_fields: ['serial_number'],
      fields: [
        {
          id: 'f-firmware',
          name: 'Firmware',
          type: 'text',
          unit: null,
          required: false,
          default: null,
          follows: null,
        },
        { name: 'Colour', type: 'text', unit: null, required: false, default: null, follows: null },
      ],
      // The new field at the end of the block's order, the built-in ones Quantity first.
      order: ['quantity', 'manufacturer', 'model', 'serial_number', 0, 1],
    })
  })

  it('Ctrl+S saves the class as Save changes does, and nothing while unchanged', async () => {
    api.updateBuiltinClass.mockImplementation(async () => details)
    await open('/classes/built-in/details')
    expect(await pressSaveKey(switchOf('Serial number'))).toBe(true)
    expect(api.updateBuiltinClass).not.toHaveBeenCalled()
    await click(switchOf('Serial number'))
    await pressSaveKey(switchOf('Serial number'))
    expect(api.updateBuiltinClass).toHaveBeenCalledOnce()
    expect(api.updateBuiltinClass.mock.calls[0]?.[1]).toMatchObject({
      hidden_fields: ['serial_number'],
    })
  })

  it('asks before deleting a custom field with values, and refuses a built-in name', async () => {
    api.updateBuiltinClass.mockImplementation(async () => ({ ...details, custom_fields: [] }))
    await open('/classes/built-in/details')
    await rename(1, 'model')
    await click(button('Save changes'))
    expect(document.body.textContent).toContain('A built-in field has this name')
    expect(api.updateBuiltinClass).not.toHaveBeenCalled()
    // Said where the user is too, wherever the page is scrolled.
    expect(
      [...document.body.querySelectorAll('.ik-toast__text')].map((el) => el.textContent?.trim()),
    ).toEqual(['Not saved. Field model: A built-in field has this name'])

    await rename(1, 'Firmware')
    const trigger = document.body.querySelector('[aria-label="Field actions"]')
    await click(trigger)
    // The menu this button controls: every field row has one.
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    await click(
      [...(menu?.querySelectorAll('[role="menuitem"]') ?? [])].find(
        (option) => option.textContent?.trim() === 'Delete field',
      ),
    )
    await click(button('Save changes'))
    expect(document.body.textContent).toContain('Remove fields in use?')
    expect(document.body.textContent).toContain('3 values are archived')
    expect(api.updateBuiltinClass).not.toHaveBeenCalled()
    await click(button('Save and remove'))
    expect(api.updateBuiltinClass).toHaveBeenCalledWith('details', {
      hidden_fields: [],
      fields: [],
      order: ['quantity', 'manufacturer', 'model', 'serial_number'],
    })
  })
  it('refused Save pressed again says it once, not a pile of the same toast', async () => {
    await open('/classes/built-in/details')
    await rename(1, 'model')

    await click(button('Save changes'))
    await click(button('Save changes'))
    await click(button('Save changes'))

    expect(api.updateBuiltinClass).not.toHaveBeenCalled()
    expect(
      [...document.body.querySelectorAll('.ik-toast__text')].map((el) => el.textContent?.trim()),
    ).toEqual(['Not saved. Field model: A built-in field has this name'])
  })

  it('a refused Save pressed again says it once, not a pile of the same toast', async () => {
    await open('/classes/built-in/details')
    await rename(1, 'model')
    await click(button('Save changes'))
    await click(button('Save changes'))
    await click(button('Save changes'))
    expect(api.updateBuiltinClass).not.toHaveBeenCalled()
    expect(
      [...document.body.querySelectorAll('.ik-toast__text')].map((el) => el.textContent?.trim()),
    ).toEqual(['Not saved. Field model: A built-in field has this name'])
  })

  it('sends the block as it read it, and on a change meanwhile shows it as it is now', async () => {
    const read = { ...details, updated_at: '2026-11-19T10:00:00.123456Z' }
    // Another tab added BIOS, which Things fill, after this page read the block.
    const now = {
      ...details,
      updated_at: '2026-11-19T10:05:00.654321Z',
      custom_fields: [stored(firmware, 3), { ...stored(weight, 2), id: 'f-bios', name: 'BIOS' }],
    }
    api.builtinClasses.mockResolvedValueOnce({ items: [read] }).mockResolvedValue({ items: [now] })
    api.updateBuiltinClass.mockRejectedValue(
      new ApiError(
        new Response(null, { status: 409 }),
        'The class changed meanwhile: it is not the one this was edited from',
        { detail: { code: 'class.stale', message: 'The class changed meanwhile' } },
        'PUT',
      ),
    )
    await open('/classes/built-in/details')
    await click(switchOf('Serial number'))
    await click(button('Save changes'))

    expect(api.updateBuiltinClass).toHaveBeenCalledWith(
      'details',
      expect.objectContaining({ updated_at: '2026-11-19T10:00:00.123456Z' }),
    )
    expect(api.builtinClasses).toHaveBeenCalledTimes(2)
    expect(document.body.querySelector('.ik-notice--error')?.textContent).toContain(
      'Someone changed this class meanwhile: here it is as it is now. Your changes were not saved.',
    )
    const names = [...document.body.querySelectorAll('input')].map((input) => input.value)
    expect(names).toContain('BIOS')
    // The form is the block as it is now: nothing to save, Serial number shown again.
    expect(button('Save changes')?.hasAttribute('disabled')).toBe(true)
    expect(document.body.textContent).not.toContain('Hidden · values kept')
  })
  // Misaka, 2026-11-29: Copy or follow takes "a field of any class": on a
  // built-in class's page, a custom class's fields are sources too.
  it('copies and follows a field of a custom class', async () => {
    api.classes.mockResolvedValue({
      items: [
        {
          id: 'c-gadget',
          name: 'Gadget',
          description: null,
          fields: [{ ...stored(firmware, 0), id: 'f-shop', name: 'Shop', follows: null }],
          things_count: 0,
          created_at: '2026-10-19T10:00:00Z',
          updated_at: '2026-10-19T10:00:00Z',
        },
      ],
    })
    api.updateBuiltinClass.mockImplementation(async () => details)
    await open('/classes/built-in/details')
    async function openSource(index: number) {
      const trigger = document.body.querySelectorAll<HTMLElement>(
        'button.ik-action-menu__trigger[aria-label="Field actions"]',
      )[index]
      await click(trigger)
      await click(
        [
          ...(document
            .getElementById(trigger?.getAttribute('aria-controls') ?? '')
            ?.querySelectorAll('[role="menuitem"]') ?? []),
        ].find((item) => item.textContent?.trim() === 'Copy or follow…'),
      )
      const from = document.body.querySelector<HTMLSelectElement>(
        '[aria-label="Copy or follow from"]',
      )
      if (!from) throw new Error('no Copy or follow')
      const groups: Record<string, string[]> = Object.fromEntries(
        [...from.querySelectorAll('optgroup')].map((group) => [
          group.label,
          [...group.querySelectorAll('option')].map((option) => option.text),
        ]),
      )
      return { from, groups }
    }

    // A field just added: the block's own saved field once, beside its built-in ones.
    await click(document.body.querySelector('.c-add .ik-row__main'))
    await rename(2, 'Batch')
    expect((await openSource(1)).groups.Details).toEqual([
      'Details → Firmware',
      'Details → Manufacturer',
      'Details → Model',
      'Details → Serial number',
    ])
    await click(button('Cancel'))

    const { from, groups } = await openSource(0)
    expect(groups.Gadget).toEqual(['Gadget → Shop'])
    from.value = [...from.options].find((option) => option.text === 'Gadget → Shop')?.value ?? ''
    from.dispatchEvent(new Event('change'))
    await flushPromises()
    for (const name of ['Copy values now', 'Follow'])
      await click(
        [...document.body.querySelectorAll('.ik-toggle-field')]
          .find(
            (node) => node.querySelector('.ik-toggle-field__label')?.textContent?.trim() === name,
          )
          ?.querySelector('input'),
      )
    await click(button('Done'))
    await click(button('Save changes'))
    expect(api.updateBuiltinClass.mock.calls[0]?.[1].fields[0]).toMatchObject({
      id: 'f-firmware',
      follows: { field_id: 'f-shop', column: null },
      copy_values_from: { field_id: 'f-shop', column: null },
    })
  })
})
