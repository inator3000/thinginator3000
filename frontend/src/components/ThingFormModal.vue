<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import { RouterLink, useRouter } from 'vue-router'
import {
  Button,
  ComboBox,
  Field,
  FileDropzone,
  FormStack,
  IK_MOBILE_BREAKPOINT,
  icons,
  InlineNotice,
  Modal,
  ModalFooter,
  SegmentedPicker,
  TextInput,
  ToggleField,
  useMediaQuery,
} from '@inator/ui-kit/v2'
import type { Thing, ThingRef, ThingStatus } from '../api/contracts'
import { DOCUMENT_ACCEPT } from '../lib/files'
import { revealInvalid, useFormFocus } from '../lib/formFocus'
import { useInsideCount } from '../lib/statusInside'
import { useSaveShortcut } from '../lib/saveShortcut'
import { STATUS_LABELS, STATUS_NOTE_MAX, statusNotePlaceholder } from '../lib/things'
import type { ThingDraft, ThingFormFocus } from '../lib/thingForm'
import { useThingFormState } from '../lib/thingFormState'
import { useSettingsStore } from '../stores/settings'
import ImportModal from './ImportModal.vue'
import PlaceField from './PlaceField.vue'
import StatusInsideCheckbox from './StatusInsideCheckbox.vue'
import ThingFormClassBlock from './ThingFormClassBlock.vue'
import ThingFormDetails from './ThingFormDetails.vue'
import ThingFormNotes from './ThingFormNotes.vue'
import ThingFormPhotos from './ThingFormPhotos.vue'
import ThingFormPurchase from './ThingFormPurchase.vue'
import { DEMO_UPLOADS_OFF, isDemo } from '../lib/demo'

