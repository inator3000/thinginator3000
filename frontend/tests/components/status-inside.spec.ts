// Marking a Thing that holds others: "Also mark the N things inside as gone?",
// asked in the page menu's Mark as …, in the Edit form's status, and by the
// Things page's bulk Status. Unticked each time it is asked (nothing is
// remembered); ticked, the change says so (`status_inside`, bulk `inside`) and
// the server marks them in the same transaction. Not asked when nothing inside
// would change. Their History entries say which Thing they went with.
import { ConfirmHost, SegmentedPicker } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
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
  insideCount: vi.fn(),
  insideCountBySearch: vi.fn(),
  bulkThings: vi.fn(),
  bulkThingsBySearch: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import StatusNoteModal from '../../src/components/StatusNoteModal.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingHeader from '../../src/components/ThingHeader.vue'
import ThingsSelectionBar from '../../src/components/ThingsSelectionBar.vue'
import { describeEvent } from '../../src/lib/thingEvents'
import ThingView from '../../src/views/things/ThingView.vue'

const BOX = '019f0000-0000-7000-8000-0000000000b1'
const box = {
  id: BOX,
  parent_id: null,
  name: 'Box',
  asset_id: null,
  asset_label: null,
  is_place: true,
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
  children_count: 2,
  descendants_count: 4,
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
const QUESTION = 'Also mark the 3 things inside as gone'

let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  setActivePinia(createPinia())
  api.updateThing.mockImplementation(async (_id: string, body: { status?: string }) => ({
    ...box,
    ...body,
  }))
  api.getThing.mockResolvedValue(box)
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  api.insideCount.mockResolvedValue({ count: 3 })
})

afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  vi.clearAllMocks()
})

/** The question's checkbox, by its words. */
function question(): HTMLInputElement | null {
  const label = [...document.body.querySelectorAll('label')].find((node) =>
    node.textContent?.includes('inside as'),
  )
  return label?.querySelector('input[type="checkbox"]') ?? null
}
function questionText(): string {
  return (
    [...document.body.querySelectorAll('label')]
      .find((node) => node.textContent?.includes('inside as'))
      ?.textContent?.trim() ?? ''
  )
}
async function tick() {
  const box = question()
  if (!box) throw new Error('no question')
  box.click()
  await flushPromises()
}
async function click(label: string) {
  const button = [...document.body.querySelectorAll('button:not([role="menuitem"])')].find(
    (node) => node.textContent?.trim() === label,
  )
  if (!button) throw new Error(`no ${label} button`)
  ;(button as HTMLButtonElement).click()
  await flushPromises()
}

describe('Mark as … from the page menu', () => {
  async function openBox(thing = box) {
    api.getThing.mockResolvedValue(thing)
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/things/:id', component: ThingView }],
    })
    await router.push(`/things/${thing.id}`)
    wrapper = mount(
      { template: '<router-view />' },
      { attachTo: document.body, global: { plugins: [router, createPinia()] } },
    )
    await flushPromises()
    return wrapper
  }
  async function pick(view: NonNullable<typeof wrapper>, key: string) {
    view.findComponent(ThingHeader).vm.$emit('menu', key)
    await flushPromises()
  }

  it('asks about what is inside, unticked: left so, only the Thing changes', async () => {
    const view = await openBox()
    await pick(view, 'status:gone')
    expect(api.insideCount).toHaveBeenCalledExactlyOnceWith([BOX], 'gone')
    expect(questionText()).toBe(QUESTION)
    expect(question()?.checked).toBe(false)

    await click('Mark as gone')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(BOX, { status: 'gone' })
  })

  it('ticked, marks them too, with the note', async () => {
    const view = await openBox()
    await pick(view, 'status:gone')
    await tick()
    const input = document.body.querySelector<HTMLInputElement>(
      'input[aria-label="Why the status changes"]',
    )
    input!.value = 'Sold the lot'
    input!.dispatchEvent(new Event('input'))
    await flushPromises()
    const insideLoads = () =>
      api.listThings.mock.calls.filter(([query]) => query?.parent_id === BOX).length
    const before = insideLoads()
    await click('Mark as gone')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(BOX, {
      status: 'gone',
      status_note: 'Sold the lot',
      status_inside: true,
    })
    // What is inside changed too: the Inside card loads again (and its gone count).
    expect(insideLoads()).toBeGreaterThan(before)
  })

  it('remembers nothing: asked again, it is unticked', async () => {
    const view = await openBox()
    await pick(view, 'status:gone')
    await tick()
    view.findComponent(StatusNoteModal).vm.$emit('update:show', false)
    await flushPromises()
    await pick(view, 'status:wanted')
    expect(questionText()).toBe('Also mark the 3 things inside as wanted')
    expect(question()?.checked).toBe(false)
  })

  it('does not ask when nothing inside would change', async () => {
    api.insideCount.mockResolvedValue({ count: 0 })
    const view = await openBox()
    await pick(view, 'status:gone')
    expect(question()).toBeNull()
    await click('Mark as gone')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(BOX, { status: 'gone' })
  })

  it('does not even count for a Thing that holds nothing', async () => {
    const view = await openBox({ ...box, children_count: 0, descendants_count: 0 })
    await pick(view, 'status:gone')
    expect(api.insideCount).not.toHaveBeenCalled()
    expect(question()).toBeNull()
  })

  it('one thing inside is "the thing inside"', async () => {
    api.insideCount.mockResolvedValue({ count: 1 })
    const view = await openBox()
    await pick(view, 'status:gone')
    expect(questionText()).toBe('Also mark the thing inside as gone')
  })
})

