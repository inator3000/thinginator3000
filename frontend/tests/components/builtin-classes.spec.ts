// Details and Purchase & warranty behave like classes: the Edit form removes
// them (form-remove.spec), the Thing page's cards offer no removal of their
// own, the Add class picker offers a hidden one back first, the Classes page
// lists both in a folded group after the custom ones, and the Thing form shows only the
// sections the Thing shows (builtin-fields.spec: what a workspace changes in them).
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const CAMERA = '019f0000-0000-7000-8000-0000000000c1'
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
  model: null,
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
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  cover: null,
  contents_value: { parts: [], inside: [], total: [], own: [], with_self: [], unpriced: 0 },
  photos_count: 0,
  documents_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const server = {
  id: '019f0000-0000-7000-8000-0000000000d1',
  name: 'Server',
  description: null,
  fields: [],
  things_count: 0,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const field = (name: string) => ({
  id: name,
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
const builtins = [
  {
    key: 'details',
    name: 'Details',
    things_count: 12,
    fields: [
      { key: 'manufacturer', name: 'Manufacturer', type: 'text', hideable: true, hidden: false },
      { key: 'quantity', name: 'Quantity', type: 'number', hideable: false, hidden: false },
    ],
    custom_fields: [],
  },
  {
    key: 'purchase',
    name: 'Purchase & warranty',
    things_count: 9,
    fields: [
      { key: 'purchased_at', name: 'Bought on', type: 'date', hideable: true, hidden: false },
      { key: 'price', name: 'Price', type: 'money', hideable: false, hidden: false },
    ],
    custom_fields: [],
  },
]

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
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  removeBuiltin: vi.fn(),
  showBuiltin: vi.fn(),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  placeTree: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormModal from '../../src/components/ThingFormModal.vue'
import BuiltinClassView from '../../src/views/classes/BuiltinClassView.vue'
import ClassesView from '../../src/views/classes/ClassesView.vue'
import ThingView from '../../src/views/things/ThingView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => vi.clearAllMocks())

afterEach(() => {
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
      { path: '/classes', component: ClassesView },
      { path: '/classes/built-in/:block', component: BuiltinClassView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(path)
  wrapper = mount(
    {
      template: '<router-view />',
    },
    {
      attachTo: document.body,
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  await editMode()
  return router
}

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

const byLabel = (label: string) => document.body.querySelector(`[aria-label="${label}"]`)
const byText = (text: string) =>
  [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === text)
const headings = () =>
  [...document.body.querySelectorAll('.inator-section-header__title, h2, h3')].map((node) =>
    node.textContent?.trim(),
  )

async function choose(menu: string, label: string) {
  const trigger = byLabel(menu)
  await press(trigger)
  // The menu the button controls, not another's.
  const list = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
  const item = [...(list?.querySelectorAll('[role="menuitem"]') ?? [])].find((option) =>
    option.textContent?.trim().startsWith(label),
  )
  await press(item)
}

describe('the Thing page cards', () => {
  it('offer no removal: it lives in the Edit form', async () => {
    const display = {
      id: '019f0000-0000-7000-8000-0000000000e1',
      name: 'Display',
      description: null,
      fields: [
        {
          id: '019f0000-0000-7000-8000-0000000000e2',
          name: 'Size',
          type: 'number',
          unit: null,
          required: false,
          value: '27',
          missing: false,
          slot: null,
        },
      ],
    }
    await open(`/things/${CAMERA}`, {
      ...camera,
      classes: [{ id: display.id, name: 'Display' }],
      applied_classes: [display],
    })
    expect(headings()).toEqual(expect.arrayContaining(['Details', 'Purchase & warranty']))
    // The built-in cards keep their pencil and lose the ⋮.
    expect(byLabel('Details actions')).toBeNull()
    expect(byLabel('Purchase & warranty actions')).toBeNull()
    expect(byLabel('Edit details')).not.toBeNull()
    // A class card has the same pencil, and no ⋮ with a Remove.
    expect(byLabel('Display actions')).toBeNull()
    expect(byLabel('Edit Display')).not.toBeNull()
    expect(byLabel('Remove from this thing')).toBeNull()
  })

  it("open the Edit form at the class, where its slots' numbers are set", async () => {
    const rack = {
      id: '019f0000-0000-7000-8000-0000000000e5',
      name: 'Rack',
      description: null,
      fields: [
        {
          id: '019f0000-0000-7000-8000-0000000000e6',
          name: 'Height',
          type: 'number',
          unit: 'U',
          required: false,
          value: null,
          missing: false,
          slot: null,
        },
        {
          id: '019f0000-0000-7000-8000-0000000000e7',
          name: 'PSU',
          type: 'item',
          unit: null,
          required: false,
          value: null,
          missing: false,
          slot: {
            min: 0,
            max: null,
            class_min: 0,
            class_max: null,
            overridden: false,
            count: 0,
            missing: 0,
            free: null,
            accepts_classes: [],
            children: [],
            off_class_ids: [],
          },
        },
      ],
    }
    await open(`/things/${CAMERA}`, {
      ...camera,
      classes: [{ id: rack.id, name: 'Rack' }],
      applied_classes: [rack],
    })
    await press(byLabel('Edit Rack'))
    const form = document.body.querySelector('.ik-modal [data-section="class:' + rack.id + '"]')
    expect(form).not.toBeNull()
    expect(form?.textContent).toContain('Height')
    // The pencil's target: the class block lights and its first field takes focus.
    await new Promise((resolve) => setTimeout(resolve, 0))
    await flushPromises()
    expect(form?.classList.contains('ik-form-section--lit')).toBe(true)
    expect(document.activeElement).toBe(form?.querySelector('input'))
    // The block says the slots' numbers save apart from the form.
    expect(form?.textContent).toContain('saved on its own')
    // Details has no slots: no slots button; the class block has one, and it
    // opens the slots dialog over the form.
    expect(document.body.querySelectorAll('[aria-label="Set slots for this thing"]')).toHaveLength(
      1,
    )
    await press(byLabel('Set slots for this thing'))
    expect(document.body.textContent).toContain('Slots of Camera')
    expect(document.body.textContent).toContain('PSU')
  })
})

describe('the Add class picker', () => {
  it('offers a hidden built-in class first and shows it again', async () => {
    api.classes.mockResolvedValue({ items: [server] })
    await open(`/things/${CAMERA}`, { ...camera, purchase_shown: false })
    api.showBuiltin.mockResolvedValue({ ...camera })
    // The server shows it from now on: the page reloads after the change.
    api.getThing.mockResolvedValue({ ...camera })
    expect(headings()).not.toContain('Purchase & warranty')

    await choose('Thing actions', 'Add class')
    const rows = [...document.body.querySelectorAll('dialog.ik-modal[open] .ik-row')].map(
      (row) => row.textContent ?? '',
    )
    expect(rows[0]).toContain('Purchase & warranty')
    expect(rows[0]).toContain('Built-in')
    expect(rows[1]).toContain('Server')
    // Details is shown already: it is not offered.
    expect(rows.some((row) => row.includes('Details'))).toBe(false)

    await press(document.body.querySelector('dialog.ik-modal[open] .ik-row__main'))
    expect(api.showBuiltin).toHaveBeenCalledWith(CAMERA, 'purchase')
    expect(headings()).toContain('Purchase & warranty')
  })
})

describe('the Classes page', () => {
  const rows = () =>
    [...document.body.querySelectorAll('.ik-row')].map((row) => row.textContent ?? '')

  beforeEach(() => localStorage.clear())

  // The group's fold: one button, named for what it does.
  const group = () =>
    [...document.body.querySelectorAll<HTMLElement>('button[aria-expanded]')].find((button) =>
      button.getAttribute('aria-label')?.endsWith('built-in classes'),
    )
  const search = async (text: string) => {
    const input = document.body.querySelector<HTMLInputElement>(
      'input[aria-label="Search classes"]',
    )
    if (!input) throw new Error('no search')
    input.value = text
    input.dispatchEvent(new Event('input'))
    await flushPromises()
  }

  it('lists the custom classes, the built-in ones folded into a group at the bottom', async () => {
    api.classes.mockResolvedValue({ items: [server, { ...server, id: 'c2', name: 'Phone' }] })
    api.builtinClasses.mockResolvedValue({ items: builtins })
    await open('/classes')
    expect(document.body.textContent).toContain('2 custom classes')
    // No switch: a group that opens.
    expect(document.body.querySelector('[role="switch"]')).toBeNull()
    expect(rows().some((row) => row.includes('Built-in'))).toBe(false)
    expect(group()?.getAttribute('aria-expanded')).toBe('false')
    expect(group()?.getAttribute('aria-label')).toBe('Show built-in classes')
    // Folded, it controls nothing yet.
    expect(group()?.hasAttribute('aria-controls')).toBe(false)
    expect(headings()).toContain('Built-in')

    await press(group())
    expect(group()?.getAttribute('aria-expanded')).toBe('true')
    expect(document.getElementById(group()?.getAttribute('aria-controls') ?? '')).not.toBeNull()
    expect(rows().map((row) => row.includes('Built-in'))).toEqual([false, false, true, true])

    // Open stays open on the next visit.
    wrapper?.unmount()
    wrapper = undefined
    await open('/classes')
    expect(rows().filter((row) => row.includes('Built-in'))).toHaveLength(2)
    // Built-ins are no custom classes.
    expect(document.body.textContent).toContain('2 custom classes')
  })

  it('lists the built-in classes last, marked', async () => {
    localStorage.setItem('thinginator.classes.builtin', 'shown')
    api.classes.mockResolvedValue({ items: [server] })
    api.builtinClasses.mockResolvedValue({ items: builtins })
    await open('/classes')
    const rows = [...document.body.querySelectorAll('.ik-row')].map((row) => row.textContent ?? '')
    expect(rows.map((row) => row.includes('Built-in'))).toEqual([false, true, true])
    expect(rows[0]).toContain('Server')
    expect(rows[1]).toContain('Details')
    expect(rows[1]).toContain('12 things')
    expect(rows[2]).toContain('Purchase & warranty')
  })

  it('searches every class, built-in ones too, by name and field', async () => {
    api.classes.mockResolvedValue({
      items: [
        { ...server, fields: [{ ...field('CPU'), id: 'f1' }] },
        { ...server, id: 'c2', name: 'Phone', description: 'The handset in the drawer' },
      ],
    })
    api.builtinClasses.mockResolvedValue({ items: builtins })
    await open('/classes')
    await search('cpu')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Server')

    // A built-in field is found with the group folded: the match shows.
    await search('BOUGHT')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Purchase & warranty')

    // Every word, any case and accent.
    await search('phóne')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Phone')

    // A word only a description has.
    await search('handset')
    expect(rows()).toHaveLength(1)
    expect(rows()[0]).toContain('Phone')

    await search('nothing like it')
    expect(rows()).toHaveLength(0)
    expect(document.body.textContent).toContain('No class matches')

    // Cleared, the group is folded again.
    await search('')
    expect(rows()).toHaveLength(2)
  })

  it("shows a built-in class's fields with nothing to rename or delete", async () => {
    api.builtinClasses.mockResolvedValue({ items: builtins })
    await open('/classes/built-in/purchase')
    const text = document.body.textContent ?? ''
    expect(text).toContain('Purchase & warranty')
    expect(text).toContain('Bought on')
    expect(text).toContain('Price and currency')
    // Only the switches to hide them: no name or type to change, no class to delete.
    expect(document.body.querySelectorAll('input:not([role="switch"]), textarea')).toHaveLength(0)
    expect(byLabel('Class actions')).toBeNull()
  })

  it("names a link field's type as the class editor does", async () => {
    const purchase = builtins[1] as (typeof builtins)[number]
    api.builtinClasses.mockResolvedValue({
      items: [
        builtins[0],
        {
          ...purchase,
          fields: [
            ...purchase.fields,
            { key: 'link', name: 'Link', type: 'url', hideable: true, hidden: false },
          ],
        },
      ],
    })
    await open('/classes/built-in/purchase')
    const notes = [...document.body.querySelectorAll('.ik-toggle-field__description')].map((node) =>
      node.textContent?.trim().replace(/\s+/g, ' '),
    )
    expect(notes.at(-1)).toBe('Link')
    expect(document.body.textContent).not.toMatch(/\burl\b/)
  })
})

describe('the Thing form', () => {
  async function form(props: Record<string, unknown>) {
    wrapper = mount(ThingFormModal, {
      props: { show: false, ...props },
      attachTo: document.body,
      global: { plugins: [createPinia()], stubs: { transition: false } },
    })
    // The form fills its draft as it opens.
    await wrapper.setProps({ show: true })
    await flushPromises()
    return [...document.body.querySelectorAll('.ik-field__label')].map((node) =>
      node.textContent?.trim(),
    )
  }

  it('leaves out the sections the Thing hides', async () => {
    const labels = await form({ thing: { ...camera, purchase_shown: false } })
    expect(labels.some((label) => label?.startsWith('Manufacturer'))).toBe(true)
    expect(labels.some((label) => label?.startsWith('Bought on'))).toBe(false)
    expect(labels.some((label) => label?.startsWith('Price'))).toBe(false)
  })

  it('keeps Purchase & warranty while it is typed in, place or not', async () => {
    const labels = () =>
      [...document.body.querySelectorAll('.ik-field__label')].map((node) =>
        node.textContent?.trim(),
      )
    const shop = () =>
      [...document.body.querySelectorAll('.ik-field')]
        .find((field) => field.textContent?.includes('Shop'))
        ?.querySelector('input') as HTMLInputElement
    const type = async (value: string) => {
      shop().value = value
      shop().dispatchEvent(new Event('input'))
      await flushPromises()
    }
    const placeSwitch = () =>
      document.body.querySelector('.ik-toggle-field [role="switch"]') as HTMLElement

    await form({})
    await press(placeSwitch())
    // Switched to a place with nothing bought: the section goes.
    expect(labels().some((label) => label?.startsWith('Bought on'))).toBe(false)
    await press(placeSwitch())
    await type('IKEA')
    await press(placeSwitch())
    // A place with a shop typed in keeps it, and clearing the shop keeps it too.
    expect(labels().some((label) => label?.startsWith('Bought on'))).toBe(true)
    await type('')
    expect(labels().some((label) => label?.startsWith('Bought on'))).toBe(true)
  })

  it('opens again for a new place without Purchase & warranty', async () => {
    const bought = () =>
      [...document.body.querySelectorAll('.ik-field__label')].some((node) =>
        node.textContent?.trim().startsWith('Bought on'),
      )
    const placeSwitch = () =>
      document.body.querySelector('.ik-toggle-field [role="switch"]') as HTMLElement
    await form({ initial: { is_place: true } })
    await press(placeSwitch())
    const shop = [...document.body.querySelectorAll('.ik-field')]
      .find((field) => field.textContent?.includes('Shop'))
      ?.querySelector('input') as HTMLInputElement
    shop.value = 'IKEA'
    shop.dispatchEvent(new Event('input'))
    await press(placeSwitch())
    expect(bought()).toBe(true)

    // Cancelled and opened again: a fresh empty place, without the section.
    await wrapper?.setProps({ show: false })
    await flushPromises()
    await wrapper?.setProps({ show: true })
    await flushPromises()
    expect(bought()).toBe(false)
  })

  it('a new place starts without Purchase & warranty, a new thing with it', async () => {
    const place = await form({ initial: { is_place: true } })
    expect(place.some((label) => label?.startsWith('Bought on'))).toBe(false)
    wrapper?.unmount()
    document.body.innerHTML = ''
    const thing = await form({})
    expect(thing.some((label) => label?.startsWith('Bought on'))).toBe(true)
  })
})
