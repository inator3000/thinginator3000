<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  nextTick,
  onBeforeUnmount,
  ref,
  shallowRef,
  useTemplateRef,
  watch,
  watchEffect,
} from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardRows,
  EmptyState,
  Field,
  firstQueryValue,
  FormStack,
  Icon,
  icons,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  NumberInput,
  PageHeader,
  PageShell,
  type PageTab,
  PageTabs,
  Row,
  SegmentedPicker,
  Select,
  TextInput,
  useDiscardGuard,
  useReorder,
  useToast,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import CustomLabelDialog from '../../components/CustomLabelDialog.vue'
import IncludeWorkspaceField from '../../components/IncludeWorkspaceField.vue'
import LabelPages from '../../components/LabelPages.vue'
import LabelsPicker from '../../components/LabelsPicker.vue'
import ThingPath from '../../components/ThingPath.vue'
import ThingThumb from '../../components/ThingThumb.vue'
import type { ThingCover, ThingListItem, ThingSearch } from '../../api/contracts'
import { exceptOf, MAX_LABELS, searchOf, withAdded } from '../../lib/labelPicks'
import { assetLabel, MAX_ASSET_ID, parseAssetId } from '../../lib/assetIds'
import { blankCode, blankLabel, codesSaid, isBlank } from '../../lib/blankLabels'
import {
  customEntry,
  type CustomLabel,
  customLabel,
  forgetCustoms,
  idsWithinMost,
  isCustom,
  isCustomKey,
  keepCustom,
  labelTotal,
  newCustomId,
  withinMost,
} from '../../lib/customLabels'
import {
  isQueueKey,
  mergedQueue,
  rememberedQueue,
  rememberQueue,
  sameOrder,
  sameThings,
  thingsNamed,
} from '../../lib/labelQueue'
import {
  fieldValuesOf,
  type LabelThing,
  readFieldValues,
  slotsOnLabels,
  type UnfinishedPrint,
} from '../../lib/niimbot/content'
import { useCodeWorkspace } from '../../lib/codeWorkspace'
import {
  CUT_DEFAULT,
  CUT_FORMAT,
  CUT_LIMITS,
  cutFormat,
  DEFAULT_FORMAT,
  LABEL_FORMATS,
  labelArea,
  labelFormat,
  pageSize,
} from '../../lib/labels'
import { bluetoothSupported, connectedPrinter, drawingPrinter } from '../../lib/niimbot/session'
import {
  rememberTemplate,
  sheetKey,
  sheetTemplateChoices,
  sheetTemplateSize,
  sheetTemplateSpec,
  startingSheetTemplate,
  useLabelTemplates,
} from '../../lib/niimbot/templateStore'
import { namedFields, repeatOf } from '../../lib/niimbot/templates'
import { thingCodeUrl } from '../../lib/thingCodes'
import { useSettingsStore } from '../../stores/settings'

// Print on Niimbot's settings and its printer, and the printer's library
// under them, load when Niimbot is first chosen.
const NiimbotPrintPanel = defineAsyncComponent(
  () => import('../../components/NiimbotPrintPanel.vue'),
)
const NiimbotPrinter = defineAsyncComponent(() => import('../../components/NiimbotPrinter.vue'))
// The templates' editor (and the YAML reader under it) loads with its tab.
const LabelTemplatesPanel = defineAsyncComponent(
  () => import('../../components/LabelTemplatesPanel.vue'),
)

// The Labels page (`/labels`, the sidebar's Labels), in two tabs (`tab`):
//
// - Print, a print workspace: on the left what to print, as the address
//   names it (`ids`, `within`, `q`, `search`: lib/labelPicks), with a search
//   to add Things and places (a place with everything in it) on top and
//   each one's row (its cover photo, else its icon) with Remove, and Add
//   blank for labels with a free code and no Thing (lib/blankLabels), Add
//   custom for a text of one's own (lib/customLabels); rows are dragged into
//   order; every change is written back as `ids`. Beside it, sticky on a wide screen, one
//   "Print on" card: where the labels go (`out`, the last choice kept on the
//   device) and everything about it, then a preview and the one Print with
//   the count. Niimbot: the printer this tab is connected to over Bluetooth
//   (Connect, Disconnect, battery, roll, its Test label), this device's
//   print settings and the template; the labels go as one batch with its
//   progress, Cancel and what did not print. Sheets & PDF: the label stock
//   chosen in `format`, laid out as they print, Print printing them alone,
//   each sheet or roll label a page of its own size (or to a PDF), each
//   label drawn with the template chosen (any of them: the stock's own
//   choice kept on the device). What a label shows, its place too, is its
//   template's. The codes name the workspace or not (Include workspace).
// - Templates: the built-in label templates and the workspace's own, their
//   YAML editor, and each label size's default.
//
// An old link's `tab=printer` opens Print, where the printer now is.
const route = useRoute()
const router = useRouter()

type Tab = 'print' | 'templates'
const TABS: PageTab<Tab>[] = [
  { id: 'print', label: 'Print' },
  { id: 'templates', label: 'Templates' },
]
const templatesPanel = useTemplateRef<{ dirty: boolean }>('templatesPanel')
const tabOf = (query: typeof route.query): Tab => {
  const asked = firstQueryValue(query.tab)
  return TABS.some((one) => one.id === asked) ? (asked as Tab) : 'print'
}
const tab = computed<Tab>(() => tabOf(route.query))
// A template's changes not saved: another tab (by the tabs, the menu's
// Labels, the browser's Back), another page, a reload ask first.
const templateGuard = useDiscardGuard({
  dirty: () => tab.value === 'templates' && !!templatesPanel.value?.dirty,
  route: true,
})
// Printing on the Niimbot: another tab, the menu's Labels, Back, another page
// or a reload ask first (the print stops with the Print tab, and with it what
// it would say did not print).
const niimbotBusy = ref(false)
// What the last Niimbot print did not print, kept here while another tab is
// open (the panel goes with the Print tab).
const niimbotUnfinished = shallowRef<UnfinishedPrint | null>(null)
const printGuard = useDiscardGuard({
  dirty: niimbotBusy,
  route: true,
  prompt: {
    title: 'Stop printing?',
    content: 'The labels not printed yet will not print.',
    confirmLabel: 'Stop printing',
    cancelLabel: 'Keep printing',
  },
})
onBeforeRouteUpdate((to) => {
  if (niimbotBusy.value) return printGuard.confirmDiscard()
  if (tab.value === 'templates' && tabOf(to.query) !== 'templates')
    return templateGuard.confirmDiscard()
  return true
})
function openTab(next: Tab) {
  if (next === tab.value) return
  void router.replace({ query: { ...route.query, tab: next === 'print' ? undefined : next } })
}
const canEdit = useSettingsStore().canEdit()

