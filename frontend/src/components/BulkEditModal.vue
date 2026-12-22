<script setup lang="ts">
import { computed, ref, useId, watch } from 'vue'
import {
  Button,
  CardHeader,
  CardRows,
  DateInput,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  Row,
  SegmentedPicker,
  Select,
  TextArea,
  TextInput,
  ToneChip,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import { BOOLEAN_OPTIONS, fieldValueText } from '../lib/fieldValues'
import type {
  BulkEditResult,
  BulkEditSummary,
  ThingBulkEditInput,
  ThingSearch,
  ThingStatus,
} from '../api/contracts'
import {
  type BulkEditForm,
  COLUMN_INPUT,
  EDIT_COLUMNS,
  type EditColumn,
  type FieldEdit,
  changeText,
  editOf,
  emptyForm,
  formProblem,
  isEmptyEdit,
  keptState,
  quantityProblem,
  thingsCount,
} from '../lib/bulkEdit'
import { changedCount } from '../lib/bulkSearch'
import { STATUS_LABELS } from '../lib/things'
import { loadTagLooks } from '../lib/tagLooks'
import TagChip from './TagChip.vue'

// Edit N things: one form over the Things picked (`ids`, in the page's
// order) or every Thing the search finds less those let go (`search`).
// It opens with what they share, asked of the server (a dry run with no
// edit): each field's one value, or "Mixed · keep". A field left alone is
// not sent, so each Thing keeps its own; Set types a value for all of them,
// Clear empties it. Preview asks the server what the edit does, Thing by
// Thing (was → will be), and which Things it cannot be applied to; Apply
// sends the same edit, which the server applies to all of them in one
// transaction, or to none. The page says it in a toast, with Undo.
const props = defineProps<{
  /** How many the bar says are picked. */
  count: number
  ids?: readonly string[] | null
  search?: ThingSearch | null
  excludeIds?: readonly string[]
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ applied: [result: BulkEditResult] }>()

const step = ref<'form' | 'preview'>('form')
const loading = ref(false)
const busy = ref(false)
const failure = ref('')
const loadFailure = ref('')
async function load() {
  loadFailure.value = ''
  loading.value = true
  try {
    const answer = await api.bulkEditThings({ ...selection(props.count), dry_run: true })
    summary.value = answer.summary
    form.value = emptyForm(answer.summary)
  } catch (error) {
    loadFailure.value = requestFailureMessage(error, 'The things could not be read')
  } finally {
    loading.value = false
  }
}
const summary = ref<BulkEditSummary | null>(null)
const form = ref<BulkEditForm>(emptyForm(null))
const preview = ref<BulkEditResult | null>(null)

// What the request names: the ids, or the search with the count to apply to.
function selection(
  count: number,
): Pick<ThingBulkEditInput, 'ids' | 'search' | 'exclude_ids' | 'count'> {
  if (props.search && !props.ids)
    return { search: props.search, exclude_ids: [...(props.excludeIds ?? [])], count }
  return { ids: [...(props.ids ?? [])] }
}

watch(
  show,
  (open) => {
    if (!open) return
    // The tags' chips in their colours and icons, as the Tags page draws them.
    void loadTagLooks()
    step.value = 'form'
    failure.value = ''
    preview.value = null
    summary.value = null
    form.value = emptyForm(null)
    void load()
  },
  { immediate: true },
)

const edit = computed(() => editOf(form.value))
const nothing = computed(() => isEmptyEdit(edit.value))
const problem = computed(() => formProblem(form.value))
// The quantity's reason, said under its box and read with it.
const quantityProblemId = `${useId()}-quantity-problem`
const shared = computed(() => new Map((summary.value?.fields ?? []).map((one) => [one.key, one])))
const label = (key: string) => shared.value.get(key)?.label ?? key
const STATUS_OPTIONS = (Object.keys(STATUS_LABELS) as ThingStatus[]).map((value) => ({
  value,
  label: STATUS_LABELS[value],
}))

function stateOf(key: string, one: FieldEdit | { mode: string }): string {
  if (one.mode === 'clear') return 'Will be cleared'
  if (one.mode === 'set') return 'Will be set'
  const field = shared.value.get(key)
  return keptState(field?.value ?? null, field?.mixed ?? false)
}
function classState(fieldId: string): string {
  const one = form.value.fields[fieldId]
  if (one?.mode === 'clear') return 'Will be cleared'
  if (one?.mode === 'set') return 'Will be set'
  const field = classField(fieldId)
  return keptState(
    field ? fieldValueText(field.type, field.value) || null : null,
    field?.mixed ?? false,
  )
}
function classField(fieldId: string) {
  return summary.value?.classes.flatMap((cls) => cls.fields).find((f) => f.id === fieldId)
}
// A class field's change reads as its page shows it: a date in the account's
// format, a yes/no as Yes or No.
function changeLine(change: { key: string; was: string | null; will_be: string | null }) {
  const field = classField(change.key)
  if (!field) return changeText(change.was, change.will_be)
  const shown = (value: string | null) =>
    value === null ? null : fieldValueText(field.type, value)
  return changeText(shown(change.was), shown(change.will_be))
}
function toggleRemove(tag: string) {
  const at = form.value.removeTags.indexOf(tag)
  if (at >= 0) form.value.removeTags.splice(at, 1)
  else form.value.removeTags.push(tag)
}

async function previewed(): Promise<BulkEditResult> {
  return api.bulkEditThings({ ...selection(props.count), edit: edit.value, dry_run: true })
}

async function ask() {
  busy.value = true
  failure.value = ''
  try {
    preview.value = await previewed()
    step.value = 'preview'
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The edit could not be previewed')
  } finally {
    busy.value = false
  }
}

async function apply() {
  const found = preview.value
  if (!found) return
  busy.value = true
  failure.value = ''
  try {
    const result = await api.bulkEditThings({ ...selection(found.count), edit: edit.value })
    show.value = false
    emit('applied', result)
  } catch (error) {
    // Nothing was changed: said here, and the preview asked again, so it
    // shows the things as they are now (another count found by the search,
    // a Thing the edit can no longer be applied to); Apply goes with that.
    const now = changedCount(error)
    failure.value =
      now === null
        ? requestFailureMessage(error, 'The things could not be edited')
        : `The search finds ${thingsCount(now)} now, not ${found.count}: nothing was changed. The preview below is for the ${thingsCount(now)}.`
    try {
      preview.value = await previewed()
      step.value = 'preview'
    } catch {
      step.value = 'form'
    }
  } finally {
    busy.value = false
  }
}

// What a name template may hold, said under its box.
const TEMPLATE_HINT = '{n} its number here, {name} its name, {asset} its label'

const conflictsLeft = computed(() => preview.value?.more_conflicts ?? 0)
const rowsLeft = computed(() => preview.value?.more_rows ?? 0)
</script>

<template>
  <Modal
    v-model:show="show"
    :title="`Edit ${thingsCount(count)}`"
    size="medium"
    tall
    initial-focus="dialog"
    :busy="busy"
    :dirty="!nothing"
  >
    <div class="t-bulk-edit">
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
      <Loading v-if="loading" compact label="Reading the things…" />

      <template v-else-if="summary && step === 'form'">
        <CardRows class="t-modal-bleed">
          <Row class="t-bulk-edit__field">
            <div class="t-bulk-edit__body">
              <span class="t-line t-strong t-bulk-edit__label">{{ label('name') }}</span>
              <span class="t-meta t-bulk-edit__state">{{ stateOf('name', form.name) }}</span>
              <template v-if="form.name.mode === 'set'">
                <TextInput
                  v-model="form.name.value"
                  :aria-label="label('name')"
                  placeholder="{name} (spare)"
                />
                <span class="t-meta">{{ TEMPLATE_HINT }}</span>
              </template>
            </div>
            <template #trailing>
              <Button
                v-if="form.name.mode === 'keep'"
                variant="quiet"
                size="small"
                :aria-label="`Set ${label('name')}`"
                @click="form.name.mode = 'set'"
                >Set</Button
              >
              <Button
                v-else
                variant="quiet"
                size="small"
                :aria-label="`Keep ${label('name')}`"
                @click="form.name = { mode: 'keep', value: '' }"
                >Keep</Button
              >
            </template>
          </Row>
          <Row class="t-bulk-edit__field">
            <div class="t-bulk-edit__body">
              <span class="t-line t-strong t-bulk-edit__label">{{ label('status') }}</span>
              <span class="t-meta t-bulk-edit__state">{{
                form.status.mode === 'set'
                ? 'Will be set'
                : keptState(
                    shared.get('status')?.value
                      ? STATUS_LABELS[shared.get('status')?.value as ThingStatus]
                      : null,
                    shared.get('status')?.mixed ?? false,
                  )
              }}</span>
              <Select
                v-if="form.status.mode === 'set'"
                v-model="form.status.value"
                :options="STATUS_OPTIONS"
                :aria-label="label('status')"
              />
            </div>
            <template #trailing>
              <Button
                variant="quiet"
                size="small"
                :aria-label="`${form.status.mode === 'set' ? 'Keep' : 'Set'} ${label('status')}`"
                @click="form.status.mode = form.status.mode === 'set' ? 'keep' : 'set'"
                >{{
                  form.status.mode === 'set' ? 'Keep' : 'Set'
                }}</Button
              >
            </template>
          </Row>
          <Row v-for="column in EDIT_COLUMNS" :key="column" class="t-bulk-edit__field">
            <div class="t-bulk-edit__body">
              <span class="t-line t-strong t-bulk-edit__label">{{ label(column) }}</span>
              <span class="t-meta t-bulk-edit__state">{{
                stateOf(column, form.columns[column as EditColumn])
              }}</span>
              <template v-if="form.columns[column].mode === 'set'">
                <TextArea
                  v-if="COLUMN_INPUT[column] === 'notes'"
                  v-model="form.columns[column].value"
                  :aria-label="label(column)"
                  :min-rows="2"
                />
                <DateInput
                  v-else-if="COLUMN_INPUT[column] === 'date'"
                  v-model="form.columns[column].value"
                  :aria-label="label(column)"
                  placeholder="Pick a date"
                />
                <span v-else-if="COLUMN_INPUT[column] === 'money'" class="t-bulk-edit__money">
                  <TextInput
                    v-model="form.columns[column].value"
                    :aria-label="label(column)"
                    inputmode="decimal"
                    placeholder="0.00"
                  />
                  <TextInput
                    v-model="form.currency"
                    aria-label="Currency"
                    maxlength="3"
                    placeholder="Its own"
                  />
                </span>
                <TextInput
                  v-else
                  v-model="form.columns[column].value"
                  :aria-label="label(column)"
                  :type="COLUMN_INPUT[column] === 'url' ? 'url' : 'text'"
                  :inputmode="COLUMN_INPUT[column] === 'number' ? 'numeric' : undefined"
                  :aria-invalid="
                    column === 'quantity' && quantityProblem(form.columns[column].value)
                      ? 'true'
                      : undefined
                  "
                  :aria-describedby="
                    column === 'quantity' && quantityProblem(form.columns[column].value)
                      ? quantityProblemId
                      : undefined
                  "
                />
                <span
                  v-if="column === 'quantity' && quantityProblem(form.columns[column].value)"
                  :id="quantityProblemId"
                  class="t-meta t-bulk-edit__problem"
                  role="alert"
                  >{{
                    quantityProblem(form.columns[column].value)
                  }}</span
                >
              </template>
            </div>
            <template #trailing>
              <template v-if="form.columns[column].mode === 'keep'">
                <Button
                  variant="quiet"
                  size="small"
                  :aria-label="`Set ${label(column)}`"
                  @click="form.columns[column].mode = 'set'"
                  >Set</Button
                >
                <Button
                  variant="quiet"
                  size="small"
                  :aria-label="`Clear ${label(column)}`"
                  @click="form.columns[column].mode = 'clear'"
                  >Clear</Button
                >
              </template>
              <Button
                v-else
                variant="quiet"
                size="small"
                :aria-label="`Keep ${label(column)}`"
                @click="form.columns[column] = { mode: 'keep', value: '' }"
                >Keep</Button
              >
            </template>
          </Row>
        </CardRows>

        <section class="t-bulk-edit__section">
          <CardHeader title="Tags" />
          <div v-if="summary.tags.length" class="t-bulk-edit__tags">
            <span v-for="tag in summary.tags" :key="tag.name" class="t-bulk-edit__tag">
              <!-- A tag to be removed in the danger tone; one kept as its chip shows it elsewhere. -->
              <ToneChip v-if="form.removeTags.includes(tag.name)" tone="danger"
                >{{ tag.name }}
                · {{ tag.count }}</ToneChip
              >
              <TagChip v-else :name="tag.name">{{ tag.name }} · {{ tag.count }}</TagChip>
              <Button
                variant="quiet"
                size="small"
                :aria-label="`${form.removeTags.includes(tag.name) ? 'Keep' : 'Remove'} ${tag.name}`"
                @click="toggleRemove(tag.name)"
                >{{
                  form.removeTags.includes(tag.name) ? 'Keep' : 'Remove'
                }}</Button
              >
            </span>
          </div>
          <TextInput
            v-model="form.addTags"
            aria-label="Add tags"
            placeholder="Add tags, with commas"
          />
        </section>

        <section v-for="cls in summary.classes" :key="cls.id" class="t-bulk-edit__section">
          <CardHeader :title="cls.name" hint="Every one of them carries it" />
          <CardRows class="t-modal-bleed">
            <Row v-for="item in cls.fields" :key="item.id" class="t-bulk-edit__field">
              <div class="t-bulk-edit__body">
                <span class="t-line t-strong t-bulk-edit__label">{{ item.name }}</span>
                <span class="t-meta t-bulk-edit__state">{{ classState(item.id) }}</span>
                <template v-if="form.fields[item.id]?.mode === 'set'">
                  <DateInput
                    v-if="item.type === 'date'"
                    v-model="form.fields[item.id].value"
                    :aria-label="item.name"
                    placeholder="Pick a date"
                  />
                  <Select
                    v-else-if="item.type === 'choice'"
                    :model-value="form.fields[item.id].value || null"
                    :options="item.options.map((option) => ({ value: option, label: option }))"
                    :aria-label="item.name"
                    placeholder="Pick one"
                    @update:model-value="(value) => (form.fields[item.id].value = value ?? '')"
                  />
                  <SegmentedPicker
                    v-else-if="item.type === 'boolean'"
                    v-model="form.fields[item.id].value"
                    :options="[...BOOLEAN_OPTIONS]"
                    :aria-label="item.name"
                    fit="content"
                  />
                  <TextInput
                    v-else
                    v-model="form.fields[item.id].value"
                    :aria-label="item.name"
                    :type="item.type === 'url' ? 'url' : 'text'"
                    :inputmode="item.type === 'number' ? 'decimal' : undefined"
                    :placeholder="item.unit ?? undefined"
                  />
                </template>
              </div>
              <template #trailing>
                <template v-if="form.fields[item.id]?.mode === 'keep'">
                  <Button
                    variant="quiet"
                    size="small"
                    :aria-label="`Set ${item.name}`"
                    @click="form.fields[item.id].mode = 'set'"
                    >Set</Button
                  >
                  <Button
                    variant="quiet"
                    size="small"
                    :aria-label="`Clear ${item.name}`"
                    @click="form.fields[item.id].mode = 'clear'"
                    >Clear</Button
                  >
                </template>
                <Button
                  v-else
                  variant="quiet"
                  size="small"
                  :aria-label="`Keep ${item.name}`"
                  @click="form.fields[item.id] = { mode: 'keep', value: '' }"
                  >Keep</Button
                >
              </template>
            </Row>
          </CardRows>
        </section>
      </template>

      <template v-else-if="preview && step === 'preview'">
        <p class="t-meta">
          {{ thingsCount(preview.count) }}: {{ preview.changing }} change<template
            v-if="preview.unchanged"
            >, {{ preview.unchanged }} already so</template
          >.
        </p>
        <InlineNotice v-if="preview.conflicts.length" tone="error" title="It cannot be applied to">
          <ul class="t-bulk-edit__conflicts">
            <li v-for="one in preview.conflicts" :key="one.id"
              >“{{ one.name }}”: {{ one.message }}</li
            >
            <li v-if="conflictsLeft">and {{ thingsCount(conflictsLeft) }} more</li>
          </ul>
        </InlineNotice>
        <CardRows v-if="preview.rows.length" class="t-modal-bleed">
          <Row v-for="one in preview.rows" :key="one.id">
            <template #leading>
              <ToneChip>{{ one.asset_label || '—' }}</ToneChip>
            </template>
            <span class="t-line t-strong">{{ one.name }}</span>
            <span v-for="change in one.changes" :key="change.key" class="t-meta t-bulk-edit__change"
              ><span class="t-bulk-edit__change-label">{{ change.label }}:</span>
              {{ changeLine(change) }}</span
            >
          </Row>
        </CardRows>
        <p v-if="rowsLeft" class="t-meta">and {{ thingsCount(rowsLeft) }} more</p>
      </template>
    </div>

    <template #footer="{ requestClose }">
      <ModalFooter>
        <template v-if="step === 'form'">
          <Button :disabled="busy" @click="requestClose">Cancel</Button>
          <Button
            variant="primary"
            :disabled="nothing || !!problem || busy || loading"
            :loading="busy"
            @click="ask"
            >Preview</Button
          >
        </template>
        <template v-else>
          <Button :disabled="busy" @click="step = 'form'">Back</Button>
          <Button
            variant="primary"
            :disabled="busy || !preview?.changing || !!preview?.conflicts.length"
            :loading="busy"
            @click="apply"
            >Apply to {{ preview?.count ?? count }}</Button
          >
        </template>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-bulk-edit {
  display: grid;
  gap: 16px;
}
.t-bulk-edit__body {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.t-bulk-edit__money {
  display: grid;
  grid-template-columns: 1fr 96px;
  gap: 8px;
}
.t-bulk-edit__section {
  display: grid;
  gap: 8px;
}
.t-bulk-edit__tags {
  display: flex;
  flex-wrap: wrap;
  gap: 6px 12px;
}
.t-bulk-edit__tag {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}
.t-bulk-edit__conflicts {
  margin: 0;
  padding-left: 18px;
}
.t-bulk-edit__change {
  display: block;
}
.t-bulk-edit__problem {
  color: var(--color-danger, var(--color-error, #ff6b81));
}
.t-bulk-edit__change-label {
  color: var(--color-text-muted);
}
</style>
