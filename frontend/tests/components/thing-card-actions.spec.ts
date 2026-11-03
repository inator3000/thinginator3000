// A card's pencil (and an empty card's text) opens the one Thing form at that
// card's part: the field it is about has focus, so typing goes there at once.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000b1'
const lamp = {
  id: LAMP,
  parent_id: null,
  name: 'Lamp',
  asset_id: null,
  asset_label: null,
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
  classes: [],
  missing_required: [],
  applied_classes: [],
  details_shown: true,
  hidden_fields: [],
  builtin_fields: { details: [], purchase: [] },
  purchase_shown: true,
  slot: null,
  cover: null,
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'

let wrapper: ReturnType<typeof mount> | undefined

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function openLamp() {
  api.getThing.mockResolvedValue({ ...lamp })
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${LAMP}`)
  wrapper = mount(
    {
      // AppScaffold gives the real page these: its confirms and toasts need them.
      components: { NDialogProvider, NMessageProvider },
      template:
        '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
    },
    {
      attachTo: document.body,
      // naive's focus trap finds the dialog as the element after its sentinel: a
      // stubbed transition would put its own element there.
      global: { plugins: [router, createPinia()], stubs: { transition: false } },
    },
  )
  await flushPromises()
  expect(document.body.textContent).toContain('Lamp')
}

async function press(element: Element | null | undefined) {
  if (!(element instanceof HTMLElement)) throw new Error('no such control')
  element.click()
  await flushPromises()
}

/** Waits for the form to put focus on the field with this label. */
async function expectFocusOn(label: RegExp) {
  await vi.waitFor(() => expect(focusedField()).toMatch(label))
}

const byLabel = (label: string) => document.body.querySelector(`[aria-label="${label}"]`)
const byText = (text: string) =>
  [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === text)

/** The label of the form field holding the focused control. */
function focusedField(): string {
  const field = document.activeElement?.closest('.inator-form-field')
  return field?.querySelector('.inator-form-field__label')?.textContent?.trim() ?? ''
}

describe("a card's pencil", () => {
  it('opens the edit form at the purchase date', async () => {
    await openLamp()
    await press(byLabel('Edit purchase & warranty'))
    expect(document.body.textContent).toContain('Edit Lamp')
    await expectFocusOn(/^Bought on/)
  })

  it('opens the edit form at the manufacturer from Details', async () => {
    await openLamp()
    await press(byLabel('Edit details'))
    await expectFocusOn(/^Manufacturer/)
  })

  it('opens the edit form at the notes', async () => {
    await openLamp()
    await press(byLabel('Edit notes & tags'))
    await expectFocusOn(/^Notes/)
  })
})

describe("an empty card's fields", () => {
  it('open the edit form at the one tapped in the Purchase fold', async () => {
    await openLamp()
    await press(byText('4 empty fields'))
    await press(byLabel('Shop: tap to set'))
    await expectFocusOn(/^Shop/)
  })

  it('open it at the warranty from the Purchase fold', async () => {
    await openLamp()
    await press(byText('4 empty fields'))
    await press(byLabel('Warranty: tap to set'))
    await expectFocusOn(/^Warranty until/)
  })

  it('open it at the very spec a "tap to set" tile names', async () => {
    await openLamp()
    await press(byText('3 empty fields'))
    const model = [...document.body.querySelectorAll('button.t-spec--empty')].find((node) =>
      node.textContent?.includes('Model'),
    )
    await press(model)
    await expectFocusOn(/^Model/)
  })
})

describe("the page header's pencil", () => {
  // The ⋮ menu has no Edit any more, so this is the way in on every screen.
  it('opens the edit form', async () => {
    await openLamp()
    await press(byLabel('Edit'))
    expect(document.body.textContent).toContain('Edit Lamp')
  })
})

describe("the page header's move button", () => {
  // Beside the pencil, so a Thing with no path to show can still be moved.
  it('opens the Move dialog for a top-level Thing', async () => {
    await openLamp()
    expect(document.body.textContent).not.toContain('Move Lamp')
    await press(byLabel('Move to…'))
    expect(document.body.textContent).toContain('Move Lamp')
  })
})

describe('the edit form', () => {
  // naive's stand-ins ("Please Input", "Select Date") read as unfinished UI.
  it('shows no naive default placeholder in any field', async () => {
    await openLamp()
    await press(byLabel('Edit'))
    await vi.waitFor(() => expect(document.body.querySelector('.t-form')).not.toBeNull())
    // An input carries its placeholder as the attribute; a textarea and a
    // select draw theirs in an element of their own.
    const shown = [
      ...[...document.body.querySelectorAll('.t-form [placeholder]')].map((node) =>
        node.getAttribute('placeholder'),
      ),
      ...[
        ...document.body.querySelectorAll(
          '.t-form .n-input__placeholder, .t-form .n-base-selection-placeholder',
        ),
      ].map((node) => node.textContent?.trim()),
    ]
    expect(shown.length).toBeGreaterThan(5)
    expect(
      shown.filter((text) => /^Please (Input|Select)$|^Select (Date|Time)$/.test(text ?? '')),
    ).toEqual([])
  })
})
