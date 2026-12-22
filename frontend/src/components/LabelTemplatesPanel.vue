<script setup lang="ts">
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  CardRows,
  Icon,
  InlineNotice,
  LoadFailure,
  Loading,
  Row,
  ToneChip,
  requestFailureMessage,
  useConfirmAction,
  useDiscardGuard,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isApiError } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { LabelTemplate } from '../api/contracts'
import { loadDataFormat } from '../lib/dataFormat'
import { BUILTIN_TEMPLATES, type BuiltinId, builtinTemplate } from '../lib/niimbot/builtins'
import { labelContent, type LabelThing } from '../lib/niimbot/content'
import {
  type Bitmap,
  type ConnectedPrinter,
  type LabelContent,
  LabelTooSmallError,
  loadLabelFonts,
  NO_PRINTER,
  pastThePrinthead,
  type PrinterGeometry,
  printableMm,
  renderTemplate,
} from '../lib/niimbot/label'
import {
  BUILTIN,
  dropLabelTemplate,
  keepLabelTemplate,
  reloadLabelTemplates,
  useLabelTemplates,
} from '../lib/niimbot/templateStore'
import { firstProblem, lineOf, pastThePrinter, readTemplateText } from '../lib/niimbot/templateText'
import {
  checkTemplate,
  inWrittenOrder,
  repeatOf,
  type LabelMm,
  type LabelTemplateSpec,
  sizeKey,
  starterTemplate,
  templateDefinition,
} from '../lib/niimbot/templates'
import { useNiimbotSettings } from '../lib/niimbot/settings'
import { thingCodeUrl } from '../lib/thingCodes'
import LabelTemplatePreview from './LabelTemplatePreview.vue'

// Label templates, the Labels page's Templates: the built-in ones (read-only,
// Duplicate makes one of the workspace's from one, drawn for the label size
// in use) and the workspace's own, which owners and editors write as YAML,
// with the label drawn beside it as it prints (the print's own renderer) and
// a line saying whether it fits or where it does not. Each row shows its
// label, drawn by the same renderer for the same made-up Thing. What a print
// starts with is not chosen here: it is the template last picked for the
// size (templateStore's rememberTemplate). Viewers see it all and print with
// it, and change nothing. Back from a template with changes not saved asks
// first (the kit's "Discard changes?"); `dirty` is there for the page, which
// asks the same before another tab or page.
const props = withDefaults(
  defineProps<{
    canEdit: boolean
    /** The label size in use: what a built-in template is shown and duplicated for (the print's, by default). */
    size?: LabelMm | null
    /** What the labels are drawn for: the printer connected's geometry, else the whole label. */
    printer?: PrinterGeometry
    /**
     * The printer connected (its own geometry, by name): what it leaves blank of
     * a label or an item wider than it prints is said. None: nothing is.
     */
    connected?: ConnectedPrinter | null
    /** The first label being printed, for the preview; a made-up Thing otherwise. */
    sample?: LabelContent | null
  }>(),
  { size: null, printer: () => NO_PRINTER, connected: null, sample: null },
)
const emit = defineEmits<{ saved: [template: LabelTemplate] }>()
const toast = useToast()
const confirmAction = useConfirmAction()
const templates = useLabelTemplates()
const printSettings = useNiimbotSettings()
const size = computed<LabelMm>(() => props.size ?? printSettings.size.value)

const CodeEditor = defineAsyncComponent({
  loader: () => import('@inator3000/ui-kit/code-editor').then((module) => module.CodeEditor),
  loadingComponent: Loading,
})

const STARTER = starterTemplate(size.value)
const SAMPLE_THING: LabelThing = {
  id: 'sample',
  name: 'Cordless drill, 18 V',
  asset_label: '000-244',
  path: [{ name: 'Garage' }, { name: 'Shelf 2' }],
  classes: [{ name: 'Power tool' }],
  purchased_at: '2025-03-14',
}
const sample = computed<LabelContent>(
  () =>
    props.sample ??
    labelContent(SAMPLE_THING, thingCodeUrl(SAMPLE_THING, null), { 'serial number': 'SN-4471' }),
)
const printable = computed(() => printableMm(props.printer))
const sizeName = (size: LabelMm) => `${size.across} × ${size.along} mm`