const FORMAT_KEY = 'thinginator.labels.format'
const remembered = (() => {
  try {
    return localStorage.getItem(FORMAT_KEY)
  } catch {
    return null
  }
})()
const formatId = computed({
  get: () => labelFormat(firstQueryValue(route.query.format) ?? remembered ?? DEFAULT_FORMAT).id,
  set: (id: string) => {
    try {
      localStorage.setItem(FORMAT_KEY, id)
    } catch {
      // Kept for this visit only.
    }
    void router.replace({ query: { ...route.query, format: id } })
  },
})
const formatOptions = LABEL_FORMATS.map((one) => ({ value: one.id, label: one.name }))

// The template a sheet's labels are drawn with: the one last picked for the
// label stock in the workspace (templateStore's startingSheetTemplate), kept
// by the server for everyone in it, a viewer's pick for this visit only. What
// this device kept before the server did is read, never written again.
const SHEET_TEMPLATES_KEY = 'thinginator.labels.sheetTemplates'
const templates = useLabelTemplates()
const sheetTemplatesOnDevice: Record<string, string> = (() => {
  try {
    const kept: unknown = JSON.parse(localStorage.getItem(SHEET_TEMPLATES_KEY) ?? '{}')
    return kept && typeof kept === 'object' && !Array.isArray(kept)
      ? (kept as Record<string, string>)
      : {}
  } catch {
    return {}
  }
})()
const sheetTemplateRef = computed({
  get: () =>
    startingSheetTemplate(
      formatId.value,
      sheetTemplatesOnDevice,
      templates.defaults,
      templates.items,
    ),
  set: (ref: string) => {
    rememberTemplate(sheetKey(formatId.value), ref, {
      save: canEdit,
      failed: (error) =>
        toast.error(requestFailureMessage(error, 'The template could not be kept for next time')),
    })
    // Hand-cut labels take a workspace template's own size once it is picked.
    const own = formatId.value === CUT_FORMAT ? sheetTemplateSize(ref, templates.items) : null
    if (own) keepCutSize(withinCut(own))
  },
})

// The size of a hand-cut sheet's labels, kept on the device: the one last
// typed in (or taken from a template picked), else the chosen template's
// own, else 50 × 25 mm.
const CUT_SIZE_KEY = 'thinginator.labels.cutSize'
type CutSize = { width: number; height: number }
const cutSize = ref<CutSize | null>(
  (() => {
    try {
      const kept: unknown = JSON.parse(localStorage.getItem(CUT_SIZE_KEY) ?? 'null')
      const { width, height } = (kept ?? {}) as Partial<CutSize>
      return typeof width === 'number' && typeof height === 'number' ? { width, height } : null
    } catch {
      return null
    }
  })(),
)
const cutNow = computed<CutSize>(() => {
  if (cutSize.value) return cutSize.value
  const own = sheetTemplateSize(sheetTemplateRef.value, templates.items)
  return own ? withinCut(own) : CUT_DEFAULT
})
/** A template's size as a hand-cut label's, inside the limits. */
function withinCut(size: { along: number; across: number }): CutSize {
  const { width, height } = cutFormat(size.along, size.across)
  return { width, height }
}
function keepCutSize(next: CutSize) {
  // As typed (the field settles it inside its limits once left); laid out within them.
  cutSize.value = { width: next.width, height: next.height }
  try {
    localStorage.setItem(CUT_SIZE_KEY, JSON.stringify(cutSize.value))
  } catch {
    // Kept for this visit only.
  }
}
const cutSide = (side: keyof CutSize) =>
  computed({
    get: () => cutNow.value[side],
    set: (value: number | null) => {
      if (value !== null) keepCutSize({ ...cutNow.value, [side]: value })
    },
  })
const cutWidth = cutSide('width')
const cutHeight = cutSide('height')
const format = computed(() =>
  formatId.value === CUT_FORMAT
    ? cutFormat(cutNow.value.width, cutNow.value.height)
    : labelFormat(formatId.value),
)
const sheetTemplateOptions = computed(() =>
  sheetTemplateChoices(templates.items).map((one) => ({ value: one.ref, label: one.name })),
)
const sheetTemplate = computed(() =>
  sheetTemplateSpec(sheetTemplateRef.value, labelArea(format.value), templates.items),
)

/** A Thing to print, as loaded: what a sheet label and a Niimbot label need, how many Things it holds, its cover. */
type Picked = LabelThing & {
  children_count?: number
  path?: ThingListItem['path']
  cover?: ThingCover | null
}
const items = ref<Picked[]>([])
// Another set of labels (changed with Sheets & PDF shown too): what the last
// Niimbot print did not print is no longer said.
watch(items, () => {
  niimbotUnfinished.value = null
})
const state = ref<'loading' | 'ready' | 'failed'>('loading')
const failure = ref('')
/** A search, or a place added, held more than {@link MAX_LABELS}: only the first are here. */
const truncated = ref<'' | 'search' | 'place' | 'added'>('')
const toast = useToast()
const { include, codeWorkspace } = useCodeWorkspace()
const urlOf = (item: LabelThing) => thingCodeUrl(item, codeWorkspace.value)

const within = computed(() => firstQueryValue(route.query.within) ?? '')
// Strings, not lists: the stock and path controls rewrite the query, and
// only a different set of Things should load the labels again.
const idList = computed(() => firstQueryValue(route.query.ids) ?? '')
const searchText = computed(() => {
  const search = searchOf(route.query)
  return search ? JSON.stringify([search, [...exceptOf(route.query)]]) : ''
})

/** Everything anywhere in `place`, a page at a time, the place first; at most `limit`, `more` when it held more. */
async function placeAndInside(place: string, limit = Number.POSITIVE_INFINITY) {
  const found: Picked[] = [await api.getThing(place)]
  let cursor: string | null = null
  do {
    const page = await api.listThings({ within: place, limit: 200, cursor })
    found.push(...page.items)
    cursor = page.has_more ? (page.next_cursor ?? null) : null
  } while (cursor && found.length <= limit)
  return { found: found.slice(0, limit), more: found.length > limit || !!cursor }
}
/** What `search` finds, less `except`, at most {@link MAX_LABELS}. */
async function found(search: ThingSearch, except: ReadonlySet<string>) {
  const kept: Picked[] = []
  let cursor: string | null = null
  do {
    const page = await api.listThings({ ...search, limit: 200, cursor })
    kept.push(...page.items.filter((one) => !except.has(one.id)))
    cursor = page.has_more ? (page.next_cursor ?? null) : null
  } while (cursor && kept.length <= MAX_LABELS)
  truncated.value = kept.length > MAX_LABELS || !!cursor ? 'search' : ''
  return kept.slice(0, MAX_LABELS)
}

let loads = 0
/** What the address says of the list as loaded or changed here (null before that): it loads nothing again. */
let ownIds: string | null = null
/**
 * The list as the address says it: its ids, or none of them once they would
 * make a longer line than a proxy takes on a reload (nginx refuses one past
 * 8 KB); the list remembered on this device is shown then.
 */
