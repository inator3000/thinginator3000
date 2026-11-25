// What the add form sends: the place switch and the classes the user picked,
// with the values typed into the fields those classes bring; and how the form
// groups its fields under the Thing page's card titles.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({
    items: [
      {
        id: 'c-display',
        name: 'Display',
        description: null,
        things_count: 0,
        created_at: '2026-10-19T10:00:00Z',
        updated_at: '2026-10-19T10:00:00Z',
        fields: [
          {
            id: 'f-size',
            name: 'Size',
            type: 'number',
            unit: '″',
            required: true,
            min: 0,
            max: null,
            accepts_classes: [],
            values_count: 0,
            slotted_count: 0,
          },
          {
            id: 'f-stand',
            name: 'Stand',
            type: 'item',
            unit: null,
            required: false,
            min: 0,
            max: 1,
            accepts_classes: [],
            values_count: 0,
            slotted_count: 0,
          },
        ],
      },
    ],
  })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(async (body: Record<string, unknown>) => ({ id: 't1', ...body })),
  uploadPhoto: vi.fn(),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  uploadDocument: vi.fn(),
  documents: vi.fn(async () => ({ items: [], limit: 50 })),
  updateThing: vi.fn(),
  removeClass: vi.fn(),
  applyClass: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { clearToasts, Toaster } from '@inator/ui-kit/v2'
import { h } from 'vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => setActivePinia(createPinia()))

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(thing: Record<string, unknown> | null = null) {
  wrapper = mount(ThingFormModal, { props: { show: false, thing }, attachTo: document.body })
  await wrapper.setProps({ show: true })
  await flushPromises()
}

async function type(input: HTMLInputElement | null | undefined, value: string) {
  if (!input) throw new Error('no such input')
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

function inputNear(label: string): HTMLInputElement | null | undefined {
  const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return field?.querySelector('input')
}

async function save(label = 'Add thing') {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
  button?.click()
  await flushPromises()
}

describe('the add form', () => {
  it('sends a place when the place switch is on', async () => {
    await openForm()
    await type(inputNear('Name'), 'Garage')
    document.body.querySelector<HTMLElement>('[role="switch"]')?.click()
    await flushPromises()
    await save()
    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ name: 'Garage', is_place: true })
  })

  it('prices a new thing in the workspace default currency unless another is picked', async () => {
    api.settings.mockResolvedValueOnce({ default_currency: 'UAH' })
    await openForm()
    await type(inputNear('Name'), 'Kettle')
    await type(inputNear('Price'), '1200')
    const currency = wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => node.find('input').attributes('aria-label') === 'Currency')
    expect(currency?.props('modelValue')).toBe('UAH')
    await save()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ price: '1200', currency: 'UAH' })

    api.createThing.mockClear()
    wrapper?.unmount()
    document.body.innerHTML = ''
    await openForm()
    await type(inputNear('Name'), 'Camera')
    await type(inputNear('Price'), '320')
    wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => node.find('input').attributes('aria-label') === 'Currency')
      ?.vm.$emit('update:modelValue', 'USD')
    await flushPromises()
    await save()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({ price: '320', currency: 'USD' })
  })

  it('narrows the currency list to what is typed, by name as well as by code', async () => {
    await openForm()
    const currency = wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => node.find('input').attributes('aria-label') === 'Currency')
    if (!currency) throw new Error('no currency picker')
    expect(currency.findAll('.ik-combo__option').length).toBeGreaterThan(100)
    const rows = () => currency.findAll('.ik-combo__option').map((row) => row.text())
    await currency.find('input').setValue('swedish')
    expect(rows()).toEqual(['SEK · kr · Swedish Krona'])
    await currency.find('input').setValue('sek')
    expect(rows()).toEqual(['SEK · kr · Swedish Krona'])
  })

  it('sends the chosen classes with the values of their fields', async () => {
    await openForm()
    await type(inputNear('Name'), 'LG 27GP850-B')
    const form = wrapper?.findComponent(ThingFormModal)
    // The class picker is the kit's ComboBox: set its model as a pick would.
    const select = form
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => String(node.props('placeholder') ?? '').startsWith('Server'))
    select?.vm.$emit('update:modelValue', ['c-display'])
    await flushPromises()
    // Only the value fields take input: the Stand slot is filled from the Thing's page.
    expect(document.body.textContent).toContain('Size (″)')
    expect(inputNear('Stand')).toBeUndefined()
    await type(inputNear('Size'), ' 27 ')
    await save()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({
      name: 'LG 27GP850-B',
      is_place: false,
      class_ids: ['c-display'],
      field_values: [{ field_id: 'f-size', value: '27' }],
    })
  })
})

