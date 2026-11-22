import { assetLabel, parseAssetId } from './assetIds'

// What a Thing's QR code says, and what a scanned code is.
//
// The code is a link into the app and nothing else: its label number's page
// (`/a/000-042`, the label page Homebox prints, already the app's route), or
// `/things/<id>` for a Thing without a number. The page opens only after
// sign-in, so the code tells whoever reads it nothing about the Thing. A
// label number is short (a small, coarse code that reads from further away
// and prints on a 12 mm square), stays with the Thing wherever it is moved,
// and is printed under the code too. Numbers count per workspace, so the
// link names its workspace (`?workspace=7`, which the router opens it in for
// a member of it; anyone else gets their own workspace's lookup).

export interface CodeTarget {
  id: string
  asset_label?: string | null
}

/** The link a Thing's QR code holds. */
export function thingCodeUrl(
  thing: CodeTarget,
  workspaceId: string | number | null | undefined,
  origin: string = window.location.origin,
): string {
  const assetId = thing.asset_label ? parseAssetId(thing.asset_label) : null
  const path = assetId ? `/a/${assetLabel(assetId)}` : `/things/${encodeURIComponent(thing.id)}`
  const where = workspaceId === null || workspaceId === undefined ? '' : String(workspaceId)
  return `${origin}${path}${where ? `?workspace=${encodeURIComponent(where)}` : ''}`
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

const ASSET_PATH = /^\/a\/([^/]+)\/?$/
const THING_PATH = /^\/things\/([0-9a-f-]{36})\/?$/i

export function readScannedCode(raw: string, origin: string = window.location.origin): ScannedCode {
  const text = raw.trim()
  const url = asUrl(text)
  if (url) {
    const ours = url.origin === origin
    const workspace = ours ? url.searchParams.get('workspace') : null
    const where = workspace ? `?workspace=${encodeURIComponent(workspace)}` : ''
    const asset = ASSET_PATH.exec(url.pathname)
    const assetId = asset ? parseAssetId(decodeURIComponent(asset[1]!)) : null
    if (assetId) {
      return { kind: 'asset', assetId, workspace, to: `/a/${assetLabel(assetId)}${where}` }
    }
    const thing = ours ? THING_PATH.exec(url.pathname) : null
    if (thing) return { kind: 'thing', id: thing[1]!, workspace, to: `/things/${thing[1]}${where}` }
  } else {
    const assetId = parseAssetId(text)
    if (assetId) return { kind: 'asset', assetId, workspace: null, to: `/a/${assetLabel(assetId)}` }
  }
  return { kind: 'search', text, to: `/things?${new URLSearchParams({ q: text })}` }
}

function asUrl(text: string): URL | null {
  if (!/^https?:\/\//i.test(text)) return null
  try {
    return new URL(text)
  } catch {
    return null
  }
}
