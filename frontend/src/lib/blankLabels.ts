import { workspaceStore } from '../api/client'
import { assetLabel, MAX_ASSET_ID, parseAssetId } from './assetIds'

// Blank labels: a code of its own and `____` for the name, written on by
// hand and stuck on a Thing that gets that code later. One is an entry of
// the Labels page's To print like a Thing's, its id `blank:<asset id>`, so
// it is remembered, said in the address and asked about with the rest. No
// Thing is made for it.

const PREFIX = 'blank:'
/** What a blank label's name prints as: a line to write on. */
export const BLANK_NAME = '____'

/** The asset id a blank label's entry stands for; null for a Thing's id. */
export function blankCode(id: string): number | null {
  return id.startsWith(PREFIX) ? parseAssetId(id.slice(PREFIX.length)) : null
}
export const isBlank = (id: string) => blankCode(id) !== null

/** The entry of a blank label for asset `code`, as the label pages and the To print rows read it. */
export function blankLabel(code: number) {
  return {
    id: `${PREFIX}${code}`,
    name: BLANK_NAME,
    asset_label: assetLabel(code),
    // No class fields to read for it: a template's field prints empty.
    applied_classes: [] as never[],
  }
}

/**
 * `count` codes from `start` up, in order, none of them `taken` (already in
 * the list) nor held by a Thing. A code below `freeFrom` (the workspace's
 * next free one: nothing is numbered at or past it) is asked about
 * (`isHeld`), a few at a time; fewer when the largest code is reached.
 */
export async function freeCodes(options: {
  start: number
  count: number
  taken: ReadonlySet<number>
  freeFrom: number
  isHeld: (code: number) => Promise<boolean>
}): Promise<number[]> {
  const { count, taken, freeFrom, isHeld } = options
  const found: number[] = []
  let code = Math.max(1, Math.floor(options.start))
  while (found.length < count) {
    const batch: number[] = []
    for (; batch.length < 6 && found.length + batch.length < count && code <= MAX_ASSET_ID; code++)
      if (!taken.has(code)) batch.push(code)
    if (!batch.length) break
    const held = await Promise.all(batch.map((one) => one < freeFrom && isHeld(one)))
    found.push(...batch.filter((_, at) => !held[at]))
  }
  return found
}

// Where the next blank labels start, past the highest printed last time,
// remembered on this device for each workspace.
const NEXT_KEY = 'thinginator.labels.blankNext.'
const nextKey = () => `${NEXT_KEY}${workspaceStore.activeWorkspaceId ?? ''}`

/** One past the highest blank label printed here last time; 0 for none. */
export function blankPrintedPast(): number {
  try {
    const kept = Number(localStorage.getItem(nextKey()))
    return Number.isSafeInteger(kept) && kept > 0 ? kept : 0
  } catch {
    return 0
  }
}

/** Remembers the blank labels just printed (their entries' ids among `ids`): the next start after the highest. */
export function blanksPrinted(ids: readonly string[]): void {
  const highest = Math.max(0, ...ids.map((id) => blankCode(id) ?? 0))
  if (!highest || highest + 1 <= blankPrintedPast()) return
  try {
    localStorage.setItem(nextKey(), String(highest + 1))
  } catch {
    // Kept for this visit only.
  }
}

/** The codes, said short: `000-041 – 000-043` for a run, each one where they skip. */
export function codesSaid(codes: readonly number[]): string {
  const runs: [number, number][] = []
  for (const code of codes) {
    const last = runs.at(-1)
    if (last && code === last[1] + 1) last[1] = code
    else runs.push([code, code])
  }
  return runs
    .map(([from, to]) =>
      from === to
        ? assetLabel(from)
        : to === from + 1
          ? `${assetLabel(from)}, ${assetLabel(to)}`
          : `${assetLabel(from)} – ${assetLabel(to)}`,
    )
    .join(', ')
}
