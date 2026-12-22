import { assetLabel, parseAssetId } from './assetIds'
import { queryPhrase } from './thingQuery'

// What a Thing's QR code says, and what a scanned code is.
//
// The code is a link into the app and nothing else: its label number's page
// (`/A/000-042`, the label page Homebox prints, already the app's route), or
// `/things/<id>` for a Thing without a number. The page opens only after
// sign-in, so the code tells whoever reads it nothing about the Thing. A
// label number is short, stays with the Thing wherever it is moved, and is
// printed under the code too. Numbers count per workspace, so the link may
// name its workspace in the path (`/A/<workspace>/000-042`, which the router
// opens in it for a member of it; anyone else gets their own workspace's
// lookup); without it the label opens in the scanner's current workspace.
//
// A label link is written in capitals: a QR code holds `0-9 A-Z $%*+-./:` and
// space in 5.5 bits a character, anything else in 8, so the capital link is a
// size smaller (version 3, 29 modules, for `HTTPS://<host>/A/000-042`), and
// reads from further away on a 12 mm square. Scheme and host do not care
// about case; the router does not either. A printed label's older link,
// `/a/000-042?workspace=<id>`, still opens as it did.

export interface CodeTarget {
  id: string
  asset_label?: string | null
}

/** The link a Thing's QR code holds; `workspaceId` null for none. */
export function thingCodeUrl(
  thing: CodeTarget,
  workspaceId: string | number | null | undefined,
  origin: string = window.location.origin,
): string {
  const assetId = thing.asset_label ? parseAssetId(thing.asset_label) : null
  const where = workspaceId === null || workspaceId === undefined ? '' : String(workspaceId)
  if (assetId) {
    const path = `/A/${where ? `${encodeURIComponent(where)}/` : ''}${assetLabel(assetId)}`
    return `${origin}${path}`.toUpperCase()
  }
  const query = where ? `?workspace=${encodeURIComponent(where)}` : ''
  return `${origin}/things/${encodeURIComponent(thing.id)}${query}`
}

/**
 * A scanned code, and the app page it leads to: `asset`, a label number
 * (one of ours, a Homebox label's `/a/…` link from any host, or a number
 * alone); `thing`, one of our `/things/<id>` links; `search`, anything else,
 * looked for as text in the Things.
 */
export type ScannedCode =
  | { kind: 'asset'; assetId: number; workspace: string | null; to: string }
  | { kind: 'thing'; id: string; workspace: string | null; to: string }
  | { kind: 'search'; text: string; to: string }

// `/a/000-042`, or ours with its workspace, `/A/<workspace>/000-042`.
const PLAIN_WORDS = /^[\p{L}\p{N}]+(?:[\s._-]+[\p{L}\p{N}]+)*$/u
const ASSET_PATH = /^\/a\/(?:([^/]+)\/)?([^/]+)\/?$/i
const THING_PATH = /^\/things\/([0-9a-f-]{36})\/?$/i

export function readScannedCode(raw: string, origin: string = window.location.origin): ScannedCode {
  const text = raw.trim()
  const url = asUrl(text)
  if (url) {
    const ours = url.origin === origin
    const asset = ASSET_PATH.exec(url.pathname)
    const inPath = asset?.[1] ? decoded(asset[1]).toLowerCase() : null
    const workspace = ours ? (inPath ?? url.searchParams.get('workspace')) : null
    const where = workspace ? `?workspace=${encodeURIComponent(workspace)}` : ''
    const assetId = asset && (ours || !inPath) ? parseAssetId(decoded(asset[2]!)) : null
    if (assetId) {
      return { kind: 'asset', assetId, workspace, to: `/a/${assetLabel(assetId)}${where}` }
    }
    const thing = ours ? THING_PATH.exec(url.pathname) : null
    if (thing) return { kind: 'thing', id: thing[1]!, workspace, to: `/things/${thing[1]}${where}` }
  } else {
    const assetId = parseAssetId(text)
    if (assetId) return { kind: 'asset', assetId, workspace: null, to: `/a/${assetLabel(assetId)}` }
  }
  // A link or another code (`WIFI:S:…`) has signs the query language reads as its own.
  const q = PLAIN_WORDS.test(text) ? text : queryPhrase(text)
  return { kind: 'search', text, to: `/things?${new URLSearchParams({ q })}` }
}

// A bare `%` in another site's address is no escape: it is read as it stands.
function decoded(part: string): string {
  try {
    return decodeURIComponent(part)
  } catch {
    return part
  }
}

function asUrl(text: string): URL | null {
  if (!/^https?:\/\//i.test(text)) return null
  try {
    return new URL(text)
  } catch {
    return null
  }
}
