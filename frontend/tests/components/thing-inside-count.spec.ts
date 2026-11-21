// A row's and a card's "N inside" is what the Thing's Inside lists: the gone
// Things it still holds are left out, as they are on its page.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import ThingRow from '../../src/components/ThingRow.vue'
import ThingTile from '../../src/components/ThingTile.vue'

// A server holding 3 Things, 2 of them gone.
const server = {
  id: '019f0000-0000-7000-8000-000000000001',
  parent_id: null,
  name: 'hulk',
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
  warranty_until: null,
  tags: [],
  path: [],
  children_count: 3,
  inside_count: 1,
  slot_field_id: null,
  classes: [],
  missing_required: [],
  hidden_fields: [],
  cover: null,
} as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

for (const [name, component] of [
  ['a row', ThingRow],
  ['a card', ThingTile],
] as const) {
  it(`${name} counts the Things inside that are not gone`, async () => {
    const router = createRouter({
      history: createMemoryHistory(),
      routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
    })
    wrapper = mount(component, { props: { thing: server }, global: { plugins: [router] } })
    await flushPromises()
    expect(wrapper.text()).toContain('1 inside')
    expect(wrapper.text()).not.toContain('3 inside')
  })
}
