// A Thing page's Inside card holds the page's sort when no class's slots list
// Things above it: beside the Rows / Cards switch in its header wherever the
// header holds it (here at every width, the card as wide as the screen;
// inside-sort-inline.spec.ts has the card too narrow for it). Either way the
// card shows one sort pill, never both. On a phone it showed two: the header's
// stayed in sight beside the one below. Measured in Chromium with the kit's
// and the app's styles in the order the built app links them: the pages'
// things.css (a chunk of its own) before the kit's stylesheet, so a rule of
// the app's that only ties with the kit's loses to it.
import '../../src/styles/things.css'
import '../../src/styles/tailwind.css'
import '@inator/ui-kit/style/core.css'
import '@inator/ui-kit/v2.css'
import { useCursorPager } from '@inator/ui-kit/v2'
import { mount } from '@vue/test-utils'
import { page } from 'vitest/browser'
import { afterEach, expect, it } from 'vitest'
import { defineComponent, h, ref } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { AppliedClass, Thing, ThingSummary } from '../../src/api/contracts'
import ClassBlock from '../../src/components/ClassBlock.vue'
import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import { provideThingDrag } from '../../src/lib/thingDrag'
import { useStoredSort } from '../../src/lib/view'

const SHELF = '019f0000-0000-7000-8000-0000000000a1'
const thing = {
  id: SHELF,
  name: 'Shelf',
  is_place: true,
  status: 'owned',
  children_count: 2,
  descendants_count: 2,
  applied_classes: [],
  hidden_fields: [],
} as unknown as Thing
const child = (n: number, name: string) =>
  ({
    id: `019f0000-0000-7000-8000-00000000000${n}`,
    parent_id: SHELF,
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
    path: [],
    children_count: 0,
    slot_field_id: null,
    classes: [],
    missing_required: [],
    hidden_fields: [],
    cover: null,
  }) as unknown as ThingSummary

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  localStorage.clear()
  document.body.innerHTML = ''
})

const block = {
  id: '019f0000-0000-7000-8000-0000000000b1',
  name: 'Server',
  description: null,
  fields: [],
} as unknown as AppliedClass

async function open(width: number, card: 'inside' | 'class' = 'inside') {
  await page.viewport(width, 800)
  const Host = defineComponent({
    setup() {
      provideThingDrag()
      const sort = useStoredSort('test.inside-sort-once.sort')
      if (card === 'class')
        return () => h(ClassBlock, { block, view: 'rows', sort, controls: true, sortable: true })
      const pager = useCursorPager<ThingSummary>({
        fetchPage: async () => ({
          items: [child(1, 'Lamp'), child(2, 'Kettle')],
          next_cursor: null,
          has_more: false,
          total: 2,
        }),
      })
      void pager.reset()
      const view = ref<'rows' | 'cards'>('rows')
      const showGone = ref(false)
      return () =>
        h(ThingInsideCard, {
          thing,
          pager,
          sort,
          goneCount: 0,
          view: view.value,
          'onUpdate:view': (next: 'rows' | 'cards') => (view.value = next),
          showGone: showGone.value,
          'onUpdate:showGone': (next: boolean) => (showGone.value = next),
        })
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  await new Promise((resolve) => setTimeout(resolve, 200))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

const shown = (selector: string) =>
  [...document.querySelectorAll<HTMLElement>(selector)].filter(
    (one) => one.getClientRects().length > 0 && getComputedStyle(one).visibility !== 'hidden',
  )
const header = () => document.querySelector<HTMLElement>('.ik-card__header')

it.each([390, 360, 1023, 1024, 1280])(
  'at %i the Inside card shows one sort pill',
  async (width) => {
    await open(width)
    expect(document.body.textContent).toContain('Kettle')
    const pills = shown('[role="group"][aria-label="Sort"]')
    expect(pills.length, `sort pills in sight at ${width}`).toBe(1)
    expect(shown('[aria-label="Rows or cards"]').length).toBe(1)
    // The header holds it at each of these widths: it is the header's, beside the switch.
    const inHeader = header()?.contains(pills[0]) ?? false
    expect(inHeader, 'the pill sits in the header').toBe(true)
  },
)

// A class's card, which holds the sort when its slots list the page's first Things.
it.each([390, 1280])('at %i a class card shows one sort pill', async (width) => {
  await open(width, 'class')
  expect(shown('[role="group"][aria-label="Sort"]').length, `sort pills at ${width}`).toBe(1)
  expect(shown('[aria-label="Rows or cards"]').length).toBe(1)
})
