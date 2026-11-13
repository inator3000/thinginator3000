// Wanted is a wishlist: its tile and row are as bright as what is owned and
// only say "wanted"; what is gone fades.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h } from 'vue'
import { createMemoryHistory, createRouter } from 'vue-router'
import type { ThingStatus, ThingSummary } from '../../src/api/contracts'
import ThingRow from '../../src/components/ThingRow.vue'
import ThingTile from '../../src/components/ThingTile.vue'

const summary = (status: ThingStatus): ThingSummary =>
  ({
    id: '019f0000-0000-7000-8000-0000000000f1',
    parent_id: null,
    name: 'Steam Deck',
    asset_id: null,
    asset_label: null,
    is_place: false,
    status,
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
})

function show(component: typeof ThingTile | typeof ThingRow, status: ThingStatus) {
  const router = createRouter({
    history: createMemoryHistory(),
    routes: [{ path: '/:rest(.*)*', component: { template: '<p />' } }],
  })
  wrapper = mount(() => h(component, { thing: summary(status) }), {
    global: { plugins: [router] },
  })
  return wrapper.element.parentElement ?? wrapper.element
}

const faded = (root: Element) =>
  !!root.querySelector('.t-avatar--dim, .t-thumb--dim, .t-tile__photo--dim')
const muted = (root: Element) =>
  [...root.querySelectorAll('.t-muted, .t-tile__name')].some(
    (node) => node.textContent?.trim() === 'Steam Deck' && node.closest('.t-tile--gone, .t-muted'),
  )

describe('how a status looks', () => {
  for (const component of [ThingTile, ThingRow]) {
    const kind = component === ThingTile ? 'tile' : 'row'
    it(`keeps a wanted ${kind} bright and says wanted`, () => {
      const root = show(component, 'wanted')
      expect(faded(root)).toBe(false)
      expect(muted(root)).toBe(false)
      expect(root.textContent?.toLowerCase()).toContain('wanted')
    })

    it(`fades a gone ${kind}`, () => {
      const root = show(component, 'gone')
      expect(faded(root)).toBe(true)
      expect(muted(root)).toBe(true)
    })
  }
})