function saidIds(ids: readonly string[]): string {
  const said = ids.join(',')
  return said.length <= 7000 ? said : ''
}
function sayIds(ids: readonly string[]) {
  ownIds = saidIds(ids)
  void router.replace({
    query: {
      ...route.query,
      ids: ownIds || undefined,
      within: undefined,
      q: undefined,
      search: undefined,
      except: undefined,
    },
  })
}
// A set arriving (Print labels on the Things page, a link) while another one
// is remembered: add it, replace it, or keep the one remembered.
const arriving = shallowRef<{
  kept: Picked[]
  incoming: Picked[]
  cut: typeof truncated.value
} | null>(null)
/** The Things arriving the list does not hold yet, and how many of them fit under {@link MAX_LABELS}: none, and Add would do nothing. */
const arrivingNew = computed(() => {
  const kept = new Set(arriving.value?.kept.map((one) => one.id))
  const fresh = labelTotal(arriving.value?.incoming.filter((one) => !kept.has(one.id)) ?? [])
  const room = MAX_LABELS - labelTotal(arriving.value?.kept ?? [])
  return { fresh, fit: Math.max(0, Math.min(fresh, room)) }
})
// A blank label's entry stands for itself, a custom one's text is on this
// device (one it does not know, from another's link, is left out): nothing to read.
const named = (ids: readonly string[]) =>
  thingsNamed<Picked>(ids, async (id) => {
    if (isCustom(id)) {
      const custom = customLabel(id)
      return custom && customEntry(id, custom)
    }
    const code = blankCode(id)
    return code === null ? api.getThing(id) : blankLabel(code)
  })
// The ids remembered as this tab last read or wrote them; another tab's change
// waiting for the Niimbot print to end (see followRemembered).
let synced: string[] = []
let followLater = false
/** Loading (or failed to, Try again standing), asking what to do with a set arriving, or printing: another tab's change waits. */
const holding = () => niimbotBusy.value || !!arriving.value || state.value !== 'ready'
async function load() {
  const mine = ++loads
  arriving.value = null
  // The page's own change, written back as `ids`: nothing to load.
  if (idList.value === ownIds && !within.value && !searchText.value) {
    state.value = 'ready'
    return
  }
  state.value = 'loading'
  truncated.value = ''
  try {
    const kept = rememberedQueue()
    synced = kept
    let loaded: Picked[] = []
    const search = searchOf(route.query)
    if (within.value) {
      const inside = await placeAndInside(within.value, MAX_LABELS)
      if (mine !== loads) return
      loaded = inside.found
      truncated.value = inside.more ? 'place' : ''
    } else if (search) loaded = await found(search, exceptOf(route.query))
    else if (idList.value) loaded = await named(idList.value.split(',').filter((id) => id.trim()))
    else {
      // Opened bare: the list remembered, less what was deleted since, said as `ids`.
      const restored = await named(kept)
      if (mine !== loads) return
      state.value = 'ready'
      setPicked(withinMost(restored))
      return
    }
    if (mine !== loads) return
    const ids = loaded.map((one) => one.id)
    if (kept.length && !sameThings(kept, ids)) {
      // What was remembered as it is now: a different list asks first.
      const keptNow = await named(kept)
      if (mine !== loads) return
      if (
        keptNow.length &&
        !sameThings(
          keptNow.map((one) => one.id),
          ids,
        )
      ) {
        state.value = 'ready'
        // Nothing arrived (deleted since, a search finding none): the list stays.
        if (!loaded.length) return setPicked(keptNow)
        items.value = keptNow
        arriving.value = { kept: keptNow, incoming: loaded, cut: truncated.value }
        truncated.value = ''
        return
      }
    }
    items.value = loaded
    state.value = 'ready'
    remember(ids)
    // Named one by one and too many for a reload: the list remembered says them.
    if (idList.value && !saidIds(ids)) sayIds(ids)
    else ownIds = saidIds(ids)
  } catch (error) {
    if (mine !== loads) return
    failure.value = requestFailureMessage(error, 'The labels could not be loaded')
    state.value = 'failed'
  }
}
watch([within, idList, searchText], () => void load(), { immediate: true })

// Another tab changing the list remembered (its Print labels, then Add):
// this tab's own writes keep what it changed (`mergedQueue` from the ids it
// last read or wrote, `synced`), and the page then shows that list. Not while
// it loads or asks what to do with a set arriving (the write that ends them
// keeps the change and shows it), nor while it prints on the Niimbot (once
// the print is over).
/** Remembers `ids`, with what another tab changed since; the page follows when that differs. */
function remember(ids: readonly string[]) {
  const now = rememberedQueue()
  const merged = sameOrder(now, synced) ? [...ids] : mergedQueue(synced, now, ids)
  const kept = idsWithinMost(merged)
  rememberQueue(kept)
  // The texts of the custom labels this tab took off the list (another tab forgets its own).
  const stay = new Set(kept)
  forgetCustoms([...synced, ...ids].filter((id) => !stay.has(id)))
  synced = kept
  // Together more than the most: the last added (here, then there) left out, and said.
  if (merged.length > kept.length) truncated.value = 'added'
  if (!sameOrder(kept, ids)) void followRemembered()
}
async function followRemembered() {
  if (holding()) {
    followLater = true
    return
  }
  followLater = false
  const ids = idsWithinMost(rememberedQueue())
  // A custom label's text may be what the other tab changed: read again.
  const have = new Map(
    items.value.flatMap((one) =>
      isCustom(one.id) && customLabel(one.id) ? [] : [[one.id, one] as const],
    ),
  )
  try {
    for (const one of await named(ids.filter((id) => !have.has(id)))) have.set(one.id, one)
  } catch {
    // Shown as this tab has it; its next change still keeps the other tab's.
    return
  }
  // Changed again meanwhile: by another tab, whose event follows it; by this
  // one, whose write keeps the other tab's change and follows when it adds one.
  if (!sameOrder(idsWithinMost(rememberedQueue()), ids)) return
  if (holding()) {
    followLater = true
    return
  }
  synced = ids
  const cut = truncated.value
  setPicked(ids.flatMap((id) => have.get(id) ?? []))
  truncated.value ||= cut
}
const onStorage = (event: StorageEvent) => {
  if (isQueueKey(event.key) || isCustomKey(event.key)) void followRemembered()
}
window.addEventListener('storage', onStorage)
onBeforeUnmount(() => window.removeEventListener('storage', onStorage))
watch(niimbotBusy, (busy) => {
  if (!busy && followLater) void followRemembered()
})

// Changes made here: the list kept, and the address saying it as `ids`.
const pickedIds = computed(() => new Set(items.value.map((one) => one.id)))
function setPicked(next: Picked[]) {
  const ids = next.map((one) => one.id)
  items.value = next
  truncated.value = ''
  remember(ids)
  sayIds(ids)
}
function add(thing: Picked) {
  setPicked(withAdded(items.value, [thing]))
}
const adding = ref(false)
async function addWithin(place: Picked) {
  adding.value = true
  try {
    const inside = await placeAndInside(place.id, MAX_LABELS)
    const next = withAdded(items.value, inside.found)
    setPicked(withinMost(next))
    if (inside.more || labelTotal(next) > MAX_LABELS) truncated.value = 'place'
  } catch (error) {
    toast.error(
      `Could not add what is in ${place.name}: ${requestFailureMessage(error, 'it did not load')}`,
    )
  } finally {
    adding.value = false
  }
}
function remove(id: string) {
  setPicked(items.value.filter((one) => one.id !== id))
}
function clearPicked() {
  setPicked([])
}
const countOf = (count: number, one = 'label') => `${count} ${one}${count === 1 ? '' : 's'}`

