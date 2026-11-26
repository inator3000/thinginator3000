<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import {
  Button,
  Field,
  FormGrid,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  NumberInput,
  SegmentedPicker,
  Select,
  useToast,
} from '@inator/ui-kit/v2'
import {
  type Bitmap,
  bitmapPixels,
  LabelTooSmallError,
  loadLabelFonts,
  NIIMBOT_LABEL_SIZES,
  renderLabel,
} from '../lib/niimbot/label'
import {
  bluetoothSupported,
  connectNiimbot,
  disconnectNiimbot,
  niimbot,
  niimbotErrorMessage,
  type PrintProgress,
  preloadNiimbot,
  printOnNiimbot,
} from '../lib/niimbot/session'
import { CUSTOM_SIZE, useNiimbotSettings } from '../lib/niimbot/settings'
import type { LabelItem } from './LabelPages.vue'

// Print on Niimbot: the labels straight to a Niimbot label printer over
// Bluetooth (the D11_H, 12 mm labels), from Chrome or Edge on a computer or
// an Android phone. Connect picks the printer once a visit; the preview
// shows each label's dots exactly as they print; Print sends them all in one
// go, with its progress and a Cancel.
const props = defineProps<{
  items: readonly LabelItem[]
  urlOf: (item: LabelItem) => string
}>()
const show = defineModel<boolean>('show', { required: true })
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
const across = number('customAcross')
const along = number('customAlong')
const copies = number('copies')

// The preview: the first labels drawn, the rest when they print.
const PREVIEW_MAX = 24
const previews = shallowRef<{ id: string; bitmap: Bitmap }[]>([])
const renderFailure = ref('')
let fontsReady: Promise<void> | null = null
function render(items: readonly LabelItem[]) {
  return items.map((item) => ({
    id: item.id,
    bitmap: renderLabel(
      { url: props.urlOf(item), code: item.asset_label ?? null, name: item.name },
      size.value,
      niimbot.printer,
    ).bitmap,
  }))
}
async function drawPreviews() {
  fontsReady ??= loadLabelFonts()
  await fontsReady
  try {
    previews.value = render(props.items.slice(0, PREVIEW_MAX))
    renderFailure.value = ''
  } catch (error) {
    previews.value = []
    renderFailure.value =
      error instanceof LabelTooSmallError
        ? 'This label is too small for a QR code that scans. Choose a larger size.'
        : `The labels could not be drawn: ${error instanceof Error ? error.message : error}`
  }
}
watch(
  () => [show.value, props.items, size.value, niimbot.printer, props.urlOf] as const,
  ([open]) => {
    if (open) void drawPreviews()
  },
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
const busy = computed(() => progress.value !== null)
const labelCount = computed(() => props.items.length * Math.max(1, settings.copies))
const printLabel = computed(() =>
  labelCount.value === 1 ? 'Print 1 label' : `Print ${labelCount.value} labels`,
)
const progressText = computed(() => {
  const now = progress.value
  if (!now) return ''
  const verb = now.phase === 'sending' ? 'Sending' : 'Printing'
  return `${verb} ${Math.min(now.done + (now.phase === 'sending' ? 1 : 0), now.total)} of ${now.total}…`
})
const progressShare = computed(() => {
  const now = progress.value
  return now && now.total ? Math.round((now.done / now.total) * 100) : 0
})

async function print() {
  if (busy.value || renderFailure.value || !props.items.length) return
  if (!connected.value && !(await connect())) return
  const controller = new AbortController()
  abort = controller
  progress.value = { phase: 'sending', done: 0, total: labelCount.value }
  try {
    await (fontsReady ??= loadLabelFonts())
    const labels =
      props.items.length <= previews.value.length
        ? previews.value.map((one) => one.bitmap)
        : render(props.items).map((one) => one.bitmap)
    const result = await printOnNiimbot(
      { labels, copies: settings.copies, density: settings.density },
      {
        signal: controller.signal,
        onProgress: (next) => {
          progress.value = next
        },
      },
    )
    if (result === 'cancelled') toast.info('Printing cancelled.')
    else
      toast.success(
        labelCount.value === 1 ? 'Printed 1 label.' : `Printed ${labelCount.value} labels.`,
      )
  } catch (error) {
    failed(error)
  } finally {
    progress.value = null
    abort = null
  }
}
function cancel() {
  abort?.abort()
}
onBeforeUnmount(() => abort?.abort())
</script>

<template>
  <Modal
    v-model:show="show"
    title="Print on Niimbot"
    :subtitle="items.length === 1 ? '1 label' : `${items.length} labels`"
    size="compact"
    :busy="busy"
  >
    <FormStack>
      <InlineNotice v-if="!supported" tone="warning" title="Needs Chrome or Edge with Bluetooth">
        Printing to a Niimbot works in Chrome or Edge on a computer or an Android phone, over https.
        Not on an iPhone or iPad, nor in Firefox or Safari: print the PDF instead.
      </InlineNotice>
      <div v-else class="t-niimbot__printer" data-testid="niimbot-printer">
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

      <FormGrid>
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
            <NumberInput v-model="across" :min="5" :max="50" suffix="mm" :disabled="busy" />
          </Field>
          <Field label="Along the tape">
            <NumberInput v-model="along" :min="10" :max="200" suffix="mm" :disabled="busy" />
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

      <section class="t-niimbot__preview" aria-label="Preview">
        <InlineNotice v-if="renderFailure" tone="error">{{ renderFailure }}</InlineNotice>
        <template v-else>
          <canvas
            v-for="one in previews"
            :key="one.id"
            :ref="(element) => paint(element, one.bitmap)"
            class="t-niimbot__label"
            :style="{ '--dots': one.bitmap.width }"
            role="img"
            :aria-label="`Label of ${items.find((item) => item.id === one.id)?.name ?? ''}`"
          />
          <p v-if="items.length > previews.length" class="t-niimbot__more">
            and {{ items.length - previews.length }} more
          </p>
        </template>
      </section>

      <div v-if="progress" class="t-niimbot__progress" data-testid="niimbot-progress">
        <div class="t-niimbot__progress-line">
          <span role="status">{{ progressText }}</span>
          <Button size="small" @click="cancel">Cancel</Button>
        </div>
        <div class="t-niimbot__bar"><span :style="{ width: `${progressShare}%` }" /></div>
      </div>
    </FormStack>
    <template #footer>
      <ModalFooter>
        <Button :disabled="busy" @click="show = false">Close</Button>
        <Button
          variant="primary"
          :disabled="!supported || busy || connecting || !!renderFailure || !items.length"
          @click="print"
        >
          {{ printLabel }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-niimbot__printer {
  display: flex;
  align-items: center;
  gap: 10px;
  padding: 8px 12px;
  border: 1px solid var(--color-border);
  border-radius: 10px;
  font-size: 13px;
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
  background: var(--color-success, #16a34a);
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
  background: var(--color-surface-sunken, rgb(0 0 0 / 0.04));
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
.t-niimbot__bar {
  height: 6px;
  overflow: hidden;
  border-radius: 3px;
  background: var(--color-border);
}
.t-niimbot__bar > span {
  display: block;
  height: 100%;
  background: var(--color-primary, #2563eb);
  transition: width 0.2s;
}
</style>
