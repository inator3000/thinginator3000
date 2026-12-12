// A History entry about a slot names the Thing the slot is of, as a link to
// that Thing's page while it is still there; once it is deleted the name stays,
// as plain text, so the card shows no dead link.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { afterEach, expect, it } from 'vitest'
import type { ThingEvent } from '../../src/api/contracts'
import ThingHistory from '../../src/components/ThingHistory.vue'

const DIMM = '019f0000-0000-7000-8000-0000000000d1'
const PC = '019f0000-0000-7000-8000-0000000000c1'
const OLD = '019f0000-0000-7000-8000-0000000000c2'

function slotEntry(id: string, parent: { id: string; name: string }, linkable: string[]) {
  return {
    id,
    thing_id: DIMM,
    event_type: 'slot_changed',
    payload: {
      from: null,
      to: { id: 'f1', name: 'RAM', class: { id: 'k', name: 'Computer' }, parent },
    },
    save_id: null,
    created_by_id: null,
    created_at: '2026-11-24T10:00:00Z',
    linkable_thing_ids: linkable,
  } as ThingEvent
}

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

it("links the slot's Thing while it is there and names a deleted one plain", async () => {
  const items = [
    slotEntry('019f0000-0000-7000-8000-0000000000e2', { id: PC, name: 'Gaming PC' }, [PC]),
    slotEntry('019f0000-0000-7000-8000-0000000000e1', { id: OLD, name: 'Old PC' }, []),
  ]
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
      return () => h(ThingHistory, { thingId: DIMM, pager })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()

  const [linked, plain] = [...document.body.querySelectorAll('.t-timeline__title')]
  expect(linked?.textContent).toBe('Fills RAM of Gaming PC')
  const link = linked?.querySelector('a')
  expect(link?.getAttribute('href')).toBe(`/things/${PC}`)
  expect(link?.textContent).toBe('Gaming PC')

  expect(plain?.textContent).toBe('Fills RAM of Old PC')
  expect(plain?.querySelector('a')).toBeNull()

  link?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${PC}`)
})

// «Installed RTX 4090» / «Took out RTX 4090» sit on the History of the Thing
// with the slot: the installed Thing's name links to its page while it is
// still there, and a deleted one stays plain text.
function childEntry(
  id: string,
  type: 'slot_filled' | 'slot_cleared',
  child: string,
  linkable: string[],
) {
  return {
    id,
    thing_id: PC,
    event_type: type,
    payload: {
      field: { id: 'f1', name: 'RAM' },
      child: { id: child, name: child === DIMM ? 'DIMM' : 'Old DIMM' },
    },
    save_id: null,
    created_by_id: null,
    created_at: '2026-11-24T10:00:00Z',
    linkable_thing_ids: linkable,
  } as ThingEvent
}

it('links the installed or taken-out Thing while it is there and names a deleted one plain', async () => {
  const GONE = '019f0000-0000-7000-8000-0000000000d2'
  const items = [
    childEntry('019f0000-0000-7000-8000-0000000000e4', 'slot_filled', DIMM, [DIMM]),
    childEntry('019f0000-0000-7000-8000-0000000000e3', 'slot_cleared', DIMM, [DIMM]),
    childEntry('019f0000-0000-7000-8000-0000000000e2', 'slot_filled', GONE, []),
    childEntry('019f0000-0000-7000-8000-0000000000e1', 'slot_cleared', GONE, []),
  ]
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
      return () => h(ThingHistory, { thingId: PC, pager })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { plugins: [router] } })
  await flushPromises()

  const titles = [...document.body.querySelectorAll('.t-timeline__title')]
  expect(titles.map((one) => one.textContent)).toEqual([
    'Installed DIMM',
    'Took out DIMM',
    'Installed Old DIMM',
    'Took out Old DIMM',
  ])
  const links = titles.map((one) => one.querySelector('a'))
  expect(links.map((one) => one && [one.textContent, one.getAttribute('href')])).toEqual([
    ['DIMM', `/things/${DIMM}`],
    ['DIMM', `/things/${DIMM}`],
    null,
    null,
  ])

  links[1]?.click()
  await flushPromises()
  expect(router.currentRoute.value.path).toBe(`/things/${DIMM}`)
})