// Add blank labels (owners and editors, who number Things): `count` codes
// from `start` that no Thing and nothing in the list has, shown before they
// are added to To print. `start` is the workspace's Add blank code by default:
// past every Thing's and past every blank printed, on any device, so no
// sticker already on paper is printed again. Things are numbered as before:
// print blank labels, then add Things, and each takes the next printed code.
// `next`: that default, to say when a first code typed below it may repeat a printed one.
const blanks = ref<{ count: number | null; start: string; next: number } | null>(null)
const blankRoom = computed(() => MAX_LABELS - labelTotal(items.value))
/** The most the dialog adds: the room left in To print, and no more than the codes from the first one on. */
const blankMax = computed(() => {
  const start = blanks.value ? parseAssetId(blanks.value.start) : null
  const codesLeft = start === null ? Number.POSITIVE_INFINITY : MAX_ASSET_ID - start + 1
  return Math.max(0, Math.min(blankRoom.value, codesLeft))
})
// "How many" as asked: nothing yet (or 0), more than fits, or a count the
// codes are found for. A count past the most is said in the field and
// stays as typed: never quietly brought down to what fits.
const blankCount = computed<'empty' | 'over' | 'ok'>(() => {
  const count = blanks.value?.count ?? null
  if (blankMax.value < 1) return 'over'
  if (count === null || count < 1) return 'empty'
  return count > blankMax.value ? 'over' : 'ok'
})
const blankCountError = computed(() => {
  if (blankCount.value !== 'over') return ''
  const most = blankMax.value
  if (blankRoom.value < 1) return `The list is full: it holds ${MAX_LABELS} labels.`
  if (most < blankRoom.value)
    return `At most ${most}: no code comes after ${assetLabel(MAX_ASSET_ID)}.`
  return items.value.length
    ? `At most ${most}: the list holds ${MAX_LABELS} labels and has ${labelTotal(items.value)}.`
    : `At most ${most}: the list holds ${MAX_LABELS} labels.`
})
const blankCodes = ref<number[] | null>(null)
const blankFailure = ref('')
const openingBlanks = ref(false)
async function openBlanks() {
  // The button is not disabled meanwhile: it would let go of the focus, and
  // the dialog could not give it back.
  if (openingBlanks.value) return
  openingBlanks.value = true
  try {
    const next = await api.blankNextAssetId()
    if (next.asset_id === null) {
      toast.error('Every code is taken: there is none left for a blank label.')
      return
    }
    blanks.value = {
      count: Math.min(1, blankRoom.value),
      start: assetLabel(next.asset_id),
      next: next.asset_id,
    }
  } catch (error) {
    toast.error(
      `Could not find the next blank code: ${requestFailureMessage(error, 'it did not load')}`,
    )
  } finally {
    openingBlanks.value = false
  }
}
// The codes for what the dialog says, a request at a time: a newer one stops the last.
let blankCheck: AbortController | undefined
let blankTimer: ReturnType<typeof setTimeout> | undefined
watch(
  () => [blanks.value?.count, blanks.value?.start, items.value] as const,
  () => {
    const asked = blanks.value
    blankCheck?.abort()
    blankCheck = undefined
    clearTimeout(blankTimer)
    blankCodes.value = null
    blankFailure.value = ''
    if (!asked) return
    const start = parseAssetId(asked.start)
    if (start === null) {
      blankFailure.value = 'Type a code, like 000-042.'
      return
    }
    // "How many" says what is wrong with it itself.
    if (blankCount.value !== 'ok' || asked.count === null) return
    const count = asked.count
    // The list's own codes from `start` on are asked for too, then left out.
    const taken = new Set(
      items.value.flatMap((one) => {
        const code = one.asset_label ? parseAssetId(one.asset_label) : null
        return code !== null && code >= start ? [code] : []
      }),
    )
    const check = new AbortController()
    blankCheck = check
    blankTimer = setTimeout(async () => {
      try {
        const free = await api.freeAssetIds(start, Math.min(1000, count + taken.size), {
          signal: check.signal,
        })
        if (check.signal.aborted) return
        const codes = free.items
          .map((one) => one.asset_id)
          .filter((code) => !taken.has(code))
          .slice(0, count)
        blankCodes.value = codes
        if (!codes.length) blankFailure.value = 'No free code from there.'
        else if (codes.length < count)
          blankFailure.value = `Only ${countOf(codes.length, 'free code')} from there.`
      } catch (error) {
        if (check.signal.aborted) return
        blankFailure.value = `Could not find the free codes: ${requestFailureMessage(error, 'they did not load')}`
      }
    }, 250)
  },
)
onBeforeUnmount(() => {
  blankCheck?.abort()
  clearTimeout(blankTimer)
})
/** A first code below the default: those codes may be on blank labels printed already. */
const blanksBelow = computed(() => {
  const asked = blanks.value
  const start = asked ? parseAssetId(asked.start) : null
  return !!asked && start !== null && start < asked.next
})
/** A first code past the default: once printed, Add blank skips the codes between for good. */
const blanksPast = computed(() => {
  const asked = blanks.value
  const start = asked ? parseAssetId(asked.start) : null
  return !!asked && start !== null && start > asked.next
})
// Added to To print only: nothing is kept on the server until they are printed.
/** The codes found are the count asked for: Add adds them. */
const blanksReady = computed(
  () =>
    blankCount.value === 'ok' &&
    !blankFailure.value &&
    !!blankCodes.value?.length &&
    blankCodes.value.length === blanks.value?.count,
)
function addBlanks() {
  const codes = blankCodes.value
  if (!blanks.value || !codes?.length || !blanksReady.value) return
  blanks.value = null
  setPicked(withinMost(withAdded<Picked>(items.value, codes.map(blankLabel))))
}
/** The highest blank label's code among `ids`; 0 for none. */
const highestBlank = (ids: readonly string[]) => Math.max(0, ...ids.map((id) => blankCode(id) ?? 0))
// A print put these on paper: the next Add blank, on any device, starts past
// the highest blank among them. Viewers number nothing.
function blanksPrinted(ids: readonly string[]) {
  return savePrinted(highestBlank(ids))
}
async function savePrinted(highest: number) {
  if (!highest || !canEdit) return
  try {
    await api.blanksPrinted(highest)
  } catch (error) {
    toast.error(
      `Printed, but the next blank code was not saved: ${requestFailureMessage(error, 'the server did not answer')}`,
    )
  }
}
// The answer to a set arriving over a remembered one: Escape and the × keep it.
function answerArriving(answer: 'add' | 'replace' | 'keep') {
  const asked = arriving.value
  if (!asked) return
  arriving.value = null
  if (answer === 'keep') setPicked(asked.kept)
  else if (answer === 'replace') {
    setPicked(asked.incoming)
    truncated.value ||= asked.cut
  } else {
    const both = withAdded(asked.kept, asked.incoming)
    setPicked(withinMost(both))
    truncated.value = labelTotal(both) > MAX_LABELS ? 'added' : truncated.value || asked.cut
  }
}
// Custom labels: one's own text, added or changed in a dialog. Anyone's, a
// viewer's too: nothing goes to the server.
const customOpen = shallowRef<{ id: string | null; label: CustomLabel | null } | null>(null)
/** The copies the dialog's label may have: the room left, and its own. */
const customRoom = computed(
  () =>
    blankRoom.value +
    (items.value.find((one) => one.id === customOpen.value?.id)?.custom?.copies ?? 0),
)
function editCustom(one: Picked) {
  if (one.custom && !niimbotBusy.value) customOpen.value = { id: one.id, label: one.custom }
}
function saveCustom(label: CustomLabel) {
  const id = customOpen.value?.id ?? newCustomId()
  customOpen.value = null
  keepCustom(id, label)
  const entry: Picked = customEntry(id, label)
  // Taken off the list by another tab meanwhile: added again.
  const there = items.value.some((one) => one.id === id)
  setPicked(
    there ? items.value.map((one) => (one.id === id ? entry : one)) : [...items.value, entry],
  )
}

