// Web links: a class's `url` field and Purchase & warranty's Link. The server
// takes only http(s) addresses; the page checks again before it makes one a
// link, so an address that came some other way is shown as text, never run.

/** The address split for a narrow line: the host stays whole, the rest may be cut. */
export type LinkParts = { href: string; host: string; rest: string }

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
  const rest = `${parsed.pathname === '/' ? '' : parsed.pathname}${parsed.search}${parsed.hash}`
  return { href: parsed.href, host: parsed.host, rest }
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
