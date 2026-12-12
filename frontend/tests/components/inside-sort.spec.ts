// A Thing page's Inside: sorted as picked (one choice for every Thing's page,
// remembered by the browser), the gone Things left out behind a "Show N gone"
// row at the end, and a heading that still counts them all.
import { SelectChip } from '@inator3000/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import { useThingPage } from '../../src/lib/thingPage'

const SHELF = '019f0000-0000-7000-8000-0000000000a1'
const BOX = '019f0000-0000-7000-8000-0000000000a2'

const child = (name: string, status = 'owned', price: string | null = null) => ({
  id: `019f0000-0000-7000-8000-${name.length.toString().padStart(12, '0')}`,
  parent_id: SHELF,
  name,
  asset_id: null,
  asset_label: null,
  status,
  quantity: 1,
  manufacturer: null,
  model: null,
  purchased_at: null,
  price,
  currency: price ? 'UAH' : null,
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 0,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
})
const shelf = (id: string, children: number, hidden: string[] = []) => ({
  id,
  name: 'Полиця',
  status: 'owned',
  children_count: children,
  descendants_count: children,
  applied_classes: [],
  hidden_fields: hidden,
})
const page = (items: unknown[], total = items.length) => ({
  items,
  next_cursor: null,
  has_more: false,
  total,
})

type Query = {
  status?: string[]
  sort?: string
  direction?: string
  parent_id?: string
  slotted?: boolean
  cursor?: string
}
const insideAsked = () =>
  api.listThings.mock.calls
    .map(([query]) => query as Query)
    .filter((query) => JSON.stringify(query.status) !== '["gone"]')
const lastInside = () => insideAsked().at(-1)

let kept: unknown[]
let gone: unknown[]
let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  vi.clearAllMocks()
  localStorage.clear()
  kept = [child('Кавоварка', 'owned', '15999.00'), child('Лампа', 'wanted')]
  gone = [child('Старий чайник', 'gone')]
  api.getThing.mockImplementation(async (id: string) => shelf(id, 3))
  api.thingEvents.mockResolvedValue(page([]))
  api.listThings.mockImplementation(async (query: Query) => {
    // One more gone Thing sits in a slot: Parts & slots shows it, not Inside.
    if (JSON.stringify(query.status) === '["gone"]')
      return page(gone.slice(0, 1), gone.length + (query.slotted === false ? 0 : 1))
    return page(query.status ? kept : [...kept, ...gone])
  })
})
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
  localStorage.clear()
})

let insidePager: ReturnType<typeof useThingPage>['inside'] | undefined
async function open(id = SHELF) {
  const thingId = ref(id)
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { render: () => null } }],
  })
  const Host = defineComponent({
    setup() {
      const data = useThingPage(thingId)
      insidePager = data.inside
      const view = ref<'rows' | 'cards'>('rows')
      return () =>
        data.thing.value
          ? h(ThingInsideCard, {
              thing: data.thing.value,
              pager: data.inside,
              sort: data.insideSort,
              goneCount: data.goneInside.value,
              view: view.value,
              'onUpdate:view': (next: 'rows' | 'cards') => {
                view.value = next
              },
              showGone: data.showGone.value,
              'onUpdate:showGone': (next: boolean) => {
                data.showGone.value = next
              },
            })
          : null
    },
  })
  wrapper = mount(() => h(Host), {
    attachTo: document.body,
    global: { plugins: [router], stubs: { transition: false } },
  })
  await flushPromises()
  return thingId
}

const text = () => document.body.textContent ?? ''
const goneRow = () =>
  [...document.body.querySelectorAll('.t-inside__gone button')][0] as HTMLElement | undefined