const props = withDefaults(
  defineProps<{
    /** The Thing being edited; none to add one. */
    thing?: Thing | null
    /** Where a new Thing goes ("Add inside"); none lets the form pick a place. */
    parent?: ThingRef | null
    /** Start values for a new Thing (the dashboard's quick add passes the name). */
    initial?: Partial<ThingDraft>
    /** Where a new Thing starts out, still changeable: the place's path, the place last. */
    initialPlace?: ThingRef[]
    /** The classes a new Thing starts with. */
    initialClasses?: string[]
    /** A card's pencil: open at this field's section and focus the field. */
    focus?: ThingFormFocus | null
  }>(),
  {
    thing: null,
    parent: null,
    initial: () => ({}),
    initialPlace: () => [],
    initialClasses: () => [],
    focus: null,
  },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{
  saved: [thing: Thing]
  /** A class block's slots button: the page opens the slots dialog for that class. */
  limits: [classId: string]
  /** "Import from a file" ran an import: the page shows what it brought. */
  imported: []
  /** That import's dialog closed, its summary read; `imported` if an import ran in it. */
  importClosed: [imported: boolean]
  /** "Add and add another" added this Thing; the dialog stays open for the next. */
  addedAnother: [thing: Thing]
  /** The saved edit took photos off or added some: the page's Photos card reloads. */
  photosChanged: []
}>()

const {
  autoName,
  photos,
  removedPhotos,
  photoOrder,
  photoUploads,
  photoProgress,
  documents,
  documentProgress,
  draft,
  currencyChoices,
  parentId,
  saving,
  failure,
  tagOptions,
  parentPath,
  classIds,
  fieldValues,
  nextAsset,
  editing,
  errors,
  fieldErrors,
  fieldSummary,
  detailsShown,
  purchaseShown,
  classOptions,
  removed,
  builtinFields,
  builtinOrder,
  shows,
  formClasses,
  kept,
  classCleared,
  removeClassBlock,
  undoClassBlock,
  pickCurrency,
  dirty,
  added,
  save,
} = useThingFormState(
  props,
  show,
  (saved) => {
    emit('saved', saved)
    if (
      editing.value &&
      (removedPhotos.value.length || photos.value.length || photoOrder.value.length)
    )
      emit('photosChanged')
    show.value = false
  },
  (saved) => {
    emit('addedAnother', saved)
    // The next one's name is typed next.
    void nextTick(() =>
      form.value?.querySelector<HTMLElement>('[data-focus="name"] input')?.focus(),
    )
  },
)

const title = computed(() =>
  editing.value
    ? `Edit ${props.thing?.name}`
    : props.parent
      ? `Add inside ${props.parent.name}`
      : 'Add thing',
)
// An edit that changes the status may say why; a new Thing's status is no change.
const statusChanged = computed(() => !!props.thing && draft.value.status !== props.thing.status)
// "Also mark the N things inside": asked anew, unticked, for each status picked.
const inside = useInsideCount()
const insideCount = inside.count
watch(
  () => [show.value, draft.value.status] as const,
  ([open, status]) => {
    draft.value.status_inside = false
    const thing = props.thing
    if (open && thing && status !== thing.status && thing.descendants_count > 0)
      void inside.ask([thing.id], status)
    else inside.forget()
  },
)
const statusOptions = (['owned', 'wanted', 'gone'] as ThingStatus[]).map((value) => ({
  value,
  label: STATUS_LABELS[value],
}))

// The class picker's value is a list; the ComboBox may hand back one value or none.
function pickClasses(value: string | string[] | null) {
  classIds.value = Array.isArray(value) ? value : value === null ? [] : [value]
}

// A closed dialog keeps its body in the DOM: the form is built as the dialog
// opens and taken down once it has left, so the page never carries the form's
// words and controls while nothing is edited.
const leaving = ref(false)
watch(show, (open, before) => {
  if (!open && before) leaving.value = true
})
const rendered = computed(() => show.value || leaving.value)

// Documents are rarer than photos: a quiet "+ Add documents" under the photos
// opens their input, and each opening of the form starts with it folded.
const documentsOpen = ref(false)
watch(show, (open) => {
  if (open) documentsOpen.value = false
})
const documentsField = useTemplateRef<HTMLElement>('documentsField')
// The button goes as the input comes: focus moves on to the input's own button.
async function openDocuments() {
  documentsOpen.value = true
  await nextTick()
  documentsField.value?.querySelector<HTMLElement>('button, input:not([type="file"])')?.focus()
}

const form = useTemplateRef<HTMLFormElement>('form')
const { flashing, focusField } = useFormFocus(form, () => props.focus, show)
// Status comes first, over Name, and the dialog gives the first control the
// focus; Name is still what is typed first, so it takes the focus back,
// unless a card's pencil asked for a field or the user already moved on.
const statusField = useTemplateRef<HTMLElement>('statusField')
function focusName() {
  if (props.focus || !show.value) return
  const active = document.activeElement
  if (form.value?.contains(active) && !statusField.value?.contains(active)) return
  form.value
    ?.querySelector<HTMLElement>('[data-focus="name"] input')
    ?.focus({ preventScroll: true })
}
watch(form, (element) => {
  if (element && show.value) setTimeout(focusName, 0)
})
function opened() {
  focusField()
  focusName()
}

// Many things at once come from a file. Only owners import, and they get
// "Import from a file" wherever this dialog adds a Thing (Things, the
// dashboard, a label's page), not in "Add inside", whose place an
// import would not use: an icon in the header beside the ×, out of the
// footer's row. The dialog closes as Cancel closes it (asking first
// about what was typed), then the import opens.
const settings = useSettingsStore()
const canImport = computed(() => !editing.value && !props.parent && settings.isOwner())
const importing = ref(false)
const modal = useTemplateRef('modal')
async function importInstead() {
  if (await modal.value?.requestClose()) importing.value = true
}
// A page that leaves on what an import brought (a label's page, once its Thing
// exists) waits for this, so the import's summary is read before it goes.
let importRan = false
function importDone() {
  importRan = true
  emit('imported')
}
watch(importing, (open) => {
  if (open) return
  emit('importClosed', importRan)
  importRan = false
})

// A Save the form refused shows why: the first field it marked, scrolled to and focused.
// So does one the server refused for a field it named (a number that is no number).
// A Save the server refused otherwise shows why where the user is: its notice is revealed.
// The button pressed spins; the other waits.
const pressedAnother = ref(false)
async function submit(another = false) {
  pressedAnother.value = another
  await save({ another })
  if (Object.keys(errors.value).length || fieldSummary.value) void revealInvalid(form.value)
}

// The added Thing's page, from the line that names it: the dialog closes
// first, asking about a next one already typed, as Cancel does. A click that
// opens a new tab leaves the dialog as it is.
const router = useRouter()
async function openAdded(event: MouseEvent, requestClose: () => Promise<boolean>) {
  if (event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return
  event.preventDefault()
  const thing = added.value
  if (thing && (await requestClose())) void router.push(`/things/${thing.id}`)
}

// A run of Things in one place (a box's cables, a shelf's books): each added
// keeps the dialog open for the next. Not on a label's page, whose number
// goes to the one Thing it makes.
const canAddAnother = computed(() => !editing.value && !props.initial.asset)
const ADD_ANOTHER = 'Add and add another'
// Cancel, "Add and add another" and Add thing take a wider card than an
// edit's Cancel and Save.
const cardSize = computed(() => (canAddAnother.value ? 'medium' : 'compact'))

// A phone's sheet keeps its footer to one row over the keyboard: no Cancel
// (the ×, a swipe down and Esc close it) and "Add another" short beside
// Add thing. A desktop keeps Cancel and the whole label.
const phone = useMediaQuery(`(max-width: ${IK_MOBILE_BREAKPOINT}px)`)

// A wanted Thing is added as one: the button says so, so a wish list's
// next entry is not added as owned unnoticed.
const addLabel = computed(() =>
  editing.value ? 'Save' : draft.value.status === 'wanted' ? 'Add wanted' : 'Add thing',
)

// Ctrl+S / ⌘S saves an edit as Save does, and adds as Add thing does: a
// press with nothing typed shows what is missing, as the click does.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut(
  {
    active: () => show.value,
    ready: () => (editing.value ? dirty.value : true) && !saving.value,
    save: () => submit(),
    within: () => saveButton.value,
  },
  () => addLabel.value,
)
</script>

<template>
  <Modal
    ref="modal"
    v-model:show="show"
    :title="title"
    :size="cardSize"
    :busy="saving"
    :dirty="dirty"
    @after-enter="opened"
    @after-leave="leaving = false"
  >
    <template v-if="canImport" #header-actions>
      <Button
        size="small"
        variant="quiet"
        icon-only
        aria-label="Import from a file"
        title="Import from a file"
        :disabled="saving"
        @click="importInstead()"
      >
        <template #icon><icons.upload /></template>
      </Button>
    </template>
    <template #default="{ requestClose }">
      <form v-if="rendered" ref="form" class="t-form" @submit.prevent="submit()">
        <FormStack :gap="16">
          <!-- What "Add and add another" just added, its page a click away. -->
          <InlineNotice v-if="added" tone="success" role="status">
            Added
            <RouterLink v-slot="{ href }" :to="`/things/${added.id}`" custom>
              <a class="t-form__added" :href="href" @click="openAdded($event, requestClose)">{{
                added.name
              }}</a>
            </RouterLink
            >.
          </InlineNotice>
          <FormStack>
            <!-- First, over Name: owned, wanted or gone is what a new Thing is
                 most easily left wrong about. -->
            <div ref="statusField">
              <Field label="Status" group>
                <SegmentedPicker
                  v-model="draft.status"
                  :options="statusOptions"
                  aria-label="Status"
                />
              </Field>
            </div>
            <Field v-if="statusChanged" label="Why?" optional>
              <TextInput
                v-model="draft.status_note"
                :placeholder="statusNotePlaceholder(draft.status)"
                :maxlength="STATUS_NOTE_MAX"
                aria-label="Why the status changes"
              />
            </Field>
            <StatusInsideCheckbox
              v-if="statusChanged"
              v-model="draft.status_inside"
              :count="insideCount"
              :status="draft.status"
            />
            <div class="t-form__name">
              <!-- Left empty, its class's template names it: the placeholder is that name,
                   kept up to date as the form changes. -->
              <Field
                label="Name"
                :hint="draft.name.trim() ? 'Clear it to name it from its class' : 'Auto'"
                :error="errors.name"
                data-focus="name"
              >
                <TextInput
                  v-model="draft.name"
                  :placeholder="autoName"
                  maxlength="200"
                  data-testid="thing-name"
                />
              </Field>
              <Field label="Asset ID" optional :error="errors.asset">
                <TextInput
                  v-model="draft.asset"
                  mono
                  :placeholder="editing ? 'None' : nextAsset || 'Next free'"
                  inputmode="numeric"
                  maxlength="12"
                />
              </Field>
            </div>
            <Field v-if="!editing && !parent" label="Where it lives" optional group>
              <PlaceField v-model="parentId" v-model:path="parentPath" />
            </Field>
            <Field label="Classes" optional hint="Templates: a Server gets CPU, RAM and PSU slots">
              <ComboBox
                :model-value="classIds"
                :options="classOptions"
                multiple
                filterable
                placeholder="Server, Phone, Display…"
                @update:model-value="pickClasses"
              />
            </Field>
            <ToggleField
              v-model="draft.is_place"
              label="It is a place"
              description="A room, shelf or box: is:place lists every place, the empty ones too."
            />
            <!-- One list for every photo, the saved ones and those picked here,
                 the first the cover: they go in (and in that order) once the
                 Thing is added or saved. -->
            <!-- A public demo takes no uploads: the field says so instead. -->
            <Field v-if="isDemo" label="Photos" optional>
              <p class="t-form__progress" data-testid="demo-uploads-off">{{ DEMO_UPLOADS_OFF }}</p>
            </Field>
            <Field v-else label="Photos" optional group>
              <ThingFormPhotos
                v-model:files="photos"
                v-model:removed="removedPhotos"
                v-model:order="photoOrder"
                :uploads="photoUploads"
                :thing-id="thing?.id"
                :thing-name="draft.name.trim() || autoName"
              />
              <p v-if="photoProgress" class="t-form__progress" role="status">{{ photoProgress }}</p>
            </Field>
            <!-- Documents go in after the photos, the same way. -->
            <template v-if="!editing && !isDemo">
              <div v-if="documentsOpen" ref="documentsField">
                <Field label="Documents" optional group>
                  <FileDropzone
                    v-model="documents"
                    :accept="DOCUMENT_ACCEPT"
                    multiple
                    title="Drop or choose documents"
                    phone-title="Choose documents"
                    active-title="Drop documents here"
                    more-title="Add more documents"
                    hint="PDF, photo or text · up to 25 MB each"
                    remove-label="Remove"
                  />
                  <p v-if="documentProgress" class="t-form__progress" role="status">
                    {{ documentProgress }}
                  </p>
                </Field>
              </div>
              <button v-else type="button" class="t-form__more" @click="openDocuments">
                + Add documents
              </button>
            </template>
          </FormStack>

          <ThingFormDetails
            v-if="detailsShown"
            :draft="draft"
            :values="fieldValues"
            :fields="builtinFields.details"
            :order="builtinOrder.details"
            :shows="shows"
            :quantity-error="errors.quantity"
            :field-errors="fieldErrors"
            :removed="removed.details"
            :lit="flashing === 'details'"
            @remove="removed.details = true"
            @undo="removed.details = false"
          />

          <!-- A class with no fields and no slots has nothing to fill in: no empty block. -->
          <template v-for="block in formClasses" :key="block.id">
            <ThingFormClassBlock
              v-if="(kept(block) || block.applied) && (block.fields.length || block.slots.length)"
              :block="block"
              :values="fieldValues"
              :field-errors="fieldErrors"
              :kept="kept(block)"
              :cleared="classCleared(block)"
              :lit="flashing === `class:${block.id}`"
              @remove="removeClassBlock(block.id)"
              @undo="undoClassBlock(block.id)"
              @limits="emit('limits', block.id)"
            />
          </template>

          <ThingFormPurchase
            v-if="purchaseShown"
            :draft="draft"
            :values="fieldValues"
            :fields="builtinFields.purchase"
            :order="builtinOrder.purchase"
            :shows="shows"
            :errors="errors"
            :field-errors="fieldErrors"
            :currency-choices="currencyChoices"
            :removed="removed.purchase"
            :lit="flashing === 'purchase'"
            @remove="removed.purchase = true"
            @undo="removed.purchase = false"
            @currency="pickCurrency"
          />

          <ThingFormNotes :draft="draft" :tag-options="tagOptions" :lit="flashing === 'notes'" />
          <!-- Fields' errors are said there too, by the fields' names; the field took the focus. -->
          <InlineNotice v-if="fieldSummary" tone="error">{{ fieldSummary }}</InlineNotice>
          <InlineNotice v-else-if="failure" tone="error" reveal>{{ failure }}</InlineNotice>
        </FormStack>
      </form>
    </template>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button v-if="!phone" :disabled="saving" @click="requestClose">Cancel</Button>
        <!-- Beside Add thing, the one that also adds and keeps the dialog for the next. -->
        <Button
          v-if="canAddAnother"
          :aria-label="phone ? ADD_ANOTHER : undefined"
          :title="phone ? ADD_ANOTHER : undefined"
          :disabled="saving && !pressedAnother"
          :loading="saving && pressedAnother"
          @click="submit(true)"
        >
          {{ phone ? 'Add another' : ADD_ANOTHER }}
        </Button>
        <Button
          ref="saveButton"
          variant="primary"
          :disabled="saving && pressedAnother"
          :loading="saving && !pressedAnother"
          v-bind="saveKeys"
          @click="submit()"
          >{{
            addLabel
          }}</Button
        >
      </ModalFooter>
    </template>
  </Modal>
  <ImportModal v-if="canImport || importing" v-model:show="importing" @imported="importDone" />
</template>

<style scoped>
/* Low-key, under the photos: a text button in the muted ink, not a field. */
.t-form__more {
  align-self: flex-start;
  margin: -4px 0 0;
  padding: 2px 0;
  border: 0;
  border-radius: 4px;
  background: none;
  color: var(--color-text-muted);
  font: inherit;
  font-size: 13px;
  cursor: pointer;
}
@media (hover: hover) and (pointer: fine) {
  .t-form__more:hover {
    color: var(--color-text);
  }
}
/* A line of quiet text: its press area reaches 31px tall without moving
   what is around it. */
.t-form__more {
  position: relative;
}
.t-form__more::after {
  content: '';
  position: absolute;
  inset: -4px 0;
}
.t-form__more:focus-visible {
  outline: 2px solid color-mix(in srgb, var(--color-brand) 45%, transparent);
  outline-offset: 2px;
}
.t-form__added {
  color: inherit;
  font-weight: 600;
}
.t-form__progress {
  margin: 6px 0 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-form__name {
  display: grid;
  grid-template-columns: minmax(0, 1fr) 11rem;
  gap: 12px;
}
@media (max-width: 480px) {
  .t-form__name {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
