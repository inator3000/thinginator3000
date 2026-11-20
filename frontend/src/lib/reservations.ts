// A visitor's reservations on a list's public link (/l/<token>). There is no
// account: the browser makes a key for each list it reserves on, the list's
// recovery code, and sends it as `X-Visitor-Key`. The key is ten Crockford
// base32 characters (50 bits), shown in groups (ABCD-EFGH-JK).
//
// Keys are kept in localStorage by the list's `visitor_scope`, which stays
// the same under a new link, so a replaced link still knows its keys; the
// token's scope is kept beside them, so a returning visitor's first read
// already carries the key.

const ALPHABET = '0123456789ABCDEFGHJKMNPQRSTVWXYZ'
const LENGTH = 10
const KEYS = 'thinginator.visitor-keys'
const SCOPES = 'thinginator.visitor-scopes'

type Store = Pick<Storage, 'getItem' | 'setItem'>

function storage(): Store | null {
  try {
    return globalThis.localStorage ?? null
  } catch {
    // Storage blocked (a private window's setting): nothing is kept.
    return null
  }
}

function readMap(store: Store | null, name: string): Record<string, string> {
  try {
    const value: unknown = JSON.parse(store?.getItem(name) ?? '{}')
    return value && typeof value === 'object' ? (value as Record<string, string>) : {}
  } catch {
    return {}
  }
}

function writeMap(store: Store | null, name: string, map: Record<string, string>) {
  try {
    store?.setItem(name, JSON.stringify(map))
  } catch {
    // A full or blocked storage keeps nothing; the page still works this once.
  }
}

/** A new key: ten characters from `crypto.getRandomValues`, each uniform (32 divides 256). */
export function newVisitorKey(
  random: (bytes: Uint8Array) => Uint8Array = (bytes) => crypto.getRandomValues(bytes),
): string {
  const bytes = random(new Uint8Array(LENGTH))
  return Array.from(bytes, (byte) => ALPHABET[byte & 31]).join('')
}

/** A key as people read and type it: ABCD-EFGH-JK. */
export function formatCode(key: string): string {
  return [key.slice(0, 4), key.slice(4, 8), key.slice(8)].filter(Boolean).join('-')
}

/**
 * A typed or pasted code as the key it stands for, or null: case, spaces and
 * dashes do not matter, and the letters Crockford reads as digits (I and L
 * as 1, O as 0) are read so.
 */
export function parseCode(text: string): string | null {
  const key = text.toUpperCase().replace(/[\s-]/g, '').replace(/[IL]/g, '1').replace(/O/g, '0')
  return key.length === LENGTH && [...key].every((char) => ALPHABET.includes(char)) ? key : null
}

/** The key this browser keeps for the list a token opened before, if any. */
export function keyForToken(token: string, store: Store | null = storage()): string | null {
  const scope = readMap(store, SCOPES)[token]
  return scope ? (readMap(store, KEYS)[scope] ?? null) : null
}

/** The key this browser keeps for a list (its `visitor_scope`), if any. */
export function keyForScope(scope: string, store: Store | null = storage()): string | null {
  return readMap(store, KEYS)[scope] ?? null
}

/** Remembers which list a token opens, so the next visit sends its key at once. */
export function rememberScope(token: string, scope: string, store: Store | null = storage()) {
  const scopes = readMap(store, SCOPES)
  if (scopes[token] === scope) return
  writeMap(store, SCOPES, { ...scopes, [token]: scope })
}

/** The list's key: the one kept, or a new one kept from now on. */
export function ensureKey(scope: string, store: Store | null = storage()): string {
  const kept = keyForScope(scope, store)
  if (kept) return kept
  const key = newVisitorKey()
  writeMap(store, KEYS, { ...readMap(store, KEYS), [scope]: key })
  return key
}

/** Keeps `key` as the list's key (a code restored), in place of any other. */
export function keepKey(scope: string, key: string, store: Store | null = storage()) {
  writeMap(store, KEYS, { ...readMap(store, KEYS), [scope]: key })
}

/** Forgets the list's key: it holds nothing there any more. */
export function forgetKey(scope: string, store: Store | null = storage()) {
  const keys = readMap(store, KEYS)
  if (!(scope in keys)) return
  delete keys[scope]
  writeMap(store, KEYS, keys)
}

/**
 * The recovery link: the list's public address with the key in the fragment
 * (`#r=<code>`), which browsers never send to a server or in a Referer.
 */
export function recoveryLink(pageUrl: string, key: string): string {
  const url = new URL(pageUrl)
  url.hash = `r=${formatCode(key)}`
  return url.toString()
}

/**
 * The code a recovery link carries in its fragment, if any. A fragment cut
 * mid-escape (`#r=ABCD-%`) carries none rather than throwing, so the page
 * still opens the list.
 */
export function codeInFragment(hash: string): string | null {
  const match = /^#?r=([^&]+)/.exec(hash)
  if (!match) return null
  try {
    return parseCode(decodeURIComponent(match[1] ?? ''))
  } catch {
    return null
  }
}

/** "Reserved", or "2 of 4 reserved" when more than one is wanted; '' for none. */
export function reservedText(thing: { wanted?: number | null; reserved?: number | null }): string {
  const wanted = thing.wanted ?? 0
  const reserved = thing.reserved ?? 0
  if (!reserved) return ''
  if (wanted <= 1 || reserved >= wanted) return 'Reserved'
  return `${reserved} of ${wanted} reserved`
}
