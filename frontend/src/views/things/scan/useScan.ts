import { computed, onBeforeUnmount, reactive, ref, shallowRef } from 'vue'
import { useRouter } from 'vue-router'
import type { CameraProblem, ScannedCode as SeenCode } from '@inator3000/ui-kit/codes'
import { isNotFoundFailure } from '@inator3000/ui-kit/api'
import { api, workspaceStore } from '../../../api/client'
import type { Thing, ThingListItem } from '../../../api/contracts'
import { assetLabel } from '../../../lib/assetIds'
import { useAuthStore } from '../../../stores/auth'
import { readScannedCode, type ScannedCode } from '../../../lib/thingCodes'
import { useScanFeedback } from './scanFeedback'
import { useScanSession } from './useScanSession'

// The Scan page's state: the mode (Open / What's inside / Scan several), the
// camera's state as the page sees it, the look-ups behind the AR cards, the
// typed number, the last result and the selection. In Open a read code (or a
// typed number) that finds its Thing opens it at once; one that finds none
// stays as a result that says why. Scan several gathers each Thing found into
// a selection, once, newest first, for the bar to act on; it is kept on the
// server for the account and workspace (useScanSession.ts), so another device
// sees it and adds to it. The Things found are the recent scans, newest first, kept on the
// device for each workspace (as the Things table's columns are): a Thing's id
// means nothing in another one.

export type Mode = 'open' | 'look' | 'several'
export type CameraState = 'starting' | 'live' | CameraProblem