// Rows dragged into another order (a finger's after a long press), or moved
// with Alt+↑ and Alt+↓ on anything in the row: they print in that order.
const rows = useTemplateRef<{ $el: HTMLElement }>('rows')
const order = useReorder({
  container: () => rows.value?.$el,
  enabled: () => !niimbotBusy.value && items.value.length > 1,
  label: (index) => items.value[index]?.name ?? 'Label',
  onMove: (from, to) => {
    const next = [...items.value]
    next.splice(to, 0, ...next.splice(from, 1))
    setPicked(next)
  },
})
function onRowKey(event: KeyboardEvent, index: number) {
  const by = event.key === 'ArrowUp' ? -1 : event.key === 'ArrowDown' ? 1 : 0
  if (!by || !event.altKey || event.ctrlKey || event.metaKey || event.shiftKey) return
  event.preventDefault()
  const to = index + by
  if (niimbotBusy.value || to < 0 || to >= listed.value.length) return
  const target = event.target as HTMLElement
  order.move(index, to)
  // A row moved in the page loses focus: what had it takes it back.
  void nextTick(() => target.focus())
}
/** A row's name where Remove says it. */
const rowName = (one: Picked) =>
  isBlank(one.id)
    ? `blank label ${one.asset_label}`
    : one.custom
      ? `custom label ${one.name}`
      : one.name
// A long list shows its first ones until Show all.
const LIST_SHORT = 12
const listAll = ref(false)
const listed = computed(() => (listAll.value ? items.value : items.value.slice(0, LIST_SHORT)))

// Where the labels go: the Niimbot, or sheets and PDF; the last choice kept on the device.
type Output = 'niimbot' | 'sheets'
const niimbotSupported = bluetoothSupported()
const OUTPUT_KEY = 'thinginator.labels.output'
const keptOutput = (() => {
  try {
    return localStorage.getItem(OUTPUT_KEY)
  } catch {
    return null
  }
})()
const output = computed<Output>({
  get: () => {
    const asked = firstQueryValue(route.query.out) ?? keptOutput
    if (asked === 'niimbot' || asked === 'sheets') return asked
    return niimbotSupported ? 'niimbot' : 'sheets'
  },
  set: (next: Output) => {
    try {
      localStorage.setItem(OUTPUT_KEY, next)
    } catch {
      // Kept for this visit only.
    }
    void router.replace({ query: { ...route.query, out: next } })
  },
})

// The class fields of the Things whose rows came without them, read once a
// sheet's template names fields.
const sheetFields = shallowRef<ReadonlyMap<string, Record<string, string>>>(new Map())
watch(
  () => [items.value, sheetTemplate.value, output.value] as const,
  async ([things, template, out]) => {
    if (out !== 'sheets' || !namedFields(template).length) return
    const missing = things.filter((one) => !sheetFields.value.has(one.id) && !fieldValuesOf(one))
    if (!missing.length) return
    try {
      const read = await readFieldValues(missing, (id) => api.getThing(id))
      sheetFields.value = new Map([...sheetFields.value, ...read])
    } catch {
      // Those fields print empty.
    }
  },
  { immediate: true },
)
const outputOptions = [
  { value: 'niimbot', label: 'Niimbot' },
  { value: 'sheets', label: 'Sheets & PDF' },
]

const counted = computed(() => {
  const count = labelTotal(items.value)
  return `${count} ${count === 1 ? 'label' : 'labels'}`
})
// A template of several Things a label fills a sheet's label with as many.
const pageCount = computed(() => {
  const sheet = format.value.sheet
  const labels = slotsOnLabels(items.value, 1, repeatOf(sheetTemplate.value)).length
  return sheet ? Math.ceil(labels / (sheet.cols * sheet.rows)) : labels
})
const subtitle = computed(() =>
  format.value.sheet
    ? `${pageCount.value} ${pageCount.value === 1 ? 'sheet' : 'sheets'} of A4`
    : `${pageCount.value} on the roll`,
)

// The printer's page: A4 for a sheet, the label's own size for a roll, no margins.
const pageRule = document.createElement('style')
pageRule.dataset.labels = ''
document.head.append(pageRule)
watchEffect(() => {
  const size = pageSize(format.value)
  pageRule.textContent = `@page { size: ${size.width}mm ${size.height}mm; margin: 0; }`
})
onBeforeUnmount(() => pageRule.remove())

// On screen the pages are shrunk to the column's width (a phone's 390px holds
// a third of an A4 sheet), and a roll's small labels shown larger.
const preview = useTemplateRef<HTMLDivElement>('preview')
const room = ref(0)
const observer = new ResizeObserver(([entry]) => {
  room.value = entry?.contentRect.width ?? 0
})
watch(preview, (element, old) => {
  if (old) observer.unobserve(old)
  if (element) observer.observe(element)
})
onBeforeUnmount(() => observer.disconnect())
const zoom = computed(() => {
  const widthPx = (pageSize(format.value).width * 96) / 25.4
  if (!room.value) return 1
  return Math.min(format.value.sheet ? 1 : 2, room.value / widthPx)
})

