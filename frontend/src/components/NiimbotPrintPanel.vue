<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Field,
  FormGrid,
  FormStack,
  InlineNotice,
  NumberInput,
  Progress,
  SegmentedPicker,
  Select,
  requestFailureMessage,
  useToast,
} from '@inator3000/ui-kit/v2'
import {
  type Bitmap,
  bitmapPixels,
  LabelTooSmallError,
  loadLabelFonts,
  NIIMBOT_LABEL_SIZES,
  pastThePrinthead,
  printableMm,
  renderTemplate,
} from '../lib/niimbot/label'
import {
  fieldValuesOf,
  labelContent,
  type LabelThing,
  readFieldValues,
  slotsOnLabels,
  thingsPrinted,
  type UnfinishedPrint,
} from '../lib/niimbot/content'
import { labelTotal } from '../lib/customLabels'
import { renderCustom } from '../lib/niimbot/customText'
import {
  rememberTemplate,
  startingTemplate,
  templateChoices,
  templateSpec,
  useLabelTemplates,
} from '../lib/niimbot/templateStore'
import { LABEL_ACROSS, LABEL_ALONG, namedFields, repeatOf, sizeKey } from '../lib/niimbot/templates'
import { api } from '../api/client'
import {
  bluetoothSupported,
  connectedPrinter,
  connectNiimbot,
  disconnectNiimbot,
  drawingPrinter,
  niimbot,
  niimbotErrorMessage,
  NiimbotPrintError,
  type PrintProgress,
  preloadNiimbot,
  printOnNiimbot,
} from '../lib/niimbot/session'
import { CUSTOM_SIZE, useNiimbotSettings } from '../lib/niimbot/settings'
import { useSettingsStore } from '../stores/settings'

// Printing to a Niimbot: the labels straight to a Niimbot label printer over
// Bluetooth (the D11_H, 12 mm labels), from Chrome or Edge on a computer or
// an Android phone. Connect picks the printer once a visit; the template
// (a built-in one or the workspace's, for the label size) says what each
// label holds, and the preview shows each label's dots exactly as they
// print; Print sends them all in one go, with its progress and a Cancel.
// A template that holds several Things a label ("3 per label") takes the
// Things a slot each, every copy a slot of its own: 7 Things print on 3
// labels, the last one's spare slots blank.
// A print that stops part way (a failure, or Cancel) says which labels did
// not print, with a Print of just those. Templates… goes to the Labels
// page's Templates, where they are written. The print dialog (a Thing's
// quick print) and the Labels page's Print tab are this.
const props = defineProps<{
  items: readonly LabelThing[]
  urlOf: (item: LabelThing) => string
  /** The dialog holding it shows Print in its own footer (the exposed `print`, `canPrint`, `printLabel`). */
  hideActions?: boolean
  /** The page shows the printer (its connection, Test label, labels and density) itself. */
  hidePrinter?: boolean
  /** The preview's labels side by side, smaller, rather than one under another. */
  previewGrid?: boolean
  /** Asked before Print the rest: the labels to print of those (null: none), as the page's Print asks. */
  check?: (items: readonly LabelThing[]) => Promise<readonly LabelThing[] | null>
}>()
/** Printing: the dialog holding it stays open meanwhile. */
const busy = defineModel<boolean>('busy', { default: false })
// `printed`: the labels a print put on paper whole (all of them, or those before a cancel or a fault).
const emit = defineEmits<{ leave: []; printed: [items: readonly LabelThing[]] }>()
const toast = useToast()

const supported = bluetoothSupported()
if (supported) preloadNiimbot()
const { settings, size } = useNiimbotSettings()
const sizeOptions = [
  ...NIIMBOT_LABEL_SIZES.map((one) => ({ value: one.id, label: one.name })),
  { value: CUSTOM_SIZE, label: 'Custom size' },
]
const densityOptions = [1, 2, 3, 4, 5].map((value) => ({ value, label: String(value) }))
const sizeId = computed({
  get: () => settings.sizeId,
  set: (value: string | null) => {
    if (value) settings.sizeId = value
  },
})
const number = (key: 'customAcross' | 'customAlong' | 'copies') =>
  computed({
    get: () => settings[key],
    set: (value: number | null) => {
      if (value !== null) settings[key] = value
    },
  })
