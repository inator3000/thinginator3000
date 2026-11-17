// Web links: a class's `url` field and Purchase & warranty's Link. The server
// takes only http(s) addresses; the page checks again before it makes one a
// link, so an address that came some other way is shown as text, never run.

import { publicSuffixes, registrableDomain } from './publicSuffix'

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

/**
 * The site a link is on, as its registrable domain: `s.click.aliexpress.com`
 * → aliexpress.com, `rozetka.com.ua` stays. Null for what is no site's
 * address (no http(s), an IP, `localhost`), or while the list cannot load.
 */
export async function linkDomain(url: string | null | undefined): Promise<string | null> {
  const parts = linkParts(url?.trim())
  if (!parts) return null
  // Without the list (it could not load) no site is named, and Shop stays.
  const list = await publicSuffixes().catch(() => null)
  return list && registrableDomain(new URL(parts.href).hostname, list)
}

/** A site's own name, capitalised: aliexpress.com → Aliexpress; null for a punycode one. */
export function siteName(domain: string): string | null {
  const name = domain.split('.')[0] ?? ''
  if (!name || name.startsWith('xn--')) return null
  return name.charAt(0).toUpperCase() + name.slice(1)
}
