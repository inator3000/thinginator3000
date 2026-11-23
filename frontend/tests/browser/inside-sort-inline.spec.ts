// The Inside card's one sort pill sits in its header's row, beside the Rows /
// Cards switch, whenever the header holds it with its title whole, and on a
// row of its own under the header only when it does not (Misaka: on a phone
// at 390 it had gone to a second row though the header held it). Decided by
// the card's own width, not the screen's, so a narrow card on a wide screen
// wraps too. The card is mounted as wide as a Thing page gives it (334px on a
// 390px phone, 264px on a 320px one, measured in the app). Chromium, with the
// kit's and the app's styles in the order the built app links them.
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
import type { Thing, ThingSummary } from '../../src/api/contracts'
import ThingInsideCard from '../../src/components/ThingInsideCard.vue'
import { provideThingDrag, type ThingDrag } from '../../src/lib/thingDrag'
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

const box = ref(0)
let drag: ThingDrag | undefined
const settle = async () => {
  await new Promise((resolve) => setTimeout(resolve, 200))
  await new Promise((resolve) => requestAnimationFrame(resolve))
}

/** The Inside card `cardWidth` wide on a screen `screen` wide, sorted by `field`. */
async function open(screen: number, cardWidth: number, field = 'bought') {
  await page.viewport(screen, 800)
  box.value = cardWidth
  const Host = defineComponent({
    setup() {
      drag = provideThingDrag()
      const sort = useStoredSort('test.inside-sort-inline.sort')
      sort.pick(field)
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
        h('div', { style: { width: `${box.value}px` } }, [
          h(ThingInsideCard, {
            thing,
            pager,
            sort,
            goneCount: 0,
            view: view.value,
            'onUpdate:view': (next: 'rows' | 'cards') => (view.value = next),
            showGone: showGone.value,
            'onUpdate:showGone': (next: boolean) => (showGone.value = next),
          }),
        ])
    },
  })
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:any(.*)*', component: { template: '<div />' } }],
  })
  wrapper = mount(Host, { global: { plugins: [router] }, attachTo: document.body })
  await settle()
}

const shown = (selector: string) =>
  [...document.querySelectorAll<HTMLElement>(selector)].filter(
    (one) => one.getClientRects().length > 0 && getComputedStyle(one).visibility !== 'hidden',
  )
const header = () => document.querySelector<HTMLElement>('.ik-card__header')!
const title = () => header().querySelector<HTMLElement>('.ik-card__title')!
const rect = (one: Element) => one.getBoundingClientRect()

/** Where the one sort pill in sight is: the header's row, or a row under the header. */
function where() {
  const pills = shown('[role="group"][aria-label="Sort"]')
  expect(pills, 'sort pills in sight').toHaveLength(1)
  expect(shown('[aria-label="Rows or cards"]')).toHaveLength(1)
  const pill = pills[0]!
  const titleBox = rect(title())
  const middle = (rect(pill).top + rect(pill).bottom) / 2
  return {
    inHeader: header().contains(pill),
    // On the title's line: its middle within the title's height.
    onTitleLine: middle > titleBox.top && middle < titleBox.bottom,
    // The title shown whole, not cut to make room.
    titleWhole: title().scrollWidth <= title().clientWidth,
    below: rect(pill).top >= rect(header()).bottom - 1,
  }
}

it("on a 390px phone: one pill, in the header row on the title's line, no second sort row", async () => {
  await open(390, 334)
  expect(document.body.textContent).toContain('Kettle')
  const at = where()
  expect(at).toEqual({ inHeader: true, onTitleLine: true, titleWhole: true, below: false })
})

it('on a 320px phone, where the header cannot hold it: still one pill, on the row under it', async () => {
  await open(320, 264)
  const at = where()
  expect(at.inHeader).toBe(false)
  expect(at.below).toBe(true)
  expect(at.titleWhole).toBe(true)
})

// It fits by what it shows: at 360 (card 304) Name's pill fits, Bought's
// longer one does not; 390 holds every field and 320 none.
it.each([
  ['name', true],
  ['bought', false],
])('on a 360px phone, sorted by %s: in the header %s', async (field, inHeader) => {
  await open(360, 304, field)
  expect(where()).toMatchObject({ inHeader, below: !inHeader, titleWhole: true })
})

it('re-measures when a part of the title row grows while the header keeps its width', async () => {
  await open(390, 334)
  expect(where().inHeader).toBe(true)
  // As a late font that sets the title wider would.
  title().style.letterSpacing = '6px'
  await settle()
  expect(where()).toMatchObject({ inHeader: false, below: true, titleWhole: true })
})

it('stays put while a Thing is dragged over the card, whose hint is long', async () => {
  localStorage.setItem('thinginator.editMode', 'on')
  await open(390, 334)
  expect(where().inHeader).toBe(true)
  drag!.dragging.value = { id: 'ram', name: 'RAM', slotFieldId: 'slot', classIds: [] }
  await settle()
  expect(header().textContent).toContain('drop here')
  expect(where().inHeader).toBe(true)
  drag!.dragging.value = null
  await settle()
  expect(where()).toMatchObject({ inHeader: true, titleWhole: true })
})

it("a narrow card on a wide screen wraps by its own width, not the screen's", async () => {
  await open(1280, 300)
  expect(where()).toMatchObject({ inHeader: false, below: true })
  box.value = 600
  await settle()
  expect(where()).toMatchObject({ inHeader: true, onTitleLine: true })
})

it('moves into the header when the card grows to hold it, and back when it shrinks', async () => {
  await open(390, 264)
  expect(where().inHeader).toBe(false)
  // A little wider, still too narrow: it stays under the header, the title whole.
  box.value = 290
  await settle()
  expect(where()).toMatchObject({ inHeader: false, below: true, titleWhole: true })
  box.value = 334
  await settle()
  expect(where()).toMatchObject({ inHeader: true, onTitleLine: true, titleWhole: true })
  box.value = 264
  await settle()
  expect(where()).toMatchObject({ inHeader: false, below: true })
})