describe('Inside', () => {
  it('leaves the gone Things out, and offers them at the end', async () => {
    await open()

    expect(lastInside()).toMatchObject({ parent_id: SHELF, status: ['owned', 'wanted'] })
    expect(text()).toContain('Кавоварка')
    expect(text()).not.toContain('Старий чайник')
    expect(goneRow()?.textContent?.trim()).toBe('Show 1 gone')
    // The heading counts what is inside, gone or not.
    expect(document.body.querySelector('.ik-card__hint')?.textContent).toBe('3')

    goneRow()?.click()
    await flushPromises()

    expect(lastInside()?.status).toBeUndefined()
    expect(text()).toContain('Старий чайник')
    expect(goneRow()?.textContent?.trim()).toBe('Hide gone')

    goneRow()?.click()
    await flushPromises()
    expect(lastInside()?.status).toEqual(['owned', 'wanted'])
    expect(text()).not.toContain('Старий чайник')
  })

  it('has no gone row without gone Things, and is not "empty" with only gone ones', async () => {
    gone = []
    await open()
    expect(goneRow()).toBeUndefined()
    wrapper?.unmount()

    kept = []
    gone = [child('Старий чайник', 'gone')]
    await open()
    expect(goneRow()?.textContent?.trim()).toBe('Show 1 gone')
    expect(text()).not.toContain('Nothing inside yet')
  })

  it('waits for the last page before offering the gone ones', async () => {
    api.listThings.mockImplementation(async (query: Query) => {
      if (JSON.stringify(query.status) === '["gone"]') return page(gone, gone.length)
      return { ...page(kept), next_cursor: 'next', has_more: true }
    })
    await open()
    expect(goneRow()).toBeUndefined()
  })

  it('sorts as picked, the same on the next Thing and the next visit', async () => {
    const thingId = await open()
    expect(lastInside()).toMatchObject({ sort: 'name', direction: 'asc' })

    wrapper?.findComponent(SelectChip).vm.$emit('update:modelValue', 'price')
    await flushPromises()
    expect(lastInside()).toMatchObject({ sort: 'price', direction: 'desc' })
    // What the list is sorted by shows beside each.
    expect(text()).toContain('15,999')

    thingId.value = BOX
    await flushPromises()
    expect(lastInside()).toMatchObject({ parent_id: BOX, sort: 'price', direction: 'desc' })

    wrapper?.unmount()
    await open()
    expect(lastInside()).toMatchObject({ sort: 'price', direction: 'desc' })
  })

  it('offers Recently changed, the last edited first, and keeps it for the next visit', async () => {
    await open()
    const offered = wrapper?.findComponent(SelectChip).props('options') as { value: string }[]
    expect(offered.map((one) => one.value)).toContain('changed')

    wrapper?.findComponent(SelectChip).vm.$emit('update:modelValue', 'changed')
    await flushPromises()
    expect(lastInside()).toMatchObject({ sort: 'changed', direction: 'desc' })

    wrapper?.unmount()
    await open()
    expect(lastInside()).toMatchObject({ sort: 'changed', direction: 'desc' })
  })

  it('shows the gone ones of one Thing only on its page', async () => {
    const thingId = await open()
    goneRow()?.click()
    await flushPromises()
    expect(lastInside()?.status).toBeUndefined()

    thingId.value = BOX
    await flushPromises()
    expect(lastInside()).toMatchObject({ parent_id: BOX, status: ['owned', 'wanted'] })
    // Asked once for the next Thing, not again as its gone ones are put away.
    expect(insideAsked().filter((query) => query.parent_id === BOX)).toHaveLength(1)
  })

  it("does not count the last Thing's gone ones on the next Thing's page", async () => {
    let late!: (value: unknown) => void
    api.listThings.mockImplementation(async (query: Query) => {
      if (JSON.stringify(query.status) !== '["gone"]') return page(kept)
      if (query.parent_id === SHELF) return new Promise((resolve) => (late = resolve))
      return page([], 0)
    })
    const thingId = await open()
    thingId.value = BOX
    await flushPromises()

    late(page(gone, 5))
    await flushPromises()

    expect(goneRow()).toBeUndefined()
  })

  it("keeps the last Thing's gone count to itself when the next one's cannot be had", async () => {
    const thingId = await open()
    expect(goneRow()?.textContent?.trim()).toBe('Show 1 gone')
    api.listThings.mockImplementation(async (query: Query) => {
      if (JSON.stringify(query.status) === '["gone"]') throw new Error('offline')
      return page(kept)
    })

    thingId.value = BOX
    await flushPromises()

    expect(text()).toContain('Кавоварка')
    expect(goneRow()).toBeUndefined()
  })

  it('counts the gone ones once for a Thing, not again for each page', async () => {
    api.listThings.mockImplementation(async (query: Query) => {
      if (JSON.stringify(query.status) === '["gone"]') return page(gone, gone.length)
      return query.cursor
        ? page([child('Дриль')])
        : { ...page(kept), next_cursor: 'next', has_more: true }
    })
    await open()
    await insidePager?.append()
    await flushPromises()

    expect(text()).toContain('Дриль')
    const counts = api.listThings.mock.calls.filter(
      ([query]) => JSON.stringify((query as Query).status) === '["gone"]',
    )
    expect(counts).toHaveLength(1)
    expect(goneRow()?.textContent?.trim()).toBe('Show 1 gone')
  })

  it("is sorted by its own choice, not the Things list's", async () => {
    localStorage.setItem('thinginator.sort.field', 'warranty')
    localStorage.setItem('thinginator.sort.direction', 'desc')
    await open()
    expect(lastInside()).toMatchObject({ sort: 'name', direction: 'asc' })
  })

  it('offers no sort for one Thing inside', async () => {
    kept = [child('Кавоварка')]
    gone = []
    await open()
    expect(text()).toContain('Кавоварка')
    expect(wrapper?.findComponent(SelectChip).exists()).toBe(false)
  })

  it('goes back to names when the workspace leaves the warranty out', async () => {
    localStorage.setItem('thinginator.inside.sort.field', 'warranty')
    api.getThing.mockImplementation(async (id: string) => shelf(id, 3, ['warranty_until']))
    await open()
    expect(lastInside()).toMatchObject({ sort: 'name', direction: 'asc' })
  })
})
