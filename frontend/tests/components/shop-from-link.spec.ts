// Purchase & warranty's Shop from its Link: a link typed or pasted names the
// shop by its domain, while Shop is empty or still the name the link before
// gave it; a shop typed by hand stays.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h, reactive, shallowRef } from 'vue'
import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'
import { shopFromLink } from '../../src/lib/links'
import { emptyDraft } from '../../src/lib/thingForm'

describe('the shop a link names', () => {
  it('is the domain without its subdomains and ending, as the shop spells itself', () => {
    const cases: [string, string][] = [
      ['https://www.aliexpress.com/item/1005006.html', 'AliExpress'],
      ['https://aliexpress.ru/item/1005006.html', 'AliExpress'],
      ['https://m.aliexpress.us/item/1.html', 'AliExpress'],
      ['https://s.click.aliexpress.com/e/_abc', 'AliExpress'],
      ['https://www.amazon.de/dp/B0C1', 'Amazon'],
      ['https://www.amazon.co.uk/dp/B0C1', 'Amazon'],
      ['https://amzn.eu/d/abc', 'Amazon'],
      ['https://rozetka.com.ua/ua/123/p123/', 'Rozetka'],
      ['https://www.ebay.com/itm/1', 'eBay'],
      ['https://www.ebay.co.uk/itm/1', 'eBay'],
      ['https://www.olx.ua/d/uk/obyavlenie/x.html', 'OLX'],
      ['https://prom.ua/p123-x.html', 'Prom'],
      ['https://allegro.pl/oferta/x-1', 'Allegro'],
      ['https://www.temu.com/x-g-1.html', 'Temu'],
      ['https://WWW.IKEA.com/ua/uk/p/x', 'Ikea'],
      ['https://epicentrk.ua/ua/shop/x.html', 'Epicentrk'],
    ]
    for (const [link, shop] of cases) expect(shopFromLink(link), link).toBe(shop)
  })

  it('is none for what is no shop address', () => {
    for (const link of [
      '',
      'aliexpress',
      'ftp://files.example.com/x',
      'https://localhost:5173/x',
      'https://192.168.1.10/x',
      'https://xn--80ak6aa92e.com/',
    ]) {
      expect(shopFromLink(link), link).toBeNull()
    }
  })
})

describe('Shop in the form', () => {
  let wrapper: ReturnType<typeof mount> | undefined
  afterEach(() => {
    wrapper?.unmount()
    wrapper = undefined
    document.body.innerHTML = ''
  })

  function open(
    start: { vendor?: string; link?: string } = {},
    shows: (column: string) => boolean = () => true,
  ) {
    const draft = reactive({ ...emptyDraft(), ...start })
    wrapper = mount(
      () =>
        h(ThingFormPurchase, {
          draft,
          values: {},
          fields: [],
          shows,
          errors: {},
          currencyChoices: [],
          removed: false,
          lit: false,
        }),
      { attachTo: document.body },
    )
    return draft
  }
  const input = (focus: string) =>
    document.body.querySelector<HTMLInputElement>(
      `[data-focus="${focus}"] input`,
    ) as HTMLInputElement
  async function type(focus: string, value: string) {
    const field = input(focus)
    field.value = value
    field.dispatchEvent(new Event('input'))
    await flushPromises()
  }

  it('is filled from a link pasted while it is empty', async () => {
    const draft = open()
    await type('link', 'https://s.click.aliexpress.com/e/_DmXyz')
    expect(draft.link).toBe('https://s.click.aliexpress.com/e/_DmXyz')
    expect(draft.vendor).toBe('AliExpress')
    expect(input('vendor').value).toBe('AliExpress')
  })

  it('follows the link while it is still the name the link gave it', async () => {
    const draft = open()
    await type('link', 'https://www.aliexpress.com/item/1.html')
    await type('link', 'https://www.amazon.de/dp/B0C1')
    expect(draft.vendor).toBe('Amazon')
    // A link that names no shop takes its name away again.
    await type('link', '')
    expect(draft.vendor).toBe('')
  })

  it('keeps a shop typed by hand', async () => {
    const draft = open()
    await type('vendor', 'Local market')
    await type('link', 'https://www.aliexpress.com/item/1.html')
    expect(draft.vendor).toBe('Local market')

    // Typed over the name a link gave it: the next link leaves it too.
    await type('vendor', 'Uncle Bob')
    await type('link', 'https://rozetka.com.ua/ua/123/p123/')
    expect(draft.vendor).toBe('Uncle Bob')
  })

  it('is left alone where the workspace hides it', async () => {
    const draft = open({}, (column) => column !== 'vendor')
    await type('link', 'https://www.amazon.de/dp/B0C1')
    expect(draft.link).toBe('https://www.amazon.de/dp/B0C1')
    expect(draft.vendor).toBe('')
  })

  it('keeps the shop a saved thing has when its link changes', async () => {
    const draft = open({ vendor: 'Epicentr', link: 'https://www.ikea.com/ua/x' })
    await type('link', 'https://www.amazon.de/dp/B0C1')
    expect(draft.vendor).toBe('Epicentr')
    wrapper?.unmount()

    // Even when it is the name its link would give: the user's, not the form's.
    const saved = open({ vendor: 'Amazon', link: 'https://www.amazon.de/dp/B0C1' })
    await type('link', '')
    expect(saved.vendor).toBe('Amazon')
    await type('link', 'https://www.aliexpress.com/item/1.html')
    expect(saved.vendor).toBe('Amazon')
  })

  it("keeps the next thing's shop when the same form opens it", async () => {
    const first = reactive({ ...emptyDraft() })
    const current = shallowRef(first)
    wrapper = mount(
      () =>
        h(ThingFormPurchase, {
          draft: current.value,
          values: {},
          fields: [],
          shows: () => true,
          errors: {},
          currencyChoices: [],
          removed: false,
          lit: false,
        }),
      { attachTo: document.body },
    )
    await type('link', 'https://www.amazon.de/dp/B0C1')
    expect(first.vendor).toBe('Amazon')

    // The form fills in another thing: its "Amazon" is saved, not the form's.
    const next = reactive({
      ...emptyDraft(),
      vendor: 'Amazon',
      link: 'https://www.amazon.de/dp/B0C1',
    })
    current.value = next
    await flushPromises()
    await type('link', 'https://www.aliexpress.com/item/1.html')
    expect(next.vendor).toBe('Amazon')
  })
})
