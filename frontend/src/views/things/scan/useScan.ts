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
// result first; Open on it goes there. Recent results are kept on the device.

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

  // Look-ups, one per code, kept for the visit.
  const lookups = reactive(new Map<string, Lookup>())
  function lookup(value: string): Lookup {
    const known = lookups.get(value)
    if (known) return known
    const code = readScannedCode(value)
    const entry: Lookup = reactive({ state: 'loading', code })
    lookups.set(value, entry)
    if (code.kind === 'search') entry.state = 'text'
    else if (code.workspace && code.workspace !== String(workspaceStore.activeWorkspaceId ?? '')) {
      entry.state = 'elsewhere'
    } else void fill(entry, code)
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
      remember(entry)
    } catch (error) {
      entry.state = isNotFoundFailure(error) ? 'missing' : 'failed'
    }
  }

  // The last code read in Open (or typed): its Thing, until Scan another.
  const result = ref<Lookup | null>(null)
  function show(value: string) {
    const entry = lookup(value)
    if (entry.state === 'text') return go(entry.code)
    result.value = entry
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

  const recents = ref<Recent[]>(readRecents())
  function remember(entry: Lookup) {
    if (!entry.thing) return
    const one: Recent = {
      label: entry.thing.asset_label ?? '',
      name: entry.thing.name,
      where: placeOf(entry.thing),
      to: `/things/${entry.thing.id}`,
      at: Date.now(),
    }
    recents.value = [one, ...recents.value.filter((old) => old.to !== one.to)].slice(0, 5)
    write(RECENT_KEY, JSON.stringify(recents.value))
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
function readRecents(): Recent[] {
  try {
    const list = JSON.parse(read(RECENT_KEY) ?? '[]')
    return Array.isArray(list) ? list.slice(0, 5) : []
  } catch {
    return []
  }
}
