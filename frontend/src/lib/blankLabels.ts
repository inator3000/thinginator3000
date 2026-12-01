import { assetLabel, parseAssetId } from './assetIds'

// Blank labels: a code of its own and a line for the name (across the
// name's whole box, label.ts's writeInRule), written on by hand and stuck
// on a Thing that gets that code later. One is an entry of the Labels
// page's To print like a Thing's, its id `blank:<asset id>`, so
// it is remembered, said in the address and asked about with the rest. No
// Thing is made for it. Things are numbered as before, so after a print the
// next Things added take the printed codes in order and get their stickers;
// the print raises the workspace's Add blank code past them
// (`/things/asset-ids/blanks-printed`), so no device prints them again.

const PREFIX = 'blank:'
/** A blank label's name, where a template's text says more than the name (else a line is drawn). */
const BLANK_NAME = '____'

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