const templates = useLabelTemplates()
const route = useRoute()
const router = useRouter()
// On the Labels page its own Templates tab, the labels being printed kept in
// the address; from elsewhere (a Thing's quick print) the Labels page's.
function openTemplates() {
  emit('leave')
  if (route.path === '/labels') void router.replace({ query: { ...route.query, tab: 'templates' } })
  else void router.push({ path: '/labels', query: { tab: 'templates' } })
}
// The template last picked for the size in the workspace (the one this
// device kept before the server did, else "QR + code"); a pick is kept for
// the size, the server's for everyone in the workspace, or a viewer's for
// this visit only.
const workspaceSettings = useSettingsStore()
const templateRef = computed({
  get: () => startingTemplate(size.value, settings.templates),
  set: (value: string | null) => {
    if (!value) return
    rememberTemplate(sizeKey(size.value), value, {
      save: workspaceSettings.canEdit(),
      failed: (error) =>
        toast.error(requestFailureMessage(error, 'The template could not be kept for next time')),
    })
  },
})
const templateOptions = computed(() =>
  templateChoices(size.value, templates.items).map((one) => ({ value: one.ref, label: one.name })),
)
const spec = computed(() =>
  templateSpec(templateRef.value, size.value, printableMm(drawingPrinter()), templates.items),
)
/** The Things a label holds: 1, or the template's slots. */
const repeat = computed(() => repeatOf(spec.value))
const across = number('customAcross')
const along = number('customAlong')
const copies = number('copies')
/** What the connected printer leaves blank of a label wider than its printhead (none connected: nothing). */
const pastPrinthead = computed(() => pastThePrinthead(size.value, connectedPrinter()))

// The preview: the first labels drawn, the rest when they print.
const PREVIEW_MAX = 24
const previews = shallowRef<{ id: string; names: string; bitmap: Bitmap }[]>([])
const renderFailure = ref('')
let fontsReady: Promise<void> | null = null
// The class fields of the Things whose rows came without them, read once
// a template names fields.
const fieldValues = new Map<string, Record<string, string>>()
async function withFields(items: readonly LabelThing[]) {
  if (!namedFields(spec.value).length) return
  const missing = items.filter((item) => !fieldValues.has(item.id) && !fieldValuesOf(item))
  const read = await readFieldValues(missing, (id) => api.getThing(id))
  for (const [id, values] of read) fieldValues.set(id, values)
}
const contentOf = (item: LabelThing) =>
  labelContent(item, props.urlOf(item), fieldValues.get(item.id) ?? fieldValuesOf(item))
type Slots = readonly (LabelThing | null)[]
/** Each label's dots; a custom label's copies, one after another, are drawn once. */
function render(labels: readonly Slots[]): Bitmap[] {
  let last: { custom: LabelThing; bitmap: Bitmap } | null = null
  return labels.map((slots) => {
    const [first] = slots
    if (first?.custom) {
      if (last?.custom !== first)
        last = {
          custom: first,
          bitmap: renderCustom(first.custom, size.value, drawingPrinter()).bitmap,
        }
      return last.bitmap
    }
    return renderTemplate(
      spec.value,
      slots.map((one) => (one ? contentOf(one) : null)),
      drawingPrinter(),
    ).bitmap
  })
}
/**
 * The labels as they are sent to the printer: a Thing each (its copies the
 * printer's), or a template's slots each, every copy in a slot; a custom
 * label's own copies each a label.
 */
const labelsSent = (items: readonly LabelThing[]) =>
  slotsOnLabels(items, repeat.value === 1 ? 1 : copiesOf(), repeat.value)
async function drawPreviews() {
  fontsReady ??= loadLabelFonts()
  await fontsReady
  try {
    // The Things on the first labels.
    const shown = props.items.slice(0, Math.ceil((PREVIEW_MAX * repeat.value) / copiesOf()))
    await withFields(shown)
    // One a label's every copy, or each label of several.
    const labels = (
      repeat.value === 1 ? shown.map((one): Slots => [one]) : labelsSent(shown)
    ).slice(0, PREVIEW_MAX)
    previews.value = render(labels).map((bitmap, at) => ({
      id: repeat.value === 1 ? labels[at]![0]!.id : `${at}`,
      names: labels[at]!.flatMap((one) => (one ? [one.name] : [])).join(', '),
      bitmap,
    }))
    renderFailure.value = ''
  } catch (error) {
    previews.value = []
    renderFailure.value =
      error instanceof LabelTooSmallError
        ? 'This label is too small for a QR code that scans. Choose a larger size or a template without one.'
        : `The labels could not be drawn: ${error instanceof Error ? error.message : error}`
  }
}
watch(
  () => [props.items, spec.value, drawingPrinter(), props.urlOf, settings.copies] as const,
  () => void drawPreviews(),
  { immediate: true },
)