describe('photos on a new thing', () => {
  afterEach(() => clearToasts())

  const photo = (name: string) => new File(['jpeg bytes'], name, { type: 'image/jpeg' })
  async function pick(files: File[]) {
    const input = document.body.querySelector<HTMLInputElement>('.ik-field input[type="file"]')
    if (!input) throw new Error('no photo input')
    Object.defineProperty(input, 'files', { value: files, configurable: true })
    input.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('adds the thing, then sends its photos to it, the first first', async () => {
    api.uploadPhoto.mockResolvedValue({})
    await openForm()
    await type(inputNear('Name'), 'Lamp')
    await pick([photo('front.jpg'), photo('back.jpg')])
    expect(document.body.textContent).toContain('front.jpg')

    await save()

    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.uploadPhoto.mock.calls.map(([id, file]) => [id, (file as File).name])).toEqual([
      ['t1', 'front.jpg'],
      ['t1', 'back.jpg'],
    ])
    expect(wrapper?.emitted('saved')).toHaveLength(1)
  })

  it('keeps the thing when a photo fails, and says which one', async () => {
    const toasts = mount(() => h(Toaster), { attachTo: document.body })
    api.uploadPhoto
      .mockRejectedValueOnce(new Error('HEIC is not supported'))
      .mockResolvedValueOnce({})
    await openForm()
    await type(inputNear('Name'), 'Lamp')
    await pick([photo('bad.jpg'), photo('good.jpg')])

    await save()

    // Added once and handed to the page, which opens it; the photo that failed is said.
    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.uploadPhoto).toHaveBeenCalledTimes(2)
    expect(wrapper?.emitted('saved')).toHaveLength(1)
    expect(document.body.textContent).toContain('Lamp was added, but a photo did not go in')
    expect(document.body.textContent).toMatch(
      /did not go in \(bad\.jpg: [^)]*HEIC is not supported\)/,
    )
    expect(document.body.textContent).not.toContain('good.jpg:')
    toasts.unmount()
  })

  it('sends only as many as the thing has room for, and says so once', async () => {
    const toasts = mount(() => h(Toaster), { attachTo: document.body })
    api.photos.mockResolvedValue({ items: [], limit: 2 })
    api.uploadPhoto.mockResolvedValue({})
    await openForm()
    await type(inputNear('Name'), 'Lamp')
    await pick([photo('a.jpg'), photo('b.jpg'), photo('c.jpg')])

    await save()

    expect(api.uploadPhoto).toHaveBeenCalledTimes(2)
    expect(document.body.textContent).toContain('Only 2 more photos fit.')
    expect(wrapper?.emitted('saved')).toHaveLength(1)
    toasts.unmount()
  })

  it('takes photos in the edit form, and no documents', async () => {
    await openForm({
      id: 't-lamp',
      name: 'Lamp',
      applied_classes: [],
      builtin_fields: { details: [], purchase: [] },
      hidden_fields: [],
      tags: [],
      status: 'owned',
      quantity: 1,
      details_shown: true,
      purchase_shown: true,
      classes: [],
      path: [],
    })
    // Photos: the Thing's own, and more to add (thing-form-photos.spec);
    // documents stay the page's once the Thing exists.
    const inputs = [...document.body.querySelectorAll<HTMLInputElement>('input[type="file"]')]
    expect(inputs.length).toBeGreaterThan(0)
    expect(inputs.every((input) => !input.accept.includes('application/pdf'))).toBe(true)
    expect(document.body.textContent).not.toContain('Add documents')
  })
})

