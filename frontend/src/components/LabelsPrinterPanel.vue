<script setup lang="ts">
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import {
  Button,
  Card,
  CardContent,
  Field,
  FormGrid,
  InlineNotice,
  NumberInput,
  Progress,
  SegmentedPicker,
  Select,
  useToast,
} from '@inator/ui-kit/v2'
import { labelContent, type LabelThing } from '../lib/niimbot/content'
import {
  type Bitmap,
  LabelTooSmallError,
  loadLabelFonts,
  NIIMBOT_LABEL_SIZES,
  printableMm,
  renderTemplate,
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
import {
  startingTemplate,
  templateChoices,
  templateSpec,
  useLabelTemplates,
} from '../lib/niimbot/templateStore'
import { thingCodeUrl } from '../lib/thingCodes'
import LabelTemplatePreview from './LabelTemplatePreview.vue'

// The Labels page's Printer: the Niimbot this tab is connected to over Web
// Bluetooth (Connect, Disconnect, what it says of its battery, roll and
// cover), this device's print settings every print starts with (the labels
// in it, the density, the copies of each), and a test label: one made-up
// Thing printed with the template this device starts the size with. A
// browser without Web Bluetooth says so here; the rest of the page works.
const toast = useToast()
const supported = bluetoothSupported()
if (supported) preloadNiimbot()

const { settings, size } = useNiimbotSettings()
const templates = useLabelTemplates()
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

// The printer as it says it is.
const connecting = computed(() => niimbot.connection === 'connecting')
const connected = computed(() => niimbot.connection === 'connected')
const statusLine = computed(() => {
  if (connecting.value) return 'Connecting…'
  if (!connected.value) return 'No printer connected'
  return `Connected to ${niimbot.deviceName || niimbot.model}`
})
const facts = computed(() => {
  if (!connected.value) return []
  const rows: { label: string; value: string; tone?: 'warning' }[] = []
  if (niimbot.model) rows.push({ label: 'Model', value: niimbot.model })
  if (niimbot.battery !== null) rows.push({ label: 'Battery', value: `${niimbot.battery}%` })
  if (niimbot.paperInserted === false)
    rows.push({ label: 'Labels', value: 'None in the printer', tone: 'warning' })
  else if (niimbot.labelsLeft !== null && niimbot.labelsTotal !== null)
    rows.push({ label: 'Labels', value: `${niimbot.labelsLeft} of ${niimbot.labelsTotal} left` })
  if (niimbot.lidClosed === false) rows.push({ label: 'Cover', value: 'Open', tone: 'warning' })
  return rows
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

// The test label: a made-up Thing, with the template this device starts the size with.
const TEST_THING: LabelThing = {
  id: 'test-label',
  name: 'Test label',
  asset_label: '000-000',
  path: [{ name: 'Thinginator' }],
  classes: [],
  purchased_at: null,
}
const testContent = labelContent(TEST_THING, thingCodeUrl(TEST_THING, null))
const templateRef = computed(() => startingTemplate(size.value, settings.templates))
const templateName = computed(
  () =>
    templateChoices(size.value, templates.items).find((one) => one.ref === templateRef.value)
      ?.name ?? '',
)
const testLabel = shallowRef<Bitmap | null>(null)
const drawFailure = ref('')
let fontsReady: Promise<void> | null = null
async function drawTest() {
  fontsReady ??= loadLabelFonts()
  await fontsReady
  try {
    const spec = templateSpec(
      templateRef.value,
      size.value,
      printableMm(niimbot.printer),
      templates.items,
    )
    testLabel.value = renderTemplate(spec, testContent, niimbot.printer).bitmap
    drawFailure.value = ''
  } catch (error) {
    testLabel.value = null
    drawFailure.value =
      error instanceof LabelTooSmallError
        ? 'This label is too small for a QR code that scans. Choose a larger size or a template without one.'
        : `The label could not be drawn: ${error instanceof Error ? error.message : error}`
  }
}
watch(
  () => [templateRef.value, size.value, niimbot.printer, templates.items] as const,
  () => void drawTest(),
  { immediate: true },
)

const progress = ref<PrintProgress | null>(null)
let abort: AbortController | null = null
async function printTest() {
  if (progress.value || !testLabel.value) return
  if (!connected.value && !(await connect())) return
  const controller = new AbortController()
  abort = controller
  progress.value = { phase: 'sending', done: 0, total: 1 }
  try {
    await drawTest()
    if (!testLabel.value) return
    const result = await printOnNiimbot(
      { labels: [testLabel.value], copies: 1, density: settings.density },
      {
        signal: controller.signal,
        onProgress: (next) => {
          progress.value = next
        },
      },
    )
    if (result === 'cancelled') toast.info('Printing cancelled.')
    else toast.success('Printed the test label.')
  } catch (error) {
    failed(error)
  } finally {
    progress.value = null
    abort = null
  }
}
onBeforeUnmount(() => abort?.abort())
</script>

<template>
  <div class="t-printer">
    <Card>
      <CardContent>
        <div class="t-printer__body">
          <InlineNotice
            v-if="!supported"
            tone="warning"
            title="This browser cannot reach a Niimbot"
            data-testid="niimbot-unsupported"
          >
            Printing to a Niimbot needs Web Bluetooth: Chrome or Edge on a computer or an Android
            phone, over https. Not on an iPhone or iPad, nor in Firefox or Safari. Templates and the
            PDF labels work here as everywhere.
          </InlineNotice>
          <template v-else>
            <div class="t-printer__status" data-testid="niimbot-printer">
              <span
                class="t-printer__dot"
                :class="{ 't-printer__dot--on': connected }"
                aria-hidden="true"
              />
              <span class="t-printer__line" role="status">{{ statusLine }}</span>
              <Button v-if="connected" variant="quiet" :disabled="!!progress" @click="disconnect">
                Disconnect
              </Button>
              <Button v-else variant="primary" :disabled="connecting" @click="connect">
                Connect
              </Button>
            </div>
            <dl v-if="facts.length" class="t-printer__facts" aria-label="The printer">
              <div
                v-for="one in facts"
                :key="one.label"
                :class="{ 't-printer__fact--warning': one.tone }"
              >
                <dt>{{ one.label }}</dt>
                <dd>{{ one.value }}</dd>
              </div>
            </dl>
            <p v-if="!connected" class="t-printer__hint">
              Switch the printer on and close the NIIMBOT app (it holds the printer), then Connect
              and pick it (<code>D11_H-…</code>) in the browser’s list. It stays connected while
              this tab is open.
            </p>
          </template>
        </div>
      </CardContent>
    </Card>

    <Card>
      <CardContent>
        <div class="t-printer__body">
          <h2 class="t-printer__heading">Print settings</h2>
          <p class="t-printer__hint">
            Kept on this device: every print here starts with them, the Print labels dialog too.
          </p>
          <FormGrid>
            <Field label="Labels">
              <Select v-model="sizeId" :options="sizeOptions" aria-label="Labels" />
            </Field>
            <Field label="Copies of each">
              <NumberInput v-model="copies" :min="1" :max="99" :precision="0" stepper />
            </Field>
            <template v-if="settings.sizeId === CUSTOM_SIZE">
              <Field label="Across the tape">
                <NumberInput v-model="across" :min="5" :max="50" suffix="mm" />
              </Field>
              <Field label="Along the tape">
                <NumberInput v-model="along" :min="10" :max="200" suffix="mm" />
              </Field>
            </template>
            <Field label="Density">
              <SegmentedPicker
                v-model="settings.density"
                :options="densityOptions"
                aria-label="Density"
                fit="equal"
              />
            </Field>
          </FormGrid>
        </div>
      </CardContent>
    </Card>

    <Card>
      <CardContent>
        <div class="t-printer__body">
          <h2 class="t-printer__heading">Test label</h2>
          <p class="t-printer__hint">
            {{ size.name }}
            · {{ templateName }} · density {{ settings.density }}
          </p>
          <InlineNotice v-if="drawFailure" tone="error">{{ drawFailure }}</InlineNotice>
          <div v-else-if="testLabel" class="t-printer__preview">
            <LabelTemplatePreview :bitmap="testLabel" label="The test label" />
          </div>
          <div v-if="progress" class="t-printer__progress" data-testid="niimbot-progress">
            <Progress :value="progress.done" :max="progress.total" active label="Printing" />
          </div>
          <div class="t-printer__actions">
            <Button
              :disabled="!supported || !!progress || connecting || !testLabel"
              :loading="!!progress"
              @click="printTest"
            >
              Print test label
            </Button>
          </div>
        </div>
      </CardContent>
    </Card>
  </div>
</template>

<style scoped>
.t-printer {
  display: grid;
  gap: 16px;
  min-width: 0;
}
.t-printer__body {
  display: grid;
  gap: 12px;
  min-width: 0;
}
.t-printer__heading {
  margin: 0;
  color: var(--color-text-strong);
  font-size: 15px;
}
.t-printer__heading + .t-printer__hint {
  margin-top: -8px;
}
.t-printer__status {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
/* The name gives way (it wraps); Connect and Disconnect keep their whole words. */
.t-printer__status > :last-child {
  flex: none;
}
.t-printer__line {
  flex: 1 1 auto;
  min-width: 0;
  color: var(--color-text-strong);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.t-printer__dot {
  flex: none;
  width: 10px;
  height: 10px;
  border-radius: 50%;
  background: var(--color-text-muted);
  opacity: 0.5;
}
.t-printer__dot--on {
  background: var(--color-success, var(--ik-tone-success-fallback));
  opacity: 1;
}
.t-printer__facts {
  display: grid;
  grid-template-columns: repeat(auto-fill, minmax(140px, 1fr));
  gap: 10px 16px;
  margin: 0;
}
.t-printer__facts dt {
  color: var(--color-text-muted);
  font-size: 12px;
}
.t-printer__facts dd {
  margin: 2px 0 0;
  color: var(--color-text-strong);
  font-size: 14px;
}
.t-printer__fact--warning dd {
  color: var(--color-warning, var(--ik-tone-warning-fallback));
}
.t-printer__hint {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-printer__preview {
  display: grid;
  justify-items: center;
  padding: 16px 12px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-printer__actions {
  display: flex;
  justify-content: flex-end;
}
</style>