/** Each preview canvas painted with its label's dots, one canvas pixel a dot. */
function paint(element: unknown, bitmap: Bitmap) {
  if (!(element instanceof HTMLCanvasElement)) return
  element.width = bitmap.width
  element.height = bitmap.height
  const context = element.getContext('2d')
  context?.putImageData(new ImageData(bitmapPixels(bitmap), bitmap.width, bitmap.height), 0, 0)
}

// The printer.
const connecting = computed(() => niimbot.connection === 'connecting')
const connected = computed(() => niimbot.connection === 'connected')
const printerLine = computed(() => {
  if (connecting.value) return 'Connecting…'
  if (!connected.value) return 'No printer connected'
  const battery = niimbot.battery === null ? '' : ` · battery ${niimbot.battery}%`
  return `Connected to ${niimbot.model || niimbot.deviceName}${battery}`
})
function failed(error: unknown) {
  const message = niimbotErrorMessage(error)
  if (message) toast.error(message)
}
async function connect() {
  try {
    await connectNiimbot()
    return true
  } catch (error) {
    failed(error)
    return false
  }
}
function disconnect() {
  void disconnectNiimbot()
}

// Printing.
const progress = ref<PrintProgress | null>(null)
let abort: AbortController | null = null
watch(progress, (now) => {
  busy.value = now !== null
})
const copiesOf = () => Math.max(1, settings.copies)
/** A Thing's labels, every copy one; and the labels they come out on, several to one for a template that repeats. */
const labelCount = computed(() => labelTotal(props.items) * copiesOf())
const sheetCount = computed(() =>
  repeat.value === 1 ? labelCount.value : labelsSent(props.items).length,
)
const countText = (labels: number, on: number) => {
  const words = labels === 1 ? '1 label' : `${labels} labels`
  return on === labels ? words : `${words} on ${on}`
}
const printLabel = computed(() => `Print ${countText(labelCount.value, sheetCount.value)}`)
const progressText = computed(() => {
  const now = progress.value
  if (!now) return ''
  const verb = now.phase === 'sending' ? 'Sending' : 'Printing'
  return `${verb} ${Math.min(now.done + (now.phase === 'sending' ? 1 : 0), now.total)} of ${now.total}…`
})

/**
 * How the last print that did not finish ended ({@link UnfinishedPrint}).
 * A model: the Labels page keeps it while another tab is open.
 */
const unfinished = defineModel<UnfinishedPrint | null>('unfinished', { default: null })
const missingNames = computed(() => {
  const missing = unfinished.value?.missing ?? []
  const named = missing
    .slice(0, 8)
    .map((one) => (one.asset_label ? `${one.name} (${one.asset_label})` : one.name))
  return missing.length > 8
    ? `${named.join(', ')} and ${missing.length - 8} more`
    : named.join(', ')
})

