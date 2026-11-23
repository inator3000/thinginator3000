// The line under a Thing's name on a card or a row says where it lives, and
// only that (Misaka: on the dashboard's Recently added one card read "Aqara",
// its maker, and the next "Kitchen", its place). A Thing with no place has
// nothing there: never its maker, its model or anything else in place of it.
// A tile keeps the line's height, empty, so a grid of them stays even.
import { useCursorPager } from '@inator/ui-kit/v2'
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type {
  AppliedClass,
  DashboardCardResult,
  Thing,
  ThingSummary,
} from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import DashboardFormatCard from '../../src/components/dashboard/DashboardFormatCard.vue'
import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import ThingRow from '../../src/components/ThingRow.vue'
import ThingTile from '../../src/components/ThingTile.vue'
import { useStoredSort } from '../../src/lib/view'

const KITCHEN = { id: '019f0000-0000-7000-8000-0000000000a0', name: 'Kitchen', is_place: true }

const thing = (extra: Partial<ThingSummary> = {}): ThingSummary =>
  ({
    id: '019f0000-0000-7000-8000-0000000000a1',
    parent_id: null,
    name: 'Door sensor',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: 'Aqara',
    model: 'MCCGQ11LM',
    serial_number: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path: [],
    children_count: 0,
    inside_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-11-20T10:00:00Z',
    ...extra,
  }) as unknown as ThingSummary

// Two Things directly on a shelf in the kitchen, one of them with no maker.
const SHELF = { id: '019f0000-0000-7000-8000-0000000000b0', name: 'Shelf', is_place: true }
const onShelf = () =>
  [nowhere, inKitchen].map((one, index) =>
    thing({
      ...one,
      id: `019f0000-0000-7000-8000-0000000000b${index + 1}`,
      parent_id: SHELF.id,
      path: [KITCHEN, SHELF],
    }),
  )

const nowhere = thing()
const inKitchen = thing({
  id: '019f0000-0000-7000-8000-0000000000a2',
  name: 'Kettle',
  parent_id: KITCHEN.id,
  path: [KITCHEN],
  manufacturer: 'Bosch',
  model: 'TWK7203',
})

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

async function show(component: unknown, props: Record<string, unknown>) {
  wrapper?.unmount()
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  // biome-ignore lint/suspicious/noExplicitAny: one mount for a row, a tile and a card.
  wrapper = mount(component as any, { props, global: { plugins: [router] } })
  await flushPromises()
  return wrapper
}

describe('the line under the name', () => {
  for (const [name, component] of [
    ['a tile', ThingTile],
    ['a row', ThingRow],
  ] as const) {
    it(`${name} of a Thing with a maker and no place says nothing under the name`, async () => {
      const shown = await show(component, { thing: nowhere })
      expect(shown.text()).toContain('Door sensor')
      expect(shown.text()).not.toContain('Aqara')
      expect(shown.text()).not.toContain('MCCGQ11LM')
    })

    it(`${name} of a Thing with a place says the place, not its maker`, async () => {
      const shown = await show(component, { thing: inKitchen })
      expect(shown.text()).toContain('Kitchen')
      expect(shown.text()).not.toContain('Bosch')
      expect(shown.text()).not.toContain('TWK7203')
    })
  }

  it('a row still says how many, which its line under the name used to carry', async () => {
    for (const one of [nowhere, inKitchen]) {
      const shown = await show(ThingRow, { thing: { ...one, quantity: 3 } })
      expect(shown.text()).toContain('×3')
      expect(shown.text()).not.toContain(one.manufacturer ?? '')
    }
  })

  it('a tile with no place keeps the line, empty, as tall as one with a place', async () => {
    const lines: (string | undefined)[] = []
    for (const one of [nowhere, inKitchen]) {
      const line = (await show(ThingTile, { thing: one })).find('.t-tile__metarow')
      lines.push(line.exists() ? line.text() : undefined)
    }
    expect(lines).toEqual(['', 'Kitchen'])
  })

  // A Thing's Inside lists what is in it: the place each one is in is the
  // page itself, said once in its heading, not again under every name.
  for (const view of ['rows', 'cards'] as const)
    it(`a Thing's Inside, as ${view}, does not repeat the page under each name, nor the maker`, async () => {
      const inside = onShelf()
      const pager = useCursorPager<ThingSummary>({
        fetchPage: async () => ({ items: inside, next_cursor: null, has_more: false }),
      })
      await pager.reset()
      const shown = await show(ThingInsideCard, {
        thing: {
          ...SHELF,
          path: [KITCHEN],
          applied_classes: [],
          children_count: 2,
          descendants_count: 2,
        } as unknown as Thing,
        pager,
        sort: useStoredSort('test.inside'),
        goneCount: 0,
        view,
        showGone: false,
      })
      const text = shown.text()
      expect(text).toContain('Door sensor')
      expect(text).toContain('Kettle')
      for (const word of ['Shelf', 'Kitchen', 'Aqara', 'Bosch']) expect(text).not.toContain(word)
    })

  // A class's slots on the page list what is in it too.
  for (const view of ['rows', 'cards'] as const)
    it(`a slot on a Thing's page, as ${view}, does not repeat the page under each name`, async () => {
      const field = {
        id: '019f0000-0000-7000-8000-0000000000d1',
        name: 'Sensors',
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
          count: 2,
          missing: 0,
          free: null,
          accepts_classes: [],
          children: onShelf(),
          off_class_ids: [],
        },
      }
      const block = { id: 'b', name: 'Smart home', description: null, fields: [field] }
      const shown = await show(ClassBlock, {
        block: block as unknown as AppliedClass,
        sort: useStoredSort('test.slots'),
        view,
      })
      const text = shown.text()
      expect(text).toContain('Door sensor')
      expect(text).toContain('Kettle')
      for (const word of ['Shelf', 'Kitchen', 'Aqara', 'Bosch']) expect(text).not.toContain(word)
    })

  it('on the page of a place, a Thing further down says where below it', async () => {
    const BOX = { id: '019f0000-0000-7000-8000-0000000000c0', name: 'Box 3', is_place: true }
    const deep = thing({ path: [KITCHEN, BOX] })
    for (const component of [ThingTile, ThingRow]) {
      const shown = await show(component, { thing: deep, within: KITCHEN.id })
      expect(shown.text()).toContain('Box 3')
      expect(shown.text()).not.toContain('Kitchen')
    }
  })

  it("the dashboard's Recently added: the place on one, nothing on the other", async () => {
    const result = {
      things: 2,
      rows: [{ thing: nowhere }, { thing: inKitchen }],
    } as unknown as DashboardCardResult
    const shown = await show(DashboardFormatCard, {
      title: 'Recently added',
      query: 'sort:added',
      format: 'tiles',
      result,
    })
    const tiles = shown.findAll('.t-tile__body')
    expect(tiles).toHaveLength(2)
    expect(tiles[0]?.text()).not.toContain('Aqara')
    expect(tiles[1]?.text()).toContain('Kitchen')
    expect(tiles[1]?.text()).not.toContain('Bosch')
  })
})