// The list and the editor.
const view = ref<'list' | 'edit'>('list')
const editing = ref<{ id: string | null; readonly: boolean; title: string }>({
  id: null,
  readonly: false,
  title: '',
})
const text = ref('')
const startText = ref('')
const codec = shallowRef<Awaited<ReturnType<typeof loadDataFormat>> | null>(null)
const fontsReady = ref(false)
const loading = ref(false)
const saving = ref(false)
const failure = ref('')
const refused = ref<{ line: number | null; problem: string; more: number } | null>(null)

void open()

async function open() {
  view.value = 'list'
  failure.value = ''
  loading.value = !codec.value
  try {
    const [module] = await Promise.all([loadDataFormat(), loadLabelFonts()])
    codec.value = module
    fontsReady.value = true
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The editor could not be loaded')
  } finally {
    loading.value = false
  }
}

const read = computed(() =>
  codec.value ? readTemplateText(text.value, codec.value) : ({ state: 'empty' } as const),
)
watch(text, () => {
  refused.value = null
})

/** The label drawn from the text as it reads, by the print's own renderer. */
const preview = computed(() => {
  const now = read.value
  if (now.state !== 'ok' || !fontsReady.value) return null
  try {
    return { bitmap: renderTemplate(now.spec, sample.value, props.printer).bitmap, tooSmall: null }
  } catch (error) {
    if (error instanceof LabelTooSmallError) return { bitmap: null, tooSmall: error }
    throw error
  }
})

type Status = { tone: 'ok' | 'warning' | 'error' | 'idle'; line: number | null; text: string }
const status = computed<Status>(() => {
  const now = read.value
  if (refused.value) return { tone: 'error', ...lined(refused.value) }
  if (now.state === 'empty') return { tone: 'idle', line: null, text: 'Nothing to read yet' }
  if (now.state === 'error') return { tone: 'error', ...lined(now) }
  const small = preview.value?.tooSmall
  if (small && codec.value) {
    // The code's size, in qrcode's own mapping or beside it.
    const item = now.spec.where[small.item] ?? []
    const own = [...item, 'qrcode', 'size']
    const at = codec.value.locateKey(text.value, own) === null ? [...item, 'size'] : own
    return {
      tone: 'error',
      line: lineOf(text.value, at, codec.value, now.definition),
      text: `a QR code this small does not scan: give it ${small.needMm} mm or more`,
    }
  }
  // What the connected printer leaves blank: an item past its printhead
  // first, where it is, else the label's own outer side, at its size.
  const printer = props.connected
  const [past] = printer ? pastThePrinter(now.spec, printableMm(printer)) : []
  if (past && codec.value)
    return {
      tone: 'warning',
      line: lineOf(text.value, past.at, codec.value, now.definition),
      text: past.message,
    }
  const wide = pastThePrinthead(now.spec.size, printer)
  if (wide && codec.value)
    return {
      tone: 'warning',
      line: lineOf(text.value, ['size'], codec.value, now.definition),
      text: wide,
    }
  const repeat = repeatOf(now.spec)
  const per = repeat > 1 ? ` · ${repeat} per label` : ''
  return { tone: 'ok', line: null, text: `fits · ${sizeName(now.spec.size)}${per}` }
})
function lined(problem: { line: number | null; problem: string; more: number }) {
  const more = problem.more ? ` (and ${problem.more} more)` : ''
  return { line: problem.line, text: `${problem.problem}${more}` }
}

const dirty = computed(() => view.value === 'edit' && text.value !== startText.value)
const canSave = computed(
  () =>
    props.canEdit &&
    !editing.value.readonly &&
    read.value.state === 'ok' &&
    !preview.value?.tooSmall &&
    !saving.value,
)

function edit(id: string | null, yaml: string, title: string, readonly = false) {
  editing.value = { id, readonly, title }
  text.value = yaml
  // Nothing typed yet is nothing to lose, a new template's starting text too.
  startText.value = yaml
  refused.value = null
  failure.value = ''
  view.value = 'edit'
}