describe('the Edit form', () => {
  const show = ref(false)

  async function openForm(thing: Record<string, unknown>) {
    show.value = false
    const Host = defineComponent({
      setup: () => () =>
        h(ThingFormModal, {
          show: show.value,
          thing,
          'onUpdate:show': (value: boolean) => (show.value = value),
        }),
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

  it('asks once the status changes; ticked, the save marks them too', async () => {
    await openForm(box)
    expect(question()).toBeNull()
    await pickStatus('gone')
    expect(api.insideCount).toHaveBeenLastCalledWith([BOX], 'gone')
    expect(questionText()).toBe(QUESTION)
    await tick()
    await click('Save')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(BOX, {
      status: 'gone',
      status_inside: true,
    })
  })

  it('unticked, or with the status back as it was, sends no status_inside', async () => {
    await openForm(box)
    await pickStatus('gone')
    await tick()
    await pickStatus('owned')
    expect(question()).toBeNull()
    await pickStatus('wanted')
    // Asked again for the new status, unticked.
    expect(question()?.checked).toBe(false)
    await click('Save')
    expect(api.updateThing).toHaveBeenCalledExactlyOnceWith(BOX, { status: 'wanted' })
  })
})

describe('bulk Status on the Things page', () => {
  const item = (name: string, children = 0) => ({
    ...box,
    id: `019f0000-0000-7000-8000-${name.padStart(12, '0')}`,
    name,
    children_count: children,
    fields: {},
  })
  const results = (ids: string[]) => ({
    done: ids.length,
    unchanged: 0,
    failed: 0,
    results: ids.map((id) => ({ id, outcome: 'done', code: null, message: null })),
  })

  async function mountBar(picked: ReturnType<typeof item>[], extra: Record<string, unknown> = {}) {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { render: () => null } }],
    })
    await router.push('/')
    wrapper = mount(ThingsSelectionBar, {
      props: { picked, allPicked: false, columns: [], ...extra },
      attachTo: document.body,
      global: { plugins: [router] },
    })
    await flushPromises()
  }
  async function status(label: string) {
    const trigger = [...document.body.querySelectorAll<HTMLElement>('button')].find(
      (one) => one.textContent?.trim() === 'Status',
    )
    trigger?.click()
    await flushPromises()
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    ;[...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((one) => one.textContent?.trim() === label)
      ?.click()
    await flushPromises()
  }

  it('applies at once when none of them holds anything', async () => {
    const picked = [item('amp'), item('lens')]
    api.bulkThings.mockResolvedValue(results(picked.map((one) => one.id)))
    await mountBar(picked)
    await status('Gone')
    expect(api.insideCount).not.toHaveBeenCalled()
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      ids: picked.map((one) => one.id),
      status: 'gone',
    })
  })

  it('asks when they hold things; unticked, only those picked change', async () => {
    const picked = [item('amp'), item('crate', 2)]
    const ids = picked.map((one) => one.id)
    api.bulkThings.mockResolvedValue(results(ids))
    await mountBar(picked)
    await status('Gone')
    expect(api.insideCount).toHaveBeenCalledExactlyOnceWith(ids, 'gone')
    expect(api.bulkThings).not.toHaveBeenCalled()
    expect(questionText()).toBe(QUESTION)
    expect(question()?.checked).toBe(false)
    await click('Mark as gone')
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      ids,
      status: 'gone',
    })
  })

  it('ticked, marks what they hold too', async () => {
    const picked = [item('amp'), item('crate', 2)]
    const ids = picked.map((one) => one.id)
    api.bulkThings.mockResolvedValue(results(ids))
    await mountBar(picked)
    await status('Gone')
    await tick()
    await click('Mark as gone')
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      ids,
      status: 'gone',
      inside: true,
    })
  })

  it('applies at once when nothing they hold would change', async () => {
    api.insideCount.mockResolvedValue({ count: 0 })
    const picked = [item('crate', 2)]
    api.bulkThings.mockResolvedValue(results([picked[0].id]))
    await mountBar(picked)
    await status('Gone')
    expect(api.bulkThings).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      ids: [picked[0].id],
      status: 'gone',
    })
  })
})