async function printThese(items: readonly LabelThing[]) {
  if (busy.value || renderFailure.value || !items.length) return
  if (!connected.value && !(await connect())) return
  const controller = new AbortController()
  abort = controller
  unfinished.value = null
  const copies = copiesOf()
  // Several Things a label: each copy drawn in a slot of its own, every label printed once.
  const printerCopies = repeat.value === 1 ? copies : 1
  const sent = labelsSent(items)
  const total = sent.length * printerCopies
  const done = countText(labelTotal(items) * copies, total)
  progress.value = { phase: 'sending', done: 0, total }
  // The pages the printer said were out: on a Cancel, the labels printed.
  let pagesOut = 0
  try {
    // Drawn now, for the labels chosen and the printer connected this moment:
    // the preview may still be catching up with either.
    await (fontsReady ??= loadLabelFonts())
    await withFields(items)
    const labels = render(sent)
    const result = await printOnNiimbot(
      { labels, copies: printerCopies, density: settings.density, offset: { ...settings.offset } },
      {
        signal: controller.signal,
        onProgress: (next) => {
          if (next.phase === 'printing') pagesOut = Math.max(pagesOut, next.done)
          progress.value = next
        },
      },
    )
    if (result === 'cancelled') {
      const printed = thingsPrinted(items, sent, Math.floor(pagesOut / printerCopies))
      unfinished.value = {
        reason: 'Printing was canceled.',
        printed,
        total: items.length,
        missing: items.slice(printed),
      }
      emit('printed', items.slice(0, printed))
      toast.info('Printing canceled.')
    } else {
      emit('printed', items)
      toast.success(`Printed ${done}.`)
    }
  } catch (error) {
    const reason = niimbotErrorMessage(error)
    if (reason) toast.error(reason)
    if (error instanceof NiimbotPrintError) {
      const printed = thingsPrinted(items, sent, error.printed)
      unfinished.value = {
        reason: reason ?? 'Printing stopped.',
        printed,
        total: items.length,
        missing: items.slice(printed),
      }
      emit('printed', items.slice(0, printed))
    }
  } finally {
    progress.value = null
    abort = null
  }
}
function print() {
  return printThese(props.items)
}
async function printMissing() {
  const missing = unfinished.value?.missing ?? []
  const items = props.check ? await props.check(missing) : missing
  if (items?.length) return printThese(items)
}
// Another set of labels: what did not print of the last one is no longer said.
watch(
  () => props.items,
  () => {
    unfinished.value = null
  },
)
function cancel() {
  abort?.abort()
}
// Going away mid-print (the Labels page's Stop printing): the print stops,
// and the page holding `busy` hears it now (the progress watcher is gone).
onBeforeUnmount(() => {
  abort?.abort()
  busy.value = false
})
// Print waits for a printer: Connect is in the printer card.
const canPrint = computed(
  () =>
    supported &&
    connected.value &&
    !busy.value &&
    !connecting.value &&
    !renderFailure.value &&
    !!props.items.length,
)
/** The labels the preview would show all of: a Thing each, or each label of several. */
const previewTotal = computed(() => (repeat.value === 1 ? props.items.length : sheetCount.value))
defineExpose({ print, canPrint, printLabel })
</script>

<template>
  <div class="t-niimbot">
    <FormStack>
      <InlineNotice
        v-if="!supported && !hidePrinter"
        tone="warning"
        title="Needs Chrome or Edge with Bluetooth"
      >
        Printing to a Niimbot works in Chrome or Edge on a computer or an Android phone, over https.
        Not on an iPhone or iPad, nor in Firefox or Safari: print the PDF instead.
      </InlineNotice>
      <div v-else-if="!hidePrinter" class="t-niimbot__printer" data-testid="niimbot-printer">
        <span
          class="t-niimbot__dot"
          :class="{ 't-niimbot__dot--on': connected }"
          aria-hidden="true"
        />
        <span class="t-niimbot__status" role="status">{{ printerLine }}</span>
        <Button v-if="connected" size="small" variant="quiet" :disabled="busy" @click="disconnect">
          Disconnect
        </Button>
        <Button v-else size="small" :disabled="connecting" @click="connect">Connect</Button>
      </div>

      <FormGrid v-if="!hidePrinter">
        <Field label="Labels">
          <Select v-model="sizeId" :options="sizeOptions" :disabled="busy" aria-label="Labels" />
        </Field>
        <Field label="Copies of each">
          <NumberInput
            v-model="copies"
            :min="1"
            :max="99"
            :precision="0"
            stepper
            :disabled="busy"
          />
        </Field>
        <template v-if="settings.sizeId === CUSTOM_SIZE">
          <Field label="Across the tape">
            <NumberInput
              v-model="across"
              :min="LABEL_ACROSS[0]"
              :max="LABEL_ACROSS[1]"
              suffix="mm"
              :disabled="busy"
            />
          </Field>
          <Field label="Along the tape">
            <NumberInput
              v-model="along"
              :min="LABEL_ALONG[0]"
              :max="LABEL_ALONG[1]"
              suffix="mm"
              :disabled="busy"
            />
          </Field>
        </template>
        <Field label="Density">
          <SegmentedPicker
            v-model="settings.density"
            :options="densityOptions"
            :disabled="busy"
            aria-label="Density"
            fit="equal"
          />
        </Field>
      </FormGrid>

      <div v-if="hidePrinter" class="t-niimbot__pair">
        <Field label="Copies of each">
          <NumberInput
            v-model="copies"
            :min="1"
            :max="99"
            :precision="0"
            stepper
            :disabled="busy"
          />
        </Field>
        <Field label="Template">
          <Select
            v-model="templateRef"
            :options="templateOptions"
            :disabled="busy"
            aria-label="Template"
          />
        </Field>
      </div>
      <Field v-else label="Template" class="t-niimbot__template">
        <div class="t-niimbot__template-line">
          <Select
            v-model="templateRef"
            :options="templateOptions"
            :disabled="busy"
            aria-label="Template"
          />
          <Button size="small" variant="soft" :disabled="busy" @click="openTemplates">
            Templates…
          </Button>
        </div>
      </Field>

      <InlineNotice v-if="pastPrinthead" tone="warning" data-testid="niimbot-too-wide">
        {{ pastPrinthead }}
      </InlineNotice>

      <section
        class="t-niimbot__preview"
        :class="{ 't-niimbot__preview--grid': previewGrid }"
        aria-label="Preview"
      >
        <p v-if="!items.length" class="t-niimbot__more">
          The labels show here as they print, once there are some to print.
        </p>
        <InlineNotice v-else-if="renderFailure" tone="error">{{ renderFailure }}</InlineNotice>
        <template v-else>
          <canvas
            v-for="one in previews"
            :key="one.id"
            :ref="(element) => paint(element, one.bitmap)"
            class="t-niimbot__label"
            :style="{ '--dots': one.bitmap.width }"
            role="img"
            :aria-label="`Label of ${one.names}`"
          />
          <p v-if="previewTotal > previews.length" class="t-niimbot__more">
            and {{ previewTotal - previews.length }} more
          </p>
        </template>
      </section>

      <InlineNotice
        v-if="unfinished && !progress"
        tone="warning"
        role="alert"
        data-testid="niimbot-unfinished"
        :title="`${unfinished.total - unfinished.printed} of ${unfinished.total} ${unfinished.total === 1 ? 'label' : 'labels'} did not print`"
      >
        {{ unfinished.reason }}
        Not printed: {{ missingNames }}.
        <template #actions>
          <Button size="small" :disabled="connecting" @click="printMissing">
            Print the {{ unfinished.missing.length }} not printed
          </Button>
        </template>
      </InlineNotice>

      <div v-if="progress" class="t-niimbot__progress" data-testid="niimbot-progress">
        <div class="t-niimbot__progress-line">
          <span role="status">{{ progressText }}</span>
          <Button size="small" @click="cancel">Cancel</Button>
        </div>
        <Progress :value="progress.done" :max="progress.total" active :label="progressText" />
      </div>
      <div v-if="!hideActions" class="t-niimbot__actions">
        <Button variant="primary" :disabled="!canPrint" @click="print">
          {{ printLabel }}
        </Button>
      </div>
    </FormStack>
  </div>
