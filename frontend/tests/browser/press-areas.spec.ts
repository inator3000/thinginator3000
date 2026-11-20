// Small controls a finger has to hit (WCAG 2.5.8): the Asset ID chip, a tag,
// "+ Add documents" in the Thing form and a public list's "Where to buy". Each
// is drawn under 24px tall, as the line it stands in asks; what answers a
// press reaches 24px or more. Measured in Chromium by where a press lands.
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import '../../src/styles/tailwind.css'
import { flushPromises, mount } from '@vue/test-utils'
import { createPinia } from 'pinia'
import { defineComponent, h, ref } from 'vue'
import { afterEach, expect, it, vi } from 'vitest'
import { createMemoryHistory, createRouter, RouterView } from 'vue-router'

const api = vi.hoisted(() => ({
  tags: vi.fn(async () => []),
  classes: vi.fn(async () => ({ items: [] })),
  builtinClasses: vi.fn(async () => ({ items: [] })),
  placeTree: vi.fn(async () => ({ items: [] })),
  settings: vi.fn(async () => ({ default_currency: 'EUR' })),
  publicList: vi.fn(),
}))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import type { Thing } from '../../src/api/contracts'
import AssetIdChip from '../../src/components/AssetIdChip.vue'
import ThingFormModal from '../../src/components/ThingFormModal.vue'
import ThingNotesCard from '../../src/components/ThingNotesCard.vue'
import PublicListView from '../../src/views/lists/PublicListView.vue'

const thing = {
  id: 't-1',
  parent_id: null,
  name: 'eva-02',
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
  link: null,
  warranty_until: null,
  tags: ['lab', 'rack'],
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
  purchase_shown: false,
  slot: null,
  created_at: '2026-11-18T10:00:00Z',
  updated_at: '2026-11-18T10:00:00Z',
} as unknown as Thing

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

// Hit testing snaps to whole pixels at 1x, so a 23.5px control can answer a
// press 24px tall: what counts as reaching 24px is half a pixel more.
const TARGET = 24.5

/** How tall a press on the control's middle column still lands on it. */
function pressHeight(element: Element): number {
  element.scrollIntoView({ block: 'center' })
  const box = element.getBoundingClientRect()
  const x = box.left + box.width / 2
  const middle = box.top + box.height / 2
  const lands = (y: number) => {
    const hit = document.elementFromPoint(x, y)
    return !!hit && (hit === element || element.contains(hit))
  }
  // Quarter-pixel steps: a 23.5px control must not round up to 24.
  let up = 0
  while (up < 40 && lands(middle - up - 0.25)) up += 0.25
  let down = 0
  while (down < 40 && lands(middle + down + 0.25)) down += 0.25
  return up + down
}

function router() {
  return createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:p(.*)*', component: { render: () => null } }],
  })
}

it('the Asset ID chip answers a press 24px tall or more', async () => {
  wrapper = mount(
    { render: () => h('div', { style: 'padding: 40px' }, [h(AssetIdChip, { label: '000-007' })]) },
    { attachTo: document.body },
  )
  const chip = document.querySelector('.t-asset') as Element
  expect(chip.getBoundingClientRect().height).toBeLessThan(24)
  expect(pressHeight(chip)).toBeGreaterThanOrEqual(TARGET)
})

it('a tag answers a press 24px tall or more', async () => {
  const r = router()
  wrapper = mount(
    {
      render: () =>
        h('div', { style: 'padding: 40px; width: 360px' }, [h(ThingNotesCard, { thing })]),
    },
    { attachTo: document.body, global: { plugins: [r, createPinia()] } },
  )
  await flushPromises()
  const tags = [...document.querySelectorAll('.t-tag-link')]
  expect(tags).toHaveLength(2)
  for (const tag of tags) expect(pressHeight(tag)).toBeGreaterThanOrEqual(TARGET)
})

it('"+ Add documents" in a new Thing\'s form answers a press 24px tall or more', async () => {
  const Page = defineComponent({
    setup() {
      const show = ref(true)
      return () =>
        h(ThingFormModal, {
          show: show.value,
          'onUpdate:show': (v: boolean) => (show.value = v),
        })
    },
  })
  wrapper = mount(Page, { attachTo: document.body, global: { plugins: [createPinia()] } })
  await flushPromises()
  await new Promise((resolve) => setTimeout(resolve, 400))
  const more = [...document.querySelectorAll('button')].find((one) =>
    one.textContent?.includes('Add documents'),
  )
  expect(more, 'the form offers documents').toBeTruthy()
  expect(pressHeight(more as Element)).toBeGreaterThanOrEqual(TARGET)
})

it('a public list\'s "Where to buy" answers a press 24px tall or more', async () => {
  api.publicList.mockResolvedValue({
    name: 'Birthday',
    description: null,
    kind: 'static',
    view: 'rows',
    truncated: false,
    reservations: null,
    visitor_scope: null,
    things: [
      {
        name: 'Tripod',
        status: 'wanted',
        note: null,
        price: null,
        photo_url: null,
        photo_large_url: null,
        link: 'https://www.shop.example/tripod',
        ref: 'ref-tripod',
        reservable: false,
        wanted: 1,
        reserved: 0,
        mine: null,
      },
    ],
  })
  const r = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/l/:token', component: PublicListView }],
  })
  await r.push(`/l/${'A'.repeat(43)}`)
  wrapper = mount(
    { render: () => h(RouterView) },
    { attachTo: document.body, global: { plugins: [r, createPinia()] } },
  )
  await flushPromises()
  const link = [...document.querySelectorAll('a[href]')].find((one) =>
    one.textContent?.includes('Where to buy'),
  )
  expect(link, 'the row has its shop link').toBeTruthy()
  expect(pressHeight(link as Element)).toBeGreaterThanOrEqual(TARGET)
})
