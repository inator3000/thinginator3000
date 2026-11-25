// Link fields: Purchase & warranty's Link and a class's `url` field show as a
// link that opens in a new tab without handing the app's window over: the
// site alone ("amazon.de", no `www.`) and an arrow named "opens in a new
// tab", the whole address on hover; only an http(s) address becomes a link.
import { mount } from '@vue/test-utils'
import { afterEach, describe, expect, it } from 'vitest'
import { h } from 'vue'
import type { BuiltinClass, Thing } from '../../src/api/contracts'
import ThingDetailsCard from '../../src/components/ThingDetailsCard.vue'
import ThingPurchaseCard from '../../src/components/ThingPurchaseCard.vue'
import { builtinPayload } from '../../src/lib/builtin'
import { linkError } from '../../src/lib/links'

let wrapper: ReturnType<typeof mount> | undefined
afterEach(() => {
  wrapper?.unmount()
  wrapper = undefined
})

const LONG = `https://www.amazon.de/catalog/kitchen/kettles/${'very-long-slug-'.repeat(12)}?ref=x`

function purchased(link: string | null): Thing {
  return {
    purchased_at: null,
    price: null,
    currency: null,
    vendor: 'Rozetka',
    link,
    warranty_until: null,
    quantity: 1,
    hidden_fields: [],
    builtin_fields: { details: [], purchase: [] },
  } as unknown as Thing
}

const linkTo = (root: Element, href: string) =>
  [...root.querySelectorAll('a')].find((a) => a.getAttribute('href') === href)

describe('the Link on the Purchase & warranty card', () => {
  it('opens the address in a new tab, without a way back into the app', () => {
    wrapper = mount(() => h(ThingPurchaseCard, { thing: purchased(LONG) }))
    const link = linkTo(wrapper.element, LONG)
    expect(link?.getAttribute('target')).toBe('_blank')
    expect(link?.getAttribute('rel')?.split(' ').sort()).toEqual(['noopener', 'noreferrer'])
    // The site alone, no `www.` and no path, and the arrow; the whole address on hover.
    expect(link?.textContent?.trim()).toBe('amazon.de')
    expect(link?.querySelector('[role="img"]')?.getAttribute('aria-label')).toBe(
      'opens in a new tab',
    )
    expect(link?.getAttribute('title')).toBe(LONG)
  })

  it('shows an address that is no web link as text, never as a link', () => {
    wrapper = mount(() => h(ThingPurchaseCard, { thing: purchased('javascript:alert(1)') }))
    expect(wrapper.element.querySelector('a')).toBeNull()
    expect(wrapper.text()).toContain('javascript:alert(1)')
  })

  it('is a field to set while empty, like the others', () => {
    wrapper = mount(() => h(ThingPurchaseCard, { thing: purchased(null) }))
    expect(wrapper.find('[aria-label="Link: tap to set"]').exists()).toBe(true)
  })
})

describe("a url field's value", () => {
  it('is a link on the card that shows it', () => {
    const thing = {
      manufacturer: null,
      model: null,
      serial_number: null,
      quantity: 1,
      hidden_fields: [],
      builtin_fields: {
        details: [
          {
            id: 'f-manual',
            name: 'Manual',
            type: 'url',
            unit: null,
            required: false,
            value: 'http://example.com/manual.pdf',
            missing: false,
            slot: null,
          },
        ],
        purchase: [],
      },
    } as unknown as Thing
    wrapper = mount(() => h(ThingDetailsCard, { thing }))
    const link = linkTo(wrapper.element, 'http://example.com/manual.pdf')
    expect(link?.getAttribute('target')).toBe('_blank')
    expect(link?.getAttribute('rel')?.split(' ')).toContain('noopener')
    expect(link?.textContent?.trim()).toBe('example.com')
    expect(link?.querySelector('[role="img"]')?.getAttribute('aria-label')).toBe(
      'opens in a new tab',
    )
    expect(link?.getAttribute('title')).toBe('http://example.com/manual.pdf')
  })
})

describe('what a link field takes', () => {
  it('asks for an http or https address', () => {
    expect(linkError('')).toBe('')
    expect(linkError('https://example.com')).toBe('')
    expect(linkError(' HTTP://example.com/a?b#c ')).toBe('')
    for (const bad of [
      'example.com',
      'javascript:alert(1)',
      'ftp://example.com',
      'https:/example.com',
      'https://exa mple.com',
    ]) {
      expect(linkError(bad), bad).toBe('An address starting with http:// or https://')
    }
    expect(linkError(`https://example.com/${'a'.repeat(2000)}`)).toBe('At most 2000 characters')
  })

  it('is a custom field type a built-in class keeps', () => {
    const purchase = { key: 'purchase', fields: [] } as unknown as BuiltinClass
    const payload = builtinPayload(purchase, {
      hidden: [],
      fields: [
        {
          key: 'k1',
          id: null,
          name: 'Manual',
          type: 'url',
          unit: '',
          required: false,
          min: 0,
          max: null,
          accepts: null,
          default: '',
          fillEmpty: false,
          follows: null,
          copyFrom: null,
          copyValues: false,
        },
      ],
    })
    expect(payload.fields).toEqual([
      { name: 'Manual', type: 'url', unit: null, required: false, default: null, follows: null },
    ])
  })
})