describe('bulk Status over a whole search (Select all N)', () => {
  const item = (name: string, children = 0) => ({
    ...box,
    id: `019f0000-0000-7000-8000-${name.padStart(12, '0')}`,
    name,
    children_count: children,
    fields: {},
  })
  const left = item('lamp').id
  const search = { q: 'old' }
  const wholeSearch = {
    allPicked: true,
    count: 9,
    allCount: 10,
    scope: { kind: 'search' as const, excludeIds: [left], count: 9 },
    search,
  }
  async function mountBar() {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/', component: { render: () => null } }],
    })
    await router.push('/')
    // With the kit's ConfirmHost: the whole search is confirmed first.
    const picked = [item('amp'), item('crate', 2)]
    wrapper = mount(
      {
        render: () => [
          h(ThingsSelectionBar, { picked, columns: [], ...wholeSearch }),
          h(ConfirmHost),
        ],
      },
      { attachTo: document.body, global: { plugins: [router] } },
    )
    await flushPromises()
  }
  async function status(label: string) {
    const trigger = [...document.body.querySelectorAll<HTMLElement>('button')].find(
      (one) => one.textContent?.trim() === 'Status',
    )
    trigger?.click()
    await flushPromises()
    const menu = document.getElementById(trigger?.getAttribute('aria-controls') ?? '')
    ;[...(menu?.querySelectorAll<HTMLElement>('[role="menuitem"]') ?? [])]
      .find((one) => one.textContent?.trim() === label)
      ?.click()
    await flushPromises()
  }

  it('says first that it is the whole search, then counts what it holds by the search; ticked, marks it too', async () => {
    api.insideCountBySearch.mockResolvedValue({ count: 3 })
    api.bulkThingsBySearch.mockResolvedValue({ count: 9, done: 9, unchanged: 0 })
    await mountBar()
    await status('Gone')
    expect(document.body.textContent).toContain(
      'Every thing the search finds but the 1 you let go, loaded or not.',
    )
    expect(api.insideCountBySearch).not.toHaveBeenCalled()
    await click('Mark gone')
    expect(api.insideCount).not.toHaveBeenCalled()
    expect(api.insideCountBySearch).toHaveBeenCalledExactlyOnceWith(search, [left], 'gone')
    expect(questionText()).toBe(QUESTION)
    expect(question()?.checked).toBe(false)
    await tick()
    await click('Mark as gone')
    expect(api.bulkThings).not.toHaveBeenCalled()
    expect(api.bulkThingsBySearch).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      status: 'gone',
      inside: true,
      search,
      exclude_ids: [left],
      count: 9,
    })
  })

  it('unticked, only what the search finds changes', async () => {
    api.insideCountBySearch.mockResolvedValue({ count: 3 })
    api.bulkThingsBySearch.mockResolvedValue({ count: 9, done: 9, unchanged: 0 })
    await mountBar()
    await status('Gone')
    await click('Mark gone')
    await click('Mark as gone')
    expect(api.bulkThingsBySearch).toHaveBeenCalledExactlyOnceWith({
      action: 'status',
      status: 'gone',
      search,
      exclude_ids: [left],
      count: 9,
    })
  })
})

describe('the History entry of a Thing marked with its container', () => {
  it('says which Thing it went with', () => {
    const view = describeEvent({
      id: 'e1',
      event_type: 'status_changed',
      payload: {
        from: 'owned',
        to: 'gone',
        note: 'Sold the lot',
        container: { id: BOX, name: 'Box', is_place: true },
      },
      created_at: '2026-11-25T08:00:00Z',
    } as never)
    expect(view.title).toBe('Marked gone')
    expect(view.meta).toBe('was owned · with Box')
    expect(view.note).toBe('Sold the lot')
  })
})
