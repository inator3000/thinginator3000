// The Thing page opens in view mode: what is recorded and nothing else — no
// card pencils, no empty fields, no empty cards. The header's "Edit mode"
// switch brings them all back, and stays as it is left: on the next Thing and
// on the next visit, a Thing with nothing but a name included.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, type Router } from 'vue-router'

const LAMP = '019f0000-0000-7000-8000-0000000000e1'
const BARE = '019f0000-0000-7000-8000-0000000000e2'

function thing(overrides: Record<string, unknown> = {}) {
  return {
    id: LAMP,
    parent_id: null,
    name: 'Lamp',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'IKEA',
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
    photos_count: 0,
    documents_count: 0,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...overrides,
  }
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
  uploadPhoto: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingView from '../../src/views/things/ThingView.vue'
import { inWorkspaceAs } from './workspace-role'

// An editor's page, unless a test says otherwise.
inWorkspaceAs('owner')

let wrapper: ReturnType<typeof mount> | undefined
let router: Router

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

async function open(things: Record<string, ReturnType<typeof thing>>, id: string) {
  api.getThing.mockImplementation(async (thingId: string) => things[thingId])
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 50 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${id}`)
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
}

const visible = (node: Element | null) =>
  node instanceof HTMLElement && !node.closest('[style*="display: none"]')
const cardTitles = () =>
  [...document.body.querySelectorAll<HTMLElement>('.ik-card')]
    .filter(visible)
    .map((node) => node.querySelector('.ik-card__title')?.textContent?.trim())
    .filter(Boolean)
const byLabel = (label: string) =>
  document.body.querySelector<HTMLElement>(`[aria-label="${label}"]`)

function modeSwitch(): HTMLElement {
  const toggle = document.body.querySelector<HTMLElement>('[role="switch"][aria-label="Edit mode"]')
  if (!toggle) throw new Error('no Edit mode switch')
  return toggle
}

/** A paste of ``files`` at ``target``, as the browser hands it over. */
function pasteOn(target: Element, files: File[]) {
  const event = new Event('paste', { bubbles: true, cancelable: true })
  Object.defineProperty(event, 'clipboardData', { value: { files } })
  target.dispatchEvent(event)
  return event
}
const image = (name = 'shot.png') => new File(['png bytes'], name, { type: 'image/png' })
const photosCard = () => document.body.querySelector<HTMLElement>('[data-drop="photos"]')!

function slotField(name: string, value: string | null, extra: Record<string, unknown> = {}) {
  return {
    id: `f-${name.toLowerCase()}`,
    name,
    type: 'text',
    unit: null,
    required: false,
    value,
    missing: false,
    slot: null,
    ...extra,
  }
}
const lightClass = {
  id: 'c-light',
  name: 'Light',
  description: '',
  fields: [
    slotField('Wattage', '9 W'),
    slotField('Colour', null, { required: true, missing: true }),
    slotField('Bulb', null, {
      type: 'item',
      slot: {
        min: 1,
        max: 2,
        class_min: 1,
        class_max: 2,
        overridden: false,
        count: 0,
        missing: 1,
        free: 1,
        accepts_classes: [],
        children: [],
        off_class_ids: [],
      },
    }),
  ],
}

describe('the Thing page in view mode', () => {
  it('shows what is recorded and no pencil, empty field or empty card', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('false')
    expect(cardTitles()).toEqual(['Details', 'History'])
    expect(document.body.textContent).toContain('IKEA')
    expect(document.body.textContent).not.toContain('empty field')
    expect(document.body.textContent).not.toContain('tap to set')
    expect(byLabel('Edit details')).toBeNull()
    expect(byLabel('Add photos')).toBeNull()
    // The page's own Edit and menu stay.
    expect(byLabel('Edit')).not.toBeNull()
    expect(byLabel('Thing actions')).not.toBeNull()
  })

  it('brings the pencils, the empty fields and the empty cards back in edit mode', async () => {
    await open({ [LAMP]: thing() }, LAMP)
    modeSwitch().click()
    await flushPromises()
    expect(cardTitles()).toEqual(
      expect.arrayContaining([
        'Details',
        'Purchase & warranty',
        'Notes & tags',
        'Documents',
        'Maintenance',
      ]),
    )
    // Model and serial number in Details; every purchase field, right away.
    expect(document.body.textContent).toMatch(/Model\s*tap to set/)
    expect(document.body.textContent).toMatch(/Serial number\s*tap to set/)
    expect(byLabel('Shop: tap to set')).not.toBeNull()
    expect(document.body.textContent).not.toContain('empty field')
    expect(byLabel('Edit details')).not.toBeNull()
    expect(byLabel('Add a document')).not.toBeNull()
  })

  it('keeps edit mode as it is left, on the next Thing and the next visit', async () => {
    const bare = thing({ id: BARE, name: 'New box', manufacturer: null })
    const things = { [LAMP]: thing(), [BARE]: bare }
    // A Thing with nothing but a name opens as the switch was left: off at first.
    await open(things, BARE)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('false')
    expect(byLabel('Edit details')).toBeNull()

    modeSwitch().click()
    await flushPromises()
    await router.push(`/things/${LAMP}`)
    await flushPromises()
    expect(document.body.textContent).toContain('IKEA')
    expect(modeSwitch().getAttribute('aria-checked')).toBe('true')
    expect(byLabel('Edit details')).not.toBeNull()

    // Another visit: the page opens in edit mode, until it is turned off.
    wrapper?.unmount()
    await open(things, LAMP)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('true')
    modeSwitch().click()
    await flushPromises()
    wrapper?.unmount()
    await open(things, BARE)
    expect(modeSwitch().getAttribute('aria-checked')).toBe('false')
  })

  // A paste lands on the page in view mode too: the Photos card, hidden with
  // no photo, must show while the upload runs and when it fails (Rei, #98).
  it('shows the Photos card with a pasted upload and with its failure, in view mode', async () => {
    let fail: (error: Error) => void = () => {}
    api.uploadPhoto.mockImplementation(
      () =>
        new Promise((_resolve, reject) => {
          fail = reject
        }),
    )
    await open({ [LAMP]: thing() }, LAMP)
    expect(photosCard().style.display).toBe('none')
    pasteOn(document.body, [image()])
    await flushPromises()
    expect(photosCard().style.display).not.toBe('none')
    expect(photosCard().textContent).toContain('Uploading')
    fail(new Error("Couldn't reach the service."))
    await flushPromises()
    expect(photosCard().style.display).not.toBe('none')
    expect(photosCard().textContent).toContain('shot.png')
  })

  // Nothing to show on the right: no empty side column, the main one takes the width.
  it('draws no side column when nothing on the right shows, and brings it back in edit mode', async () => {
    const cols = () => document.body.querySelector<HTMLElement>('.t-cols')!
    const side = () => document.body.querySelector<HTMLElement>('.t-cols__side')!
    await open({ [LAMP]: thing() }, LAMP)
    expect(cols().classList).toContain('t-cols--single')
    expect(side().style.display).toBe('none')

    modeSwitch().click()
    await flushPromises()
    expect(cols().classList).not.toContain('t-cols--single')
    expect(side().style.display).not.toBe('none')
  })

  it('keeps the side column for what is recorded there, and for a pasted photo', async () => {
    const cols = () => document.body.querySelector<HTMLElement>('.t-cols')!
    await open({ [LAMP]: thing({ vendor: 'Rozetka' }) }, LAMP)
    expect(cols().classList).not.toContain('t-cols--single')

    wrapper?.unmount()
    await open({ [LAMP]: thing({ photos_count: 2 }) }, LAMP)
    expect(cols().classList).not.toContain('t-cols--single')

    wrapper?.unmount()
    api.uploadPhoto.mockImplementation(() => new Promise(() => {}))
    await open({ [LAMP]: thing() }, LAMP)
    expect(cols().classList).toContain('t-cols--single')
    pasteOn(document.body, [image()])
    await flushPromises()
    expect(cols().classList).not.toContain('t-cols--single')
    expect(photosCard().textContent).toContain('Uploading')
  })

  it('shows no Parts & slots and no block for a class with no fields or slots', async () => {
    const plain = { id: 'c-plain', name: 'Plain', description: '', fields: [] }
    await open(
      {
        [LAMP]: thing({
          classes: [{ id: plain.id, name: plain.name }],
          applied_classes: [plain],
        }),
      },
      LAMP,
    )
    for (const edit of [false, true]) {
      if (edit) {
        modeSwitch().click()
        await flushPromises()
      }
      expect(document.body.textContent).not.toContain('Parts & slots')
      expect(cardTitles()).not.toContain('Plain')
    }
    // Its chip in the header still says the Thing has it.
    expect(document.body.querySelector('.t-head__chips')?.textContent).toContain('Plain')
  })

  it('shows only the recorded values of a class block, its empty and add rows in edit mode', async () => {
    await open(
      {
        [LAMP]: thing({
          classes: [{ id: lightClass.id, name: lightClass.name }],
          applied_classes: [lightClass],
        }),
      },
      LAMP,
    )
    const light = () =>
      [...document.body.querySelectorAll<HTMLElement>('.ik-card')].find(
        (node) => node.querySelector('.ik-card__title')?.textContent?.trim() === 'Light',
      )!
    expect(light().textContent).toContain('9 W')
    expect(light().textContent).not.toContain('tap to set')
    expect(light().textContent).not.toContain('Pick an existing thing')
    expect(light().textContent).not.toContain('empty field')
    modeSwitch().click()
    await flushPromises()
    expect(light().textContent).toContain('Colour')
    expect(light().textContent).toContain('tap to set')
    expect(light().textContent).toContain('Pick an existing thing')
  })

  it('shows no class control on the page in view mode (Add class is in the ⋮); edit mode adds its own', async () => {
    await open(
      {
        [LAMP]: thing({
          classes: [{ id: lightClass.id, name: lightClass.name }],
          applied_classes: [lightClass],
        }),
      },
      LAMP,
    )
    const classControls = (selector: string) =>
      [...document.body.querySelectorAll<HTMLElement>(selector)]
        .filter(visible)
        .map((node) => node.getAttribute('aria-label') || node.textContent?.trim() || '')
        .filter((name) => /\b(add|hide|remove)\b.*\bclass\b/i.test(name))
    const onPage = () => classControls('button:not([role="menuitem"]), a:not([role="menuitem"])')
    const inMenu = () => classControls('[role="menuitem"]')
    expect(onPage()).toEqual([])
    expect(inMenu()).toEqual(['Add class'])
    modeSwitch().click()
    await flushPromises()
    // Parts & slots' +, and the ⋮'s row as before.
    expect(onPage()).toEqual(['Add class'])
    expect(inMenu()).toEqual(['Add class'])
  })

  it("says in a class block's header what required value is missing, never how many are recorded", async () => {
    const complete = { ...lightClass, fields: lightClass.fields.filter((field) => !field.missing) }
    for (const [applied, said] of [
      [lightClass, '1 required missing'],
      [complete, ''],
    ] as const) {
      await open(
        {
          [LAMP]: thing({
            classes: [{ id: lightClass.id, name: lightClass.name }],
            applied_classes: [applied],
          }),
        },
        LAMP,
      )
      const header = [...document.body.querySelectorAll<HTMLElement>('.ik-card__header')].find(
        (node) => node.querySelector('.ik-card__title')?.textContent?.trim() === 'Light',
      )
      expect(header?.querySelector('.ik-card__beside')?.textContent?.trim() ?? '').toBe(said)
      expect(header?.textContent).not.toContain('recorded')
      wrapper?.unmount()
      wrapper = undefined
      document.body.innerHTML = ''
    }
  })
})