</template>

<style scoped>
/* Copies and Template, one line on the page: copies a third (it holds a digit or two). */
.t-niimbot__pair {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 2fr);
  gap: 12px;
}
.t-niimbot__actions {
  display: flex;
  justify-content: flex-end;
}
.t-niimbot__printer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  font-size: 13px;
}
.t-niimbot__template-line {
  display: flex;
  align-items: center;
  gap: 8px;
  min-width: 0;
}
/* The picker gives way; Templates… keeps its whole label. */
.t-niimbot__template-line > :first-child {
  flex: 1 1 auto;
  min-width: 0;
}
.t-niimbot__template-line > :last-child {
  flex: none;
}
.t-niimbot__status {
  flex: 1 1 auto;
  min-width: 0;
  overflow: hidden;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.t-niimbot__dot {
  flex: none;
  width: 8px;
  height: 8px;
  border-radius: 50%;
  background: var(--color-text-muted);
  opacity: 0.5;
}
.t-niimbot__dot--on {
  background: var(--color-success, var(--ik-tone-success-fallback));
  opacity: 1;
}
/* The labels at one CSS pixel a printer dot (a 40 mm label is 472 dots), less
   on a narrow screen; each dot drawn square, never blurred. */
.t-niimbot__preview {
  display: grid;
  justify-items: center;
  gap: 10px;
  max-height: 46vh;
  overflow: auto;
  padding: 12px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-niimbot__label {
  width: min(calc(var(--dots) * 1px), 100%);
  height: auto;
  border-radius: 6px;
  background: #fff;
  box-shadow:
    0 0 0 1px rgb(0 0 0 / 0.1),
    0 1px 4px rgb(0 0 0 / 0.12);
  image-rendering: pixelated;
}
.t-niimbot__preview--grid {
  grid-template-columns: repeat(auto-fill, minmax(150px, 1fr));
  align-items: start;
}
.t-niimbot__preview--grid .t-niimbot__more {
  grid-column: 1 / -1;
}
.t-niimbot__more {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-niimbot__progress {
  display: grid;
  gap: 6px;
}
.t-niimbot__progress-line {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 10px;
  font-size: 13px;
}
</style>
