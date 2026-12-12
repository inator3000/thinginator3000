// The Warranty row's time left is drawn in the kit's tone for how it stands:
// success with time left, warning when it ends soon, the muted text once it
// has ended. The "until" day under it is muted whatever the tone.
// Read off the colours Chromium computes with the app's stylesheets.
import '@inator3000/ui-kit/style/core.css'
import '../../src/styles/tailwind.css'
import '../../src/styles/things.css'
import { mount } from '@vue/test-utils'
import { afterEach, beforeEach, expect, it, vi } from 'vitest'
import { h } from 'vue'
import type { Thing } from '../../src/api/contracts'
import ThingPurchaseCard from '../../src/components/ThingPurchaseCard.vue'

let wrapper: ReturnType<typeof mount> | undefined
beforeEach(() => {
  vi.useFakeTimers({ toFake: ['Date'] })
  vi.setSystemTime(new Date(2026, 10, 13, 12))
})
afterEach(() => {
  vi.useRealTimers()
  wrapper?.unmount()
  wrapper = undefined
  document.body.innerHTML = ''
})

/** What a colour token resolves to on this page. */
const resolved = (colour: string) => {
  const probe = document.createElement('div')
  probe.style.color = colour
  document.body.append(probe)
  const value = getComputedStyle(probe).color
  probe.remove()
  return value
}
const SUCCESS = 'var(--color-success, var(--ik-tone-success-fallback))'
const WARNING = 'var(--color-warning, var(--ik-tone-warning-fallback))'
const MUTED = 'var(--color-text-muted)'

function warrantyLines(warranty_until: string) {
  const thing = {
    purchased_at: '2025-10-20',
    price: null,
    currency: null,
    vendor: null,
    warranty_until,
    quantity: 1,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
  } as unknown as Thing
  wrapper = mount(() => h(ThingPurchaseCard, { thing }), { attachTo: document.body })
  const label = [...document.querySelectorAll('dt')].find((dt) => dt.textContent === 'Warranty')
  const [left, until] = [...label!.nextElementSibling!.children] as HTMLElement[]
  return { left: getComputedStyle(left).color, until: getComputedStyle(until).color }
}

it('draws the time left in the tone for how the warranty stands', () => {
  const ok = warrantyLines('2027-10-20')
  wrapper!.unmount()
  const soon = warrantyLines('2026-12-01')
  wrapper!.unmount()
  const expired = warrantyLines('2026-11-03')

  expect(ok.left).toBe(resolved(SUCCESS))
  expect(soon.left).toBe(resolved(WARNING))
  expect(expired.left).toBe(resolved(MUTED))
  expect(new Set([ok.left, soon.left, expired.left]).size).toBe(3)
})

it('keeps the until day muted whatever the tone', () => {
  for (const day of ['2027-10-20', '2026-12-01', '2026-11-03']) {
    expect(warrantyLines(day).until).toBe(resolved(MUTED))
    wrapper!.unmount()
    wrapper = undefined
  }
})
