// "Bought on" Today / Yesterday, on the calendar of the page's zone (the day
// the date picker marks as today); "Warranty until" +1y / +2y / +3y: calendar
// years from the day it was bought, or from today without one (with no line
// about it); none where the workspace leaves either out. The chips are the
// kit's quick picks: a press fills the date, the chip holding it shows pressed.
import { flushPromises, mount } from '@vue/test-utils'
import { useDateTimePreferences } from '@inator/ui-kit/v2'
import { afterEach, describe, expect, it, vi } from 'vitest'
import { h, reactive } from 'vue'
import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'
import { emptyDraft } from '../../src/lib/thingForm'
import { boughtChoices, warrantyChoices } from '../../src/lib/warranty'

describe('the purchase day choices', () => {
  // 21:30 UTC on 15 June 2030: already the 16th in Tokyo, still the 15th in New York
  // (and in Kyiv, where the tests run, the 16th: neither zone is the device's).
  const evening = new Date(Date.UTC(2030, 5, 15, 21, 30))

  it("are today and yesterday on the page's zone's calendar, not the UTC one", () => {
    expect(boughtChoices(evening, 'Asia/Tokyo')).toEqual([
      { label: 'Today', value: '2030-06-16' },
      { label: 'Yesterday', value: '2030-06-15' },
    ])
    expect(boughtChoices(evening, 'America/New_York').map((choice) => choice.value)).toEqual([
      '2030-06-15',
      '2030-06-14',
    ])
  })

  it('cross a year', () => {
    // 20:10 UTC on 31 December: New Year in Tokyo, still the 31st in Kyiv.
    const newYear = new Date(Date.UTC(2030, 11, 31, 20, 10))
    expect(boughtChoices(newYear, 'Asia/Tokyo').map((choice) => choice.value)).toEqual([
      '2031-01-01',
      '2030-12-31',
    ])
  })
})

describe('the warranty choices', () => {
  // 21:30 UTC on 15 June 2030: still the 15th in New York, the 16th in Kyiv.
  const evening = new Date(Date.UTC(2030, 5, 15, 21, 30))

  it('go from the day it was bought', () => {
    expect(warrantyChoices('2024-02-29', evening, 'America/New_York')).toEqual({
      fromToday: false,
      choices: [
        { years: 1, label: '+1y', until: '2025-02-28' },
        { years: 2, label: '+2y', until: '2026-02-28' },
        { years: 3, label: '+3y', until: '2027-02-28' },
      ],
    })
  })

  it("go from today, on the page's zone's calendar, without that day", () => {
    for (const bought of [null, '', 'not a day']) {
      const { fromToday, choices } = warrantyChoices(bought, evening, 'America/New_York')
      expect(fromToday).toBe(true)
      expect(choices.map((choice) => choice.until)).toEqual([
        '2031-06-15',
        '2032-06-15',
        '2033-06-15',
      ])
    }
  })
})

describe("the warranty choices from today, in the account's zone", () => {
  afterEach(() => {
    useDateTimePreferences().timeZone.value = null
  })

  it("go from the day that is today on that zone's clock", () => {
    // 00:30 on 21 Nov in Kyiv, the tests' zone; still 20 Nov in UTC, the account's.
    useDateTimePreferences().timeZone.value = 'UTC'
    const { choices } = warrantyChoices(null, new Date('2026-11-20T22:30:00Z'))
    expect(choices[0]?.until).toBe('2027-11-20')
  })
})

describe('the chips in the form', () => {
  let wrapper: ReturnType<typeof mount> | undefined
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
  })

  function open(bought: string | null, shown: (column: string) => boolean = () => true) {
    const draft = reactive({ ...emptyDraft(), purchased_at: bought })
    wrapper = mount(
      () =>
        h(ThingFormPurchase, {
          draft,
          values: {},
          fields: [],
          shows: shown,
          errors: {},
          currencyChoices: [],
          removed: false,
          lit: false,
        }),
      { attachTo: document.body },
    )
    return draft
  }
  const chip = (years: number) =>
    document.body.querySelector<HTMLElement>(
      // Named by what it shows first ("+2y"), then what it does.
      `[aria-label="+${years}y: warranty for ${years} ${years === 1 ? 'year' : 'years'}"]`,
    )

  it('fill the warranty from the purchase day', async () => {
    const draft = open('2024-02-29')
    expect(document.body.textContent).not.toContain('from today')

    chip(2)?.click()
    await flushPromises()

    expect(draft.warranty_until).toBe('2026-02-28')
    expect(chip(2)?.getAttribute('aria-pressed')).toBe('true')
    expect(chip(1)?.getAttribute('aria-pressed')).toBe('false')
  })

  // Without a purchase day the chips still count from today, but the form
  // says nothing about it: a line under the chips stretched the form.
  it('count from today without a purchase day, or where it is left out, and say nothing about it', async () => {
    vi.useFakeTimers({ toFake: ['Date'] })
    vi.setSystemTime(new Date(2026, 5, 15, 12, 0, 0))
    try {
      let draft = open(null)
      chip(2)?.click()
      await flushPromises()
      expect(draft.warranty_until).toBe('2028-06-15')
      expect(document.body.textContent).not.toContain('from today')
      expect(document.body.textContent).not.toContain('Bought on date')
      wrapper?.unmount()

      draft = open('2024-02-29', (column) => column !== 'purchased_at')
      chip(1)?.click()
      await flushPromises()
      expect(draft.warranty_until).toBe('2027-06-15')
      expect(document.body.textContent).not.toContain('from today')
    } finally {
      vi.useRealTimers()
    }
  })

  const named = (word: string) =>
    [...document.body.querySelectorAll<HTMLButtonElement>('button')].find(
      (node) => node.textContent?.trim() === word,
    ) ?? null

  it('fill Bought on with today or yesterday, the chip pressed, and the warranty follows', async () => {
    const draft = open(null)
    const today = boughtChoices()[0]!.value
    const yesterday = boughtChoices()[1]!.value
    named('Yesterday')?.click()
    await flushPromises()
    expect(draft.purchased_at).toBe(yesterday)
    expect(named('Yesterday')?.getAttribute('aria-pressed')).toBe('true')
    expect(named('Today')?.getAttribute('aria-pressed')).toBe('false')
    named('Today')?.click()
    await flushPromises()
    expect(draft.purchased_at).toBe(today)
    // Bought today: the warranty counts from that day, and says nothing of today.
    expect(document.body.textContent).not.toContain('from today')
    chip(1)?.click()
    await flushPromises()
    expect(draft.warranty_until).toBe(warrantyChoices(today).choices[0]?.until)
  })

  it('offer no Today or Yesterday where Bought on is left out', () => {
    open(null, (column) => column !== 'purchased_at')
    expect(named('Today')).toBeNull()
    expect(named('Yesterday')).toBeNull()
  })

  it('are not there when the warranty is left out', () => {
    open('2024-02-29', (column) => column !== 'warranty_until')
    expect(chip(1)).toBeNull()
  })
})
