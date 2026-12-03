/**
 * Asset ids as Homebox prints and reads them (the backend's `app/contracts/asset_ids.py`):
 * `1` is `000-001`, a longer number keeps its digits (`1234567` is `123-4567`), and
 * `000-001`, `000001` and `1` all name asset 1.
 */

/** The highest asset id the backend takes. */
export const MAX_ASSET_ID = 2_147_483_647
const DIGITS = /^\+?[0-9]+$/

export function assetLabel(assetId: number | null | undefined): string {
  if (assetId === null || assetId === undefined || assetId <= 0) return ''
  const digits = String(assetId).padStart(6, '0')
  return `${digits.slice(0, 3)}-${digits.slice(3)}`
}

/** The asset `text` names, or `null` when it names none. */
export function parseAssetId(text: string): number | null {
  const cleaned = text.trim().replaceAll('"', '').replaceAll('-', '')
  if (!DIGITS.test(cleaned)) return null
  const value = Number(cleaned)
  return value >= 1 && value <= MAX_ASSET_ID ? value : null
}
