// History's Maintenance tab says what the Thing's done maintenance cost, next
// to its count; the other tabs, which list changes too, do not.
import { flushPromises, mount } from '@vue/test-utils'
import { defineComponent, h, ref } from 'vue'
import { useCursorPager } from '@inator3000/ui-kit/v2'
import { afterEach, describe, expect, it } from 'vitest'
import type { HistoryKind, MaintenanceSpent, ThingEvent } from '../../src/api/contracts'
import ThingHistory from '../../src/components/ThingHistory.vue'

const LAMP = '019f0000-0000-7000-8000-0000000000b1'
const created = {
  id: '019f0000-0000-7000-8000-0000000000e1',
  thing_id: LAMP,
  event_type: 'created',
  payload: {},
  created_at: '2026-10-19T10:00:00Z',
  created_by_id: null,
} as ThingEvent

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

const kind = ref<HistoryKind>('all')
const spent = ref<MaintenanceSpent[]>([])

async function openHistory() {
  const Host = defineComponent({
    setup() {
      const pager = useCursorPager<ThingEvent>({
        fetchPage: async () => ({ items: [created], next_cursor: null, has_more: false }),
      })
      void pager.reset()
      return () =>
        h(ThingHistory, {
          thingId: LAMP,
          pager,
          kind: kind.value,
          'onUpdate:kind': (next: HistoryKind) => (kind.value = next),
          spent: spent.value,
        })
    },
  })
  wrapper = mount(Host, { attachTo: document.body, global: { stubs: { transition: false } } })
  await flushPromises()
}

const hint = () => document.body.querySelector('.ik-card__hint')?.textContent ?? ''

describe('History: what maintenance cost', () => {
  it('says the spend on the Maintenance tab only', async () => {
    kind.value = 'all'
    spent.value = [{ currency: 'UAH', total: '2880.00', entries: 3 }]
    await openHistory()
    expect(hint()).toBe('1 event')

    kind.value = 'maintenance'
    await flushPromises()
    expect(hint()).toBe('1 event · ₴2,880 spent')

    kind.value = 'changes'
    await flushPromises()
    expect(hint()).not.toContain('spent')
  })

  it('says no spend when nothing done had a cost', async () => {
    kind.value = 'maintenance'
    spent.value = []
    await openHistory()
    expect(hint()).toBe('1 event')
  })
})