/** A name the workspace's templates do not have yet: "Big code copy", "Big code copy 2"… */
function freeName(base: string) {
  const taken = new Set(templates.items.map((one) => one.name.toLowerCase()))
  for (let n = 1; ; n++) {
    const name = n === 1 ? `${base} copy` : `${base} copy ${n}`
    if (!taken.has(name.toLowerCase())) return name
  }
}

// The fields a template's text may hold, as written in it.
const HELP_FIELDS = ['{code}', '{name}', '{place}', '{path}', '{class}', '{bought}', '{field:Name}']

const yamlOf = (definition: unknown) =>
  codec.value?.stringifyData(inWrittenOrder(definition), 'yaml') ?? ''

function duplicateBuiltin(id: BuiltinId) {
  const spec = builtinTemplate(id, size.value, printable.value)
  const name = freeName(spec.name)
  edit(null, yamlOf(templateDefinition({ ...spec, name })), `New from ${spec.name}`)
}
function viewBuiltin(id: BuiltinId) {
  const spec = builtinTemplate(id, size.value, printable.value)
  edit(id, yamlOf(templateDefinition(spec)), spec.name, true)
}
function duplicate(template: LabelTemplate) {
  const name = freeName(template.name)
  edit(null, yamlOf({ ...template.definition, name }), `New from ${template.name}`)
}
function open1(template: LabelTemplate) {
  edit(template.id, yamlOf(template.definition), template.name, !props.canEdit)
}
function create() {
  edit(null, STARTER, 'New template')
}

const discardGuard = useDiscardGuard({ dirty, warnOnUnload: false })
async function back() {
  if (!(await discardGuard.confirmDiscard())) return
  view.value = 'list'
  failure.value = ''
}
defineExpose({ dirty })

async function save() {
  const now = read.value
  if (!canSave.value || now.state !== 'ok' || !codec.value) return
  saving.value = true
  failure.value = ''
  try {
    const id = editing.value.id
    const saved = id
      ? await api.updateLabelTemplate(id, now.definition)
      : await api.createLabelTemplate(now.definition)
    keepLabelTemplate(saved)
    emit('saved', saved)
    toast.success(`Saved “${saved.name}”.`)
    startText.value = text.value
    view.value = 'list'
  } catch (error) {
    const problems = refusedProblems(error)
    if (problems) refused.value = firstProblem(text.value, problems, codec.value, now.definition)
    else if (isApiError(error) && error.status === 409)
      refused.value = {
        line: lineOf(text.value, ['name'], codec.value),
        problem: requestFailureMessage(error, 'Another template has this name'),
        more: 0,
      }
    else failure.value = requestFailureMessage(error, 'The template could not be saved')
  } finally {
    saving.value = false
  }
}

/** A 422's problems, each where it is in the definition (`["body", "definition", …]`). */
function refusedProblems(error: unknown) {
  if (!isApiError(error) || error.status !== 422) return null
  const detail = (error.body as { detail?: unknown } | null)?.detail
  if (!Array.isArray(detail)) return null
  return detail.map((item: { loc?: (string | number)[]; msg?: string }) => ({
    at: (item.loc ?? []).slice(2),
    message: item.msg ?? '',
  }))
}

