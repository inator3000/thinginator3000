// A host's registrable domain (s.click.aliexpress.com → aliexpress.com,
// rozetka.com.ua → rozetka.com.ua) by the Public Suffix List's ICANN rules,
// vendored in publicSuffixList.dat. The list is some 75 kB: it loads the first
// time a link asks, apart from the pages that never do.

/** The list's rules, every one in ASCII (an IDN rule as its punycode). */
export type Suffixes = {
  rules: Set<string>
  /** `*.ck` as `ck`: any one label under it is a suffix. */
  wildcards: Set<string>
  /** `!www.ck`: no suffix, though a wildcard says so. */
  exceptions: Set<string>
}

const ascii = (name: string) =>
  /^[\x21-\x7e]*$/.test(name) ? name : new URL(`http://${name}`).hostname

/** The rules of a list in the Public Suffix List's format. */
export function parseSuffixList(text: string): Suffixes {
  const list: Suffixes = { rules: new Set(), wildcards: new Set(), exceptions: new Set() }
  for (const line of text.split('\n')) {
    const rule = line.trim().split(/\s/)[0]?.toLowerCase() ?? ''
    if (!rule || rule.startsWith('//')) continue
    if (rule.startsWith('!')) list.exceptions.add(ascii(rule.slice(1)))
    else if (rule.startsWith('*.')) list.wildcards.add(ascii(rule.slice(2)))
    else list.rules.add(ascii(rule))
  }
  return list
}

/**
 * The public suffix of `host` and one label more, or null where there is
 * none: a suffix itself (`co.uk`), one label (`localhost`), an IP address.
 */
export function registrableDomain(host: string, list: Suffixes): string | null {
  const name = host.toLowerCase().replace(/\.$/, '')
  if (!name || name.includes(':') || /^\d+$/.test(name.split('.').at(-1) ?? '')) return null
  const labels = name.split('.')
  if (labels.some((label) => !label)) return null
  // An exception rule names a registrable domain outright; otherwise the
  // longest rule that matches is the suffix, a label by default (`*`).
  const tail = (at: number) => labels.slice(at).join('.')
  const exception = labels.findIndex((_label, at) => list.exceptions.has(tail(at)))
  const rule = labels.findIndex(
    (_label, at) => list.rules.has(tail(at)) || list.wildcards.has(tail(at + 1)),
  )
  const suffix =
    exception >= 0 ? labels.length - exception - 1 : rule >= 0 ? labels.length - rule : 1
  return suffix < labels.length ? labels.slice(-suffix - 1).join('.') : null
}

let loading: Promise<Suffixes> | null = null

/** The vendored list, read once; a load that failed (offline, a chunk gone after a deploy) is tried again next time. */
export function publicSuffixes(): Promise<Suffixes> {
  loading ??= import('./publicSuffixList.dat?raw').then(
    (module) => parseSuffixList(module.default),
    (error: unknown) => {
      loading = null
      throw error
    },
  )
  return loading
}
