// "Bought on" Today / Yesterday, on the local calendar; "Warranty until" +1y /
// +2y / +3y: calendar years from the day it was bought, or from today (and the
// form says so) without one; none where the workspace leaves either out. The
// chips are the kit's quick picks: a press fills the date, the chip holding
// it shows pressed.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h, reactive } from 'vue'
import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'
import { emptyDraft } from '../../src/lib/thingForm'
import { boughtChoices, warrantyChoices } from '../../src/lib/warranty'

describe('the purchase day choices', () => {
  it('are today and yesterday on the local calendar, across a month and a year', () => {
    // Late in the evening: the local day, not the UTC one.
    expect(boughtChoices(new Date(2030, 5, 15, 23, 30))).toEqual([
      { label: 'Today', value: '2030-06-15' },
      { label: 'Yesterday', value: '2030-06-14' },
    ])
    expect(boughtChoices(new Date(2031, 0, 1, 0, 10)).map((choice) => choice.value)).toEqual([
      '2031-01-01',
      '2030-12-31',
    ])
  })
})

describe('the warranty choices', () => {
  // Late in the evening: the local day, not the UTC one.
  const today = new Date(2030, 5, 15, 23, 30)

  it('go from the day it was bought', () => {
    expect(warrantyChoices('2024-02-29', today)).toEqual({
      fromToday: false,
      choices: [
        { years: 1, label: '+1y', until: '2025-02-28' },
        { years: 2, label: '+2y', until: '2026-02-28' },
        { years: 3, label: '+3y', until: '2027-02-28' },
      ],
    })
  })

  it('go from today, on the local calendar, without that day', () => {
    for (const bought of [null, '', 'not a day']) {
      const { fromToday, choices } = warrantyChoices(bought, today)
      expect(fromToday).toBe(true)
      expect(choices.map((choice) => choice.until)).toEqual([
        '2031-06-15',
        '2032-06-15',
        '2033-06-15',
      ])
    }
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

  it('say they count from today without a purchase day, or where it is left out', async () => {
    open(null)
    expect(document.body.textContent).toContain('from today')
    wrapper?.unmount()

    const draft = open('2024-02-29', (column) => column !== 'purchased_at')
    expect(document.body.textContent).toContain('from today')
    chip(1)?.click()
    await flushPromises()
    expect(draft.warranty_until).toBe(warrantyChoices(null).choices[0]?.until)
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
