// Purchase & warranty's Shop from its Link: a link typed or pasted names the
// shop, the one this workspace's Things on that site name most often, else the
// site's own name, while Shop is empty or still the name the form gave it; a
// shop typed by hand or saved stays.
import { flushPromises, mount } from '@vue/test-utils'
import { afterEach, beforeAll, beforeEach, describe, expect, it, vi } from 'vitest'
import { h, reactive, shallowRef } from 'vue'

const api = vi.hoisted(() => ({ shopSuggestion: vi.fn() }))
vi.mock('../../src/api/client', async (original) => {
  const real = await original<typeof import('../../src/api/client')>()
  return { ...real, api: { ...real.api, ...api } }
})

import ThingFormPurchase from '../../src/components/ThingFormPurchase.vue'
import { linkDomain, siteName } from '../../src/lib/links'
import { parseSuffixList, publicSuffixes, registrableDomain } from '../../src/lib/publicSuffix'
import { emptyDraft } from '../../src/lib/thingForm'

beforeAll(async () => {
  await publicSuffixes()
})

describe('the site a link is on', () => {
  it('is its registrable domain by the public suffix list', async () => {
    const cases: [string, string][] = [
      ['https://www.aliexpress.com/item/1005006.html', 'aliexpress.com'],
      ['https://s.click.aliexpress.com/e/_abc', 'aliexpress.com'],
      ['https://aliexpress.ru/item/1.html', 'aliexpress.ru'],
      ['https://www.amazon.co.uk/dp/B0C1', 'amazon.co.uk'],
      ['https://rozetka.com.ua/ua/123/p123/', 'rozetka.com.ua'],
      ['https://m.olx.ua/d/uk/x.html', 'olx.ua'],
      ['https://WWW.IKEA.com/ua/uk/p/x', 'ikea.com'],
      ['https://shop.example.kiev.ua/x', 'example.kiev.ua'],
    ]
    for (const [link, domain] of cases) expect(await linkDomain(link), link).toBe(domain)
  })

  it('is none for what is no site', async () => {
    for (const link of [
      '',
      'aliexpress',
      'ftp://files.example.com/x',
      'https://localhost:5173/x',
      'https://192.168.1.10/x',
      'https://[::1]/x',
      'https://co.uk/x',
    ]) {
      expect(await linkDomain(link), link).toBeNull()
    }
  })

  it('follows wildcard and exception rules', () => {
    const list = parseSuffixList('// a comment\nuk\nco.uk\n*.ck\n!www.ck\n')
    expect(registrableDomain('a.b.co.uk', list)).toBe('b.co.uk')
    expect(registrableDomain('shop.foo.ck', list)).toBe('shop.foo.ck')
    expect(registrableDomain('foo.ck', list)).toBeNull()
    expect(registrableDomain('a.www.ck', list)).toBe('www.ck')
    // A rule in another script matches the punycode a browser reads a host as.
    const idn = parseSuffixList('укр\nорг.укр\n')
    const host = (name: string) => new URL(`http://${name}`).hostname
    expect(registrableDomain(host('shop.лайка.орг.укр'), idn)).toBe(host('лайка.орг.укр'))
    // A top-level domain the list lacks is a suffix all the same.
    expect(registrableDomain('shop.example.zzz', list)).toBe('example.zzz')
  })

  it('names a shop by the domain, capitalised', () => {
    expect(siteName('aliexpress.com')).toBe('Aliexpress')
    expect(siteName('rozetka.com.ua')).toBe('Rozetka')
    expect(siteName('xn--80ak6aa92e.com')).toBeNull()
  })
})

describe('Shop in the form', () => {
  let wrapper: ReturnType<typeof mount> | undefined
  beforeEach(() => {
    api.shopSuggestion.mockReset()
    api.shopSuggestion.mockResolvedValue({ shop: null })
  })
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
    await flushPromises()
  }

  it("is the site's own name when the workspace has none for it", async () => {
    const draft = open()
    await type('link', 'https://s.click.aliexpress.com/e/_DmXyz')
    expect(api.shopSuggestion).toHaveBeenCalledWith('aliexpress.com')
    expect(draft.link).toBe('https://s.click.aliexpress.com/e/_DmXyz')
    expect(draft.vendor).toBe('Aliexpress')
    expect(input('vendor').value).toBe('Aliexpress')
  })

  it('is the shop the workspace has recorded for the site', async () => {
    api.shopSuggestion.mockImplementation(async (domain: string) => ({
      shop: domain === 'aliexpress.com' ? 'AliExpress' : null,
    }))
    const draft = open()
    await type('link', 'https://s.click.aliexpress.com/e/_DmXyz')
    expect(draft.vendor).toBe('AliExpress')
    // Asked once per site while the form is open.
    await type('link', 'https://www.aliexpress.com/item/2.html')
    expect(draft.vendor).toBe('AliExpress')
    expect(api.shopSuggestion).toHaveBeenCalledTimes(1)
  })

  it('asks the workspace for a site in another script by its punycode', async () => {
    api.shopSuggestion.mockResolvedValue({ shop: 'Лайка' })
    const draft = open()
    await type('link', 'https://лайка.укр/чайник')
    expect(api.shopSuggestion).toHaveBeenCalledWith('xn--80aa0aec.xn--j1amh')
    expect(draft.vendor).toBe('Лайка')
  })

  it('follows the link while it is still the name the form gave it', async () => {
    const draft = open()
    await type('link', 'https://www.aliexpress.com/item/1.html')
    await type('link', 'https://www.amazon.de/dp/B0C1')
    expect(draft.vendor).toBe('Amazon')
    // A link that names no site takes its name away again.
    await type('link', '')
    expect(draft.vendor).toBe('')
  })

  it('keeps a shop typed while the workspace answers', async () => {
    let answer: (value: { shop: string | null }) => void = () => {}
    api.shopSuggestion.mockReturnValue(new Promise((resolve) => (answer = resolve)))
    const draft = open()
    await type('link', 'https://www.aliexpress.com/item/1.html')
    expect(draft.vendor).toBe('Aliexpress')
    await type('vendor', 'Uncle Bob')
    answer({ shop: 'AliExpress' })
    await flushPromises()
    expect(draft.vendor).toBe('Uncle Bob')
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