describe('documents on a new thing', () => {
  afterEach(() => clearToasts())

  const pdf = (name: string) => new File(['%PDF-1.7'], name, { type: 'application/pdf' })
  const addDocuments = () =>
    [...document.body.querySelectorAll('button')].find(
      (node) => node.textContent?.trim() === '+ Add documents',
    )
  async function openDocuments() {
    addDocuments()?.click()
    await flushPromises()
  }
  async function pickDocuments(files: File[]) {
    const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
      node.textContent?.trim().startsWith('Documents'),
    )
    const input = field?.querySelector<HTMLInputElement>('input[type="file"]')
    if (!input) throw new Error('no documents input')
    Object.defineProperty(input, 'files', { value: files, configurable: true })
    input.dispatchEvent(new Event('change'))
    await flushPromises()
  }

  it('offers a quiet entry under the photos that opens the documents input', async () => {
    await openForm()
    // Folded at first: one text button, no second file input.
    expect(addDocuments()).toBeDefined()
    expect(document.body.querySelectorAll('input[type="file"]')).toHaveLength(1)

    await openDocuments()

    expect(addDocuments()).toBeUndefined()
    expect(document.body.querySelectorAll('input[type="file"]')).toHaveLength(2)
    // Focus goes on to the input's own button, not lost with the entry.
    expect(document.activeElement?.closest('.ik-field')?.textContent).toContain('Documents')
  })

  it('adds the thing, then its photos, then its documents', async () => {
    api.uploadPhoto.mockResolvedValue({})
    api.uploadDocument.mockResolvedValue({})
    await openForm()
    await type(inputNear('Name'), 'Kettle')
    await openDocuments()
    await pickDocuments([pdf('manual.pdf'), pdf('receipt.pdf')])

    await save()

    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.uploadDocument.mock.calls.map(([id, file]) => [id, (file as File).name])).toEqual([
      ['t1', 'manual.pdf'],
      ['t1', 'receipt.pdf'],
    ])
    expect(wrapper?.emitted('saved')).toHaveLength(1)
  })

  it('keeps the thing when a document fails, and says which one', async () => {
    const toasts = mount(() => h(Toaster), { attachTo: document.body })
    api.uploadDocument
      .mockRejectedValueOnce(new Error('Not a PDF, image or text'))
      .mockResolvedValueOnce({})
    await openForm()
    await type(inputNear('Name'), 'Kettle')
    await openDocuments()
    await pickDocuments([pdf('bad.pdf'), pdf('good.pdf')])

    await save()

    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.uploadDocument).toHaveBeenCalledTimes(2)
    expect(wrapper?.emitted('saved')).toHaveLength(1)
    expect(document.body.textContent).toContain('Kettle was added, but a document did not go in')
    expect(document.body.textContent).toMatch(/\(bad\.pdf: [^)]*Not a PDF, image or text\)/)
    toasts.unmount()
  })

  it('sends only as many as the thing has room for, and says so once', async () => {
    const toasts = mount(() => h(Toaster), { attachTo: document.body })
    api.documents.mockResolvedValue({ items: [], limit: 1 })
    api.uploadDocument.mockResolvedValue({})
    await openForm()
    await type(inputNear('Name'), 'Kettle')
    await openDocuments()
    await pickDocuments([pdf('a.pdf'), pdf('b.pdf')])

    await save()

    expect(api.uploadDocument).toHaveBeenCalledOnce()
    expect(document.body.textContent).toContain('Only 1 more document fits.')
    expect(wrapper?.emitted('saved')).toHaveLength(1)
    toasts.unmount()
  })
})

describe('the Link field', () => {
  it('sends where it was bought online, and refuses what is no web address', async () => {
    await openForm()
    await type(inputNear('Name'), 'Kettle')
    const link = inputNear('Link')
    expect(link?.type).toBe('url')

    await type(link, 'javascript:alert(1)')
    await save()
    expect(api.createThing).not.toHaveBeenCalled()
    expect(document.body.querySelector('.ik-field--invalid')?.textContent).toContain(
      'An address starting with http:// or https://',
    )

    await type(link, ' https://rozetka.com.ua/kettle/p123/ ')
    await save()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({
      link: 'https://rozetka.com.ua/kettle/p123/',
    })
  })
})

describe('a Save the form refuses', () => {
  it('scrolls to the first marked field and focuses it', async () => {
    const scrolled: Element[] = []
    vi.spyOn(HTMLElement.prototype, 'scrollIntoView').mockImplementation(function (
      this: HTMLElement,
    ) {
      scrolled.push(this)
    })
    await openForm()
    await type(inputNear('Name'), 'Lamp')
    // Far down the form, under Purchase & warranty.
    await type(inputNear('Price'), 'abc')
    scrolled.length = 0

    await save()

    expect(api.createThing).not.toHaveBeenCalled()
    const marked = document.body.querySelector('.ik-field--invalid')!
    expect(marked.textContent).toContain('Price')
    expect(scrolled).toEqual([marked])
    expect(document.activeElement).toBe(inputNear('Price'))
  })
})

