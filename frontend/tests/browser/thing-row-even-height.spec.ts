// Rows of Things in one list are all as tall as each other (Misaka, on a
// Thing's Inside card): a Thing directly in the page has no place line under
// its name, and its row is no shorter than one that has an asset label, ×2
// or a "wanted" chip on that line. A tile keeps its line's height the same
// way. Measured in Chromium with the kit's and the app's styles.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { Card, CardRows } from '@inator/ui-kit/v2'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingSummary } from '../../src/api/contracts'
import ThingRow from '../../src/components/ThingRow.vue'

const PAGE = { id: '019f0000-0000-7000-8000-0000000000a0', name: 'Desk PC', is_place: false }
const thing = (n: number, name: string, extra: Partial<ThingSummary> = {}): ThingSummary =>
  ({
    id: `019f0000-0000-7000-8000-0000000000b${n}`,
    parent_id: PAGE.id,
    name,
    asset_id: null,
    asset_label: null,
    is_place: false,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path: [PAGE],
    children_count: 0,
    inside_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    ...extra,
  }) as unknown as ThingSummary

// All directly in the page, as its Inside card lists them.
const inside = [
  thing(1, 'Allen key'),
  thing(2, 'Door sensor', { manufacturer: 'Aqara' }),
  thing(3, 'Label printer', { asset_label: '000-312' }),
  thing(4, 'USB cable', { quantity: 2 }),
  thing(5, 'Spare fan', { status: 'wanted' }),
]

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

it('rows of Things directly in the page are all as tall, chip or none', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(
    () =>
      h(Card, null, () =>
        h(CardRows, null, () =>
          inside.map((one) => h(ThingRow, { key: one.id, thing: one, within: PAGE.id })),
        ),
      ),
    { attachTo: document.body, global: { plugins: [router] } },
  )
  await router.isReady()
  const rows = [...document.querySelectorAll<HTMLElement>('.t-thing-row')]
  expect(rows).toHaveLength(inside.length)
  // No place line, and never the maker in place of it.
  expect(rows[0]?.textContent).not.toContain('Desk PC')
  expect(rows[1]?.textContent).not.toContain('Aqara')
  const heights = rows.map((row) => Math.round(row.getBoundingClientRect().height))
  expect(new Set(heights).size, `heights ${heights.join(', ')}`).toBe(1)
})
