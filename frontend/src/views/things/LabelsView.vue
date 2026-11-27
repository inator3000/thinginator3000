<script setup lang="ts">
import {
  computed,
  defineAsyncComponent,
  onBeforeUnmount,
  ref,
  useTemplateRef,
  watch,
  watchEffect,
} from 'vue'
import { onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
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
  Select,
  Toggle,
  useDiscardGuard,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import IncludeWorkspaceField from '../../components/IncludeWorkspaceField.vue'
import LabelPages, { type LabelItem } from '../../components/LabelPages.vue'
import LabelsPrinterPanel from '../../components/LabelsPrinterPanel.vue'
import { useCodeWorkspace } from '../../lib/codeWorkspace'
import { DEFAULT_FORMAT, LABEL_FORMATS, labelFormat, pageSize } from '../../lib/labels'
import { bluetoothSupported, niimbot } from '../../lib/niimbot/session'
import { thingCodeUrl } from '../../lib/thingCodes'
import { useSettingsStore } from '../../stores/settings'

// Print on Niimbot's dialog, and the printer's library under it, load when it
// first opens.
const NiimbotPrintModal = defineAsyncComponent(
  () => import('../../components/NiimbotPrintModal.vue'),
)
// The templates' editor (and the YAML reader under it) loads with its tab.
const LabelTemplatesPanel = defineAsyncComponent(
  () => import('../../components/LabelTemplatesPanel.vue'),
)

// The Labels page (`/labels`, the sidebar's Labels), in three tabs (`tab`):
//
// - Print: the Things named in `ids` (the Things page's selection, a
//   Thing's Print label) or a place and everything anywhere in it
//   (`within`), on the label stock chosen in `format`, the last one chosen
//   by default, their codes naming the workspace or not (Include
//   workspace). The page shows them laid out as they print; Print prints
//   them alone, each sheet or roll label a page of its own size (or to a
//   PDF), and Print on Niimbot sends them to a Niimbot label printer over
//   Bluetooth, in a browser that has it (otherwise a hint says which do).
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
onBeforeRouteUpdate((to) => {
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

const items = ref<LabelItem[]>([])
const state = ref<'loading' | 'ready' | 'failed'>('loading')
const failure = ref('')
const { include, codeWorkspace } = useCodeWorkspace()
const urlOf = (item: LabelItem) => thingCodeUrl(item, codeWorkspace.value)

const within = computed(() => firstQueryValue(route.query.within) ?? '')
// A string, not the list: the stock and path controls rewrite the query, and
// only a different set of Things should load the labels again.
const idList = computed(() => firstQueryValue(route.query.ids) ?? '')
/** Whether Things were named to print: the Print tab shows them, else how to pick some. */
const chosen = computed(() => !!within.value || !!idList.value)
let loads = 0
async function load() {
  const mine = ++loads
  state.value = 'loading'
  try {
    const found: LabelItem[] = []
    if (within.value) {
      found.push(await api.getThing(within.value))
      let cursor: string | null = null
      do {
        const page = await api.listThings({ within: within.value, limit: 200, cursor })
        found.push(...page.items)
        cursor = page.has_more ? (page.next_cursor ?? null) : null
      } while (cursor)
    } else {
      // A few at a time, in the order named.
      const ids = idList.value.split(',').filter((id) => id.trim())
      for (let at = 0; at < ids.length; at += 6) {
        const batch = ids.slice(at, at + 6)
        found.push(...(await Promise.all(batch.map((id) => api.getThing(id)))))
      }
    }
    if (mine !== loads) return
    items.value = found
    state.value = 'ready'
  } catch (error) {
    if (mine !== loads) return
    failure.value = requestFailureMessage(error, 'The labels could not be loaded')
    state.value = 'failed'
  }
}
watch([within, idList], () => void load(), { immediate: true })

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
  if (!chosen.value || state.value !== 'ready') return ''
  return `${counted.value} · ${subtitle.value}`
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
const niimbotSupported = bluetoothSupported()
const niimbotOpened = ref(false)
const niimbotShown = ref(false)
function printOnNiimbot() {
  niimbotOpened.value = true
  niimbotShown.value = true
}
function back() {
  if (window.history.state?.back) router.back()
  else void router.push(within.value ? `/things/${within.value}` : '/things')
}
</script>

<template>
  <PageShell>
    <PageHeader title="Labels" :description="description">
      <template v-if="tab === 'print' && chosen" #actions>
        <Button @click="back">
          <template #icon><Icon name="back" /></template>
          Back
        </Button>
        <Button
          v-if="niimbotSupported"
          :disabled="state !== 'ready' || !items.length"
          @click="printOnNiimbot"
        >
          Print on Niimbot
        </Button>
        <Button variant="primary" :disabled="state !== 'ready' || !items.length" @click="print">
          Print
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
        <EmptyState
          v-if="!chosen"
          title="Nothing to print yet"
          description="Pick Things on the Things page and press Print labels, or open a place’s ⋮ → Labels for everything in it."
        >
          <template #actions>
            <Button variant="primary" @click="router.push('/things')">Go to Things</Button>
          </template>
        </EmptyState>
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
                </div>
                <!-- Half the card, near the stock picker above; the whole width on a phone. -->
                <FormGrid><IncludeWorkspaceField v-model="include" /></FormGrid>
                <p
                  v-if="!niimbotSupported"
                  class="t-labels__niimbot-hint"
                  data-testid="niimbot-hint"
                >
                  Print on Niimbot needs Chrome or Edge with Bluetooth.
                </p>
              </FormStack>
            </CardContent>
          </Card>
          <Loading v-if="state === 'loading'" label="Loading the labels…" />
          <InlineNotice v-else-if="state === 'failed'" tone="error">
            {{ failure }}
            <template #actions><Button size="small" @click="load">Try again</Button></template>
          </InlineNotice>
          <div v-else ref="preview" class="t-labels__preview" :style="{ '--fit': zoom }">
            <LabelPages :items="items" :format="format" :show-path="showPath" :url-of="urlOf" />
          </div>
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
    <NiimbotPrintModal
      v-if="niimbotOpened"
      v-model:show="niimbotShown"
      :items="items"
      :url-of="urlOf"
    />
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
.t-labels__niimbot-hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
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
