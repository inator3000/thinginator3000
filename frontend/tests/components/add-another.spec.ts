// "Add and add another" in the Add thing dialog: the Thing is added and the
// dialog stays open for the next one, its place, classes, status and tags
// kept, its name, notes and photos emptied, the focus back in Name, and a
// line saying what was added with a link to it.
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => [{ name: 'cables' }]),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({
    items: [
      {
        id: 'c-cable',
        name: 'Cable',
        description: null,
        things_count: 0,
        created_at: '2026-10-19T10:00:00Z',
        updated_at: '2026-10-19T10:00:00Z',
        fields: [
          {
            id: 'f-length',
            name: 'Length',
            type: 'text',
            unit: null,
            required: false,
            min: 0,
            max: null,
            accepts_classes: [],
            values_count: 0,
            slotted_count: 0,
          },
        ],
      },
    ],
  })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(),
  uploadPhoto: vi.fn(async () => ({})),
  photos: vi.fn(async () => ({ items: [], limit: 20 })),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import PlaceField from '../../src/components/PlaceField.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'

const show = ref(false)
let wrapper: ReturnType<typeof mount> | undefined
let router: ReturnType<typeof createRouter> | undefined
let added = 0

beforeEach(() => {
  setActivePinia(createPinia())
  added = 0
  api.createThing.mockImplementation(async (body: Record<string, unknown>) => ({
    id: `t${++added}`,
    ...body,
  }))
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

async function openForm(props: Record<string, unknown> = {}) {
  show.value = false
  router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  await router.push('/')
  const Host = defineComponent({
    setup: () => () =>
      h(ThingFormModal, {
        show: show.value,
        ...props,
        'onUpdate:show': (value: boolean) => (show.value = value),
      }),
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  show.value = true
  await flushPromises()
}

const form = () => wrapper!.findComponent(ThingFormModal)

function inputNear(label: string): HTMLInputElement | null | undefined {
  const field = [...document.body.querySelectorAll('.ik-field')].find((node) =>
    node.textContent?.trim().startsWith(label),
  )
  return field?.querySelector('input, textarea') as HTMLInputElement | null | undefined
}

async function type(label: string, value: string) {
  const input = inputNear(label)
  if (!input) throw new Error(`no ${label} field`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

const button = (label: string) =>
  [...document.body.querySelectorAll('button')].find((node) => node.textContent?.trim() === label)

async function click(label: string) {
  const found = button(label)
  if (!found) throw new Error(`no ${label} button`)
  found.click()
  await flushPromises()
}

async function pickPhoto(name: string) {
  const input = document.body.querySelector<HTMLInputElement>('.ik-field input[type="file"]')
  if (!input) throw new Error('no photo input')
  const file = new File(['jpeg bytes'], name, { type: 'image/jpeg' })
  Object.defineProperty(input, 'files', { value: [file], configurable: true })
  input.dispatchEvent(new Event('change'))
  await flushPromises()
}

const picker = (placeholder: string) =>
  form()
    .findAllComponents({ name: 'ComboBox' })
    .find((node) => String(node.props('placeholder') ?? '').startsWith(placeholder))

describe('"Add and add another"', () => {
  it('adds the Thing and keeps the dialog open for the next, the choices of a run kept', async () => {
    await openForm()
    form().findComponent(PlaceField).vm.$emit('update:modelValue', 'p-box')
    picker('Server')?.vm.$emit('update:modelValue', ['c-cable'])
    await flushPromises()
    picker('Type a tag')?.vm.$emit('update:modelValue', ['cables'])
    form().findComponent(ThingFormPurchase).vm.$emit('currency', 'USD')
    await flushPromises()
    await click('Wanted')
    await type('Name', 'USB-C cable')
    await type('Notes', '2 m, braided')
    await type('Length', '2 m')
    await pickPhoto('cable.jpg')

    await click('Add and add another')

    expect(api.createThing).toHaveBeenCalledOnce()
    expect(api.createThing.mock.calls[0]?.[0]).toMatchObject({
      name: 'USB-C cable',
      notes: '2 m, braided',
      parent_id: 'p-box',
      class_ids: ['c-cable'],
      status: 'wanted',
      tags: ['cables'],
      field_values: [{ field_id: 'f-length', value: '2 m' }],
    })
    expect(api.uploadPhoto).toHaveBeenCalledOnce()
    // Still open, nothing said to the page as a finished add.
    expect(show.value).toBe(true)
    expect(form().emitted('saved')).toBeUndefined()
    expect(form().emitted('addedAnother')?.[0]?.[0]).toMatchObject({ id: 't1' })
    // Name, notes and photos are the one Thing's: emptied, the focus back in Name.
    expect(inputNear('Name')?.value).toBe('')
    expect(inputNear('Notes')?.value ?? '').toBe('')
    // A class's value is the one Thing's too (a serial, a length): emptied.
    expect(inputNear('Length')?.value).toBe('')
    expect(document.body.textContent).not.toContain('cable.jpg')
    expect(document.activeElement).toBe(inputNear('Name'))
    // What was added is said, with a link to its page.
    const notice = document.body.querySelector('[role="status"].ik-notice')
    expect(notice?.textContent).toContain('Added USB-C cable')
    expect(notice?.querySelector('a')?.getAttribute('href')).toBe('/things/t1')

    // The next one goes to the same place, with the same class and status.
    await type('Name', 'HDMI cable')
    await type('Price', '12')
    // Wanted, the button says so.
    await click('Add wanted')
    expect(api.createThing).toHaveBeenCalledTimes(2)
    const next = api.createThing.mock.calls[1]?.[0] as Record<string, unknown>
    expect(next).toMatchObject({
      name: 'HDMI cable',
      parent_id: 'p-box',
      class_ids: ['c-cable'],
      status: 'wanted',
      tags: ['cables'],
      price: '12',
      currency: 'USD',
      field_values: [],
    })
    expect(next.notes ?? null).toBeNull()
    expect(form().emitted('saved')?.[0]?.[0]).toMatchObject({ id: 't2' })
    expect(show.value).toBe(false)
  })

  it('keeps "It is a place" for the next one', async () => {
    await openForm()
    document.body.querySelector<HTMLElement>('[role="switch"]')?.click()
    await type('Name', 'Shelf A')
    await click('Add and add another')
    await type('Name', 'Shelf B')
    await click('Add thing')
    expect(api.createThing.mock.calls.map(([body]) => [body.name, body.is_place])).toEqual([
      ['Shelf A', true],
      ['Shelf B', true],
    ])
  })

  it('leaves a form with nothing typed since: Cancel closes it without asking', async () => {
    await openForm()
    await type('Name', 'Mouse')
    await click('Add and add another')
    await click('Cancel')
    expect(document.querySelector('.ik-confirm[open]')).toBeNull()
    expect(show.value).toBe(false)
  })

  it('the added Thing’s link asks before dropping a next one already typed, and opens the page once answered', async () => {
    await openForm()
    await type('Name', 'Mouse')
    await click('Add and add another')
    await type('Name', 'Keyboard')
    const link = () => document.body.querySelector<HTMLAnchorElement>('[role="status"] a')
    link()!.click()
    await flushPromises()
    expect(document.querySelector('.ik-confirm[open] .ik-confirm__title')?.textContent).toBe(
      'Discard changes?',
    )
    expect(router!.currentRoute.value.fullPath).toBe('/')
    // The open question's Discard (the place picker carries a question of its own).
    ;[...document.querySelectorAll<HTMLButtonElement>('.ik-confirm[open] button')]
      .find((one) => one.textContent?.trim() === 'Discard')
      ?.click()
    await flushPromises()
    await vi.waitFor(() => expect(router!.currentRoute.value.fullPath).toBe('/things/t1'))
    expect(show.value).toBe(false)
  })

  it('keeps everything when the add fails, and says why', async () => {
    api.createThing.mockRejectedValueOnce(new Error('offline'))
    await openForm()
    await type('Name', 'Keyboard')
    await click('Add and add another')
    expect(inputNear('Name')?.value).toBe('Keyboard')
    expect(document.body.querySelector('.ik-notice--error')).toBeTruthy()
    expect(document.body.textContent).not.toContain('Added Keyboard')
    expect(form().emitted('addedAnother')).toBeUndefined()
  })

  it('a new dialog starts without the last run’s confirmation', async () => {
    await openForm()
    await type('Name', 'Mouse')
    await click('Add and add another')
    show.value = false
    await flushPromises()
    show.value = true
    await flushPromises()
    expect(document.body.textContent).not.toContain('Added Mouse')
  })

  it('is not offered on a label’s page, whose number goes to one Thing', async () => {
    await openForm({ thing: null, initial: { asset: '000-123' } })
    expect(button('Add thing')).toBeTruthy()
    expect(button('Add and add another')).toBeUndefined()
  })
})
