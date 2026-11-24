// Some of a Thing moved splits it: the Thing that stays reads "Split 3 into
// <the new one>", the new one "Split 3 from <the one it came from>", each a
// link to the other's page while that one is still there.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useCursorPager } from '@inator/ui-kit/v2'
import { afterEach, expect, it } from 'vitest'
import type { ThingEvent } from '../../src/api/contracts'
import ThingHistory from '../../src/components/ThingHistory.vue'

const SOURCE = '019f0000-0000-7000-8000-0000000000a1'
const NEW = '019f0000-0000-7000-8000-0000000000a2'
const GONE = '019f0000-0000-7000-8000-0000000000a3'
const OFFICE = { id: '019f0000-0000-7000-8000-0000000000b1', name: 'Office', is_place: true }
const BATTERIES = 'AA batteries'

function entry(id: string, event_type: string, payload: object, linkable: string[]) {
  return {
    id,
    thing_id: SOURCE,
    event_type,
    payload,
    save_id: null,
    created_by_id: null,
    created_at: '2026-11-24T10:00:00Z',
    linkable_thing_ids: linkable,
  } as ThingEvent
}

const into = (thing: string, linkable: string[]) =>
  entry(
    '019f0000-0000-7000-8000-0000000000e2',
    'split_into',
    {
      count: 3,
      thing: { id: thing, name: BATTERIES, is_place: false },
      asset_id: 12,
      to: OFFICE,
      quantity: { from: 5, to: 2 },
    },
    linkable,
  )
const from = entry(
  '019f0000-0000-7000-8000-0000000000e1',
  'split_from',
  {
    count: 3,
    thing: { id: SOURCE, name: BATTERIES, is_place: false },
    from_asset_id: 4,
    name: BATTERIES,
    asset_id: 12,
    status: 'owned',
    parent: OFFICE,
    tags: [],
  },
  [SOURCE],
)

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

async function show(items: ThingEvent[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/things/:id', component: { render: () => null } }],
  })
  const Host = defineComponent({
    setup() {
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items, next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () => h(ThingHistory, { thingId: SOURCE, pager })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  return router
}

const entries = () =>
  [...document.body.querySelectorAll('.t-timeline__title')].map((title) => ({
    title: title.textContent,
    href: title.querySelector('a')?.getAttribute('href') ?? null,
    meta: title.parentElement?.querySelector('.t-timeline__meta')?.textContent ?? '',
  }))

it('names the other half of a split on both, as a link to its page', async () => {
  const router = await show([into(NEW, [NEW]), from])

  expect(entries()).toEqual([
    {
      title: `Split 3 into ${BATTERIES}`,
      href: `/things/${NEW}`,
      meta: '000-012 · to Office · 2 left of 5',
    },
    {
      title: `Split 3 from ${BATTERIES}`,
      href: `/things/${SOURCE}`,
      meta: 'as 000-012 · in Office',
    },
  ])
  document.body.querySelector('a')?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${NEW}`)
})

it('names a deleted other half plain', async () => {
  await show([into(GONE, [])])

  expect(entries()).toEqual([
    { title: `Split 3 into ${BATTERIES}`, href: null, meta: '000-012 · to Office · 2 left of 5' },
  ])
})