// The one Print, under the card: the Niimbot panel's, or the browser's for sheets.
const panel = useTemplateRef<{ print: () => Promise<void>; canPrint: boolean; printLabel: string }>(
  'panel',
)
const printWords = computed(() => {
  if (!items.value.length) return 'Print'
  if (output.value === 'sheets') return `Print ${counted.value}`
  return panel.value?.printLabel ?? `Print ${counted.value}`
})
// The Niimbot's labels: none while they load (the same list while they stay).
const NONE: Picked[] = []
const printable = computed(() => (state.value === 'ready' ? items.value : NONE))
const canPrint = computed(() => {
  if (state.value !== 'ready' || !items.value.length || checkingBlanks.value) return false
  return output.value === 'sheets' || !!panel.value?.canPrint
})
// Blank labels are checked with the server before they print: one below
// Add blank's code now may be on a sticker printed already (since it was
// added, on this or another device, or on purpose: a reprint) or be a
// Thing's code, and printing it again puts a second sticker for the code on
// paper. Print asks about them first; the Niimbot's Print the rest too.
const checkingBlanks = ref(false)
type BlanksAnswer = 'print' | 'leave' | 'cancel'
const blanksOut = ref<{
  codes: number[]
  next: number | null
  answer: (answer: BlanksAnswer) => void
} | null>(null)
/** `list` less what the answer leaves out once its blank labels are checked; null: print nothing. */
async function checkedBlanks<T extends { id: string }>(
  list: readonly T[],
): Promise<readonly T[] | null> {
  const codes = list.flatMap((one) => {
    const code = blankCode(one.id)
    return code === null ? [] : [code]
  })
  if (!codes.length) return list
  checkingBlanks.value = true
  let next: number | null
  try {
    next = (await api.blankNextAssetId()).asset_id
  } catch (error) {
    toast.error(
      `Could not check the blank labels: ${requestFailureMessage(error, 'the server did not answer')}`,
    )
    return null
  } finally {
    checkingBlanks.value = false
  }
  const out = codes.filter((code) => next === null || code < next)
  if (!out.length) return list
  const answer = await new Promise<BlanksAnswer>((done) => {
    blanksOut.value = { codes: out, next, answer: done }
  })
  blanksOut.value = null
  if (answer === 'cancel') return null
  if (answer === 'print') return list
  return list.filter((one) => !out.includes(blankCode(one.id) ?? 0))
}
async function print() {
  // A list with no blank label prints in the click itself.
  if (!items.value.some((one) => isBlank(one.id))) return printNow()
  const asked = items.value
  const list = await checkedBlanks(asked)
  if (!list) return
  // Only what the answer left out goes: the list as it is now keeps what
  // another tab changed meanwhile.
  const left = new Set(asked.filter((one) => !list.includes(one)).map((one) => one.id))
  if (left.size) {
    setPicked(items.value.filter((one) => !left.has(one.id)))
    await nextTick()
    if (!items.value.length) return
  }
  printNow()
}
// The browser says nothing of a print dialog canceled: whether blank labels
// came out is asked before Add blank moves past them.
const askedPrinted = ref(0)
function printNow() {
  if (output.value === 'sheets') {
    window.print()
    const highest = highestBlank(items.value.map((one) => one.id))
    if (highest && canEdit) askedPrinted.value = highest
  } else void panel.value?.print()
}
function answerPrinted(printed: boolean) {
  const highest = askedPrinted.value
  askedPrinted.value = 0
  if (printed) void savePrinted(highest)
}
</script>

