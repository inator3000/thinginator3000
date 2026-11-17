// Web links: a class's `url` field and Purchase & warranty's Link. The server
// takes only http(s) addresses; the page checks again before it makes one a
// link, so an address that came some other way is shown as text, never run.

/** An address the page may open: `href` for the link, `site` for its words (the host, no `www.`). */
export type LinkParts = { href: string; site: string }

/** `url` as a link the page may open, or null when it is no http(s) address. */
export function linkParts(url: string | null | undefined): LinkParts | null {
  if (!url) return null
  let parsed: URL
  try {
    parsed = new URL(url)
  } catch {
    return null
  }
  if (!['http:', 'https:'].includes(parsed.protocol) || !parsed.hostname) return null
  return { href: parsed.href, site: parsed.hostname.replace(/^www\./, '') }
}

/** What a link field's input refuses before Save: the server's rule, said early. */
export function linkError(value: string | undefined | null): string {
  const text = value?.trim() ?? ''
  if (!text) return ''
  if (text.length > 2000) return 'At most 2000 characters'
  if (/\s/.test(text) || !linkParts(text) || !/^https?:\/\//i.test(text)) {
    return 'An address starting with http:// or https://'
  }
  return ''
}

// Shops whose own spelling is not the domain's name with a capital.
const SHOP_NAMES: Record<string, string> = {
  aliexpress: 'AliExpress',
  amazon: 'Amazon',
  amzn: 'Amazon',
  ebay: 'eBay',
  olx: 'OLX',
}

// The second level of a country's domain a shop sits under (rozetka.com.ua).
const COUNTRY_SECOND_LEVELS = new Set([
  'ac',
  'biz',
  'co',
  'com',
  'edu',
  'gov',
  'in',
  'kiev',
  'net',
  'or',
  'org',
])

/**
 * The shop a link points at, for Purchase & warranty's Shop: the name of its
 * domain without the subdomains and the ending (`s.click.aliexpress.com` →
 * AliExpress, `rozetka.com.ua` → Rozetka), capitalised or as the shop spells
 * itself. Null for what is no shop's address (no http(s), an IP, `localhost`).
 */
export function shopFromLink(url: string | null | undefined): string | null {
  const parts = linkParts(url?.trim())
  if (!parts) return null
  const labels = parts.site.toLowerCase().replace(/\.$/, '').split('.')
  const ending = labels.at(-1) ?? ''
  if (labels.length < 2 || !/^[a-z]{2,}$/.test(ending)) return null
  const second = labels.at(-2) ?? ''
  const name =
    labels.length > 2 && ending.length === 2 && COUNTRY_SECOND_LEVELS.has(second)
      ? (labels.at(-3) ?? '')
      : second
  if (!name || name.startsWith('xn--')) return null
  return SHOP_NAMES[name] ?? name.charAt(0).toUpperCase() + name.slice(1)
}
