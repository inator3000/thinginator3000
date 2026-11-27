<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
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
  EmptyState,
  firstQueryValue,
  FormGrid,
  FormStack,
  Icon,
  InlineNotice,
  Loading,
  PageHeader,
  PageShell,
  type PageTab,
  PageTabs,
  SegmentedPicker,
  Select,
  Toggle,
  useDiscardGuard,
  useToast,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import IncludeWorkspaceField from '../../components/IncludeWorkspaceField.vue'
import LabelPages from '../../components/LabelPages.vue'
import LabelsPicker from '../../components/LabelsPicker.vue'
import LabelsPrinterPanel from '../../components/LabelsPrinterPanel.vue'
import ThingPath from '../../components/ThingPath.vue'
import type { ThingListItem, ThingSearch } from '../../api/contracts'
import { exceptOf, MAX_LABELS, searchOf, withAdded } from '../../lib/labelPicks'
import type { LabelThing, UnfinishedPrint } from '../../lib/niimbot/content'
import { useCodeWorkspace } from '../../lib/codeWorkspace'
import { DEFAULT_FORMAT, LABEL_FORMATS, labelFormat, pageSize } from '../../lib/labels'
import { bluetoothSupported, niimbot } from '../../lib/niimbot/session'
import { thingCodeUrl } from '../../lib/thingCodes'
import { useSettingsStore } from '../../stores/settings'

// Print on Niimbot's dialog, and the printer's library under it, load when it
// first opens.
const NiimbotPrintPanel = defineAsyncComponent(
  () => import('../../components/NiimbotPrintPanel.vue'),
)
// The templates' editor (and the YAML reader under it) loads with its tab.
const LabelTemplatesPanel = defineAsyncComponent(
  () => import('../../components/LabelTemplatesPanel.vue'),
)

// The Labels page (`/labels`, the sidebar's Labels), in three tabs (`tab`):
//
// - Print: what to print, as the address names it (`ids`, `within`, `q`,
//   `search`: lib/labelPicks), with a search to add Things and places
//   (a place with everything in it) and each one's Remove; every change is
//   written back as `ids`. Then where it goes (`out`, the last choice kept
//   on the device): Niimbot, the labels sent to the printer over Bluetooth
//   as one batch with its progress, Cancel and what did not print (a hint
//   says which browsers can); or Sheets & PDF, on the label stock chosen in
//   `format`, laid out as they print, Print printing them alone, each
//   sheet or roll label a page of its own size (or to a PDF). The codes
//   name the workspace or not (Include workspace).
// - Printer: the Niimbot this tab is connected to, this device's print
//   settings and a test label.
// - Templates: the built-in label templates and the workspace's own, their
//   YAML editor, and each label size's default.
const route = useRoute()
const router = useRouter()

