// The Things table at 1280 (its card 1012px wide): one Thing kept in a place
// with a long name must not widen the Place column until Status and Qty are
// past the card's edge. The path gives way at its outer places, as on a card,
// and its whole text stays in the title.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { mount } from '@vue/test-utils'
import { afterEach, expect, it } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingListItem } from '../../src/api/contracts'
import ThingsTable from '../../src/components/ThingsTable.vue'

const SHELF = 'Top shelf with the long name nobody shortens because it is the one above the door'
const thing = (index: number, path: string[]) =>
  ({
    id: `019f0000-0000-7000-8000-${String(index).padStart(12, '0')}`,
    parent_id: null,
    name: `Thing ${index}`,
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
    path: path.map((name, step) => ({ id: `p${step}`, name, is_place: true })),
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: '2026-10-01T10:00:00Z',
    updated_at: '2026-10-01T10:00:00Z',
    fields: {},
  }) as unknown as ThingListItem

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  document.body.innerHTML = ''
})

it('keeps Status and Qty inside a 1012px card when one place has a long name', async () => {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
  const host = document.createElement('div')
  host.style.width = '1012px'
  document.body.append(host)
  wrapper = mount(
    {
      render: () =>
        h(ThingsTable, {
          items: [thing(1, ['Garage']), thing(2, ['Garage', 'Rack', SHELF])],
          options: [],
          fields: new Map(),
          sort: { key: 'name', direction: 'asc' },
          columns: ['name', 'class', 'place', 'status', 'quantity'],
          columnPicker: false,
        }),
    },
    { global: { plugins: [router] }, attachTo: host },
  )
  await router.isReady()
  await new Promise((resolve) => requestAnimationFrame(resolve))

  const right = (label: string) =>
    [...document.querySelectorAll('thead th')]
      .find((th) => th.textContent?.trim() === label)
      ?.getBoundingClientRect().right ?? Number.POSITIVE_INFINITY
  const card = host.getBoundingClientRect().right
  expect({ status: right('Status') <= card, qty: right('Qty') <= card }).toEqual({
    status: true,
    qty: true,
  })
  // The whole path is in the cell's title.
  const cell = [...document.querySelectorAll('tbody tr')][1]?.querySelectorAll('td')[2]
  expect(cell?.querySelector('[title]')?.getAttribute('title')).toBe(`Garage › Rack › ${SHELF}`)
})
