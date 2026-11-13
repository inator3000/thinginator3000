// The Warranty row of the Purchase & warranty card says how long is left (or
// how long ago it ended) and, under it, the day: "341 days left" over
// "until 20 Oct 2027". There is no second line or chip for it under the rows.
// It is amber from the workspace's "Warranty ends soon" (30 days unless
// changed), green before.
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { h } from 'vue'
import type { Thing } from '../../src/api/contracts'
import ThingPurchaseCard from '../../src/components/ThingPurchaseCard.vue'

const thing = (warranty_until: string | null) =>
  ({
    purchased_at: '2025-10-20',
    price: null,
    currency: null,
    vendor: 'Amazon',
    warranty_until,
    quantity: 1,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
  }) as unknown as Thing

const text = (el: Element | null | undefined) => el?.textContent?.replace(/\s+/g, ' ').trim()

function render(warranty_until: string | null, soonDays?: number) {
  const wrapper = mount(() => h(ThingPurchaseCard, { thing: thing(warranty_until), soonDays }))
  const label = [...wrapper.findAll('dt')].find((dt) => dt.text() === 'Warranty')
  const row = label?.element.nextElementSibling ?? null
  const lines = row ? [...row.children].map((line) => text(line)) : []
  return { wrapper, row, lines }
}

function tone(warranty_until: string, soonDays?: number): string | undefined {
  const { wrapper, row } = render(warranty_until, soonDays)
  const left = row?.querySelector('.t-warranty__left')
  const found = [...(left?.classList ?? [])].find((name) => name.startsWith('t-warranty__left--'))
  wrapper.unmount()
  return found?.replace('t-warranty__left--', '')
}

describe('the Warranty row', () => {
  beforeEach(() => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 10, 13, 12))
  })
  afterEach(() => {
    vi.useRealTimers()
  })

  it('says how long is left, then until when', () => {
    const { wrapper, lines } = render('2027-10-20')
    expect(lines).toEqual(['341 days left', 'until 20 Oct 2027'])
    wrapper.unmount()
  })

  it('says the few days left of one that ends soon', () => {
    const { wrapper, lines } = render('2026-12-01')
    expect(lines).toEqual(['18 days left', 'until 1 Dec 2026'])
    wrapper.unmount()
  })

  it('says how long ago an expired one ended', () => {
    const { wrapper, lines } = render('2026-11-03')
    expect(lines).toEqual(['expired 10 days ago', 'until 3 Nov 2026'])
    wrapper.unmount()
  })

  it('keeps the time left in the row only, with no chip under the rows', () => {
    const { wrapper } = render('2027-10-20')
    expect(wrapper.text().match(/days left/g)).toHaveLength(1)
    expect(wrapper.find('dl').text()).toContain('341 days left')
    wrapper.unmount()
  })

  it('is amber 30 days before its end and green 31 days before, by default', () => {
    // 13 Nov 2026: 13 Dec is 30 days away, 14 Dec 31, 8 Dec 25, 23 Dec 40.
    expect(tone('2026-12-13')).toBe('warning')
    expect(tone('2026-12-14')).toBe('success')
    expect(tone('2026-12-08')).toBe('warning')
    expect(tone('2026-12-23')).toBe('success')
  })

  it('follows the workspace’s own "Warranty ends soon"', () => {
    expect(tone('2026-12-23', 45)).toBe('warning')
    expect(tone('2026-12-08', 10)).toBe('success')
    expect(tone('2026-11-23', 10)).toBe('warning')
    expect(tone('2026-11-13', 0)).toBe('warning')
    expect(tone('2026-11-14', 0)).toBe('success')
  })

  it('says no time left without a warranty', () => {
    const { wrapper, row } = render(null)
    expect(text(row)).not.toMatch(/left|expired|until/)
    expect(wrapper.text()).not.toMatch(/left|expired/)
    wrapper.unmount()
  })
})
