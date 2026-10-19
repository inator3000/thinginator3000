<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { NIcon, NInput, NInputNumber } from 'naive-ui'
import { AddOutline, ChevronForwardOutline } from '@vicons/ionicons5'
import {
  ActionButton,
  ActionMenu,
  EmptyState,
  Eyebrow,
  FormField,
  FormSelect,
  FormStack,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ModalFooter,
  PageCard,
  PageShell,
  ResponsiveDrawer,
  SectionHeader,
  SoftButton,
  ToggleField,
  ToneChip,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { FieldType, ThingClass, ThingSummary } from '../../api/contracts'
import ThingAvatar from '../../components/ThingAvatar.vue'
import {
  CLASS_TEMPLATES,
  type ClassDraft,
  classDraftErrors,
  classPayload,
  draftFromClass,
  draftFromTemplate,
  emptyField,
  FIELD_TYPE_LABELS,
  type FieldDraft,
  slotPreview,
} from '../../lib/classes'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()

const classId = computed(() => {
  const id = String(route.params.id ?? '')
  return id === 'new' ? null : id
})
const original = ref<ThingClass | null>(null)
const draft = ref<ClassDraft>({ name: '', description: '', fields: [] })
const saved = ref('')
const allClasses = ref<ThingClass[]>([])
const members = ref<ThingSummary[]>([])
const membersTotal = ref(0)
const loading = ref(false)
const missing = ref(false)
const failure = ref('')
const saving = ref(false)
const touched = ref(false)
const confirmingSave = ref(false)
const deleting = ref(false)
const deleteBusy = ref(false)
const deleteFailure = ref('')
const template = ref('')

const typeOptions = (['text', 'number', 'item'] as FieldType[]).map((value) => ({
  value,
  label: FIELD_TYPE_LABELS[value],
}))
const acceptsOptions = computed(() => [
  { label: 'Any thing', value: '' },
  ...allClasses.value
    .filter((cls) => cls.id !== classId.value)
    .map((cls) => ({ label: cls.name, value: cls.id })),
  ...(classId.value && original.value
    ? [{ label: `${original.value.name} (this class)`, value: classId.value }]
    : []),
])
const acceptsName = (id: string | null) =>
  acceptsOptions.value.find((option) => option.value === (id ?? ''))?.label ?? 'Any thing'

const errors = computed(() => (touched.value ? classDraftErrors(draft.value) : {}))
const dirty = computed(() => JSON.stringify(classPayload(draft.value)) !== saved.value)
const usage = computed(
  () => new Map((original.value?.fields ?? []).map((field) => [field.id, field])),
)
const removedInUse = computed(() => {
  const kept = new Set(draft.value.fields.map((field) => field.id))
  return (original.value?.fields ?? []).filter(
    (field) => !kept.has(field.id) && (field.values_count || field.slotted_count),
  )
})
const subtitle = computed(() => {
  const fields = draft.value.fields
  const required = fields.filter((field) => field.type === 'item' && field.min > 0).length
  const parts = []
  if (original.value) {
    const count = original.value.things_count
    parts.push(count ? `${count} ${count === 1 ? 'thing uses' : 'things use'} it` : 'unused')
  }
  parts.push(`${fields.length} ${fields.length === 1 ? 'field' : 'fields'}`)
  if (required) parts.push(`${required} required ${required === 1 ? 'slot' : 'slots'}`)
  return parts.join(' · ')
})

function remember() {
  saved.value = JSON.stringify(classPayload(draft.value))
}

async function load() {
  loading.value = true
  failure.value = ''
  missing.value = false
  touched.value = false
  try {
    const [list, cls] = await Promise.all([
      api.classes(),
      classId.value ? api.getClass(classId.value) : null,
    ])
    allClasses.value = list.items
    original.value = cls
    draft.value = cls ? draftFromClass(cls) : { name: '', description: '', fields: [] }
    template.value = ''
    remember()
    if (cls) void loadMembers(cls.id)
    else members.value = []
  } catch (error) {
    missing.value = isNotFoundFailure(error)
    failure.value = requestFailureMessage(error, 'This class could not be loaded')
  } finally {
    loading.value = false
  }
}

async function loadMembers(id: string) {
  try {
    const page = await api.listThings({ class_id: id, limit: 12 })
    members.value = page.items
    membersTotal.value = page.total
  } catch {
    members.value = []
  }
}

watch(classId, load, { immediate: true })

function useTemplate(name: string) {
  template.value = name
  const found = CLASS_TEMPLATES.find((item) => item.name === name)
  draft.value = found
    ? draftFromTemplate(found, allClasses.value)
    : { name: '', description: '', fields: [] }
}

function addField() {
  draft.value.fields.push(emptyField())
}

function setType(field: FieldDraft, type: FieldType) {
  field.type = type
  if (type !== 'item') {
    field.min = 0
    field.max = null
    field.accepts = null
  } else {
    field.required = false
    field.unit = ''
  }
}

function fieldMenu(index: number) {
  return [
    { key: 'up', label: 'Move up', disabled: index === 0 },
    { key: 'down', label: 'Move down', disabled: index === draft.value.fields.length - 1 },
    { key: 'delete', label: 'Delete field' },
  ]
}

function onFieldMenu(index: number, key: string | number) {
  const fields = draft.value.fields
  if (key === 'delete') fields.splice(index, 1)
  else if (key === 'up' && index > 0) fields.splice(index - 1, 0, ...fields.splice(index, 1))
  else if (key === 'down' && index < fields.length - 1)
    fields.splice(index + 1, 0, ...fields.splice(index, 1))
}

function usageText(field: FieldDraft): string {
  const known = field.id ? usage.value.get(field.id) : undefined
  if (!known) return ''
  if (known.slotted_count)
    return `${known.slotted_count} ${known.slotted_count === 1 ? 'thing' : 'things'} in it`
  if (known.values_count)
    return `${known.values_count} ${known.values_count === 1 ? 'value' : 'values'}`
  return ''
}

// The server refuses a new type for a field in use; the select says so first.
function typeLocked(field: FieldDraft): boolean {
  const known = field.id ? usage.value.get(field.id) : undefined
  return !!known && !!(known.values_count || known.slotted_count)
}

function requestSave() {
  touched.value = true
  if (Object.keys(classDraftErrors(draft.value)).length) return
  if (removedInUse.value.length) confirmingSave.value = true
  else void save()
}

async function save() {
  saving.value = true
  failure.value = ''
  try {
    const payload = classPayload(draft.value)
    const result = classId.value
      ? await api.updateClass(classId.value, payload)
      : await api.createClass(payload)
    confirmingSave.value = false
    original.value = result
    draft.value = draftFromClass(result)
    remember()
    if (!classId.value) await router.replace(`/classes/${result.id}`)
    else void loadMembers(result.id)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The class could not be saved')
    confirmingSave.value = false
  } finally {
    saving.value = false
  }
}

async function removeClass() {
  if (!original.value) return
  deleteBusy.value = true
  deleteFailure.value = ''
  try {
    await api.deleteClass(original.value.id, original.value.things_count > 0)
    remember()
    deleting.value = false
    await router.replace('/classes')
  } catch (error) {
    deleteFailure.value = requestFailureMessage(error, 'The class could not be deleted')
  } finally {
    deleteBusy.value = false
  }
}

onBeforeRouteLeave(() => {
  if (!dirty.value || saving.value || deleting.value) return true
  return window.confirm('Leave without saving the class?')
})
</script>

<template>
  <PageShell :padding-bottom="48">
    <LoadingState v-if="loading && !original && classId" label="Loading…" />
    <PageCard v-else-if="classId && !original">
      <EmptyState
        :title="missing ? 'This class is gone' : 'Something went wrong'"
        :description="missing ? 'It was deleted, or it was never here.' : failure"
      >
        <template #actions>
          <SoftButton @click="router.push('/classes')">All classes</SoftButton>
        </template>
      </EmptyState>
    </PageCard>

    <template v-else>
      <header class="c-head">
        <div class="c-head__title-block">
          <Eyebrow tone="brand">Class</Eyebrow>
          <h1 class="c-head__title">{{ draft.name.trim() || 'New class' }}</h1>
          <div class="c-head__sub t-muted">{{ subtitle }}</div>
        </div>
        <div class="c-head__actions">
          <ActionButton :loading="saving" :disabled="!!classId && !dirty" @click="requestSave">
            {{ classId ? 'Save changes' : 'Create class' }}
          </ActionButton>
          <ActionMenu
            v-if="original"
            :options="[{ key: 'delete', label: 'Delete class…' }]"
            aria-label="Class actions"
            @select="deleting = true"
          />
        </div>
      </header>

      <InlineNotice v-if="failure" tone="error" class="c-gap">{{ failure }}</InlineNotice>

      <div class="t-cols">
        <div class="t-stack">
          <PageCard v-if="!classId">
            <SectionHeader title="Start from" hint="a starting point you can change" size="sm" />
            <div class="c-templates">
              <button
                v-for="item in CLASS_TEMPLATES"
                :key="item.name"
                type="button"
                class="c-template"
                :class="{ 'c-template--on': template === item.name }"
                @click="useTemplate(item.name)"
              >
                {{ item.name }}
              </button>
              <button
                type="button"
                class="c-template"
                :class="{ 'c-template--on': template === '' }"
                @click="useTemplate('')"
              >
                Blank
              </button>
            </div>
          </PageCard>

          <PageCard>
            <FormStack>
              <FormField label="Name" :error="errors.name" surface>
                <n-input
                  v-model:value="draft.name"
                  maxlength="120"
                  placeholder="Server, Phone, Memory module…"
                  :status="errors.name ? 'error' : undefined"
                />
              </FormField>
              <FormField label="Description" optional surface>
                <n-input
                  v-model:value="draft.description"
                  maxlength="2000"
                  placeholder="What things of this class are"
                />
              </FormField>
            </FormStack>
          </PageCard>

          <PageCard flush>
            <SectionHeader
              title="Fields"
              :hint="String(draft.fields.length)"
              :flush="false"
              size="sm"
            />
            <p v-if="!draft.fields.length" class="t-empty c-pad">
              No fields yet. Text and number fields hold a value; an item slot holds other things (a
              Server's RAM).
            </p>
            <div
              v-for="(field, index) in draft.fields"
              :key="field.key"
              class="c-field"
              :class="{ 'c-field--error': errors[field.key] }"
            >
              <div class="c-field__top">
                <n-input
                  v-model:value="field.name"
                  maxlength="80"
                  placeholder="Field name"
                  class="c-field__name"
                  :status="errors[field.key] ? 'error' : undefined"
                  :aria-label="`Field ${index + 1} name`"
                />
                <FormSelect
                  :value="field.type"
                  :options="typeOptions"
                  :disabled="typeLocked(field)"
                  class="c-field__type"
                  aria-label="Field type"
                  @update:value="(value) => setType(field, value as FieldType)"
                />
                <ActionMenu
                  :options="fieldMenu(index)"
                  aria-label="Field actions"
                  @select="(key) => onFieldMenu(index, key)"
                />
              </div>
              <p v-if="errors[field.key]" class="c-field__error">{{ errors[field.key] }}</p>

              <div v-if="field.type === 'item'" class="c-field__slot">
                <div class="c-field__cell">
                  <span class="c-field__label">Required</span>
                  <n-input-number
                    :value="field.min"
                    :min="0"
                    :max="100"
                    :precision="0"
                    button-placement="both"
                    aria-label="Required count"
                    @update:value="(value) => (field.min = value ?? 0)"
                  />
                </div>
                <div class="c-field__cell">
                  <span class="c-field__label">Max</span>
                  <n-input-number
                    v-model:value="field.max"
                    :min="Math.max(1, field.min)"
                    :max="1000"
                    :precision="0"
                    clearable
                    placeholder="No limit"
                    button-placement="both"
                    aria-label="Maximum count"
                  />
                </div>
                <div class="c-field__cell c-field__cell--wide">
                  <span class="c-field__label">Accepts</span>
                  <FormSelect
                    :value="field.accepts ?? ''"
                    :options="acceptsOptions"
                    filterable
                    aria-label="Accepted class"
                    @update:value="(value) => (field.accepts = value ? String(value) : null)"
                  />
                </div>
              </div>
              <div v-else class="c-field__value">
                <n-input
                  v-if="field.type === 'number'"
                  v-model:value="field.unit"
                  maxlength="16"
                  placeholder="Unit (GB, Hz, W)"
                  class="c-field__unit"
                  aria-label="Unit"
                />
                <ToggleField
                  v-model="field.required"
                  size="small"
                  label="Required"
                  description="Empty shows as needing attention"
                  class="c-field__required"
                />
              </div>

              <p class="c-field__preview">
                <span class="t-dim">A thing sees:</span>
                <span class="t-strong">{{ field.name.trim() || 'this field' }}</span>
                <span class="t-muted">
                  ·
                  {{
                    field.type === 'item'
                      ? `item · ${acceptsName(field.accepts)} · ${slotPreview(field.min, field.max)}`
                      : `${field.type}${field.unit.trim() && field.type === 'number' ? ` · ${field.unit.trim()}` : ''}${field.required ? ' · required' : ''}`
                  }}
                </span>
                <span v-if="usageText(field)" class="c-field__usage t-mono">{{
                  usageText(field)
                }}</span>
              </p>
            </div>
            <InteractiveRow last class="c-add" @activate="addField">
              <template #leading>
                <span class="c-add__plus"
                  ><n-icon :size="16"><AddOutline /></n-icon></span
                >
              </template>
              <span class="t-line t-brand">Add field</span>
            </InteractiveRow>
          </PageCard>
        </div>

        <div class="t-stack">
          <InlineNotice tone="info">
            Only <strong>required</strong> slots draw placeholders on a thing's page; optional empty
            ones fold into one "Not recorded" line. <strong>Accepts</strong> is a soft rule: things
            of that class are offered first, anything else still fits, with a warning. A thing can
            set its own required and max ("this board has 4 DIMM").
          </InlineNotice>
          <PageCard v-if="original" flush>
            <SectionHeader
              title="Things with this class"
              :hint="String(membersTotal)"
              :flush="false"
              size="sm"
            />
            <InteractiveRow
              v-for="(thing, index) in members"
              :key="thing.id"
              :last="index === members.length - 1"
              @activate="router.push(`/things/${thing.id}`)"
            >
              <template #leading><ThingAvatar :name="thing.name" :size="28" /></template>
              <span class="t-line t-strong">{{ thing.name }}</span>
              <template #trailing>
                <span class="t-trail">
                  <ToneChip v-if="thing.missing_required.length" tone="brand" compact>
                    {{ thing.missing_required.length }}
                    missing
                  </ToneChip>
                  <ToneChip v-else tone="success" compact>complete</ToneChip>
                  <n-icon :size="16" class="t-dim"><ChevronForwardOutline /></n-icon>
                </span>
              </template>
            </InteractiveRow>
            <p v-if="!members.length" class="t-empty c-pad">
              No thing has this class yet. Add it from a thing's page.
            </p>
          </PageCard>
        </div>
      </div>

      <ResponsiveDrawer v-model="confirmingSave" title="Remove fields in use?" :width="460">
        <FormStack>
          <p class="c-text">Saving deletes these fields:</p>
          <ul class="c-list">
            <li v-for="field in removedInUse" :key="field.id">
              <strong>{{ field.name }}</strong>
              <span class="t-muted">
                —
                {{
                  field.type === 'item'
                    ? `${field.slotted_count} ${field.slotted_count === 1 ? 'thing leaves' : 'things leave'} the slot and stay inside`
                    : `${field.values_count} ${field.values_count === 1 ? 'value goes' : 'values go'}`
                }}
              </span>
            </li>
          </ul>
        </FormStack>
        <template #footer>
          <ModalFooter>
            <SoftButton @click="confirmingSave = false">Cancel</SoftButton>
            <SoftButton tone="danger" :loading="saving" @click="save">Save and remove</SoftButton>
          </ModalFooter>
        </template>
      </ResponsiveDrawer>

      <ResponsiveDrawer
        v-if="original"
        v-model="deleting"
        :title="`Delete ${original.name}?`"
        :width="460"
      >
        <FormStack>
          <p v-if="original.things_count" class="c-text">
            {{ original.things_count }}
            {{ original.things_count === 1 ? 'thing carries' : 'things carry' }}
            it. They lose its values; things in its slots stay inside them.
          </p>
          <p v-else class="c-text">No thing carries it.</p>
          <InlineNotice v-if="deleteFailure" tone="error">{{ deleteFailure }}</InlineNotice>
        </FormStack>
        <template #footer>
          <ModalFooter>
            <SoftButton @click="deleting = false">Cancel</SoftButton>
            <SoftButton tone="danger" :loading="deleteBusy" @click="removeClass">{{
              original.things_count ? 'Remove from things and delete' : 'Delete'
            }}</SoftButton>
          </ModalFooter>
        </template>
      </ResponsiveDrawer>
    </template>
  </PageShell>
</template>

<style scoped>
.c-head {
  display: grid;
  grid-template-columns: minmax(0, 1fr) auto;
  align-items: start;
  gap: 12px;
  margin-bottom: var(--inator-page-section-gap, 16px);
}
.c-head__title-block {
  display: grid;
  gap: 4px;
  min-width: 0;
  padding-left: 12px;
  border-left: 3px solid var(--color-brand);
}
.c-head__title {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.15;
  overflow-wrap: anywhere;
}
.c-head__sub {
  font-size: 13px;
}
.c-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.c-gap {
  margin-bottom: 12px;
}
.c-pad {
  padding: 4px 16px 14px;
}
.c-templates {
  display: flex;
  flex-wrap: wrap;
  gap: 8px;
}
.c-template {
  padding: 6px 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface-2);
  color: var(--color-text);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
.c-template--on {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
.c-field {
  display: grid;
  gap: 10px;
  padding: 14px 16px;
  border-top: 1px solid var(--color-border);
}
.c-field--error {
  background: rgba(255, 122, 26, 0.05);
}
.c-field__top {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 150px auto;
  align-items: center;
  gap: 8px;
}
.c-field__error {
  margin: -4px 0 0;
  color: var(--color-brand);
  font-size: 12.5px;
}
.c-field__slot {
  display: grid;
  grid-template-columns: auto auto minmax(0, 1fr);
  align-items: end;
  gap: 10px 14px;
}
.c-field__cell {
  display: grid;
  gap: 4px;
  min-width: 0;
}
.c-field__label {
  color: var(--color-text-dim);
  font-size: 11px;
  letter-spacing: 0.05em;
  text-transform: uppercase;
}
.c-field__cell :deep(.n-input-number) {
  width: 136px;
}
.c-field__value {
  display: grid;
  grid-template-columns: 160px minmax(0, 1fr);
  align-items: center;
  gap: 10px 14px;
}
.c-field__value > :only-child {
  grid-column: 1 / -1;
}
.c-field__preview {
  display: flex;
  flex-wrap: wrap;
  align-items: baseline;
  gap: 4px 6px;
  margin: 0;
  padding: 6px 10px;
  border: 1px dashed var(--color-border);
  border-radius: 8px;
  font-size: 12.5px;
}
.c-field__usage {
  margin-left: auto;
  color: var(--color-text-dim);
  font-size: 11.5px;
}
.c-add {
  border-top: 1px solid var(--color-border);
}
.c-add__plus {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px dashed var(--color-brand);
  border-radius: 9px;
  color: var(--color-brand);
}
.c-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
.c-list {
  display: grid;
  gap: 6px;
  margin: 0;
  padding-left: 18px;
  font-size: 14px;
}
@media (max-width: 600px) {
  .c-field__top {
    grid-template-columns: minmax(0, 1fr) auto;
  }
  .c-field__type {
    grid-column: 1;
    grid-row: 2;
  }
  .c-field__slot {
    grid-template-columns: auto minmax(0, 1fr);
  }
  .c-field__cell--wide {
    grid-column: 1 / -1;
  }
  .c-field__value {
    grid-template-columns: minmax(0, 1fr);
  }
}
@media (max-width: 767px) {
  .c-head {
    grid-template-columns: minmax(0, 1fr);
  }
  .c-head__actions {
    grid-row: 1;
    justify-self: end;
  }
  .c-head__title {
    font-size: 22px;
  }
}
</style>