describe('the edit form', () => {
  const display = { id: 'c-display', name: 'Display' }
  const phone = { id: 'c-phone', name: 'Phone' }
  const lamp = {
    id: 't-lamp',
    parent_id: null,
    name: 'Lamp',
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
    classes: [display],
    missing_required: [],
    applied_classes: [{ ...display, description: null, fields: [] }],
    details_shown: true,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
    purchase_shown: true,
    slot: null,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
  }

  it('leaves an emptied quantity empty, and Save asks for at least 1', async () => {
    await openForm(lamp)
    const quantity = inputNear('Quantity')
    expect(quantity?.value).toBe('1')
    await type(quantity, '')
    // Nothing is written back into the cleared field.
    expect(quantity?.value).toBe('')
    await save('Save')
    expect(document.body.textContent).toContain('At least 1')
    expect(api.updateThing).not.toHaveBeenCalled()
  })

  it('draws no block for a class with no fields and no slots', async () => {
    await openForm(lamp)
    // Display carries nothing to fill in here: no empty block under its name.
    expect(document.body.querySelector('[data-section="class:c-display"]')).toBeNull()

    // The same class with its fields (the workspace's list) has its block.
    await openForm({
      ...lamp,
      applied_classes: [
        {
          ...display,
          description: null,
          fields: [
            {
              id: 'f-size',
              name: 'Size',
              type: 'number',
              unit: '″',
              required: true,
              value: null,
              missing: true,
              slot: null,
            },
          ],
        },
      ],
    })
    expect(document.body.querySelector('[data-section="class:c-display"]')).not.toBeNull()
  })

  it('swaps a class in one request, and a failed Save sends the same again', async () => {
    // Display is swapped for Phone: the server removes one and applies the other together.
    api.updateThing.mockRejectedValueOnce(new Error('Phone is busy')).mockResolvedValueOnce({
      ...lamp,
      classes: [phone],
    })
    await openForm(lamp)
    const select = wrapper
      ?.findAllComponents({ name: 'ComboBox' })
      .find((node) => String(node.props('placeholder') ?? '').startsWith('Server'))
    select?.vm.$emit('update:modelValue', ['c-phone'])
    await flushPromises()

    await save('Save')
    // Nothing landed: the page keeps its Thing.
    expect(wrapper?.emitted('saved')).toBeUndefined()
    expect(document.body.textContent).toContain('Phone is busy')

    await save('Save')
    expect(api.updateThing).toHaveBeenCalledTimes(2)
    for (const call of api.updateThing.mock.calls) {
      expect(call[1]).toEqual({ remove_class_ids: ['c-display'], add_class_ids: ['c-phone'] })
    }
    expect(api.removeClass).not.toHaveBeenCalled()
    expect(api.applyClass).not.toHaveBeenCalled()
    expect(wrapper?.emitted('saved')).toHaveLength(1)
  })
})

describe('the form in the dialog', () => {
  it('is built as the dialog opens and taken down once it has left', async () => {
    wrapper = mount(ThingFormModal, {
      props: { show: false, thing: null },
      attachTo: document.body,
    })
    await flushPromises()
    // Closed, the dialog holds no form: the page carries none of its words.
    expect(document.querySelector('.t-form')).toBeNull()
    await wrapper.setProps({ show: true })
    await flushPromises()
    expect(document.querySelector('.t-form')).not.toBeNull()
    await wrapper.setProps({ show: false })
    await flushPromises()
    // The form stays for the dialog's leave, and goes with it.
    expect(document.querySelector('.t-form')).not.toBeNull()
    await vi.waitFor(() => expect(document.querySelector('.t-form')).toBeNull(), {
      timeout: 2000,
    })
  })
})

