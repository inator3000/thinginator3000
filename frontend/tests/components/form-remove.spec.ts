// The Thing form takes a class off with the × on its block: the block folds to
// a line saying what Save clears, Undo brings it back, Cancel forgets it, and
// Save sends the removal with the other edits in one request.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] as unknown[] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't1', ...body })),
  updateThing: vi.fn(),
  removeClass: vi.fn(),
  applyClass: vi.fn(),
  removeBuiltin: vi.fn(),
  setFieldValues: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'

const display = {
  id: 'c-display',
  name: 'Display',
  description: null,
  fields: [
    {
      id: 'f-size',
      name: 'Size',
      type: 'number',
      unit: null,
      required: false,
      value: '27',
      missing: false,
      slot: null,
    },
    {
      id: 'f-stand',
      name: 'Stand',
      type: 'item',
      unit: null,
      required: false,
      value: null,
      missing: false,
      slot: { count: 1 },
    },
  ],
}
const camera = {
  id: 't-camera',
  parent_id: null,
  name: 'Camera',
  asset_id: null,
  is_place: false,
  status: 'owned',
  quantity: 1,
  manufacturer: 'Sony',
  model: 'ILCE-7M3',
  serial_number: null,
  purchased_at: '2024-03-02',
  price: '1299.00',
  currency: 'USD',
  vendor: 'Rozetka',
  warranty_until: '2027-03-02',
  tags: [],
  notes: null,
  path: [],
  children_count: 0,
  descendants_count: 0,
  slot_field_id: null,
  classes: [{ id: 'c-display', name: 'Display' }],
  missing_required: [],
  applied_classes: [display],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const PURCHASE_KEYS = ['purchased_at', 'price', 'currency', 'vendor', 'warranty_until']
const DETAILS_KEYS = ['manufacturer', 'model', 'serial_number', 'quantity']

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(thing: Record<string, unknown> | null = camera) {
  wrapper = mount(ThingFormModal, { props: { show: false, thing }, attachTo: document.body })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

/** The form's blocks by title; a folded one reads as its line, "+ Undo" for its button. */
function blocks(): string[] {
  return [...document.body.querySelectorAll('form .ik-form-section')].map((card) => {
    const title = card.querySelector('.ik-form-section__title')
    if (title) return title.textContent?.trim() ?? ''
    const undo = [...card.querySelectorAll('button')].find(
      (node) => node.textContent?.trim() === 'Undo',
    )
    const text = (card.textContent ?? '')
      .replace(/Undo\s*$/, '')
      .replace(/\s+/g, ' ')
      .trim()
    return undo ? `${text} + Undo` : text
  })
}

async function removeBlock(title: string) {
  const card = [...document.body.querySelectorAll('form .ik-form-section')].find(
    (node) => node.querySelector('.ik-form-section__title')?.textContent?.trim() === title,
  )
  const button = card?.querySelector<HTMLElement>('[aria-label="Remove from this thing"]')
  if (!button) throw new Error(`no × on ${title}`)
  button.click()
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

async function type(label: string, value: string) {
  const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  const input = field?.querySelector('input')
  if (!input) throw new Error(`no ${label} input`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

describe('the × on a block', () => {
  it('folds Purchase & warranty and Save clears and hides it with the other edits, in one request', async () => {
    api.updateThing.mockResolvedValue({ ...camera, purchase_shown: false })
    await openForm()
    expect(blocks()).toEqual(['Details', 'Display', 'Purchase & warranty', 'Notes & tags'])

    await removeBlock('Purchase & warranty')
    expect(blocks()).toContain('Purchase & warranty will be removed · 4 values cleared + Undo')
    expect(document.body.textContent).not.toContain('Bought on')
    // Nothing is sent before Save.
    expect(api.updateThing).not.toHaveBeenCalled()

    await type('Name', 'Camera body')
    await press('Save')

    expect(api.updateThing).toHaveBeenCalledOnce()
    const [id, body] = api.updateThing.mock.calls[0] ?? []
    expect(id).toBe('t-camera')
    expect(body).toEqual({ name: 'Camera body', purchase_shown: false })
    for (const call of [api.removeBuiltin, api.removeClass, api.applyClass, api.setFieldValues])
      expect(call).not.toHaveBeenCalled()
    expect(wrapper?.emitted('saved')).toHaveLength(1)
  })

  it('says that Details takes quantity back to 1 and sends none of its fields', async () => {
    api.updateThing.mockResolvedValue({ ...camera, details_shown: false })
    await openForm({ ...camera, quantity: 3 })
    await type('Manufacturer', 'Sony Corp')

    await removeBlock('Details')
    expect(blocks()).toContain('Details will be removed · 2 values cleared · quantity → 1 + Undo')
    await press('Save')

    const body = api.updateThing.mock.calls[0]?.[1] as Record<string, unknown>
    expect(body.details_shown).toBe(false)
    for (const key of DETAILS_KEYS) expect(body).not.toHaveProperty(key)
  })

  it('folds an empty block without a count', async () => {
    await openForm({
      ...camera,
      ...Object.fromEntries(PURCHASE_KEYS.map((key) => [key, null])),
    })
    await removeBlock('Purchase & warranty')
    expect(blocks()).toContain('Purchase & warranty will be removed + Undo')
  })

  it('takes a class off in the same request, with what leaves its slots', async () => {
    api.updateThing.mockResolvedValue({ ...camera, classes: [], applied_classes: [] })
    await openForm()
    await removeBlock('Display')
    expect(blocks()).toContain(
      'Display will be removed · 1 value cleared · 1 thing leaves its slots + Undo',
    )
    await press('Save')

    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ remove_class_ids: ['c-display'] })
    expect(api.removeClass).not.toHaveBeenCalled()
  })

  it('Undo brings the block back as it was and Save leaves it', async () => {
    api.updateThing.mockResolvedValue({ ...camera })
    await openForm()
    await type('Shop', 'Comfy')
    await removeBlock('Purchase & warranty')
    await removeBlock('Display')

    await press('Undo')
    await press('Undo')
    expect(blocks()).toEqual(['Details', 'Display', 'Purchase & warranty', 'Notes & tags'])
    expect(document.body.textContent).toContain('Bought on')
    await press('Save')

    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ vendor: 'Comfy' })
  })

  it('Cancel forgets it: the form opens again with the block and nothing is sent', async () => {
    await openForm()
    await removeBlock('Purchase & warranty')
    // A removal is a change: Cancel asks first and Discard closes.
    await press('Cancel')
    expect(
      document.querySelector('.ik-confirm[open] .ik-confirm__title')?.textContent?.trim(),
    ).toBe('Discard changes?')
    await press('Discard')
    expect(wrapper?.emitted('update:show')?.at(-1)).toEqual([false])
    // The page closes the modal and opens it again.
    await wrapper?.setProps({ show: false })
    await wrapper?.setProps({ show: true })
    await flushPromises()

    expect(blocks()).toContain('Purchase & warranty')
    expect(api.updateThing).not.toHaveBeenCalled()
  })

  it('a failed Save keeps the form open with the block still folded', async () => {
    api.updateThing.mockRejectedValue(new Error('Server is busy'))
    await openForm()
    await removeBlock('Purchase & warranty')
    await press('Save')

    expect(wrapper?.emitted('saved')).toBeUndefined()
    expect(blocks()).toContain('Purchase & warranty will be removed · 4 values cleared + Undo')
    expect(document.body.textContent).toContain('Server is busy')
  })
})

describe('a folded block', () => {
  it('is not checked: an invalid price in it does not stop Save', async () => {
    api.updateThing.mockResolvedValue({ ...camera, purchase_shown: false })
    await openForm()
    await type('Price', 'abc')
    await removeBlock('Purchase & warranty')
    await press('Save')

    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({ purchase_shown: false })
  })

  it('is checked again after Undo', async () => {
    await openForm()
    await type('Price', 'abc')
    await removeBlock('Purchase & warranty')
    await press('Undo')
    await press('Save')

    expect(api.updateThing).not.toHaveBeenCalled()
    expect(document.body.textContent).toContain('A price like 149.99')
  })
})

describe('class values in the edit form', () => {
  it('sends only the values that changed, with the rest of the edit', async () => {
    api.updateThing.mockResolvedValue({ ...camera })
    await openForm()
    await type('Size', ' 32 ')
    await press('Save')

    expect(api.updateThing).toHaveBeenCalledOnce()
    expect(api.updateThing.mock.calls[0]?.[1]).toEqual({
      field_values: [{ field_id: 'f-size', value: '32' }],
    })
  })

  // Misaka, 2026-11-29: a class's slots are one line under its fields,
  // "+ 10 slots ⓘ". Which they are and how they work is in its tip, so the
  // form shows no list of slot names in each class.
  it.each([
    [[], '+ 1 slot', 'Stand'],
    [['Mount', 'Strap'], '+ 3 slots', 'Stand, Mount, Strap'],
  ])(
    "says a class's slots %j as one line, with the names in its tip",
    async (more, line, names) => {
      const [size, stand] = display.fields
      const fields = [size, stand, ...more.map((name) => ({ ...stand, id: `f-${name}`, name }))]
      await openForm({ ...camera, applied_classes: [{ ...display, fields }] })

      const trigger = document.querySelector<HTMLButtonElement>('.t-form__slots button')
      expect(trigger?.textContent?.trim()).toBe(line)
      const tip = document.querySelector('.t-form__slots [role="tooltip"]')
      expect(tip?.textContent).toContain(names)
      expect(tip?.textContent).toContain("Filled on the thing's page")
      // The form's own text has none of it.
      const form = document.querySelector('form')!.cloneNode(true) as HTMLElement
      for (const one of form.querySelectorAll('[role="tooltip"]')) one.remove()
      expect(form.textContent).toContain(line)
      expect(form.textContent).not.toContain('Stand')
      expect(form.textContent).not.toContain('Filled on the thing')
    },
  )
})

describe('the add form', () => {
  it('creates the Thing without a block taken off', async () => {
    await openForm(null)
    await type('Name', 'Cable')
    await removeBlock('Details')
    await removeBlock('Purchase & warranty')
    await press('Add thing')

    const body = api.createThing.mock.calls[0]?.[0] as Record<string, unknown>
    expect(body).toMatchObject({ name: 'Cable', details_shown: false, purchase_shown: false })
    for (const key of [...DETAILS_KEYS, ...PURCHASE_KEYS]) expect(body).not.toHaveProperty(key)
  })
})