type Tab = 'print' | 'printer' | 'templates'
const TABS: PageTab<Tab>[] = [
  { id: 'print', label: 'Print' },
  { id: 'printer', label: 'Printer' },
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
const format = computed(() => labelFormat(formatId.value))
const formatOptions = LABEL_FORMATS.map((one) => ({ value: one.id, label: one.name }))
const showPath = computed({
  get: () => firstQueryValue(route.query.path) !== '0',
  set: (on: boolean) =>
    void router.replace({ query: { ...route.query, path: on ? undefined : '0' } }),
})

/** A Thing to print, as loaded: what a sheet label and a Niimbot label need, and whether it is a place. */
type Picked = LabelThing & { is_place?: boolean; path?: ThingListItem['path'] }
const items = ref<Picked[]>([])
// Another set of labels (changed with Sheets & PDF shown too): what the last
// Niimbot print did not print is no longer said.
watch(items, () => {
  niimbotUnfinished.value = null
})
const state = ref<'loading' | 'ready' | 'failed'>('loading')
const failure = ref('')
/** A search, or a place added, held more than {@link MAX_LABELS}: only the first are here. */
const truncated = ref<'' | 'search' | 'place'>('')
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
/** Whether Things were named to print. */
const chosen = computed(() => !!within.value || !!idList.value || !!searchText.value)
/** The page was opened for some Things (Back goes back to them); not from the menu. */
const cameWith = chosen.value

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
/** The ids the list holds as loaded or changed here: the address saying them loads nothing again. */
let ownIds = ''
async function load() {
  const mine = ++loads
  // The page's own change, written back as `ids`: nothing to load.
  if (idList.value && idList.value === ownIds && !within.value && !searchText.value) {
    state.value = 'ready'
    return
  }
  state.value = 'loading'
  truncated.value = ''
  try {
    let loaded: Picked[] = []
    const search = searchOf(route.query)
    if (within.value) loaded = (await placeAndInside(within.value)).found
    else if (search) loaded = await found(search, exceptOf(route.query))
    else {
      // A few at a time, in the order named.
      const ids = idList.value.split(',').filter((id) => id.trim())
      for (let at = 0; at < ids.length; at += 6) {
        const batch = ids.slice(at, at + 6)
        loaded.push(...(await Promise.all(batch.map((id) => api.getThing(id)))))
      }
    }
    if (mine !== loads) return
    items.value = loaded
    ownIds = loaded.map((one) => one.id).join(',')
    state.value = 'ready'
  } catch (error) {
    if (mine !== loads) return
    failure.value = requestFailureMessage(error, 'The labels could not be loaded')
    state.value = 'failed'
  }
}
watch([within, idList, searchText], () => void load(), { immediate: true })

// Changes made here: the list kept, and the address saying it as `ids`.
const pickedIds = computed(() => new Set(items.value.map((one) => one.id)))
function setPicked(next: Picked[]) {
  items.value = next
  ownIds = next.map((one) => one.id).join(',')
  truncated.value = ''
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
function add(thing: Picked) {
  setPicked(withAdded(items.value, [thing]))
}
const adding = ref(false)
async function addWithin(place: Picked) {
  adding.value = true
  try {
    const inside = await placeAndInside(place.id, MAX_LABELS)
    const next = withAdded(items.value, inside.found)
    setPicked(next.slice(0, MAX_LABELS))
    if (inside.more || next.length > MAX_LABELS) truncated.value = 'place'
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
const outputOptions = [
  { value: 'niimbot', label: 'Niimbot' },
  { value: 'sheets', label: 'Sheets & PDF' },
]

const counted = computed(() => {
  const count = items.value.length
  return `${count} ${count === 1 ? 'label' : 'labels'}`
})
const pageCount = computed(() => {
  const sheet = format.value.sheet
  return sheet ? Math.ceil(items.value.length / (sheet.cols * sheet.rows)) : items.value.length
})
const subtitle = computed(() =>
  format.value.sheet
    ? `${pageCount.value} ${pageCount.value === 1 ? 'sheet' : 'sheets'} of A4`
    : `${pageCount.value} on the roll`,
)
const description = computed(() => {
  if (tab.value === 'printer') return 'The Niimbot printer, over Bluetooth from this browser'
  if (tab.value === 'templates') return 'What a Niimbot label holds'
  return 'Pick what to print, then print it on the Niimbot or as sheets'
})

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

function print() {
  window.print()
}
function back() {
  if (window.history.state?.back) router.back()
  else void router.push(within.value ? `/things/${within.value}` : '/things')
}
</script>

<template>
  <PageShell>
    <PageHeader title="Labels" :description="description">
      <template v-if="tab === 'print' && cameWith" #actions>
        <Button @click="back">
          <template #icon><Icon name="back" /></template>
          Back
        </Button>
      </template>
    </PageHeader>
    <PageTabs
      :model-value="tab"
      :tabs="TABS"
      aria-label="Labels"
      panel-id="t-labels-panel"
      @update:model-value="openTab"
    />
    <div id="t-labels-panel" class="t-labels" role="tabpanel">
      <template v-if="tab === 'print'">
        <Card>
          <CardHeader :title="state === 'ready' && items.length ? counted : 'What to print'">
            <template v-if="state === 'ready' && items.length" #actions>
              <Button size="small" variant="quiet" :disabled="niimbotBusy" @click="clearPicked">
                Clear
              </Button>
            </template>
          </CardHeader>
          <CardContent>
            <section class="t-labels__picked" aria-label="What to print">
              <Loading v-if="state === 'loading'" label="Loading the labels…" />
              <InlineNotice v-else-if="state === 'failed'" tone="error">
                {{ failure }}
                <template #actions><Button size="small" @click="load">Try again</Button></template>
              </InlineNotice>
              <template v-else>
                <EmptyState
                  v-if="!items.length"
                  compact
                  data-testid="labels-empty"
                  title="Nothing to print yet"
                  description="Search below, or pick Things on the Things page and press Print labels."
                />
                <InlineNotice v-if="truncated" tone="warning">
                  {{
                    truncated === 'search'
                      ? `The search finds more: only its first ${MAX_LABELS} are here.`
                      : `That place holds more: only the first ${MAX_LABELS} labels are here.`
                  }}
                </InlineNotice>
                <ul v-if="items.length" class="t-labels__list" aria-label="To print">
                  <li v-for="one in listed" :key="one.id" class="t-labels__item">
                    <div class="t-labels__item-copy">
                      <strong>{{ one.name }}</strong>
                      <span class="t-labels__item-meta">
                        <span v-if="one.asset_label">{{ one.asset_label }}</span>
                        <ThingPath v-if="one.path?.length" :path="one.path" prefix="in" />
                      </span>
                    </div>
                    <Button
                      v-if="one.is_place"
                      size="small"
                      variant="quiet"
                      :disabled="adding || niimbotBusy"
                      :aria-label="`Add everything in ${one.name}`"
                      @click="addWithin(one)"
                    >
                      Add all inside
                    </Button>
                    <Button
                      size="small"
                      variant="quiet"
                      :disabled="niimbotBusy"
                      :aria-label="`Remove ${one.name}`"
                      @click="remove(one.id)"
                    >
                      <template #icon><Icon name="close" /></template>
                    </Button>
                  </li>
                </ul>
                <Button
                  v-if="items.length > LIST_SHORT && !listAll"
                  size="small"
                  variant="quiet"
                  @click="listAll = true"
                >
                  Show all {{ items.length }}
                </Button>
              </template>
              <LabelsPicker
                :picked="pickedIds"
                :busy="adding || niimbotBusy"
                @add="add"
                @add-within="addWithin"
              />
            </section>
          </CardContent>
        </Card>

        <template v-if="state === 'ready' && items.length">
          <SegmentedPicker
            v-model="output"
            :options="outputOptions"
            aria-label="Print on"
            :disabled="niimbotBusy"
          />
          <Card v-if="output === 'niimbot'">
            <CardContent>
              <NiimbotPrintPanel
                v-model:busy="niimbotBusy"
                v-model:unfinished="niimbotUnfinished"
                :items="items"
                :url-of="urlOf"
              />
            </CardContent>
          </Card>
          <template v-else>
            <Card>
              <CardContent padding="compact">
                <FormStack>
                  <div class="t-labels__bar">
                    <Select v-model="formatId" :options="formatOptions" aria-label="Label stock" />
                    <label class="t-labels__path">
                      <Toggle v-model="showPath" aria-label="Where it lives" />
                      Where it lives
                    </label>
                    <Button variant="primary" class="t-labels__print" @click="print">
                      Print
                    </Button>
                  </div>
                  <!-- Half the card, near the stock picker above; the whole width on a phone. -->
                  <FormGrid><IncludeWorkspaceField v-model="include" /></FormGrid>
                  <p class="t-labels__hint">{{ subtitle }}</p>
                </FormStack>
              </CardContent>
            </Card>
            <div ref="preview" class="t-labels__preview" :style="{ '--fit': zoom }">
              <LabelPages :items="items" :format="format" :show-path="showPath" :url-of="urlOf" />
            </div>
          </template>
        </template>
      </template>
      <LabelsPrinterPanel v-else-if="tab === 'printer'" />
      <LabelTemplatesPanel
        v-else
        ref="templatesPanel"
        :can-edit="canEdit"
        :printer="niimbot.printer"
      />
    </div>
    <!-- What Print prints: the pages alone, at their size, on body's top level. -->
    <Teleport to="body">
      <div v-if="tab === 'print' && state === 'ready'" class="t-labels-print">
        <LabelPages :items="items" :format="format" :show-path="showPath" :url-of="urlOf" />
      </div>
    </Teleport>
  </PageShell>
</template>

<style scoped>
.t-labels {
  display: grid;
  gap: 16px;
}
.t-labels__bar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 10px 20px;
}
.t-labels__bar > :first-child {
  flex: 0 1 420px;
  min-width: 0;
}
.t-labels__path {
  display: flex;
  align-items: center;
  gap: 8px;
  color: var(--color-text-muted);
  font-size: 13px;
  cursor: pointer;
}
.t-labels__preview {
  min-width: 0;
}
.t-labels__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-labels__print {
  margin-left: auto;
}
.t-labels__picked {
  display: grid;
  gap: 12px;
  min-width: 0;
}
.t-labels__list {
  display: grid;
  gap: 2px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-labels__item {
  display: flex;
  align-items: center;
  gap: 6px;
  min-width: 0;
  padding: 4px 0 4px 4px;
  border-bottom: 1px solid var(--color-border);
}
.t-labels__item-copy {
  display: grid;
  flex: 1 1 auto;
  min-width: 0;
  font-size: 14px;
}
.t-labels__item-copy strong {
  overflow: hidden;
  color: var(--color-text-strong);
  font-weight: 600;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-labels__item-meta {
  display: flex;
  gap: 8px;
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 12px;
  white-space: nowrap;
}
.t-labels__preview :deep(.t-label-pages) {
  display: flex;
  flex-wrap: wrap;
  gap: 16px;
  zoom: var(--fit);
}
.t-labels__preview :deep(.t-label-page) {
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.08),
    0 2px 10px rgb(0 0 0 / 0.12);
}
/* A sheet's labels drawn faintly on screen: where the sheet's die cuts are. */
.t-labels__preview :deep(.t-label-page--sheet .t-label) {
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
