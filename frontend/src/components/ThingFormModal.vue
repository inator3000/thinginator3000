<script setup lang="ts">
import { computed, ref, useTemplateRef, watch } from 'vue'
import { NDatePicker, NInput, NInputNumber, NSelect } from 'naive-ui'
import {
  ActionButton,
  FormField,
  FormSelect,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SegmentedPicker,
  SoftButton,
  ToggleField,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type {
  BuiltinBlock,
  FieldValueInput,
  Thing,
  ThingClass,
  ThingRef,
  ThingStatus,
} from '../api/contracts'
import { clearedText, clearedValues, purchaseShownOnCreate, withoutBlocks } from '../lib/builtin'
import { currencyOptions } from '../lib/currency'
import { STATUS_LABELS } from '../lib/things'
import {
  createPayload,
  draftErrors,
  draftFrom,
  emptyDraft,
  patchPayload,
  type ThingDraft,
  type ThingFormFocus,
} from '../lib/thingForm'
import { useSettingsStore } from '../stores/settings'
import ClassFieldInput from './ClassFieldInput.vue'
import FormBlock from './FormBlock.vue'

const props = withDefaults(
  defineProps<{
    /** The Thing being edited; none to add one. */
    thing?: Thing | null
    /** Where a new Thing goes ("Add inside"); none lets the form pick a place. */
    parent?: ThingRef | null
    /** Start values for a new Thing (the dashboard's quick add passes the name). */
    initial?: Partial<ThingDraft>
    /** A card's pencil: open at this field's section and focus the field. */
    focus?: ThingFormFocus | null
  }>(),
  { thing: null, parent: null, initial: () => ({}), focus: null },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [thing: Thing] }>()

const settings = useSettingsStore()
const draft = ref<ThingDraft>(emptyDraft(settings.defaultCurrency))
// Set when the user picks a currency: the workspace's default, read late, then leaves it alone.
const currencyPicked = ref(false)
const currencyChoices = computed(() => currencyOptions(draft.value.currency))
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
const errors = computed(() => (touched.value ? formErrors() : {}))
// Only the built-in classes the Thing shows. A new place starts without
// Purchase & warranty; set as the form opens and as "It is a place" flips,
// never while a purchase field is being typed in.
const detailsShown = computed(() => props.thing?.details_shown ?? true)
const newPurchaseShown = ref(true)
const purchaseShown = computed(() =>
  props.thing ? props.thing.purchase_shown : newPurchaseShown.value,
)
watch(
  () => draft.value.is_place,
  () => {
    newPurchaseShown.value = purchaseShownOnCreate(draft.value)
  },
)
const classOptions = computed(() =>
  classes.value.map((cls) => ({ label: cls.name, value: cls.id })),
)
// Details or Purchase & warranty taken off with its ×: Save removes it.
const removed = ref<Record<BuiltinBlock, boolean>>({ details: false, purchase: false })

type FormField = { id: string; name: string; type: string; unit?: string | null; required: boolean }
// The workspace's custom fields of each built-in class, after its own fields;
// the values they hold now; the built-in fields its pages leave out.
const builtinFields = ref<Record<BuiltinBlock, FormField[]>>({ details: [], purchase: [] })
const builtinStored = ref<Record<string, string>>({})
const hiddenColumns = ref<string[]>([])
const shows = (column: string) => !hiddenColumns.value.includes(column)
const blockShown = (block: BuiltinBlock) =>
  (block === 'details' ? detailsShown.value : purchaseShown.value) && !removed.value[block]
const customFilled = (block: BuiltinBlock) =>
  builtinFields.value[block].filter((field) => fieldValues.value[field.id]?.trim()).length
type FormClass = {
  id: string
  name: string
  /** Its text and number fields, filled in the form. */
  fields: FormField[]
  /** Its item fields: slots, filled on the Thing's page. */
  slots: string[]
  /** The values it holds now; none for a class this form adds. */
  stored: Record<string, string>
  /** Things in its slots, which leave them when it goes. */
  inSlots: number
  applied: boolean
}
// One block per class: those the Thing carries, in their order, then those
// picked here. A carried class taken off folds until Save; one picked here just goes.
const formClasses = computed<FormClass[]>(() => {
  const applied: FormClass[] = (props.thing?.applied_classes ?? []).map((block) => ({
    id: block.id,
    name: block.name,
    fields: block.fields.filter((field) => field.type !== 'item'),
    slots: block.fields.filter((field) => field.type === 'item').map((field) => field.name),
    stored: Object.fromEntries(
      block.fields.filter((field) => field.value !== null).map((field) => [field.id, field.value!]),
    ),
    inSlots: block.fields.reduce((sum, field) => sum + (field.slot?.count ?? 0), 0),
    applied: true,
  }))
  const picked = classIds.value
    .filter((id) => !applied.some((block) => block.id === id))
    .flatMap((id) => {
      const found = classes.value.find((item) => item.id === id)
      return found
        ? [
            {
              id,
              name: found.name,
              fields: found.fields.filter((field) => field.type !== 'item'),
              slots: found.fields
                .filter((field) => field.type === 'item')
                .map((field) => field.name),
              stored: {},
              inSlots: 0,
              applied: false,
            },
          ]
        : []
    })
  return [...applied, ...picked]
})
const kept = (block: FormClass) => classIds.value.includes(block.id)

function classCleared(block: FormClass): string {
  const values = block.fields.filter((field) => fieldValues.value[field.id]?.trim()).length
  const parts = [clearedValues(values)]
  if (block.inSlots)
    parts.push(
      `${block.inSlots} ${block.inSlots === 1 ? 'thing leaves' : 'things leave'} its slots`,
    )
  return parts.filter(Boolean).join(' · ')
}

function removeClassBlock(id: string) {
  classIds.value = classIds.value.filter((item) => item !== id)
}

function undoClassBlock(id: string) {
  if (!classIds.value.includes(id)) classIds.value = [...classIds.value, id]
}

function classChanges(applied: string[]) {
  const remove = applied.filter((id) => !classIds.value.includes(id))
  const add = classIds.value.filter((id) => !applied.includes(id))
  return {
    ...(remove.length ? { remove_class_ids: remove } : {}),
    ...(add.length ? { add_class_ids: add } : {}),
  }
}

// The class values Save sends: those changed, of the classes the Thing keeps
// and of the built-in classes it shows.
function changedValues(): FieldValueInput[] {
  const changed = (fields: FormField[], stored: Record<string, string>) =>
    fields
      .filter((field) => (fieldValues.value[field.id] ?? '').trim() !== (stored[field.id] ?? ''))
      .map((field) => ({
        field_id: field.id,
        value: fieldValues.value[field.id]?.trim() || null,
      }))
  return [
    ...(['details', 'purchase'] as const)
      .filter(blockShown)
      .flatMap((block) => changed(builtinFields.value[block], builtinStored.value)),
    ...formClasses.value.filter(kept).flatMap((block) => changed(block.fields, block.stored)),
  ]
}

// The problems of what Save sends: a folded block's fields are cleared, not checked.
function formErrors(): ReturnType<typeof draftErrors> {
  const found = draftErrors(draft.value)
  if (removed.value.details) delete found.quantity
  if (removed.value.purchase) {
    delete found.price
    delete found.currency
  }
  return found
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
    const [tags, tree, classList, builtins] = await Promise.all([
      api.tags(),
      editing.value || props.parent ? null : api.placeTree(),
      api.classes(),
      // An edited Thing brings its own; a new one takes the workspace's, or
      // without them the form offers the built-in fields alone.
      editing.value ? null : api.builtinClasses().catch(() => null),
    ])
    tagOptions.value = tags.map((tag) => ({ label: tag.name, value: tag.name }))
    classes.value = classList.items
    if (builtins) {
      for (const cls of builtins.items) builtinFields.value[cls.key] = cls.custom_fields
      hiddenColumns.value = builtins.items.flatMap((cls) =>
        cls.fields.filter((field) => field.hidden).map((field) => field.key),
      )
    }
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

const form = useTemplateRef<HTMLFormElement>('form')
const flashing = ref<string | null>(null)
let flashTimer: ReturnType<typeof setTimeout> | undefined

// Brings the asked-for field's section into view, heading first, and focuses
// the field, the section lit for a moment. Runs once the form is in and again when the modal has opened,
// after naive's own first-control focus.
function focusField() {
  const target = props.focus
  const field = target ? form.value?.querySelector<HTMLElement>(`[data-focus="${target}"]`) : null
  if (!target || !field) return
  // A date picker's box takes focus as Tab gives it: ringed, its calendar shut.
  field
    .querySelector<HTMLElement>('.n-input[tabindex="0"], input, textarea')
    ?.focus({ preventScroll: true })
  const area = field.closest<HTMLElement>('[data-section]')
  ;(area ?? field).scrollIntoView({ block: 'start' })
  field.scrollIntoView({ block: 'nearest' })
  if (flashing.value === null) {
    flashing.value = area?.dataset.section ?? null
    clearTimeout(flashTimer)
    flashTimer = setTimeout(() => (flashing.value = null), 1600)
  }
}

// The modal opens under a resting pointer: whatever field lands there would
// show naive's hover border, the same colour as focus, next to the field the
// form focused. Hover shows once the pointer really moves. Temporary, for this
// form only, until the kit owns it for every modal (ui-kit #109).
const pointerMoved = ref(false)
function onPointerMove(event: PointerEvent) {
  if (event.movementX || event.movementY) pointerMoved.value = true
}

function pickCurrency(value: string | number | null) {
  if (typeof value !== 'string') return
  draft.value.currency = value
  currencyPicked.value = true
}

watch(show, (open) => {
  if (!open) {
    flashing.value = null
    return
  }
  pointerMoved.value = false
  failure.value = ''
  touched.value = false
  draft.value = props.thing
    ? draftFrom(props.thing, settings.defaultCurrency)
    : emptyDraft(settings.defaultCurrency, props.initial)
  newPurchaseShown.value = purchaseShownOnCreate(draft.value)
  currencyPicked.value = false
  void settings.load().then(() => {
    if (currencyPicked.value || (props.thing && props.thing.currency)) return
    if (!props.thing && props.initial.currency) return
    const untouched = !dirty.value
    draft.value.currency = settings.defaultCurrency
    // The workspace's currency arriving late is not a change of the user's.
    if (untouched) opened.value = snapshot()
  })
  parentId.value = props.thing ? props.thing.parent_id : (props.parent?.id ?? null)
  classIds.value = props.thing ? props.thing.applied_classes.map((applied) => applied.id) : []
  builtinFields.value = {
    details: props.thing?.builtin_fields.details ?? [],
    purchase: props.thing?.builtin_fields.purchase ?? [],
  }
  builtinStored.value = Object.fromEntries(
    [
      ...(props.thing?.builtin_fields.details ?? []),
      ...(props.thing?.builtin_fields.purchase ?? []),
    ]
      .filter((field) => field.value !== null)
      .map((field) => [field.id, field.value as string]),
  )
  hiddenColumns.value = props.thing ? [...props.thing.hidden_fields] : []
  fieldValues.value = Object.fromEntries([
    ...Object.entries(builtinStored.value),
    ...(props.thing?.applied_classes ?? []).flatMap((block) =>
      block.fields
        .filter((field) => field.type !== 'item')
        .map((field) => [field.id, field.value ?? '']),
    ),
  ])
  removed.value = { details: false, purchase: false }
  opened.value = snapshot()
  nextAsset.value = ''
  void loadChoices()
  if (!props.thing) void loadNextAsset()
})
// The modal builds the form a tick after it opens, and naive's focus trap
// takes focus as it mounts: the field takes it back right after that.
watch(form, (element) => {
  if (element && show.value) setTimeout(focusField, 0)
})

// What the user can change, as the form opened: Escape, the mask, a swipe or
// Cancel ask before throwing a change away (the kit's ModalCard `dirty`).
function snapshot() {
  return JSON.stringify([
    draft.value,
    parentId.value,
    classIds.value,
    // As Save sees them: a field typed into and emptied again is no change.
    Object.fromEntries(
      Object.entries(fieldValues.value)
        .map(([id, value]) => [id, value.trim()])
        .filter(([, value]) => value),
    ),
    removed.value,
  ])
}
const opened = ref('')
const dirty = computed(() => show.value && opened.value !== '' && snapshot() !== opened.value)

// A titled section a pencil can open the form at, lit while it is the one asked for.
function section(name: string) {
  return {
    'data-section': name,
    class: ['t-form__section', { 't-form__section--lit': flashing.value === name }],
  }
}

async function save() {
  touched.value = true
  if (Object.keys(formErrors()).length) return
  saving.value = true
  failure.value = ''
  // One request either way: the server saves the whole form in one
  // transaction, the blocks taken off included, or nothing of it.
  try {
    let saved: Thing
    const values = changedValues()
    if (props.thing) {
      const applied = props.thing.applied_classes.map((block) => block.id)
      saved = await api.updateThing(props.thing.id, {
        ...withoutBlocks(patchPayload(draft.value, props.thing), removed.value),
        // Only the classes taken off or added: one applied elsewhere meanwhile stays.
        ...classChanges(applied),
        ...(values.length ? { field_values: values } : {}),
      })
    } else {
      saved = await api.createThing({
        ...withoutBlocks(createPayload(draft.value, parentId.value || null), removed.value),
        class_ids: classIds.value,
        field_values: values.filter((value) => value.value !== null),
      })
    }
    emit('saved', saved)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The thing could not be saved')
  } finally {
    saving.value = false
  }
}
</script>

<template>
  <ModalCard
    v-model:show="show"
    :title="title"
    size="compact"
    :busy="saving"
    :dirty="dirty"
    @after-enter="focusField"
  >
    <form
      ref="form"
      class="t-form"
      :class="{ 't-form--resting': !pointerMoved }"
      @pointermove="onPointerMove"
      @submit.prevent="save"
    >
      <FormStack :gap="16">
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
            <FormField label="Asset ID" optional :error="errors.asset" surface>
              <n-input
                v-model:value="draft.asset"
                class="t-form__asset"
                :placeholder="editing ? 'None' : nextAsset || 'Next free'"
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
          <FormField label="Status" group>
            <SegmentedPicker v-model="draft.status" :options="statusOptions" aria-label="Status" />
          </FormField>
          <ToggleField
            v-model="draft.is_place"
            label="It is a place"
            description="A room, shelf or box: it shows under Places."
          />
        </FormStack>

        <FormBlock
          v-if="detailsShown"
          title="Details"
          :removed="removed.details"
          :cleared="clearedText(draft, 'details', customFilled('details'))"
          v-bind="section('details')"
          @remove="removed.details = true"
          @undo="removed.details = false"
        >
          <div class="t-form__grid">
            <FormField
              v-if="shows('manufacturer')"
              label="Manufacturer"
              optional
              surface
              data-focus="manufacturer"
            >
              <n-input v-model:value="draft.manufacturer" maxlength="200" placeholder="Sony" />
            </FormField>
            <FormField v-if="shows('model')" label="Model" optional surface data-focus="model">
              <n-input v-model:value="draft.model" maxlength="200" placeholder="ILCE-7M3" />
            </FormField>
            <FormField
              v-if="shows('serial_number')"
              label="Serial number"
              optional
              surface
              data-focus="serial_number"
            >
              <n-input v-model:value="draft.serial_number" maxlength="200" placeholder="S/N" />
            </FormField>
            <FormField label="Quantity" :error="errors.quantity" surface data-focus="quantity">
              <n-input-number
                v-model:value="draft.quantity"
                :min="1"
                :precision="0"
                placeholder=""
              />
            </FormField>
            <ClassFieldInput
              v-for="field in builtinFields.details"
              :key="field.id"
              v-model="fieldValues[field.id]"
              :field="field"
            />
          </div>
        </FormBlock>

        <template v-for="block in formClasses" :key="block.id">
          <FormBlock
            v-if="kept(block) || block.applied"
            :title="block.name"
            :removed="!kept(block)"
            :cleared="classCleared(block)"
            @remove="removeClassBlock(block.id)"
            @undo="undoClassBlock(block.id)"
          >
            <FormStack :gap="12">
              <div v-if="block.fields.length" class="t-form__grid">
                <ClassFieldInput
                  v-for="field in block.fields"
                  :key="field.id"
                  v-model="fieldValues[field.id]"
                  :field="field"
                />
              </div>
              <p v-if="block.slots.length" class="t-form__slots">
                Slots {{ block.slots.join(', ') }}: filled on the thing's page.
              </p>
            </FormStack>
          </FormBlock>
        </template>

        <FormBlock
          v-if="purchaseShown"
          title="Purchase & warranty"
          :removed="removed.purchase"
          :cleared="clearedText(draft, 'purchase', customFilled('purchase'))"
          v-bind="section('purchase')"
          @remove="removed.purchase = true"
          @undo="removed.purchase = false"
        >
          <div class="t-form__grid">
            <FormField
              v-if="shows('purchased_at')"
              label="Bought on"
              optional
              surface
              data-focus="purchased_at"
            >
              <n-date-picker
                v-model:formatted-value="draft.purchased_at"
                type="date"
                value-format="yyyy-MM-dd"
                clearable
                placeholder="Pick a date"
              />
            </FormField>
            <FormField v-if="shows('vendor')" label="Shop" optional surface>
              <n-input
                v-model:value="draft.vendor"
                maxlength="200"
                placeholder="Where you bought it"
              />
            </FormField>
            <FormField label="Price" optional :error="errors.price" surface data-focus="price">
              <n-input v-model:value="draft.price" inputmode="decimal" placeholder="0.00" />
            </FormField>
            <FormField label="Currency" :error="errors.currency" surface>
              <FormSelect
                :value="draft.currency"
                :options="currencyChoices"
                filterable
                aria-label="Currency"
                @update:value="pickCurrency"
              />
            </FormField>
            <FormField v-if="shows('warranty_until')" label="Warranty until" optional surface>
              <n-date-picker
                v-model:formatted-value="draft.warranty_until"
                type="date"
                value-format="yyyy-MM-dd"
                clearable
                placeholder="Pick a date"
              />
            </FormField>
            <ClassFieldInput
              v-for="field in builtinFields.purchase"
              :key="field.id"
              v-model="fieldValues[field.id]"
              :field="field"
            />
          </div>
        </FormBlock>

        <FormBlock title="Notes & tags" fixed :removed="false" v-bind="section('notes')">
          <FormStack :gap="12">
            <FormField label="Notes" optional surface data-focus="notes">
              <n-input
                v-model:value="draft.notes"
                type="textarea"
                :autosize="{ minRows: 3, maxRows: 8 }"
                placeholder="Anything worth remembering"
              />
            </FormField>
            <FormField label="Tags" optional surface data-focus="tags">
              <n-select
                v-model:value="draft.tags"
                multiple
                filterable
                tag
                :options="tagOptions"
                placeholder="Type a tag and press Enter"
              />
            </FormField>
          </FormStack>
        </FormBlock>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="saving" @click="requestClose">Cancel</SoftButton>
        <ActionButton :loading="saving" @click="save">{{
          editing ? 'Save' : 'Add thing'
        }}</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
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
/* Until the pointer moves, a field under it keeps its resting border (an
   error or warning keeps its own). Temporary: ui-kit #109. */
.t-form--resting
:deep(
  .n-input:not(.n-input--focus):not(.n-input--error-status):not(.n-input--warning-status):hover
    .n-input__state-border
),
.t-form--resting
  :deep(
    .n-base-selection:not(.n-base-selection--focus):not(.n-base-selection--active):not(
        .n-base-selection--error-status
      ):not(.n-base-selection--warning-status):hover
      .n-base-selection__state-border
  ) {
  border: var(--n-border);
}
/* The section a card's pencil opened the form at, outlined for a moment; it
   scrolls in with room for the outline above its heading. */
.t-form__section {
  scroll-margin-top: 12px;
  border-radius: 12px;
  outline: 2px solid transparent;
  outline-offset: 3px;
  transition: outline-color 0.6s ease;
}
.t-form__section--lit {
  outline-color: color-mix(in srgb, var(--color-brand) 45%, transparent);
  transition: none;
}
.t-form__slots {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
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