describe('the form sections', () => {
  /** Each field label under the heading above it, in the order they read. */
  function sections(): Record<string, string[]> {
    const groups: Record<string, string[]> = {}
    let heading = ''
    for (const node of document.body.querySelectorAll('form h3, form .ik-field__label')) {
      if (node.tagName === 'H3') {
        heading = node.textContent?.trim() ?? ''
        continue
      }
      // The caption's own words, without the "optional" or hint beside it.
      const caption = node.cloneNode(true) as Element
      for (const meta of caption.querySelectorAll('.ik-field__meta')) meta.remove()
      const label = caption.textContent?.trim() ?? ''
      groups[heading] = [...(groups[heading] ?? []), label]
    }
    return groups
  }

  it('reads like the Thing page cards: the status, then the identity fields, untitled', async () => {
    await openForm()
    expect(sections()).toEqual({
      '': ['Status', 'Name', 'Asset ID', 'Where it lives', 'Classes', 'Photos'],
      Details: ['Quantity', 'Manufacturer', 'Model', 'Serial number'],
      // Two to a row: Bought on | Warranty until, Shop | Link, Price | Currency.
      'Purchase & warranty': ['Bought on', 'Warranty until', 'Shop', 'Link', 'Price', 'Currency'],
      'Notes & tags': ['Notes', 'Tags'],
    })
  })

  // A workspace's own order (Classes → Details → Order), built-in and custom
  // fields mixed: the form lays each block out in it, as the Thing page does.
  const builtinField = (key: string, name: string, type = 'text') => ({
    key,
    name,
    type,
    hideable: key !== 'quantity' && key !== 'price',
    hidden: false,
    query_key: key,
    aliases: [],
  })
  const customField = (id: string, name: string) => ({
    id,
    name,
    type: 'text',
    unit: null,
    required: false,
    min: 0,
    max: null,
    accepts_classes: [],
    values_count: 0,
    slotted_count: 0,
  })
  const ownOrder = {
    details: ['manufacturer', 'f-firmware', 'quantity', 'model', 'serial_number'],
    purchase: ['price', 'purchased_at', 'warranty_until', 'vendor', 'f-receipt', 'link'],
  }

  it('lays a new thing’s blocks out in the workspace’s order of their fields', async () => {
    api.builtinClasses.mockResolvedValueOnce({
      items: [
        {
          key: 'details',
          name: 'Details',
          things_count: 0,
          updated_at: null,
          fields: [
            builtinField('quantity', 'Quantity', 'number'),
            builtinField('manufacturer', 'Manufacturer'),
            builtinField('model', 'Model'),
            builtinField('serial_number', 'Serial number'),
          ],
          custom_fields: [customField('f-firmware', 'Firmware')],
          order: ownOrder.details,
        },
        {
          key: 'purchase',
          name: 'Purchase & warranty',
          things_count: 0,
          updated_at: null,
          fields: [
            builtinField('purchased_at', 'Bought on', 'date'),
            builtinField('warranty_until', 'Warranty until', 'date'),
            builtinField('vendor', 'Shop'),
            builtinField('link', 'Link', 'url'),
            builtinField('price', 'Price', 'money'),
          ],
          custom_fields: [customField('f-receipt', 'Receipt no.')],
          order: ownOrder.purchase,
        },
      ],
    })
    await openForm()
    const found = sections()
    expect(found.Details).toEqual([
      'Manufacturer',
      'Firmware',
      'Quantity',
      'Model',
      'Serial number',
    ])
    expect(found['Purchase & warranty']).toEqual([
      'Price',
      'Currency',
      'Bought on',
      'Warranty until',
      'Shop',
      'Receipt no.',
      'Link',
    ])
  })

  it('lays an edited thing’s blocks out in the order it carries', async () => {
    const value = (id: string, name: string, text: string) => ({
      ...customField(id, name),
      value: text,
    })
    await openForm({
      id: 't-lamp',
      parent_id: null,
      name: 'Lamp',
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
      link: null,
      warranty_until: null,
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
      hidden_fields: [],
      builtin_fields: {
        details: [value('f-firmware', 'Firmware', '1.2')],
        purchase: [value('f-receipt', 'Receipt no.', 'R-7')],
      },
      builtin_order: {
        details: ['serial_number', 'f-firmware', 'quantity', 'manufacturer', 'model'],
        purchase: ['vendor', 'link', 'f-receipt', 'price', 'purchased_at', 'warranty_until'],
      },
      slot: null,
      created_at: '2026-10-19T10:00:00Z',
      updated_at: '2026-10-19T10:00:00Z',
    })
    const found = sections()
    expect(found.Details).toEqual([
      'Serial number',
      'Firmware',
      'Quantity',
      'Manufacturer',
      'Model',
    ])
    expect(found['Purchase & warranty']).toEqual([
      'Shop',
      'Link',
      'Receipt no.',
      'Price',
      'Currency',
      'Bought on',
      'Warranty until',
    ])
  })
})