export interface Lookup {
  state: 'loading' | 'found' | 'missing' | 'elsewhere' | 'failed' | 'text'
  code: ScannedCode
  /** `elsewhere`: a workspace this account is not in. */
  stranger?: boolean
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

/** `holding`: the bar is acting on the selection; it does not change meanwhile. */
export function useScan(holding: () => boolean = () => false) {
  const router = useRouter()

  const kept = read(MODE_KEY)
  const mode = ref<Mode>(kept === 'look' || kept === 'several' ? kept : 'open')
  function setMode(next: Mode) {
    mode.value = next
    result.value = null
    took.value = ''
    write(MODE_KEY, next)
  }
  const tabs = [
    { value: 'open' as const, label: 'Open' },
    { value: 'look' as const, label: 'What’s inside' },
    { value: 'several' as const, label: 'Scan several' },
  ]

  const camera = ref<CameraState>('starting')
  function onProblem(problem: CameraProblem | null) {
    camera.value = problem ?? 'starting'
  }

  const leaving = ref(false)
  // Left by another way (a link, Back): a look-up still out opens nothing.
  onBeforeUnmount(() => {
    leaving.value = true
  })
  function go(code: ScannedCode) {
    leaving.value = true
    void router.push(code.to)
  }
  function open(thing: Thing) {
    leaving.value = true
    void router.push(thingPage(thing))
  }

  // Look-ups, one per code, kept for the visit; `settled` once answered. One
  // that failed (no network) is asked again when its code is read again.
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
      const mine = useAuthStore().user?.workspaces
      entry.stranger = !!mine && !mine.some((one) => String(one.id) === code.workspace)
    } else settled.set(value, fill(entry, code))
    return entry
  }
  function forgetFailed(value: string) {
    if (lookups.get(value)?.state !== 'failed') return
    lookups.delete(value)
    settled.delete(value)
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

  // Stamped when read: a slow look-up answering later keeps its place in the
  // recent scans. Each is later than the one before, even within one millisecond.
  let lastShownAt = 0
  const stamp = () => (lastShownAt = Math.max(Date.now(), lastShownAt + 1))

  // The last code read in Open (or typed) while it is looked up, and one that
  // found no Thing, until Scan another. One that finds its Thing opens it,
  // unless a later code has taken its place meanwhile.
  const result = ref<Lookup | null>(null)
  function show(value: string) {
    forgetFailed(value)
    const entry = lookup(value)
    if (entry.state === 'text') return go(entry.code)
    result.value = entry
    const at = stamp()
    void (settled.get(value) ?? Promise.resolve()).then(() => {
      remember(entry, at)
      if (entry.thing && result.value === entry && !leaving.value && mode.value === 'open')
        open(entry.thing)
    })
  }
  function clearResult() {
    result.value = null
  }
  function onCode(value: string) {
    if (camera.value !== 'live') camera.value = 'live'
    if (mode.value === 'several') collect(value)
    else if (mode.value === 'open' && !leaving.value && result.value?.code !== lookup(value).code) {
      show(value)
    }
  }

  const typed = ref('')
  function submitTyped() {
    const text = typed.value.trim()
    if (!text) return
    if (mode.value === 'several') {
      collect(text)
      typed.value = ''
    } else show(text)
  }

  // Scan several: each Thing a code finds joins the selection once, newest
  // first; `took` says what came of the last code read, and a buzz, a beep
  // and its row lit a moment say it too (scanFeedback.ts).
  const session = useScanSession(() => mode.value === 'several', holding)
  const feedback = useScanFeedback()
  const selection = session.selection
  const took = ref('')
  let reading = 0
  function collect(value: string) {
    forgetFailed(value)
    const entry = lookup(value)
    const mine = ++reading
    const say = (text: string) => {
      if (mine === reading) took.value = text
    }
    if (entry.state === 'text') return say(`“${cardTitle(entry)}” is not a label`)
    if (entry.state === 'elsewhere') return say(`${cardTitle(entry)}: In another workspace`)
    if (entry.state === 'loading') say(`${cardTitle(entry)}: Looking it up…`)
    const at = stamp()
    void (settled.get(value) ?? Promise.resolve()).then(() => {
      const thing = entry.thing
      if (!thing) {
        return say(
          `${cardTitle(entry)}: ${entry.state === 'missing' ? lookupLine(entry) : 'Could not be looked up'}`,
        )
      }
      remember(entry, at)
      void session.add(thing.id).then((added) => {
        if (added === 'added' || added === 'already') feedback.heard(thing.id, added)
        say(
          typeof added === 'object'
            ? `“${thing.name}” is not added: the selection holds ${added.most} things at most`
            : {
                added: `Added “${thing.name}”`,
                already: `“${thing.name}” is in the selection already`,
                failed: `“${thing.name}” could not be added`,
              }[added],
        )
      })
    })
  }
  const drop = (id: string) => session.drop(id)
  function clearSelection() {
    session.clear()
    took.value = ''
  }
  // The Things a bar action is done to: those selected as it starts.
  let actingOn: string[] = []
  function acting() {
    actingOn = selection.value.map((one) => one.id)
  }
  /** A bar action ran: what failed stays selected, the rest leaves (on every
   * device), and what was scanned meanwhile stays. What the codes found is
   * looked up again from now on: it may have moved. */
  function acted(failed: string[]) {
    const kept = new Set(failed)
    session.done(actingOn.filter((id) => !kept.has(id)))
    actingOn = []
    lookups.clear()
    settled.clear()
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
    for (const code of codes) {
      // Come back into view: a label that could not be looked up is asked again.
      if (!next.has(code.value)) forgetFailed(code.value)
      next.set(code.value, { value: code.value, box: code.box, seen: now })
    }
    inView.value = [...next.values()].filter((one) => now - one.seen <= KEEP_MS)
  }
  const cards = computed(() =>
    mode.value === 'look' ? inView.value.map((one) => ({ ...one, lookup: lookup(one.value) })) : [],
  )

  // A workspace switch leaves the page (lib/workspaces.ts), so the one it
  // opens in is the one it stays in.
  const workspace = () => String(workspaceStore.activeWorkspaceId ?? '')
  const thingPage = (thing: Pick<Thing, 'id'>) => {
    const where = workspace()
    return `/things/${thing.id}${where ? `?workspace=${encodeURIComponent(where)}` : ''}`
  }
  const recents = ref<Recent[]>(readRecents(workspace()))
  function remember(entry: Lookup, at: number) {
    if (!entry.thing) return
    const where = workspace()
    const one: Recent = {
      label: entry.thing.asset_label ?? '',
      name: entry.thing.name,
      where: placeOf(entry.thing),
      to: thingPage(entry.thing),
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
    selection,
    took,
    lit: feedback.lit,
    drop,
    clearSelection,
    acting,
    acted,
  }
}

export function cardTitle(entry: Lookup) {
  if (entry.thing) return entry.thing.name
  if (entry.code.kind === 'asset') return assetLabel(entry.code.assetId)
  if (entry.code.kind === 'search') return entry.code.text
  return 'A thing'
}

export const moreInside = (entry: Lookup) => (entry.insideTotal ?? 0) - (entry.inside?.length ?? 0)

const placeOf = (thing: Pick<Thing, 'path'>) =>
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
      return entry.stranger
        ? 'In another workspace, one you are not in'
        : 'In another workspace: tap to open it there'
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
