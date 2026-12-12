// Every Thing a History entry names, in its title or in its detail line, is a
// link to that Thing's page while it is still there («Duplicated from
// [Lamp]», «in [Garage]», «Moved to [Office]», «from [Shed]», «with [Box]»),
// and so is the class it names («Is now a [Server]»). One deleted since stays
// plain text, so the card shows no dead link.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { afterEach, expect, it } from 'vitest'
import type { ThingEvent } from '../../src/api/contracts'
import ThingHistory from '../../src/components/ThingHistory.vue'

const ME = '019f0000-0000-7000-8000-000000000001'
const LAMP = '019f0000-0000-7000-8000-0000000000a1'
const GARAGE = '019f0000-0000-7000-8000-0000000000a2'
const OFFICE = '019f0000-0000-7000-8000-0000000000a3'
const SHED = '019f0000-0000-7000-8000-0000000000a4'
const BOX = '019f0000-0000-7000-8000-0000000000a5'
const PC = '019f0000-0000-7000-8000-0000000000a6'
const SERVER = '019f0000-0000-7000-8000-0000000000b1'
const ROUTER = '019f0000-0000-7000-8000-0000000000b2'

const names: Record<string, string> = {
  [LAMP]: 'Lamp',
  [GARAGE]: 'Garage',
  [OFFICE]: 'Office',
  [SHED]: 'Shed',
  [BOX]: 'Box',
  [PC]: 'Gaming PC',
  [SERVER]: 'Server',
  [ROUTER]: 'Router',
}
const ref = (id: string) => ({ id, name: names[id] })

