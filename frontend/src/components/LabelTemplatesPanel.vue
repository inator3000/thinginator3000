<script setup lang="ts">
import { computed, defineAsyncComponent, ref, shallowRef, watch } from 'vue'
import {
  Button,
  CardRows,
  Field,
  FormGrid,
  Icon,
  InlineNotice,
  Loading,
  Row,
  RowTile,
  Select,
  ToneChip,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { LabelTemplate } from '../api/contracts'
import { loadDataFormat } from '../lib/dataFormat'
import { BUILTIN_TEMPLATES, type BuiltinId, builtinTemplate } from '../lib/niimbot/builtins'
import { labelContent, type LabelThing } from '../lib/niimbot/content'
import {
  D11_H,
  type LabelContent,
  LabelTooSmallError,
  loadLabelFonts,
  NIIMBOT_LABEL_SIZES,
  type PrinterGeometry,
  printableMm,
  renderTemplate,
} from '../lib/niimbot/label'
import {
  applyLabelTemplates,
  BUILTIN,
  DEFAULT_REF,
  dropLabelTemplate,
  keepLabelTemplate,
  templateChoices,
  useLabelTemplates,
} from '../lib/niimbot/templateStore'
import { firstProblem, lineOf, pastThePrinter, readTemplateText } from '../lib/niimbot/templateText'
import { inWrittenOrder, type LabelMm, sizeKey, templateDefinition } from '../lib/niimbot/templates'
import { useNiimbotSettings } from '../lib/niimbot/settings'
import { thingCodeUrl } from '../lib/thingCodes'
import LabelTemplatePreview from './LabelTemplatePreview.vue'

// Label templates, the Labels page's Templates: the built-in ones (read-only,
// Duplicate makes one of the workspace's from one, drawn for the label size
// in use) and the workspace's own, which owners and editors write as YAML,
// with the label drawn beside it as it prints (the print's own renderer) and
// a line saying whether it fits or where it does not. Each label size's
// default (what a print starts with) is chosen here too. Viewers see it all
// and print with it, and change nothing. Leaving a template with changes not
// saved (Back, another tab, another page) asks first: `confirmLeave`.
const props = withDefaults(
  defineProps<{
    canEdit: boolean
    /** The label size in use: what a built-in template is shown and duplicated for (the print's, by default). */
    size?: LabelMm | null
    printer?: PrinterGeometry
    /** The first label being printed, for the preview; a made-up Thing otherwise. */
    sample?: LabelContent | null
  }>(),
  { size: null, printer: () => D11_H, sample: null },
)
const emit = defineEmits<{ saved: [template: LabelTemplate] }>()
const toast = useToast()
const confirmAction = useConfirmAction()
const templates = useLabelTemplates()
const printSettings = useNiimbotSettings()
const size = computed<LabelMm>(() => props.size ?? printSettings.size.value)

const CodeEditor = defineAsyncComponent({
  loader: () => import('@inator/ui-kit/code-editor').then((module) => module.CodeEditor),
  loadingComponent: Loading,
})

const STARTER = `name: Shelf label
size: ${sizeKey(size.value)}
items:
  - qrcode: {x: 0, y: 0, size: 12}
  - text: "{name}"
    x: 13
    y: 1
    font: 9
    lines: 2
  - text: "{code} · {place}"
    x: 13
    y: 8
    font: 7
`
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
    const at = [...(now.spec.where[small.item] ?? []), 'qrcode', 'size']
    return {
      tone: 'error',
      line: lineOf(text.value, at, codec.value, now.definition),
      text: `a QR code this small does not scan: give it ${small.needMm} mm or more`,
    }
  }
  const [past] = pastThePrinter(now.spec, printable.value)
  if (past && codec.value)
    return {
      tone: 'warning',
      line: lineOf(text.value, past.at, codec.value, now.definition),
      text: past.message,
    }
  return { tone: 'ok', line: null, text: `fits · ${sizeName(now.spec.size)}` }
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
  startText.value = id ? yaml : ''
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
const HELP_FIELDS = ['{code}', '{name}', '{place}', '{class}', '{bought}', '{field:Name}']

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

async function back() {
  if (!(await confirmLeave())) return
  view.value = 'list'
  failure.value = ''
}

/** Whether to leave the template being edited: yes when nothing would be lost, else as answered. */
async function confirmLeave(): Promise<boolean> {
  if (!dirty.value) return true
  const yes = await confirmAction({
    title: 'Discard the changes?',
    content: `The changes to “${editing.value.title}” are not saved.`,
    confirmLabel: 'Discard',
    tone: 'danger',
  })
  if (yes) startText.value = text.value
  return yes
}
defineExpose({ confirmLeave })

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
      'The template goes for everyone in this workspace. A label size it was the default of starts with “QR + code” again.',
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

