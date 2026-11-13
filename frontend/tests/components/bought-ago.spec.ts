// When a Thing was bought reads as how long ago, short and quieter, and then
// the day: "2y ago · 15 Oct 2024", the way the warranty's row puts its quiet
// "until" before its day. The warranty line keeps its own words.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import type { Thing } from '../../src/api/contracts'
import ThingPurchaseCard from '../../src/components/ThingPurchaseCard.vue'
import { agoText } from '../../src/lib/things'

describe('how long ago a day was', () => {
  const today = new Date(2026, 10, 10, 9, 30)
  it.each([
    ['2026-11-10', 'today'],
    ['2026-11-07', '3d ago'],
    ['2026-10-11', '30d ago'],
    ['2026-10-10', '1mo ago'],
    ['2026-06-01', '5mo ago'],
    ['2025-11-11', '11mo ago'],
    ['2025-11-10', '1y ago'],
    ['2024-10-15', '2y ago'],
  ])('%s is %s', (day, text) => {
    expect(agoText(day, today)).toBe(text)
  })

  it('says nothing of a day to come, of none, or of one it cannot read', () => {
    expect(agoText('2026-11-11', today)).toBe('')
    expect(agoText(null, today)).toBe('')
    expect(agoText('someday', today)).toBe('')
  })
})

describe('the Purchase & warranty card', () => {
  afterEach(() => {
    vi.useRealTimers()
  })

  it('shows how long ago it was bought, then the day', () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 10, 10, 12))
    const thing = {
      purchased_at: '2024-10-15',
      price: null,
      currency: null,
      vendor: null,
      warranty_until: null,
      quantity: 1,
      hidden_fields: [],
      builtin_fields: { details: [], purchase: [] },
    } as unknown as Thing
    const wrapper = mount(() => h(ThingPurchaseCard, { thing }))
    const bought = [...wrapper.findAll('dt')].find((dt) => dt.text() === 'Bought')
    expect(bought?.element.nextElementSibling?.textContent?.replace(/\s+/g, ' ').trim()).toBe(
      '2y ago · 15 Oct 2024',
    )
    expect(wrapper.find('.t-bought-ago').classes()).toContain('t-muted')
    wrapper.unmount()
  })
})