async function remove(template: LabelTemplate) {
  const yes = await confirmAction({
    title: `Delete “${template.name}”?`,
    content:
      'The template goes for everyone in this workspace. Where it was the last one picked, a print starts with a built-in one again.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteLabelTemplate(template.id)
    dropLabelTemplate(template.id)
    toast.success(`Deleted “${template.name}”.`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The template could not be deleted'))
  }
}

// Each row's label, drawn once for its template and the size (a built-in
// one for the size in use, one of the workspace's for its own), again when
// the template is saved changed or the made-up Thing or printer is another.
type RowSpec = Pick<LabelTemplateSpec, 'size' | 'items' | 'repeat'>
const drawn = new Map<string, Bitmap | null>()
let drawnFor: readonly unknown[] = []
function drawnOnce(key: string, spec: () => RowSpec | null): Bitmap | null {
  if (!drawn.has(key)) {
    let bitmap: Bitmap | null = null
    try {
      const one = spec()
      if (one) bitmap = renderTemplate(one, sample.value, props.printer).bitmap
    } catch {
      // Too small for its QR code: the row shows no label, its editor says why.
    }
    drawn.set(key, bitmap)
  }
  return drawn.get(key) ?? null
}
const rowLabels = computed(() => {
  const labels = new Map<string, Bitmap | null>()
  if (!fontsReady.value) return labels
  if (drawnFor[0] !== sample.value || drawnFor[1] !== props.printer) {
    drawn.clear()
    drawnFor = [sample.value, props.printer]
  }
  const key = sizeKey(size.value)
  for (const one of BUILTIN_TEMPLATES)
    labels.set(
      `${BUILTIN}${one.id}`,
      drawnOnce(`${BUILTIN}${one.id}@${key}`, () =>
        builtinTemplate(one.id, size.value, printable.value),
      ),
    )
  for (const one of templates.items)
    labels.set(
      one.id,
      drawnOnce(`${one.id}@${JSON.stringify(one.definition)}`, () => {
        const checked = checkTemplate(one.definition)
        return checked.ok ? checked.spec : null
      }),
    )
  return labels
})

const builtinRows = BUILTIN_TEMPLATES.map((one) => ({ ...one, ref: `${BUILTIN}${one.id}` }))
const title = computed(() => (view.value === 'list' ? 'Label templates' : editing.value.title))
const subtitle = computed(() => {
  if (view.value === 'list')
    return `Built-in ones fit every label size · shown for ${sizeName(size.value)}`
  if (editing.value.readonly) return 'Read-only'
  return 'YAML · sizes in mm, fonts in pt'
})
</script>

<template>
  <Card class="t-templates-panel">
    <CardHeader :title="title" :description="subtitle">
      <template v-if="view === 'list'" #actions>
        <Button v-if="canEdit && !loading" variant="primary" @click="create">New template</Button>
      </template>
      <template v-else #actions>
        <Button :disabled="saving" @click="back">
          <template #icon><Icon name="back" /></template>
          Back
        </Button>
        <Button
          v-if="canEdit && !editing.readonly"
          variant="primary"
          :disabled="!canSave"
          :loading="saving"
          @click="save"
        >
          Save
        </Button>
      </template>
    </CardHeader>
    <CardContent>
      <Loading v-if="loading" label="Loading…" />
      <div v-else-if="view === 'list'" class="t-templates">
        <LoadFailure
          v-if="templates.status === 'failed'"
          message="The workspace’s own templates could not be read; the built-in ones are here."
          @retry="reloadLabelTemplates"
        />
        <CardRows :keys="false" aria-label="Templates">
          <Row v-for="one in builtinRows" :key="one.ref">
            <div class="t-templates__row">
              <div class="t-templates__copy">
                <div class="t-templates__name">
                  <strong>{{ one.name }}</strong>
                  <ToneChip compact tone="neutral">Built-in</ToneChip>
                </div>
                <LabelTemplatePreview
                  v-if="rowLabels.get(one.ref)"
                  compact
                  :bitmap="rowLabels.get(one.ref)!"
                  :label="`${one.name}, label of ${sample.name}`"
                />
              </div>
              <div class="t-templates__actions">
                <Button size="small" variant="quiet" @click="viewBuiltin(one.id)">View</Button>
                <Button
                  v-if="canEdit"
                  size="small"
                  variant="soft"
                  @click="duplicateBuiltin(one.id)"
                >
                  Duplicate
                </Button>
              </div>
            </div>
          </Row>
          <Row v-for="one in templates.items" :key="one.id">
            <div class="t-templates__row">
              <div class="t-templates__copy">
                <div class="t-templates__name">
                  <strong>{{ one.name }}</strong>
                  <ToneChip compact tone="info">{{ one.size.replace('x', ' × ') }} mm</ToneChip>
                </div>
                <LabelTemplatePreview
                  v-if="rowLabels.get(one.id)"
                  compact
                  :bitmap="rowLabels.get(one.id)!"
                  :label="`${one.name}, label of ${sample.name}`"
                />
              </div>
              <div class="t-templates__actions">
                <Button size="small" variant="quiet" @click="open1(one)">
                  {{ canEdit ? 'Edit' : 'View' }}
                </Button>
                <template v-if="canEdit">
                  <Button size="small" variant="quiet" @click="duplicate(one)">Duplicate</Button>
                  <Button
                    size="small"
                    variant="quiet"
                    tone="danger"
                    :aria-label="`Delete ${one.name}`"
                    @click="remove(one)"
                    >Delete</Button
                  >
                </template>
              </div>
            </div>
          </Row>
        </CardRows>
        <LoadFailure v-if="failure && !codec" :message="failure" @retry="open" />
        <InlineNotice v-else-if="failure" tone="error" role="alert" :message="failure" />
      </div>
      <div v-else class="t-template-edit">
        <div class="t-template-edit__editor">
          <CodeEditor
            v-model="text"
            label="Template as YAML"
            language="yaml"
            :readonly="editing.readonly"
          />
        </div>
        <div class="t-template-edit__side">
          <section class="t-template-edit__preview" aria-label="Preview">
            <LabelTemplatePreview
              v-if="preview?.bitmap"
              :bitmap="preview.bitmap"
              :label="`Label of ${sample.name}`"
            />
            <p v-else class="t-template-edit__empty">The label shows here once the text reads.</p>
          </section>
          <p
            class="t-template-edit__status"
            :class="`t-template-edit__status--${status.tone}`"
            role="status"
            data-testid="template-status"
          >
            <Icon
              v-if="status.tone !== 'idle'"
              :name="status.tone === 'ok' ? 'done' : 'warning'"
              :size="14"
            />
            <span>
              <template v-if="status.line">Line {{ status.line }}: </template>{{ status.text }}
            </span>
          </p>
          <p class="t-template-edit__help">
            Items: <code>qrcode</code> (x, y, size), <code>text</code> (x, y, width, font, lines,
            align, valign, bold, mono, shrink), <code>line</code>, <code>rect</code>. Fields:
            <template v-for="(one, at) in HELP_FIELDS" :key="one"
              >{{ at ? ' ' : '' }}<code>{{ one }}</code></template
            >. Comments (#) are not kept.
          </p>
          <InlineNotice v-if="failure" tone="error" role="alert" :message="failure" />
        </div>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
.t-templates,
.t-template-edit {
  display: grid;
  grid-template-columns: minmax(0, 1fr);
  gap: 14px;
  min-width: 0;
}
.t-templates__row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  flex-wrap: wrap;
  gap: 6px 12px;
  min-width: 0;
}
.t-templates__copy {
  display: grid;
  justify-items: start;
  gap: 6px;
  min-width: 0;
  max-width: 100%;
}
.t-templates__name {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 8px;
  min-width: 0;
  color: var(--color-text-strong);
  font-size: 14px;
  overflow-wrap: anywhere;
}
.t-templates__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
  margin-left: auto;
}
/* The text and the label side by side on a wide screen, one under the other
   on a phone. */
@media (min-width: 900px) {
  .t-template-edit {
    grid-template-columns: minmax(0, 1fr) minmax(0, 480px);
    align-items: start;
  }
}
.t-template-edit__editor {
  height: min(56vh, 480px);
  min-width: 0;
}
.t-template-edit__side {
  display: grid;
  gap: 10px;
  min-width: 0;
}
.t-template-edit__preview {
  display: grid;
  justify-items: center;
  padding: 16px 12px;
  border-radius: 10px;
  background: var(--color-surface-inset);
}
.t-template-edit__empty {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-template-edit__status {
  display: flex;
  align-items: flex-start;
  gap: 6px;
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
  overflow-wrap: anywhere;
}
.t-template-edit__status :deep(svg) {
  flex: none;
  margin-top: 2px;
}
.t-template-edit__status--ok {
  color: var(--color-success, var(--ik-tone-success-fallback));
}
.t-template-edit__status--warning {
  color: var(--color-warning, var(--ik-tone-warning-fallback));
}
.t-template-edit__status--error {
  color: var(--color-danger, var(--ik-tone-danger-fallback));
}
.t-template-edit__help {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.6;
}
</style>
