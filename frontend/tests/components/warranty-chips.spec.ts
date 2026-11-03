// "Warranty until" +1y / +2y / +3y: calendar years from the day it was bought,
// or from today (and the form says so) without one; none where the workspace
// leaves the warranty out.
import { flushPromises, mount } from '@vue/test-utils'
import { NDialogProvider, NMessageProvider } from 'naive-ui'
import { afterEach, describe, expect, it } from 'vitest'
import { h, reactive } from 'vue'
import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'
import { emptyDraft } from '../../src/lib/thingForm'
import { warrantyChoices, yearsAfter } from '../../src/lib/warranty'

describe('years after a day', () => {
  it('counts calendar years', () => {
    expect(yearsAfter('2024-11-29', 1)).toBe('2025-11-29')
    expect(yearsAfter('2025-01-31', 3)).toBe('2028-01-31')
  })

  it('lands 29 February on 28 February in a year without one', () => {
    expect(yearsAfter('2024-02-29', 1)).toBe('2025-02-28')
    expect(yearsAfter('2024-02-29', 3)).toBe('2027-02-28')
    expect(yearsAfter('2024-02-29', 4)).toBe('2028-02-29')
  })

  it('has no answer for what is not a day', () => {
    expect(yearsAfter('2025-02-30', 1)).toBeNull()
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
        h(NMessageProvider, () =>
          h(NDialogProvider, () =>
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
          ),
        ),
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

  it('are not there when the warranty is left out', () => {
    open('2024-02-29', (column) => column !== 'warranty_until')
    expect(chip(1)).toBeNull()
  })
})
