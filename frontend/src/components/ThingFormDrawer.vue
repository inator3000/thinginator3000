<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NDatePicker, NInput, NInputNumber, NSelect } from 'naive-ui'
import {
  ActionButton,
  FormField,
  FormSelect,
  FormStack,
  InlineNotice,
  ModalFooter,
  ResponsiveDrawer,
  SegmentedPicker,
  SoftButton,
  ToggleField,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { Thing, ThingClass, ThingRef, ThingStatus } from '../api/contracts'
import { STATUS_LABELS } from '../lib/things'
import {
  createPayload,
  draftErrors,
  draftFrom,
  emptyDraft,
  patchPayload,
  type ThingDraft,
} from '../lib/thingForm'

const props = withDefaults(
  defineProps<{
    /** The Thing being edited; none to add one. */
    thing?: Thing | null
    /** Where a new Thing goes ("Add inside"); none lets the form pick a place. */
    parent?: ThingRef | null
    /** Start values for a new Thing (the dashboard's quick add passes the name). */
    initial?: Partial<ThingDraft>
  }>(),
  { thing: null, parent: null, initial: () => ({}) },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [thing: Thing] }>()

const draft = ref<ThingDraft>(emptyDraft())
const parentId = ref<string | null>(null)
const saving = ref(false)
const failure = ref('')
const touched = ref(false)
const tagOptions = ref<{ label: string; value: string }[]>([])
const placeOptions = ref<{ label: string; value: string }[]>([])
const classes = ref<ThingClass[]>([])
const classIds = ref<string[]>([])
const fieldValues = ref<Record<string, string>>({})
// The label a new Thing gets when the field is left empty.
const nextAsset = ref('')

const editing = computed(() => !!props.thing)
const title = computed(() =>
  editing.value
    ? `Edit ${props.thing?.name}`
    : props.parent
      ? `Add inside ${props.parent.name}`
      : 'Add thing',
)
const errors = computed(() => (touched.value ? draftErrors(draft.value) : {}))
const classOptions = computed(() =>
  classes.value.map((cls) => ({ label: cls.name, value: cls.id })),
)
// A new Thing's classes show their text and number fields at once.
const classFields = computed(() =>
  editing.value
    ? []
    : classIds.value.flatMap((id) =>
        (classes.value.find((cls) => cls.id === id)?.fields ?? [])
          .filter((field) => field.type !== 'item')
          .map((field) => ({ ...field, className: cls(id) })),
      ),
)
const removedClasses = computed(() =>
  (props.thing?.classes ?? []).filter((applied) => !classIds.value.includes(applied.id)),
)
function cls(id: string): string {
  return classes.value.find((item) => item.id === id)?.name ?? ''
}
const statusOptions = (['owned', 'wanted', 'gone'] as ThingStatus[]).map((value) => ({
  value,
  label: STATUS_LABELS[value],
}))

async function loadNextAsset() {
  try {
    nextAsset.value = (await api.nextAssetId()).asset_label ?? ''
  } catch {
    // Only the placeholder goes; the server still hands out the number.
  }
}

async function loadChoices() {
  try {
    const [tags, tree, classList] = await Promise.all([
      api.tags(),
      editing.value || props.parent ? null : api.placeTree(),
      api.classes(),
    ])
    tagOptions.value = tags.map((tag) => ({ label: tag.name, value: tag.name }))
    classes.value = classList.items
    if (tree) {
      const names = new Map(tree.items.map((node) => [node.id, node]))
      const label = (id: string) => {
        const parts: string[] = []
        for (
          let node = names.get(id);
          node;
          node = node.parent_id ? names.get(node.parent_id) : undefined
        ) {
          parts.unshift(node.name)
        }
        return parts.join(' › ')
      }
      placeOptions.value = [
        { label: 'Not in a place', value: '' },
        ...tree.items.map((node) => ({ label: label(node.id), value: node.id })),
      ]
    }
  } catch {
    // The pickers stay empty; typing a tag still works.
  }
}

watch(show, (open) => {
  if (!open) return
  failure.value = ''
  touched.value = false
  draft.value = props.thing ? draftFrom(props.thing) : emptyDraft(props.initial)
  parentId.value = props.thing ? props.thing.parent_id : (props.parent?.id ?? null)
  classIds.value = props.thing ? props.thing.classes.map((applied) => applied.id) : []
  fieldValues.value = {}
  nextAsset.value = ''
  void loadChoices()
  if (!props.thing) void loadNextAsset()
})

async function save() {
  touched.value = true
  if (Object.keys(draftErrors(draft.value)).length) return
  saving.value = true
  failure.value = ''
  // On edit a Save is several requests; once one has landed the page must show
  // the server's Thing even if a later one fails, and a retry diffs against it.
  let landed: Thing | null = null
  try {
    let saved: Thing
    if (props.thing) {
      saved = await api.updateThing(props.thing.id, patchPayload(draft.value, props.thing))
      landed = saved
      const wanted = [...classIds.value]
      for (const applied of saved.classes.filter((cls) => !wanted.includes(cls.id))) {
        saved = await api.removeClass(saved.id, applied.id)
        landed = saved
      }
      for (const id of wanted.filter((id) => !saved.classes.some((cls) => cls.id === id))) {
        saved = await api.applyClass(saved.id, id)
        landed = saved
      }
    } else {
      saved = await api.createThing({
        ...createPayload(draft.value, parentId.value || null),
        class_ids: classIds.value,
        field_values: classFields.value
          .filter((field) => fieldValues.value[field.id]?.trim())
          .map((field) => ({ field_id: field.id, value: fieldValues.value[field.id]!.trim() })),
      })
    }
    emit('saved', saved)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The thing could not be saved')
    if (landed) emit('saved', landed)
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <ResponsiveDrawer v-model="show" :title="title" :width="560" height-preset="viewport">
    <form class="t-form" @submit.prevent="save">
      <FormStack>
        <div class="t-form__name">
          <FormField label="Name" :error="errors.name" surface>
            <n-input
              v-model:value="draft.name"
              placeholder="Sony A7 III, Garage, Box of cables…"
              maxlength="200"
              :status="errors.name ? 'error' : undefined"
            />
          </FormField>
          <FormField
            label="Asset ID"
            optional
            :error="errors.asset"
            :hint="editing ? 'Empty: no label number' : 'Empty: the next free number'"
            surface
          >
            <n-input
              v-model:value="draft.asset"
              class="t-form__asset"
              :placeholder="editing ? '000-000' : nextAsset || '000-001'"
              inputmode="numeric"
              maxlength="12"
              :status="errors.asset ? 'error' : undefined"
            />
          </FormField>
        </div>
        <FormField v-if="!editing && !parent" label="Where it lives" optional surface>
          <FormSelect
            :value="parentId ?? ''"
            :options="placeOptions"
            filterable
            aria-label="Where it lives"
            @update:value="(value) => (parentId = value ? String(value) : null)"
          />
        </FormField>
        <FormField
          label="Classes"
          optional
          hint="Templates: a Server gets CPU, RAM and PSU slots"
          surface
        >
          <n-select
            v-model:value="classIds"
            multiple
            filterable
            :options="classOptions"
            placeholder="Server, Phone, Display…"
          />
        </FormField>
        <InlineNotice v-if="removedClasses.length" tone="warning">
          Removing {{ removedClasses.map((item) => item.name).join(', ') }} drops
          {{ removedClasses.length === 1 ? 'its' : 'their' }}
          values; things in
          {{ removedClasses.length === 1 ? 'its' : 'their' }}
          slots stay inside.
        </InlineNotice>
        <div v-if="classFields.length" class="t-form__grid">
          <FormField
            v-for="field in classFields"
            :key="field.id"
            :label="field.unit ? `${field.name} (${field.unit})` : field.name"
            :optional="!field.required"
            :hint="classIds.length > 1 ? field.className : ''"
            surface
          >
            <n-input
              v-model:value="fieldValues[field.id]"
              :inputmode="field.type === 'number' ? 'decimal' : 'text'"
              :placeholder="field.type === 'number' ? '0' : ''"
              maxlength="2000"
            />
          </FormField>
        </div>
        <FormField label="Status" group>
          <SegmentedPicker v-model="draft.status" :options="statusOptions" aria-label="Status" />
        </FormField>
        <ToggleField
          v-model="draft.is_place"
          label="It is a place"
          description="A room, shelf or box: it shows under Places."
        />

        <div class="t-form__grid">
          <FormField label="Manufacturer" optional surface>
            <n-input v-model:value="draft.manufacturer" maxlength="200" placeholder="Sony" />
          </FormField>
          <FormField label="Model" optional surface>
            <n-input v-model:value="draft.model" maxlength="200" placeholder="ILCE-7M3" />
          </FormField>
          <FormField label="Serial number" optional surface>
            <n-input v-model:value="draft.serial_number" maxlength="200" />
          </FormField>
          <FormField label="Quantity" :error="errors.quantity" surface>
            <n-input-number v-model:value="draft.quantity" :min="1" :precision="0" />
          </FormField>
        </div>

        <div class="t-form__grid">
          <FormField label="Bought on" optional surface>
            <n-date-picker
              v-model:formatted-value="draft.purchased_at"
              type="date"
              value-format="yyyy-MM-dd"
              clearable
            />
          </FormField>
          <FormField label="Shop" optional surface>
            <n-input v-model:value="draft.vendor" maxlength="200" />
          </FormField>
          <FormField label="Price" optional :error="errors.price" surface>
            <n-input v-model:value="draft.price" inputmode="decimal" placeholder="0.00" />
          </FormField>
          <FormField label="Currency" :error="errors.currency" surface>
            <n-input v-model:value="draft.currency" maxlength="3" placeholder="EUR" />
          </FormField>
          <FormField label="Warranty until" optional surface>
            <n-date-picker
              v-model:formatted-value="draft.warranty_until"
              type="date"
              value-format="yyyy-MM-dd"
              clearable
            />
          </FormField>
        </div>

        <FormField label="Tags" optional surface>
          <n-select
            v-model:value="draft.tags"
            multiple
            filterable
            tag
            :options="tagOptions"
            placeholder="Type a tag and press Enter"
          />
        </FormField>
        <FormField label="Notes" optional surface>
          <n-input
            v-model:value="draft.notes"
            type="textarea"
            :autosize="{ minRows: 3, maxRows: 8 }"
          />
        </FormField>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer>
      <ModalFooter>
        <SoftButton @click="show = false">Cancel</SoftButton>
        <ActionButton :loading="saving" @click="save">{{
          editing ? 'Save' : 'Add thing'
        }}</ActionButton>
      </ModalFooter>
    </template>
  </ResponsiveDrawer>
</template>

<style scoped>
.t-form__name {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 11rem;
  gap: 12px;
}
.t-form__asset :deep(input) {
  font-family: 'JetBrains Mono', ui-monospace, monospace;
}
.t-form__grid {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
.t-form__grid :deep(.n-date-picker),
.t-form__grid :deep(.n-input-number) {
  width: 100%;
}
@media (max-width: 480px) {
  .t-form__name,
  .t-form__grid {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
