// The Thing page's data (useThingPage) when the page moves on to another
// Thing while an answer for the previous one is on its way: the answer must
// not land on the next Thing's page, whether or not the next reload arrives.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { defineComponent, nextTick, ref } from 'vue'

const DRILL = '019f0000-0000-7000-8000-0000000000d1'
const GARAGE = '019f0000-0000-7000-8000-0000000000d2'

const thing = (id: string, name: string, status = 'owned') => ({ id, name, status })
const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
const never = () => new Promise<never>(() => {})

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  updateThing: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { useThingPage } from '../../src/lib/thingPage'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  vi.clearAllMocks()
})

async function open(id: string) {
  const thingId = ref(id)
  let page!: ReturnType<typeof useThingPage>
  wrapper = mount(
    defineComponent({
      setup() {
        page = useThingPage(thingId)
        return () => null
      },
    }),
  )
  await flushPromises()
  return { thingId, page }
}

describe('an answer for the Thing the page has left', () => {
  it("a reload after a save leaves the next Thing's page and lists alone", async () => {
    api.listThings.mockResolvedValue(empty)
    api.thingEvents.mockResolvedValue(empty)
    api.getThing.mockResolvedValueOnce(thing(DRILL, 'Drill'))
    const { thingId, page } = await open(DRILL)
    // The reload after the save answers only once the page is on Garage.
    let reload!: (value: unknown) => void
    api.getThing.mockImplementationOnce(() => new Promise((resolve) => (reload = resolve)))
    const refreshed = page.refresh()
    api.getThing.mockResolvedValueOnce(thing(GARAGE, 'Garage'))
    thingId.value = GARAGE
    await flushPromises()
    reload(thing(DRILL, 'Drill'))
    await refreshed
    await flushPromises()
    expect(page.thing.value?.name).toBe('Garage')
    expect(page.refreshFailure.value).toBe('')
    // Garage's Inside and History load once, as the page moved to it.
    const forGarage = (calls: unknown[][]) =>
      calls.filter((call) => JSON.stringify(call).includes(GARAGE)).length
    expect(forGarage(api.listThings.mock.calls)).toBe(1)
    expect(forGarage(api.thingEvents.mock.calls)).toBe(1)
  })

  it('a status change of the previous Thing does not replace the next one', async () => {
    api.listThings.mockResolvedValue(empty)
    api.thingEvents.mockResolvedValue(empty)
    api.getThing.mockResolvedValueOnce(thing(DRILL, 'Drill'))
    const { thingId, page } = await open(DRILL)
    let answer!: (value: unknown) => void
    api.updateThing.mockImplementationOnce(() => new Promise((resolve) => (answer = resolve)))
    const changed = page.setStatus('gone')
    api.getThing.mockResolvedValueOnce(thing(GARAGE, 'Garage'))
    thingId.value = GARAGE
    await flushPromises()
    // Garage's next reload would not come back to paint over a stale Drill.
    api.getThing.mockImplementation(never)
    answer(thing(DRILL, 'Drill', 'gone'))
    await changed
    await nextTick()
    expect(page.thing.value?.name).toBe('Garage')
  })

  it("a class dialog's answer for the previous Thing does not replace the next one", async () => {
    api.listThings.mockResolvedValue(empty)
    api.thingEvents.mockResolvedValue(empty)
    api.getThing.mockResolvedValueOnce(thing(GARAGE, 'Garage'))
    const { page } = await open(GARAGE)
    api.getThing.mockImplementation(never)
    page.applied(thing(DRILL, 'Drill') as never)
    await nextTick()
    expect(page.thing.value?.name).toBe('Garage')
  })
})

describe('a photo or document change', () => {
  it('reloads the Thing (its cover and counts) and its history', async () => {
    api.listThings.mockResolvedValue(empty)
    api.thingEvents.mockResolvedValue(empty)
    api.getThing.mockResolvedValue(thing(DRILL, 'Drill'))
    const { page } = await open(DRILL)
    const events = api.thingEvents.mock.calls.length
    const loads = api.getThing.mock.calls.length
    page.filesChanged()
    await flushPromises()
    expect(api.thingEvents.mock.calls.length).toBe(events + 1)
    expect(api.getThing.mock.calls.length).toBe(loads + 1)
  })
})
