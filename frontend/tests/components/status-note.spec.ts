// Why a status changed: the "Why?" field of the Edit form and of the page menu's
// "Mark as …", what they send, and the note under the History row.
import { SegmentedPicker } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { createPinia, setActivePinia } from 'pinia'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  tags: vi.fn(async () => []),
  builtinClasses: vi.fn(async () => ({ items: [] as unknown[] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  classes: vi.fn(async () => ({ items: [] })),
  nextAssetId: vi.fn(async () => ({ asset_id: 7, asset_label: '000-007' })),
  createThing: vi.fn(),
  updateThing: vi.fn(),
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import StatusNoteModal from '../../src/components/StatusNoteModal.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingHeader from '../../src/components/ThingHeader.vue'
import ThingTimeline from '../../src/components/ThingTimeline.vue'
import { describeEvent } from '../../src/lib/things'
import ThingView from '../../src/views/things/ThingView.vue'

const LAMP = '019f0000-0000-7000-8000-0000000000c1'
const lamp = {
  id: LAMP,
  parent_id: null,
  name: 'Лампа',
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
  created_at: '2026-10-19T10:00:00Z',
  updated_at: '2026-10-19T10:00:00Z',
}
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.updateThing.mockImplementation(async (_id: string, body: { status?: string }) => ({
    ...lamp,
    ...body,
  }))
  api.getThing.mockResolvedValue(lamp)
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

function fieldNamed(label: string): HTMLElement | undefined {
  return [...document.body.querySelectorAll<HTMLElement>('.inator-form-field, .ik-field')].find(
    (node) => node.textContent?.trim().startsWith(label),
  )
}

async function type(label: string, value: string) {
  const input = fieldNamed(label)?.querySelector('input')
  if (!input) throw new Error(`no ${label} field`)
  input.value = value
  input.dispatchEvent(new Event('input'))
  await flushPromises()
}

async function click(label: string) {
  const button = [...document.body.querySelectorAll('button')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  button.click()
  await flushPromises()
}

describe('the Edit form', () => {
  const show = ref(false)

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

  async function pickStatus(status: string) {
    const picker = wrapper
      ?.findAllComponents(SegmentedPicker)
      .find((one) => one.props('ariaLabel') === 'Status')
    picker?.vm.$emit('update:modelValue', status)
    await flushPromises()
  }

  it('asks why once the status changes, and sends the note with it', async () => {
    await openForm(lamp)
    expect(fieldNamed('Why?')).toBeUndefined()

    await pickStatus('gone')
    expect(fieldNamed('Why?')).toBeDefined()
    await type('Why?', '  Продала сусідці  ')
    await click('Save')

    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(LAMP, {
      status: 'gone',
      status_note: 'Продала сусідці',
    })
  })

  it('sends no note when the status goes back', async () => {
    await openForm(lamp)
    await pickStatus('wanted')
    await type('Why?', 'Lost it')
    await pickStatus('owned')
    expect(fieldNamed('Why?')).toBeUndefined()
    await type('Name', 'Лампа нова')
    await click('Save')
    expect(api.updateThing).toHaveBeenLastCalledWith(LAMP, { name: 'Лампа нова' })
  })

  it('changes the status alone when no note is typed', async () => {
    await openForm(lamp)
    await pickStatus('wanted')
    await click('Save')
    expect(api.updateThing).toHaveBeenLastCalledWith(LAMP, { status: 'wanted' })
  })

  it('does not ask on a new Thing: its status is no change', async () => {
    await openForm(null)
    await pickStatus('wanted')
    expect(fieldNamed('Why?')).toBeUndefined()
  })
})

describe('Mark as … from the page menu', () => {
  async function openLamp() {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/things/:id', component: ThingView }],
    })
    await router.push(`/things/${LAMP}`)
    wrapper = mount(
      {
        components: { NDialogProvider, NMessageProvider },
        template:
          '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
      },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()
    return wrapper
  }

  async function pick(view: NonNullable<typeof wrapper>, key: string) {
    view.findComponent(ThingHeader).vm.$emit('menu', key)
    await flushPromises()
  }

  it('asks why first and sends the note with the status', async () => {
    const view = await openLamp()
    await pick(view, 'status:gone')
    expect(api.updateThing).not.toHaveBeenCalled()
    expect(view.findComponent(StatusNoteModal).props('show')).toBe(true)

    await type('Why?', 'Розбилась')
    await click('Mark as gone')

    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(LAMP, {
      status: 'gone',
      status_note: 'Розбилась',
    })
    expect(view.findComponent(StatusNoteModal).props('show')).toBe(false)
  })

  it('changes the status without a note when none is typed', async () => {
    const view = await openLamp()
    await pick(view, 'status:wanted')
    await click('Mark as wanted')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(LAMP, { status: 'wanted' })
  })

  it('stays open with the note and says why when the change fails', async () => {
    api.updateThing.mockRejectedValue(new Error('503 Service Unavailable'))
    const view = await openLamp()
    await pick(view, 'status:gone')
    await type('Why?', 'Розбилась')
    await click('Mark as gone')

    const modal = view.findComponent(StatusNoteModal)
    expect(modal.props('show')).toBe(true)
    expect(modal.props('failure')).toContain('reach the service')
    expect(fieldNamed('Why?')?.querySelector('input')?.value).toBe('Розбилась')
  })
})

describe('a change of status the page moved on from', () => {
  const OTHER = '019f0000-0000-7000-8000-0000000000c2'

  async function openLampThenOther() {
    api.getThing.mockImplementation(async (id: string) =>
      id === OTHER ? { ...lamp, id: OTHER, name: 'Чайник' } : lamp,
    )
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/things/:id', component: ThingView }],
    })
    await router.push(`/things/${LAMP}`)
    wrapper = mount(
      {
        components: { NDialogProvider, NMessageProvider },
        template:
          '<n-message-provider><n-dialog-provider><router-view /></n-dialog-provider></n-message-provider>',
      },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()
    wrapper.findComponent(ThingHeader).vm.$emit('menu', 'status:gone')
    await flushPromises()
    return { router, view: wrapper }
  }

  it('closes the question when another Thing opens', async () => {
    const { router, view } = await openLampThenOther()
    await router.push(`/things/${OTHER}`)
    await flushPromises()
    expect(view.findComponent(StatusNoteModal).props('show')).toBe(false)
  })

  it('lets the next Thing ask its own question while the first answer is on its way', async () => {
    let succeed: (value: unknown) => void = () => {}
    api.updateThing.mockReturnValueOnce(new Promise((resolve) => (succeed = resolve)))
    const { router, view } = await openLampThenOther()
    await click('Mark as gone')
    await router.push(`/things/${OTHER}`)
    await flushPromises()
    view.findComponent(ThingHeader).vm.$emit('menu', 'status:wanted')
    await flushPromises()
    const modal = () => view.findComponent(StatusNoteModal)
    expect(modal().props('busy')).toBe(false)
    await type('Why?', 'Lost it')

    succeed({ ...lamp, status: 'gone' })
    await flushPromises()
    expect(modal().props('show')).toBe(true)
    expect(fieldNamed('Why?')?.querySelector('input')?.value).toBe('Lost it')

    await click('Mark as wanted')
    expect(api.updateThing).toHaveBeenLastCalledWith(OTHER, {
      status: 'wanted',
      status_note: 'Lost it',
    })
    expect(modal().props('show')).toBe(false)
  })

  it('leaves the question reopened on the first Thing alone too', async () => {
    let succeed: (value: unknown) => void = () => {}
    api.updateThing.mockReturnValueOnce(new Promise((resolve) => (succeed = resolve)))
    const { router, view } = await openLampThenOther()
    await click('Mark as gone')
    await router.push(`/things/${OTHER}`)
    await flushPromises()
    await router.push(`/things/${LAMP}`)
    await flushPromises()
    view.findComponent(ThingHeader).vm.$emit('menu', 'status:wanted')
    await flushPromises()
    await type('Why?', 'Found it')

    succeed({ ...lamp, status: 'gone' })
    await flushPromises()
    const modal = view.findComponent(StatusNoteModal)
    expect(modal.props('show')).toBe(true)
    expect(modal.props('busy')).toBe(false)
    expect(fieldNamed('Why?')?.querySelector('input')?.value).toBe('Found it')
  })

  it('keeps a late failure off a question asked since on the same Thing', async () => {
    let fail: (error: unknown) => void = () => {}
    api.updateThing.mockReturnValueOnce(new Promise((_resolve, reject) => (fail = reject)))
    const { router, view } = await openLampThenOther()
    await click('Mark as gone')
    await router.push(`/things/${OTHER}`)
    await flushPromises()
    await router.push(`/things/${LAMP}`)
    await flushPromises()
    view.findComponent(ThingHeader).vm.$emit('menu', 'status:wanted')
    await flushPromises()

    fail(new Error('503 Service Unavailable'))
    await flushPromises()
    expect(view.findComponent(StatusNoteModal).props('failure')).toBe('')

    // Sent: the change goes through and no failure of the earlier question shows.
    await click('Mark as wanted')
    expect(view.findComponent(StatusNoteModal).props('show')).toBe(false)
    expect(document.body.textContent).not.toContain('reach the service')
  })

  it('does not put its failure on the next Thing', async () => {
    let fail: (error: unknown) => void = () => {}
    api.updateThing.mockReturnValueOnce(new Promise((_resolve, reject) => (fail = reject)))
    const { router, view } = await openLampThenOther()
    await click('Mark as gone')
    await router.push(`/things/${OTHER}`)
    await flushPromises()

    fail(new Error('503 Service Unavailable'))
    await flushPromises()

    expect(view.text()).toContain('Чайник')
    expect(document.body.textContent).not.toContain('reach the service')
    // Nor when the next Thing asks its own question.
    view.findComponent(ThingHeader).vm.$emit('menu', 'status:wanted')
    await flushPromises()
    expect(document.body.textContent).not.toContain('reach the service')
  })
})

describe('the History row', () => {
  it('shows the note under the change', () => {
    const view = describeEvent({
      event_type: 'status_changed',
      payload: { from: 'owned', to: 'gone', note: 'Продала сусідці' },
    })
    expect(view).toEqual({
      kind: 'status',
      title: 'Marked gone',
      meta: 'was owned',
      note: 'Продала сусідці',
    })
    wrapper = mount(ThingTimeline, { props: { events: [{ id: 'e1', when: '10:00', ...view }] } })
    expect(wrapper.find('.t-timeline__note').text()).toBe('Продала сусідці')
  })

  it.each([{}, { note: '' }, { note: 42 }])('has no note line without a note: %o', (extra) => {
    const view = describeEvent({
      event_type: 'status_changed',
      payload: { from: 'owned', to: 'wanted', ...extra },
    })
    expect(view.note).toBeUndefined()
    wrapper = mount(ThingTimeline, { props: { events: [{ id: 'e1', when: '10:00', ...view }] } })
    expect(wrapper.find('.t-timeline__note').exists()).toBe(false)
  })
})