let serial = 0
function entry(
  event_type: string,
  payload: Record<string, unknown>,
  linkable: string[] = [],
  linkableClasses: string[] = [],
): ThingEvent {
  serial += 1
  return {
    id: `019f0000-0000-7000-8000-${String(1000 - serial).padStart(12, '0')}`,
    thing_id: ME,
    event_type,
    payload,
    save_id: null,
    created_by_id: null,
    created_at: '2026-11-24T10:00:00Z',
    linkable_thing_ids: linkable,
    linkable_class_ids: linkableClasses,
    maintenance: null,
  } as ThingEvent
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** Each row's title and detail line as read, and the links in each. */
async function rendered(items: ThingEvent[]) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [
      { path: '/things/:id', component: { render: () => null } },
      { path: '/classes/:id', component: { render: () => null } },
    ],
  })
  const Host = defineComponent({
    setup() {
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items, next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () => h(ThingHistory, { thingId: ME, pager })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()
  // The card shows its first few rows; the rest open with "Show all".
  document.body.querySelector<HTMLButtonElement>('[aria-label="Show all history"]')?.click()
  await flushPromises()
  const links = (el: Element | null) =>
    [...(el?.querySelectorAll('a') ?? [])].map(
      (a) => `${a.textContent} → ${a.getAttribute('href')}`,
    )
  return {
    router,
    rows: [...document.body.querySelectorAll('.t-timeline__item')].map((row) => {
      const title = row.querySelector('.t-timeline__title')
      const meta = row.querySelector('.t-timeline__meta')
      return {
        title: title?.textContent,
        titleLinks: links(title),
        meta: meta?.textContent ?? '',
        metaLinks: links(meta),
      }
    }),
  }
}

it('links each Thing an entry names while it is there and names a deleted one plain', async () => {
  const { rows, router } = await rendered([
    entry('created', { name: 'Lamp', parent: ref(GARAGE) }, [GARAGE]),
    entry('created', { name: 'Lamp', parent: ref(SHED) }),
    entry('duplicated', { from: ref(LAMP), parent: ref(GARAGE) }, [LAMP, GARAGE]),
    entry('duplicated', { from: ref(LAMP), parent: ref(GARAGE) }, [GARAGE]),
    entry('moved', { from: ref(SHED), to: ref(OFFICE) }, [OFFICE]),
    entry('moved', { from: ref(GARAGE), to: ref(SHED) }, [GARAGE]),
    entry('moved', { from: ref(SHED), to: ref(OFFICE), reason: 'parent_deleted' }, [OFFICE]),
    entry('status_changed', { from: 'active', to: 'gone', container: ref(BOX) }, [BOX]),
    entry('status_changed', { from: 'active', to: 'gone', container: ref(BOX) }),
    entry('split_into', { count: 2, thing: ref(LAMP), to: ref(OFFICE) }, [OFFICE]),
    entry('split_from', { count: 2, thing: ref(LAMP), parent: ref(GARAGE) }, [LAMP, GARAGE]),
    entry('child_deleted', { child: ref(LAMP) }),
    entry(
      'slot_changed',
      {
        from: { id: 'f1', name: 'GPU', parent: ref(PC) },
        to: { id: 'f2', name: 'GPU', parent: ref(BOX) },
      },
      [PC],
    ),
  ])

  expect(rows).toEqual([
    {
      title: 'Added',
      titleLinks: [],
      meta: 'in Garage',
      metaLinks: [`Garage → /things/${GARAGE}`],
    },
    { title: 'Added', titleLinks: [], meta: 'in Shed', metaLinks: [] },
    {
      title: 'Duplicated from Lamp',
      titleLinks: [`Lamp → /things/${LAMP}`],
      meta: 'in Garage',
      metaLinks: [`Garage → /things/${GARAGE}`],
    },
    {
      title: 'Duplicated from Lamp',
      titleLinks: [],
      meta: 'in Garage',
      metaLinks: [`Garage → /things/${GARAGE}`],
    },
    {
      title: 'Moved to Office',
      titleLinks: [`Office → /things/${OFFICE}`],
      meta: 'from Shed',
      metaLinks: [],
    },
    {
      title: 'Moved to Shed',
      titleLinks: [],
      meta: 'from Garage',
      metaLinks: [`Garage → /things/${GARAGE}`],
    },
    {
      title: 'Moved to Office',
      titleLinks: [`Office → /things/${OFFICE}`],
      meta: 'Shed was deleted',
      metaLinks: [],
    },
    {
      title: 'Marked gone',
      titleLinks: [],
      meta: 'was active · with Box',
      metaLinks: [`Box → /things/${BOX}`],
    },
    { title: 'Marked gone', titleLinks: [], meta: 'was active · with Box', metaLinks: [] },
    {
      title: 'Split 2 into Lamp',
      titleLinks: [],
      meta: 'to Office',
      metaLinks: [`Office → /things/${OFFICE}`],
    },
    {
      title: 'Split 2 from Lamp',
      titleLinks: [`Lamp → /things/${LAMP}`],
      meta: 'in Garage',
      metaLinks: [`Garage → /things/${GARAGE}`],
    },
    { title: 'Deleted Lamp', titleLinks: [], meta: '', metaLinks: [] },
    {
      title: 'Fills GPU of Box',
      titleLinks: [],
      meta: 'was GPU of Gaming PC',
      metaLinks: [`Gaming PC → /things/${PC}`],
    },
  ])

  const garage = document.body.querySelector<HTMLAnchorElement>('.t-timeline__meta a')
  garage?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${GARAGE}`)
})

it('links the class an entry names while it is there and names a deleted one plain', async () => {
  const { rows, router } = await rendered([
    entry('class_applied', { class: ref(SERVER) }, [], [SERVER]),
    entry('class_removed', { class: ref(SERVER) }, [], [SERVER]),
    entry('class_removed', { class: ref(ROUTER), reason: 'class_deleted' }),
    entry('class_fields_removed', { class: ref(SERVER), dropped_values: ['Rack'] }, [], [SERVER]),
    entry('class_applied', { class: ref(ROUTER) }),
  ])

  expect(rows.map(({ title, titleLinks }) => ({ title, titleLinks }))).toEqual([
    { title: 'Is now a Server', titleLinks: [`Server → /classes/${SERVER}`] },
    { title: 'No longer a Server', titleLinks: [`Server → /classes/${SERVER}`] },
    { title: 'No longer a Router', titleLinks: [] },
    { title: 'Server fields removed', titleLinks: [`Server → /classes/${SERVER}`] },
    { title: 'Is now a Router', titleLinks: [] },
  ])

  document.body.querySelector<HTMLAnchorElement>('.t-timeline__title a')?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/classes/${SERVER}`)
})