<template>
  <PageShell>
    <PageHeader title="Labels" />
    <PageTabs
      :model-value="tab"
      :tabs="TABS"
      aria-label="Labels"
      panel-id="t-labels-panel"
      @update:model-value="openTab"
    />
    <div id="t-labels-panel" role="tabpanel">
      <div v-if="tab === 'print'" class="t-labels">
        <Card class="t-labels__queue">
          <CardHeader title="To print">
            <template v-if="state === 'ready'" #actions>
              <Button
                size="small"
                variant="quiet"
                v-if="canEdit"
                :disabled="niimbotBusy || blankRoom < 1"
                @click="openBlanks"
              >
                Add blank
              </Button>
              <Button
                size="small"
                variant="quiet"
                :disabled="niimbotBusy || blankRoom < 1"
                @click="customOpen = { id: null, label: null }"
              >
                Add custom
              </Button>
              <Button
                v-if="items.length"
                size="small"
                variant="quiet"
                :disabled="niimbotBusy"
                @click="clearPicked"
              >
                Clear
              </Button>
            </template>
          </CardHeader>
          <CardContent padding="compact">
            <LabelsPicker
              :picked="pickedIds"
              :busy="adding || niimbotBusy"
              @add="add"
              @add-within="addWithin"
            />
          </CardContent>
          <CardContent v-if="state === 'loading'" padding="compact">
            <Loading label="Loading the labels…" />
          </CardContent>
          <CardContent v-else-if="state === 'failed'" padding="compact">
            <LoadFailure :message="failure" @retry="load" />
          </CardContent>
          <template v-else>
            <EmptyState
              v-if="!items.length"
              compact
              data-testid="labels-empty"
              title="Nothing to print yet"
              description="Search above, or pick Things on the Things page and press Print labels."
            >
              <template #icon><Icon name="tag" /></template>
            </EmptyState>
            <CardContent v-if="truncated" padding="compact">
              <InlineNotice tone="warning">
                {{
                  truncated === 'search'
                    ? `The search finds more: only its first ${MAX_LABELS} are here.`
                    : truncated === 'added'
                      ? `Together they are more: only the first ${MAX_LABELS} labels are here.`
                      : `That place holds more: only the first ${MAX_LABELS} labels are here.`
                }}
              </InlineNotice>
            </CardContent>
            <CardRows v-if="items.length" ref="rows" role="list" aria-label="To print">
              <Row
                v-for="(one, index) in listed"
                :key="one.id"
                role="listitem"
                v-bind="order.item(index)"
                :to="isBlank(one.id) || one.custom ? undefined : `/things/${one.id}`"
                :data-blank="isBlank(one.id) || undefined"
                :interactive="!isBlank(one.id) && !one.custom"
                @keydown="onRowKey($event, index)"
              >
                <template #leading>
                  <span v-if="isBlank(one.id) || one.custom" class="t-labels__glyph">
                    <Icon name="tag" />
                  </span>
                  <ThingThumb
                    v-else-if="one.cover"
                    :name="one.name"
                    :cover="one.cover"
                    :size="36"
                  />
                  <span v-else class="t-labels__glyph">
                    <Icon name="tag" />
                  </span>
                </template>
                <span class="t-labels__copy">
                  <strong>{{ one.name }}</strong>
                  <span class="t-labels__meta">
                    <span v-if="one.asset_label" class="t-labels__code">{{ one.asset_label }}</span>
                    <span v-if="isBlank(one.id)">Blank label</span>
                    <span v-if="one.custom">
                      Custom label{{
                        one.custom.copies > 1 ? ` · ${one.custom.copies} copies` : ''
                      }}
                    </span>
                    <ThingPath v-if="one.path?.length" :path="one.path" prefix="in" />
                  </span>
                </span>
                <template #actions>
                  <Button
                    v-if="(one.children_count ?? 0) > 0"
                    size="small"
                    variant="quiet"
                    :disabled="adding || niimbotBusy"
                    :aria-label="`Add everything in ${one.name}`"
                    @click="addWithin(one)"
                  >
                    Add all inside
                  </Button>
                  <Button
                    v-if="one.custom"
                    variant="ghost"
                    size="small"
                    shape="round"
                    icon-only
                    :disabled="niimbotBusy"
                    :aria-label="`Edit ${rowName(one)}`"
                    :title="`Edit ${rowName(one)}`"
                    @click="editCustom(one)"
                  >
                    <template #icon>
                      <Icon :size="14"><icons.edit /></Icon>
                    </template>
                  </Button>
                  <Button
                    variant="ghost"
                    tone="danger"
                    size="small"
                    shape="round"
                    icon-only
                    :disabled="niimbotBusy"
                    :aria-label="`Remove ${rowName(one)}`"
                    :title="`Remove ${rowName(one)}`"
                    @click="remove(one.id)"
                  >
                    <template #icon>
                      <Icon :size="14"><icons.delete /></Icon>
                    </template>
                  </Button>
                </template>
              </Row>
            </CardRows>
            <CardContent v-if="items.length > LIST_SHORT && !listAll" padding="compact">
              <Button size="small" variant="quiet" @click="listAll = true">
                Show all {{ items.length }}
              </Button>
            </CardContent>
          </template>
        </Card>

        <aside class="t-labels__side" aria-label="Print">
          <Card class="t-labels__card">
            <CardHeader title="Print on">
              <template #actions>
                <SegmentedPicker
                  v-model="output"
                  :options="outputOptions"
                  aria-label="Print on"
                  size="small"
                  :disabled="niimbotBusy"
                />
              </template>
            </CardHeader>
            <CardContent
              class="t-labels__body"
              :class="{ 't-labels__body--sheets': output === 'sheets' }"
            >
              <FormStack v-if="output === 'niimbot'">
                <NiimbotPrinter :busy="niimbotBusy" />
                <NiimbotPrintPanel
                  ref="panel"
                  v-model:busy="niimbotBusy"
                  v-model:unfinished="niimbotUnfinished"
                  :items="printable"
                  :url-of="urlOf"
                  hide-printer
                  hide-actions
                  preview-grid
                  :check="checkedBlanks"
                  @printed="(done) => blanksPrinted(done.map((one) => one.id))"
                />
              </FormStack>
              <FormStack v-else>
                <div class="t-labels__pair">
                  <Field label="Label stock">
                    <Select v-model="formatId" :options="formatOptions" aria-label="Label stock" />
                  </Field>
                  <Field label="Template">
                    <Select
                      v-model="sheetTemplateRef"
                      :options="sheetTemplateOptions"
                      aria-label="Template"
                    />
                  </Field>
                </div>
                <div v-if="formatId === CUT_FORMAT" class="t-labels__pair">
                  <Field label="Width">
                    <NumberInput
                      v-model="cutWidth"
                      :min="CUT_LIMITS.width.min"
                      :max="CUT_LIMITS.width.max"
                      suffix="mm"
                    />
                  </Field>
                  <Field label="Height">
                    <NumberInput
                      v-model="cutHeight"
                      :min="CUT_LIMITS.height.min"
                      :max="CUT_LIMITS.height.max"
                      suffix="mm"
                    />
                  </Field>
                </div>
                <IncludeWorkspaceField v-model="include" />
                <p v-if="!items.length" class="t-labels__hint">
                  The labels show here as they print, once there are some to print.
                </p>
                <div v-else ref="preview" class="t-labels__sheets" :style="{ '--fit': zoom }">
                  <LabelPages
                    :items="items"
                    :format="format"
                    :template="sheetTemplate"
                    :fields="sheetFields"
                    :url-of="urlOf"
                  />
                </div>
              </FormStack>
            </CardContent>
            <div class="t-labels__foot">
              <span v-if="output === 'sheets' && items.length" class="t-labels__sum">{{
                subtitle
              }}</span>
              <Button
                variant="primary"
                class="t-labels__print"
                :disabled="!canPrint"
                data-testid="labels-print"
                @click="print"
              >
                {{ printWords }}
              </Button>
            </div>
          </Card>
        </aside>
      </div>
      <LabelTemplatesPanel
        v-else
        ref="templatesPanel"
        :can-edit="canEdit"
        :printer="drawingPrinter()"
        :connected="connectedPrinter()"
      />
    </div>
    <!-- What Print prints: the pages alone, at their size, on body's top level. -->
    <Teleport to="body">
      <div v-if="tab === 'print' && state === 'ready'" class="t-labels-print">
        <LabelPages
          :items="items"
          :format="format"
          :template="sheetTemplate"
          :fields="sheetFields"
          :url-of="urlOf"
        />
      </div>
    </Teleport>
    <Modal
      v-if="arriving"
      :show="!!arriving"
      :title="`You already have ${countOf(labelTotal(arriving?.kept ?? []))} to print`"
      size="narrow"
      data-testid="labels-arriving"
      @update:show="(open: boolean) => open || answerArriving('keep')"
    >
      <p v-if="arrivingNew.fit" class="t-labels__ask">
        Add the {{ countOf(arrivingNew.fit, 'new label') }} to them, or replace them with the
        {{ countOf(labelTotal(arriving.incoming)) }}
        arriving. Keep leaves the list as it is.
      </p>
      <p v-else-if="arrivingNew.fresh" class="t-labels__ask">
        The list is full ({{ MAX_LABELS }}
        labels). Replace it with the
        {{ countOf(labelTotal(arriving.incoming)) }}
        arriving, or keep it as it is.
      </p>
      <p v-else class="t-labels__ask">
        Every label arriving is in it already. Replace the list with just the
        {{ countOf(labelTotal(arriving.incoming)) }}
        arriving, or keep it as it is.
      </p>
      <template #footer>
        <ModalFooter>
          <Button @click="answerArriving('keep')">Keep</Button>
          <Button @click="answerArriving('replace')">Replace</Button>
          <Button v-if="arrivingNew.fit" variant="primary" @click="answerArriving('add')"
            >Add</Button
          >
        </ModalFooter>
      </template>
    </Modal>
    <Modal
      v-if="blanksOut"
      :show="!!blanksOut"
      :title="`${blanksOut.codes.length === 1 ? 'A blank label' : 'Blank labels'} may be printed already`"
      size="narrow"
      data-testid="labels-blanks-out"
      @update:show="(open: boolean) => open || blanksOut?.answer('cancel')"
    >
      <p class="t-labels__ask">
        {{ codesSaid(blanksOut.codes) }}
        {{ blanksOut.codes.length === 1 ? 'is' : 'are' }}
        {{
          blanksOut.next === null ? 'past the last code' : `below ${assetLabel(blanksOut.next)}, the next blank code`
        }}:
        {{ blanksOut.codes.length === 1 ? 'it' : 'they' }}
        may already be on stickers printed before, on this or another device, or be a Thing's code.
        Printing again puts a second sticker for the code on paper.
      </p>
      <template #footer>
        <ModalFooter>
          <Button @click="blanksOut.answer('cancel')">Cancel</Button>
          <Button @click="blanksOut.answer('leave')">{{
            blanksOut.codes.length === 1 ? 'Leave it out' : 'Leave them out'
          }}</Button>
          <Button @click="blanksOut.answer('print')">Print anyway</Button>
        </ModalFooter>
      </template>
    </Modal>
    <Modal
      v-if="askedPrinted"
      :show="!!askedPrinted"
      title="Did the blank labels print?"
      size="narrow"
      data-testid="labels-blanks-printed"
      @update:show="(open: boolean) => open || answerPrinted(false)"
    >
      <p class="t-labels__ask">
        Yes moves Add blank past {{ assetLabel(askedPrinted) }} on every device, so no sticker is
        printed twice. No, if the print was canceled, leaves it where it is.
      </p>
      <template #footer>
        <ModalFooter>
          <Button @click="answerPrinted(false)">No</Button>
          <Button variant="primary" @click="answerPrinted(true)">Yes</Button>
        </ModalFooter>
      </template>
    </Modal>
    <CustomLabelDialog
      v-if="customOpen"
      :label="customOpen.label"
      :room="customRoom"
      :format="output === 'sheets' ? format : null"
      @close="customOpen = null"
      @save="saveCustom"
    />
    <Modal
      v-if="blanks"
      :show="!!blanks"
      title="Add blank labels"
      size="narrow"
      data-testid="labels-blanks"
      @update:show="(open: boolean) => open || (blanks = null)"
    >
      <FormStack>
        <p class="t-labels__ask">
          Each one has a code of its own and a line for the name, to write on. No Thing is made.
        </p>
        <div class="t-labels__pair">
          <Field label="How many" :error="blankCountError">
            <NumberInput
              v-model="blanks.count"
              :min="1"
              :max="blankMax"
              :step="1"
              :precision="0"
              :clamp="false"
              data-testid="labels-blanks-count"
            />
          </Field>
          <Field label="First code">
            <TextInput v-model="blanks.start" mono inputmode="numeric" />
          </Field>
        </div>
        <InlineNotice v-if="blankFailure" tone="warning">{{ blankFailure }}</InlineNotice>
        <p
          v-else-if="blankCount === 'empty'"
          class="t-labels__ask"
          data-testid="labels-blanks-hint"
        >
          Type how many, 1 to {{ blankMax }}.
        </p>
        <template v-else-if="blankCount === 'ok'">
          <p v-if="blankCodes" class="t-labels__ask" data-testid="labels-blanks-codes">
            {{ blankCodes.length === 1 ? 'Code' : 'Codes' }} {{ codesSaid(blankCodes) }}
          </p>
          <p v-else class="t-labels__ask">Finding free codes…</p>
        </template>
        <InlineNotice
          v-if="blanksPast && !blankFailure"
          tone="warning"
          data-testid="labels-blanks-past"
        >
          {{ assetLabel(blanks.next) }}
          is the next blank code. Once these are printed, Add blank starts past them for good, and
          new Things reach their codes only after every code before.
        </InlineNotice>
        <InlineNotice
          v-if="blanksBelow && !blankFailure"
          tone="info"
          data-testid="labels-blanks-below"
        >
          Codes below {{ assetLabel(blanks.next) }} may already be on blank labels printed before.
        </InlineNotice>
      </FormStack>
      <template #footer>
        <ModalFooter>
          <Button @click="blanks = null">Cancel</Button>
          <Button variant="primary" :disabled="!blanksReady" @click="addBlanks">{{
            blanksReady && blankCodes ? `Add ${countOf(blankCodes.length, 'blank label')}` : 'Add'
          }}</Button>
        </ModalFooter>
      </template>
    </Modal>
  </PageShell>