// Each label size's default.
const defaultSizes = computed<LabelMm[]>(() => {
  const rolls = NIIMBOT_LABEL_SIZES.map((one) => ({ across: one.across, along: one.along }))
  const key = sizeKey(size.value)
  return rolls.some((one) => sizeKey(one) === key) ? rolls : [...rolls, size.value]
})
const settingDefault = ref('')
function defaultOf(size: LabelMm) {
  const ref = templates.defaults[sizeKey(size)]
  return ref && templateChoices(size).some((one) => one.ref === ref) ? ref : DEFAULT_REF
}
function choicesFor(size: LabelMm) {
  return templateChoices(size).map((one) => ({ value: one.ref, label: one.name }))
}
async function setDefault(size: LabelMm, value: string | number | null) {
  if (typeof value !== 'string' || value === defaultOf(size)) return
  const key = sizeKey(size)
  settingDefault.value = key
  try {
    applyLabelTemplates(
      await api.setLabelTemplateDefault(key, value === DEFAULT_REF ? null : value),
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The default could not be changed'))
  } finally {
    settingDefault.value = ''
  }
}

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
  <section class="t-templates-panel" aria-labelledby="t-templates-title">
    <header class="t-templates-panel__head">
      <div class="t-templates-panel__title">
        <h2 id="t-templates-title">{{ title }}</h2>
        <p>{{ subtitle }}</p>
      </div>
      <div v-if="view === 'list'" class="t-templates-panel__actions">
        <Button v-if="canEdit && !loading" variant="primary" @click="create">New template</Button>
      </div>
      <div v-else class="t-templates-panel__actions">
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
      </div>
    </header>
    <Loading v-if="loading" label="Loading…" />
    <div v-else-if="view === 'list'" class="t-templates">
      <InlineNotice v-if="templates.status === 'failed'" tone="warning">
        The workspace’s own templates could not be read; the built-in ones are here.
      </InlineNotice>
      <CardRows :keys="false" aria-label="Templates">
        <Row v-for="one in builtinRows" :key="one.ref">
          <template #leading>
            <RowTile><Icon name="tag" /></RowTile>
          </template>
          <div class="t-templates__row">
            <div class="t-templates__copy">
              <strong>{{ one.name }}</strong>
              <ToneChip compact tone="neutral">Built-in</ToneChip>
            </div>
            <div class="t-templates__actions">
              <Button size="small" variant="quiet" @click="viewBuiltin(one.id)">View</Button>
              <Button v-if="canEdit" size="small" variant="soft" @click="duplicateBuiltin(one.id)">
                Duplicate
              </Button>
            </div>
          </div>
        </Row>
        <Row v-for="one in templates.items" :key="one.id">
          <template #leading>
            <RowTile><Icon name="tag" /></RowTile>
          </template>
          <div class="t-templates__row">
            <div class="t-templates__copy">
              <strong>{{ one.name }}</strong>
              <ToneChip compact tone="info">{{ one.size.replace('x', ' × ') }} mm</ToneChip>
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
      <section class="t-templates__defaults" aria-labelledby="t-templates-defaults">
        <h3 id="t-templates-defaults">The print starts with</h3>
        <p>
          For each label size, for everyone in this workspace. A device that printed a size before
          starts with what it printed last.
        </p>
        <FormGrid>
          <Field v-for="size in defaultSizes" :key="sizeKey(size)" :label="sizeName(size)">
            <Select
              :model-value="defaultOf(size)"
              :options="choicesFor(size)"
              :disabled="!canEdit || settingDefault === sizeKey(size)"
              :aria-label="`Default template for ${sizeName(size)}`"
              @update:model-value="setDefault(size, $event)"
            />
          </Field>
        </FormGrid>
      </section>
      <InlineNotice v-if="failure" tone="error" role="alert" :message="failure" />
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
  </section>
</template>

<style scoped>
.t-templates-panel {
  display: grid;
  gap: 16px;
  min-width: 0;
}
.t-templates-panel__head {
  display: flex;
  flex-wrap: wrap;
  align-items: flex-start;
  justify-content: space-between;
  gap: 10px 16px;
}
.t-templates-panel__title {
  min-width: 0;
}
.t-templates-panel__title h2 {
  margin: 0;
  color: var(--color-text-strong);
  font-size: 16px;
  overflow-wrap: anywhere;
}
.t-templates-panel__title p {
  margin: 2px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-templates-panel__actions {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
  margin-left: auto;
}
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
.t-templates__defaults h3 {
  margin: 0;
  color: var(--color-text-strong);
  font-size: 14px;
}
.t-templates__defaults p {
  margin: 2px 0 10px;
  color: var(--color-text-muted);
  font-size: 13px;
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
