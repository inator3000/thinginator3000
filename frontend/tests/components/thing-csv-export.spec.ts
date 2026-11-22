// ⋯ → Export inside as CSV on the page of a Thing that holds others (a
// place: the bill of materials): everything inside it at any depth, with the
// Things table's columns as last chosen, each one's path, and what the owned
// ones cost, saved under the name the server gives.
import { ActionMenu, ConfirmHost, clearToasts, Toaster } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { h } from 'vue'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const HOUSE = '019f0000-0000-7000-8000-0000000000c1'

function thing(id: string, name: string, extra: Record<string, unknown> = {}) {
  return {
    id,
    parent_id: null,
    name,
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
    photos_count: 0,
    documents_count: 0,
    created_at: '2026-10-19T10:00:00Z',
    updated_at: '2026-10-19T10:00:00Z',
    ...extra,
  }
}

const api = vi.hoisted(() => ({
  getThing: vi.fn(),
  listThings: vi.fn(),
  thingEvents: vi.fn(),
  tags: vi.fn(),
  classes: vi.fn(),
  placeTree: vi.fn(),
  photos: vi.fn(),
  documents: vi.fn(),
  maintenance: vi.fn(),
  exportThingsCsv: vi.fn(),
}))
vi.mock('@inator/ui-kit/runtime', async (original) => {
  const real = await original<typeof import('@inator/ui-kit/runtime')>()
  return { ...real, downloadBlob: vi.fn() }
})
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import { downloadBlob } from '@inator/ui-kit/runtime'
import { workspaceStore } from '../../src/api/client'
import ThingHeader from '../../src/components/ThingHeader.vue'
import { thingMenu } from '../../src/lib/thingSpecs'
import ThingView from '../../src/views/things/ThingView.vue'

const empty = { items: [], next_cursor: null, has_more: false, total: 0 }
let wrapper: ReturnType<typeof mount> | undefined

beforeEach(() => {
  localStorage.clear()
  workspaceStore.sync({
    workspaces: [{ id: 'w1', name: 'Home', kind: 'personal', role: 'owner' }],
    default_workspace_id: 'w1',
  })
  api.getThing.mockResolvedValue(
    thing(HOUSE, 'Будинок', { is_place: true, children_count: 2, descendants_count: 5 }),
  )
  api.listThings.mockResolvedValue(empty)
  api.thingEvents.mockResolvedValue(empty)
  api.tags.mockResolvedValue([])
  api.classes.mockResolvedValue({ items: [] })
  api.placeTree.mockResolvedValue({ items: [] })
  api.photos.mockResolvedValue({ items: [], limit: 20 })
  api.documents.mockResolvedValue({ items: [], limit: 20 })
  api.maintenance.mockResolvedValue({ items: [], spent: [], limit: 500 })
  api.exportThingsCsv.mockResolvedValue(
    new Response(new Blob(['\ufeffLabel number\r\n']), {
      headers: {
        'content-disposition': `attachment; filename*=UTF-8''%D0%91%D1%83%D0%B4%D0%B8%D0%BD%D0%BE%D0%BA%202026-11-22.csv`,
      },
    }),
  )
})

afterEach(() => {
  vi.clearAllMocks()
  clearToasts()
  wrapper?.unmount()
  wrapper = undefined
  workspaceStore.clear()
  document.body.innerHTML = ''
})

async function openHouse() {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: ThingView },
      { path: '/:rest(.*)*', component: { template: '<p />' } },
    ],
  })
  await router.push(`/things/${HOUSE}`)
  wrapper = mount(
    { render: () => [h(RouterView), h(ConfirmHost), h(Toaster)] },
    { attachTo: document.body, global: { plugins: [router, createPinia()] } },
  )
  await flushPromises()
  return wrapper
}

// The Export inside as CSV row of the ⋯ menu the header renders.
function exportRow(header: ReturnType<NonNullable<typeof wrapper>['findComponent']>) {
  const menu = header
    .findAllComponents(ActionMenu)
    .find((one) =>
      (one.props('options') as ReturnType<typeof thingMenu>).some(
        (option) => 'key' in option && option.key === 'export-csv',
      ),
    )
  return (menu?.props('options') as ReturnType<typeof thingMenu> | undefined)?.find(
    (option) => 'key' in option && option.key === 'export-csv',
  )
}

const keys = (options: ReturnType<typeof thingMenu>) =>
  options.map((option) => ('key' in option ? option.key : ''))

describe('Export inside as CSV', () => {
  it('is offered for a Thing that holds others, to its owners and editors', () => {
    const house = thing(HOUSE, 'House', { is_place: true, descendants_count: 3 })
    expect(keys(thingMenu(house as never, true))).toContain('export-csv')
    expect(
      keys(thingMenu(thing(HOUSE, 'Empty shelf', { is_place: true }) as never, true)),
    ).not.toContain('export-csv')
    expect(keys(thingMenu(house as never, false))).not.toContain('export-csv')
  })

  it('saves everything inside with the columns last chosen and the totals', async () => {
    localStorage.setItem('thinginator.columns:w1', 'name,maker,server.ram')
    const view = await openHouse()

    view.findComponent(ThingHeader).vm.$emit('menu', 'export-csv')
    await flushPromises()

    expect(api.exportThingsCsv).toHaveBeenCalledExactlyOnceWith({
      within: HOUSE,
      columns: ['name', 'maker', 'server.ram'],
      totals: true,
    })
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), 'Будинок 2026-11-22.csv')
  })

  it('takes the table’s default columns where none were chosen', async () => {
    const view = await openHouse()

    view.findComponent(ThingHeader).vm.$emit('menu', 'export-csv')
    await flushPromises()

    expect(api.exportThingsCsv).toHaveBeenCalledWith(
      expect.objectContaining({ columns: ['name', 'class', 'place', 'status', 'quantity'] }),
    )
  })

  it('makes one at a time: the row is off while it is made, and a second pick waits for none', async () => {
    let answer: (value: Response) => void = () => {}
    api.exportThingsCsv.mockReturnValue(new Promise<Response>((resolve) => (answer = resolve)))
    const view = await openHouse()
    const header = view.findComponent(ThingHeader)

    header.vm.$emit('menu', 'export-csv')
    await flushPromises()
    header.vm.$emit('menu', 'export-csv')
    await flushPromises()

    expect(api.exportThingsCsv).toHaveBeenCalledTimes(1)
    // The ⋯ menu the header shows has the row off while the file is made.
    expect(exportRow(header)).toMatchObject({ disabled: true })

    answer(
      new Response(new Blob(['x']), {
        headers: { 'content-disposition': 'attachment; filename="h.csv"' },
      }),
    )
    await flushPromises()
    expect(downloadBlob).toHaveBeenCalledWith(expect.any(Blob), 'h.csv')
    expect(exportRow(header)).toMatchObject({ disabled: false })
  })

  it('says so when it fails, and saves nothing', async () => {
    api.exportThingsCsv.mockRejectedValue(new Error('Too many exports; try again in a minute'))
    const view = await openHouse()

    view.findComponent(ThingHeader).vm.$emit('menu', 'export-csv')
    await flushPromises()

    expect(downloadBlob).not.toHaveBeenCalled()
    const said = [...document.querySelectorAll('.ik-toast__text')].map((one) => one.textContent)
    expect(said.join(' ')).toMatch(/CSV|Too many exports/)
  })
})
