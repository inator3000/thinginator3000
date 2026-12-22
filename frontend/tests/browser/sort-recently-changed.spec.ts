// The Sort menu offers Recently changed beside Recently added, on a phone as at
// a desk: every line of the open menu in sight, and picking it orders the list
// by the last edit, newest first. Shown with a Thing page's Inside card, whose
// pill is the same SortControls the Things page and a list have; the "server"
// here orders a page as `GET /things` does for the sort it is asked for.
import '../../src/styles/things.css'
import '../../src/styles/tailwind.css'
import '@inator3000/ui-kit/style/core.css'
import '@inator3000/ui-kit/v2.css'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { mount } from '@vue/test-utils'
import { page } from 'vitest/browser'
import { afterEach, expect, it } from 'vitest'
import { defineComponent, h, ref, watch } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { Thing, ThingSummary } from '../../src/api/contracts'
import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import { provideThingDrag } from '../../src/lib/thingDrag'
import { sortThings, type ThingSortField, useStoredSort } from '../../src/lib/view'

const SHELF = '019f0000-0000-7000-8000-0000000000a1'
const thing = {
  id: SHELF,
  name: 'Shelf',
  status: 'owned',
  children_count: 3,
  descendants_count: 3,
  applied_classes: [],
  hidden_fields: [],
} as unknown as Thing
// Added in one order, edited in another.
const child = (n: number, name: string, added: string, changed: string) =>
  ({
    id: `019f0000-0000-7000-8000-00000000000${n}`,
    parent_id: SHELF,
    name,
    asset_id: null,
    asset_label: null,
    status: 'owned',
    quantity: 1,
    manufacturer: null,
    model: null,
    purchased_at: null,
    price: null,
    currency: null,
    warranty_until: null,
    tags: [],
    path: [],
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
    created_at: added,
    updated_at: changed,
  }) as unknown as ThingSummary
const CHILDREN = [
  child(1, 'Amp', '2026-11-01T10:00:00Z', '2026-12-01T10:00:00Z'),
  child(2, 'Kettle', '2026-11-02T10:00:00Z', '2026-12-09T10:00:00Z'),
  child(3, 'Lamp', '2026-11-03T10:00:00Z', '2026-11-03T10:00:00Z'),
]

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
  document.body.innerHTML = ''
})

async function settle() {
  await new Promise((resolve) => setTimeout(resolve, 200))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

async function open(width: number) {
  await page.viewport(width, 800)
  const Host = defineComponent({
    setup() {
      provideThingDrag()
      const sort = useStoredSort('test.sort-recently-changed.sort')
      const pager = useCursorPager<ThingSummary>({
        fetchPage: async () => ({
          items: sortThings(CHILDREN, sort.field.value as ThingSortField, sort.direction.value),
          next_cursor: null,
          has_more: false,
          total: CHILDREN.length,
        }),
      })
      void pager.reset()
      watch([sort.field, sort.direction], () => void pager.reset())
      const view = ref<'rows' | 'cards'>('rows')
      return () =>
        h(ThingInsideCard, {
          thing,
          pager,
          sort,
          goneCount: 0,
          view: view.value,
          'onUpdate:view': (next: 'rows' | 'cards') => (view.value = next),
          showGone: false,
        })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  await settle()
}

const names = () =>
  [...document.querySelectorAll<HTMLElement>('.t-thing-row')]
    .filter((row) => row.getClientRects().length > 0)
    .map((row) => (row.textContent ?? '').match(/Amp|Kettle|Lamp/)?.[0])

it.each([390, 1280])(
  'at %i the open Sort menu shows Recently changed in sight, and picking it orders by the last edit',
  async (width) => {
    await open(width)
    expect(names()).toEqual(['Amp', 'Kettle', 'Lamp'])

    document.querySelector<HTMLElement>('[aria-label^="Sort by"]')?.click()
    await settle()
    const options = [...document.querySelectorAll<HTMLElement>('[role="option"]')]
    expect(options.map((one) => one.textContent?.trim())).toEqual([
      'Name',
      'Recently added',
      'Recently changed',
      'Bought',
      'Price',
      'Warranty ends',
    ])
    // On a phone the menu slides in from below the screen: measure it once it stands.
    await expect
      .poll(() => Math.max(...options.map((one) => one.getBoundingClientRect().bottom)))
      .toBeLessThanOrEqual(800)
    // Every line of the menu inside the screen: nothing to scroll to on a phone.
    for (const one of options) {
      const box = one.getBoundingClientRect()
      expect(box.height, `${one.textContent} has a line of its own`).toBeGreaterThan(0)
      expect(box.left, `${one.textContent} at ${width}`).toBeGreaterThanOrEqual(0)
      expect(box.right, `${one.textContent} at ${width}`).toBeLessThanOrEqual(width)
      expect(box.bottom, `${one.textContent} at ${width}`).toBeLessThanOrEqual(800)
    }

    options.find((one) => one.textContent?.trim() === 'Recently changed')?.click()
    await settle()
    // The last edited first: not the order they were added in, nor by name.
    expect(names()).toEqual(['Kettle', 'Amp', 'Lamp'])
  },
)
