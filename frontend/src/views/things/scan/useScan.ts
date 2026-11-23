import { computed, reactive, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import type { CameraProblem, ScannedCode as SeenCode } from '@inator/ui-kit/codes'
import { isNotFoundFailure } from '@inator/ui-kit/api'
import { api, workspaceStore } from '../../../api/client'
import type { Thing, ThingListItem } from '../../../api/contracts'
import { assetLabel } from '../../../lib/assetIds'
import { readScannedCode, type ScannedCode } from '../../../lib/thingCodes'

// The Scan page's state: the mode (Open / What's inside), the camera's state
// as the page sees it, the look-ups behind the AR cards, the typed number,
// and the last result. A read code (or a typed number) shows its Thing as a
// result first; Open on it goes there. The Things shown so are the recent
// scans, newest first, kept on the device for each workspace (as the Things
// table's columns are): a Thing's id means nothing in another one.

export type Mode = 'open' | 'look'
export type CameraState = 'starting' | 'live' | CameraProblem

export interface Lookup {
  state: 'loading' | 'found' | 'missing' | 'elsewhere' | 'failed' | 'text'
  code: ScannedCode
  thing?: Thing
  inside?: ThingListItem[]
  insideTotal?: number
}

export interface Recent {
  label: string
  name: string
  where: string
  to: string
  at: number
}

const MODE_KEY = 'thinginator.scan.mode'
const RECENT_KEY = 'thinginator.scan.recent'

export function useScan() {
  const router = useRouter()

  const mode = ref<Mode>(read(MODE_KEY) === 'look' ? 'look' : 'open')
  function setMode(next: Mode) {
    mode.value = next
    write(MODE_KEY, next)
  }
  const tabs = [
    { value: 'open' as const, label: 'Open' },
    { value: 'look' as const, label: 'What’s inside' },
  ]

  const camera = ref<CameraState>('starting')
  function onProblem(problem: CameraProblem | null) {
    camera.value = problem ?? 'starting'
  }

  const leaving = ref(false)
  function go(code: ScannedCode) {
    leaving.value = true
    void router.push(code.to)
  }

  // Look-ups, one per code, kept for the visit; `settled` once answered.
  const lookups = reactive(new Map<string, Lookup>())
  const settled = new Map<string, Promise<void>>()
  function lookup(value: string): Lookup {
    const known = lookups.get(value)
    if (known) return known
    const code = readScannedCode(value)
    const entry: Lookup = reactive({ state: 'loading', code })
    lookups.set(value, entry)
    if (code.kind === 'search') entry.state = 'text'
    else if (code.workspace && code.workspace !== String(workspaceStore.activeWorkspaceId ?? '')) {
      entry.state = 'elsewhere'
    } else settled.set(value, fill(entry, code))
    return entry
  }
  async function fill(entry: Lookup, code: Exclude<ScannedCode, { kind: 'search' }>) {
    try {
      const thing =
        code.kind === 'asset'
          ? await api.thingByAsset(String(code.assetId))
          : await api.getThing(code.id)
      entry.thing = thing
      if (thing.children_count > 0) {
        const page = await api.listThings({ parent_id: thing.id, limit: 6 })
        entry.inside = page.items
        entry.insideTotal = page.total ?? page.items.length
      } else {
        entry.inside = []
        entry.insideTotal = 0
      }
      entry.state = 'found'
    } catch (error) {
      entry.state = isNotFoundFailure(error) ? 'missing' : 'failed'
    }
  }

  // The last code read in Open (or typed): its Thing, until Scan another.
  const result = ref<Lookup | null>(null)
  let lastShownAt = 0
  function show(value: string) {
    const entry = lookup(value)
    if (entry.state === 'text') return go(entry.code)
    result.value = entry
    // Stamped now: a slow look-up answering later keeps its place in the order.
    // Each showing is later than the one before, even within one millisecond.
    const at = (lastShownAt = Math.max(Date.now(), lastShownAt + 1))
    void (settled.get(value) ?? Promise.resolve()).then(() => remember(entry, at))
  }
  function clearResult() {
    result.value = null
  }
  function onCode(value: string) {
    if (camera.value !== 'live') camera.value = 'live'
    if (mode.value === 'open' && !leaving.value && result.value?.code !== lookup(value).code) {
      show(value)
    }
  }

  const typed = ref('')
  function submitTyped() {
    const text = typed.value.trim()
    if (text) show(text)
  }

  // The codes in view, each kept a moment after it was last seen, so a card
  // does not blink out when one look misses its code.
  const KEEP_MS = 900
  const inView = shallowRef<{ value: string; box: SeenCode['box']; seen: number }[]>([])
  function onCodes(codes: SeenCode[]) {
    if (camera.value !== 'live') camera.value = 'live'
    if (mode.value !== 'look') return
    const now = Date.now()
    const next = new Map(inView.value.map((one) => [one.value, one]))
    for (const code of codes) next.set(code.value, { value: code.value, box: code.box, seen: now })
    inView.value = [...next.values()].filter((one) => now - one.seen <= KEEP_MS)
  }
  const cards = computed(() =>
    mode.value === 'look' ? inView.value.map((one) => ({ ...one, lookup: lookup(one.value) })) : [],
  )

  // A workspace switch leaves the page (lib/workspaces.ts), so the one it
  // opens in is the one it stays in.
  const workspace = () => String(workspaceStore.activeWorkspaceId ?? '')
  const recents = ref<Recent[]>(readRecents(workspace()))
  function remember(entry: Lookup, at: number) {
    if (!entry.thing) return
    const where = workspace()
    const one: Recent = {
      label: entry.thing.asset_label ?? '',
      name: entry.thing.name,
      where: placeOf(entry.thing),
      to: `/things/${entry.thing.id}${where ? `?workspace=${encodeURIComponent(where)}` : ''}`,
      at,
    }
    // Newest first by when each was shown; a later showing of it wins.
    if (recents.value.some((old) => old.to === one.to && old.at > at)) return
    recents.value = [one, ...recents.value.filter((old) => old.to !== one.to)]
      .sort((a, b) => b.at - a.at)
      .slice(0, 5)
    write(recentKey(where), JSON.stringify(recents.value))
  }

  return {
    mode,
    setMode,
    tabs,
    camera,
    onProblem,
    leaving,
    go,
    result,
    clearResult,
    onCode,
    typed,
    submitTyped,
    onCodes,
    cards,
    recents,
  }
}

export function cardTitle(entry: Lookup) {
  if (entry.thing) return entry.thing.name
  if (entry.code.kind === 'asset') return assetLabel(entry.code.assetId)
  if (entry.code.kind === 'search') return entry.code.text
  return 'A thing'
}

export const moreInside = (entry: Lookup) => (entry.insideTotal ?? 0) - (entry.inside?.length ?? 0)

export const placeOf = (thing: Pick<Thing, 'path'>) =>
  (thing.path ?? []).map((step) => step.name).join(' › ')

export const cardStyle = (box: SeenCode['box']) => ({
  left: `${box.left + box.width / 2}px`,
  top: `${box.top + box.height + 10}px`,
})

/** One line for a result or an AR card that found no Thing. */
export function lookupLine(entry: Lookup): string {
  switch (entry.state) {
    case 'loading':
      return 'Looking it up…'
    case 'missing':
      return 'No thing has this label yet'
    case 'elsewhere':
      return 'In another workspace: tap to open it there'
    case 'failed':
      return 'Could not be looked up: tap to open'
    case 'text':
      return 'Not a label: tap to search for it'
    default:
      return ''
  }
}

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}
function write(key: string, value: string) {
  try {
    localStorage.setItem(key, value)
  } catch {
    // Kept for this visit only.
  }
}
const recentKey = (workspace: string) => `${RECENT_KEY}:${workspace}`
function readRecents(workspace: string): Recent[] {
  try {
    const list = JSON.parse(read(recentKey(workspace)) ?? '[]')
    return Array.isArray(list) ? list.slice(0, 5) : []
  } catch {
    return []
  }
}