</template>

<style scoped>
/* The queue on the left, the print card beside it (sticky) on a wide screen;
   one under the other on a narrow one. */
.t-labels {
  display: grid;
  gap: var(--ik-card-step, 16px);
  align-items: start;
}
@media (min-width: 1000px) {
  .t-labels {
    grid-template-columns: minmax(0, 1fr) minmax(360px, 420px);
  }
  .t-labels__side {
    position: sticky;
    top: 16px;
  }
  /* As tall as the screen at most, so Print stays on it beside a long queue
     whatever the stock adds: the settings scroll, the footer does not. */
  .t-labels__card {
    display: flex;
    flex-direction: column;
    max-height: calc(100dvh - 32px);
  }
  .t-labels__body {
    flex: 1 1 auto;
    min-height: 0;
    overflow: auto;
  }
  .t-labels__foot {
    flex: none;
  }
}
.t-labels__queue,
.t-labels__side {
  min-width: 0;
}
.t-labels__side :deep(.t-niimbot__preview) {
  max-height: 38vh;
}
.t-labels__glyph {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 8px;
  background: var(--color-surface-inset);
  color: var(--color-text-muted);
  font-size: 15px;
}
.t-labels__ask {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
.t-labels__copy {
  display: grid;
  min-width: 0;
  font-size: 14px;
}
.t-labels__copy strong {
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-labels__meta {
  display: flex;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
}
.t-labels__code {
  font-family: var(--font-mono, ui-monospace, monospace);
}
.t-labels__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-labels__foot {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  gap: 12px;
  padding: 12px 16px;
  border-top: 1px solid var(--color-border);
  background: var(--color-surface-inset);
}
.t-labels__sum {
  min-width: 0;
  margin-right: auto;
  color: var(--color-text-muted);
  font-size: 13px;
}
/* A phone: Print stays under the thumb while the card is in view. */
@media (max-width: 999px) {
  .t-labels__foot {
    position: sticky;
    bottom: 0;
    z-index: 1;
  }
}
/* Label stock and Template, one line: halves, both names are long. */
.t-labels__pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 1fr);
  gap: 12px;
}
/* Scrolled when tall; its scrollbar's room kept, so the sheets' fit to its
   width does not change with it. */
.t-labels__sheets {
  min-width: 0;
  max-height: 60vh;
  overflow: auto;
  scrollbar-gutter: stable;
}
/* Beside the queue the card's body is the one scroller: the sheets grow in
   it, and its scrollbar's room is kept instead, for the same reason. */
@media (min-width: 1000px) {
  .t-labels__body--sheets {
    scrollbar-gutter: stable;
  }
  .t-labels__sheets {
    max-height: none;
    overflow: visible;
    scrollbar-gutter: auto;
  }
}
.t-labels__sheets :deep(.t-label-pages) {
  display: flex;
  flex-wrap: wrap;
  gap: 12px;
  zoom: var(--fit);
}
.t-labels__sheets :deep(.t-label-page) {
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.08),
    0 2px 10px rgb(0 0 0 / 0.12);
}
/* A sheet's labels drawn faintly on screen: where the sheet's die cuts are
   (a hand-cut sheet prints its own cut guides). */
.t-labels__sheets :deep(.t-label-page--sheet:not(.t-label-page--cut) .t-label) {
  outline: 1px dashed rgb(0 0 0 / 0.14);
  outline-offset: -1px;
}
</style>

<style>
.t-labels-print {
  display: none;
}
@media print {
  html,
  body {
    margin: 0 !important;
    padding: 0 !important;
    background: #fff !important;
  }
  body > :not(.t-labels-print) {
    display: none !important;
  }
  .t-labels-print {
    display: block;
  }
  .t-labels-print .t-label-page:not(:last-child) {
    break-after: page;
  }
  .t-labels-print * {
    print-color-adjust: exact;
    -webkit-print-color-adjust: exact;
  }
}
</style>
