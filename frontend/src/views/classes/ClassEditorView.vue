<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  ActionMenu,
  Button,
  Card,
  CardContent,
  Checkbox,
  CardEmpty,
  CardHeader,
  CardRows,
  EmptyState,
  Field,
  FormStack,
  Icon,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  PageHeader,
  PageShell,
  Row,
  Select,
  TextArea,
  TextInput,
  ToneChip,
  useConfirmAction,
  useDiscardGuard,
  useToast,
  type ToastHandle,
} from '@inator/ui-kit/v2'
import {
  ApiError,
  apiErrorCode,
  isNotFoundFailure,
  requestFailureMessage,
} from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { Thing, ThingClass, ThingSummary } from '../../api/contracts'
import ClassFieldsCard from '../../components/ClassFieldsCard.vue'
import NameTemplateInput from '../../components/NameTemplateInput.vue'
import RemoveFieldsModal from '../../components/RemoveFieldsModal.vue'
import ThingThumb from '../../components/ThingThumb.vue'
import {
  type BlockFields,
  type ClassDraft,
  classDraftErrors,
  refusalText,
  classPayload,
  descendantIds,
  draftFromClass,
  fieldDrafts,
  inheritedFrom,
  LEAVE_PROMPT,
  orList,
  templateError,
  templatePreview,
} from '../../lib/classes'
import { DEFAULT_TEMPLATE, followRenames, tokenSuggestions } from '../../lib/nameTemplates'
import { refName, withQueryClass } from '../../lib/thingQuery'
import { revealInvalid } from '../../lib/formFocus'
import { READ_ONLY_TEXT, saveFailureMessage } from '../../lib/saveFailure'
import { useSettingsStore } from '../../stores/settings'
import { useSaveShortcut } from '../../lib/saveShortcut'
import '../../styles/things.css'

// How an item field (a slot) works, behind the ⓘ beside Fields.
const SLOTS_TIP =
  'An item field is a slot for other things. Only required slots draw placeholders on a ' +
  'thing’s page; optional empty ones fold into one “Not recorded” line. Accepts is a soft ' +
  'rule: things of that class are offered first, anything else still fits, with a warning. ' +
  'A thing can set its own required and max (“this board has 4 DIMM”).'

const route = useRoute()
const router = useRouter()

const classId = computed(() => {
  const id = String(route.params.id ?? '')
  return id === 'new' ? null : id
})
const original = ref<ThingClass | null>(null)
const draft = ref<ClassDraft>({
  name: '',
  description: '',
  name_template: '',
  fields: [],
  parent_id: null,
  counted: false,
})
// What the editor last loaded or saved; until the first load, the empty draft
// (leaving a class that is still loading asks nothing).
const saved = ref(JSON.stringify(classPayload(draft.value)))
const allClasses = ref<ThingClass[]>([])
// The built-in classes' custom fields: a field may copy values from or follow them.
const builtinFields = ref<BlockFields[]>([])
const members = ref<ThingSummary[]>([])
const membersTotal = ref(0)
const loading = ref(false)
const missing = ref(false)
const failure = ref('')
// A save that landed after the user came back and edited again: the form's
// base is older than what the server holds, so saving it replaces that save.
const staleSave = ref('')
// Said after a save the server refused because the class changed meanwhile:
// shown as it is now, or (that read failed too) still as the form had it.
const CHANGED_MEANWHILE =
  'Someone changed this class meanwhile: here it is as it is now. Your changes were not saved.'
const CHANGED_UNREAD =
  'Someone changed this class meanwhile, so your changes were not saved. Reload the page to see it as it is now.'
const saving = ref(false)
const touched = ref(false)
const confirmingSave = ref(false)
const deleting = ref(false)
const deleteBusy = ref(false)
const deleteFailure = ref('')

// Things searched by the class, where its card's count and "Show all" go.
const thingsOfClass = computed(() =>
  original.value
    ? { path: '/things', query: { q: withQueryClass('', refName(original.value.name)) } }
    : null,
)
const membersCount = computed(
  () => `${membersTotal.value} ${membersTotal.value === 1 ? 'thing' : 'things'}`,
)

// None picked: the slot takes any thing.
const acceptsOptions = computed(() => [
  ...allClasses.value
    .filter((cls) => cls.id !== classId.value)
    .map((cls) => ({ label: cls.name, value: cls.id })),
  ...(classId.value && original.value
    ? [{ label: `${original.value.name} (this class)`, value: classId.value }]
    : []),
])

// The workspace's other classes: a field may copy values from or follow theirs.
const otherClasses = computed(() => allClasses.value.filter((cls) => cls.id !== classId.value))

// The class it may extend: any other, but not one that extends it (a loop).
const parentOptions = computed(() => {
  const below = classId.value ? descendantIds(allClasses.value, classId.value) : new Set()
  return otherClasses.value
    .filter((cls) => !below.has(cls.id))
    .map((cls) => ({ label: cls.name, value: cls.id }))
})
// A class it extends (at any depth) is counted: its things are counted too.
const countedInherited = computed(() => {
  const seen = new Set<string>()
  let id = draft.value.parent_id ?? null
  while (id && !seen.has(id)) {
    seen.add(id)
    const cls = allClasses.value.find((one) => one.id === id)
    if (!cls) break
    if (cls.counted) return true
    id = cls.parent?.id ?? null
  }
  return false
})
const countedHint = computed(() =>
  countedInherited.value
    ? 'Counted, as the class it extends is'
    : 'For consumables: take one or restock from its things’ pages and lists; 0 is out of stock',
)
// The fields its things get from the class it extends (and what that one extends).
const inheritedFields = computed(() => inheritedFrom(allClasses.value, draft.value.parent_id))
const parentHint = computed(() => {
  const fields = inheritedFields.value
  if (!draft.value.parent_id) return 'Its things count as that class too and get its fields'
  if (!fields.length) return 'Its things count as that class too'
  const names = fields.map((field) => field.name)
  return `Its things count as that class too and get ${orList(names, 'and')}`
})
// The template may name those fields too.
const templateDraft = computed(() => ({
  ...draft.value,
  fields: [...fieldDrafts(inheritedFields.value), ...draft.value.fields],
}))

// What stops Save, with the fields from the class it extends, which its template may name.
const draftErrors = () => classDraftErrors(draft.value, fieldDrafts(inheritedFields.value))
const errors = computed(() => (touched.value ? draftErrors() : {}))
// A template naming no field of the class is said as it is typed, not only on Save.
const templateProblem = computed(() => templateError(templateDraft.value))
const templateTokens = computed(() =>
  tokenSuggestions(
    templateDraft.value.fields.map((field) => ({ name: field.name, type: field.type })),
  ),
)
// A thing of the class whose values the preview names, else sample values.
const sample = ref<Thing | null>(null)
const preview = computed(() => templatePreview(templateDraft.value, sample.value, classId.value))

// A field renamed here: its tokens in the template follow it to its new name, as the
// server's save does. The name each field's tokens carry, by field key, starts as loaded.
let tokenNames = new Map<string, string>()
watch(
  () => draft.value,
  (now) => {
    tokenNames = new Map(now.fields.map((field) => [field.key, field.name.trim()] as const))
  },
  { immediate: true },
)
watch(
  () => draft.value.fields.map((field) => ({ key: field.key, name: field.name })),
  (fields) => {
    const next = followRenames(draft.value.name_template, tokenNames, fields)
    if (next !== draft.value.name_template) draft.value.name_template = next
  },
)
const dirty = computed(() => JSON.stringify(classPayload(draft.value)) !== saved.value)
const removedInUse = computed(() => {
  const kept = new Set(draft.value.fields.map((field) => field.id))
  return (original.value?.fields ?? []).filter(
    (field) => !kept.has(field.id) && (field.values_count || field.slotted_count),
  )
})
const subtitle = computed(() => {
  const fields = draft.value.fields
  const required = fields.filter((field) => field.type === 'item' && (field.min ?? 0) > 0).length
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

// Only the newest load writes: /classes/A → /classes/B while A is still
// loading must not leave A in the editor under B's address.
let loadGeneration = 0

// False only when this read failed (`failure` says why); a newer load taking
// over counts as done.
async function load(): Promise<boolean> {
  const mine = ++loadGeneration
  staleSave.value = ''
  loading.value = true
  failure.value = ''
  missing.value = false
  touched.value = false
  try {
    const [list, cls, builtins] = await Promise.all([
      api.classes(),
      classId.value ? api.getClass(classId.value) : null,
      // Only sources for Copy or follow: the class edits without them.
      api.builtinClasses().catch(() => null),
    ])
    if (mine !== loadGeneration) return true
    allClasses.value = list.items
    if (builtins)
      builtinFields.value = builtins.items.map((block) => ({
        key: block.key,
        fields: block.custom_fields,
      }))
    original.value = cls
    draft.value = cls
      ? draftFromClass(cls)
      : {
          name: '',
          description: '',
          name_template: '',
          fields: [],
          parent_id: null,
          counted: false,
        }
    remember()
    if (cls) void loadMembers(cls.id)
    else {
      members.value = []
      membersTotal.value = 0
      sample.value = null
    }
    return true
  } catch (error) {
    if (mine !== loadGeneration) return true
    missing.value = isNotFoundFailure(error)
    failure.value = requestFailureMessage(error, 'This class could not be loaded')
    return false
  } finally {
    if (mine === loadGeneration) loading.value = false
  }
}

// The thing the template's example names; none (sample values) if it cannot be read.
async function loadSample(classId: string, thingId: string | null) {
  sample.value = null
  if (!thingId) return
  try {
    const thing = await api.getThing(thingId)
    if (original.value?.id === classId) sample.value = thing
  } catch {
    sample.value = null
  }
}

async function loadMembers(id: string) {
  try {
    const page = await api.listThings({ class_id: id, limit: 12 })
    if (original.value?.id !== id) return
    members.value = page.items
    membersTotal.value = page.total
    void loadSample(id, page.items[0]?.id ?? null)
  } catch {
    if (original.value?.id === id) {
      members.value = []
      membersTotal.value = 0
      sample.value = null
    }
  }
}

const toast = useToast()
// A viewer of the workspace reads the class: its form is shut, with no Save and no Delete.
const canEdit = useSettingsStore().canEdit()
// Which class the editor is on: another class or leaving the page starts a
// new one, and a save or delete still on its way belongs to the old one (its
// answer goes nowhere, its busy state does not follow).
let editorGeneration = 0
let unmounted = false
onBeforeUnmount(() => {
  editorGeneration += 1
  unmounted = true
})

// The class a save just created: /classes/new moves to its address, and the
// editor already holds what the save returned.
let created: string | null = null

watch(
  classId,
  (id) => {
    if (id && id === created) {
      created = null
      // The /classes/new load may still be on its way: it must not land
      // here. Its class list (what a slot may accept) is fetched again.
      loadGeneration += 1
      loading.value = false
      void api.classes().then(
        (list) => {
          if (classId.value === id) allClasses.value = list.items
        },
        () => {},
      )
      return
    }
    // Another class: the one left behind goes at once (its edits were
    // discarded at "Leave"), so it can never be shown or saved under the new
    // address while that one loads, and neither can its save or delete.
    editorGeneration += 1
    saving.value = false
    confirmingSave.value = false
    deleting.value = false
    deleteBusy.value = false
    deleteFailure.value = ''
    staleSave.value = ''
    original.value = null
    draft.value = {
      name: '',
      description: '',
      name_template: '',
      fields: [],
      parent_id: null,
      counted: false,
    }
    members.value = []
    membersTotal.value = 0
    sample.value = null
    remember()
    void load()
  },
  { immediate: true },
)

const form = useTemplateRef<HTMLElement>('form')

// The last refused Save's toast: a press again replaces it, never stacks a copy.
let refusal: ToastHandle | undefined

function requestSave() {
  touched.value = true
  refusal?.dismiss()
  refusal = undefined
  const refused = draftErrors()
  if (Object.keys(refused).length) {
    // Said where the user is, and the field brought into view: Save never just does nothing.
    refusal = toast.error(refusalText(refused, draft.value.fields))
    void revealInvalid(form.value)
    return
  }
  if (removedInUse.value.length) confirmingSave.value = true
  else void save()
}

// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut(
  {
    active: () => canEdit && !!classId.value,
    ready: () => dirty.value,
    save: () => requestSave(),
    within: () => saveButton.value,
  },
  () => 'Save changes',
)

const confirmAction = useConfirmAction()
// The class delete's "Delete archived values": its values go for good.
const discardOnDelete = ref(false)

/** A save refused for values a field's new type (or a choice's shorter list)
 * cannot hold, which it may archive instead: what, and how many it archives. */
function archivableRefusal(error: unknown): string | null {
  const code = apiErrorCode(error)
  if (code !== 'class.field_type_in_use' && code !== 'class.option_in_use') return null
  if (!(error instanceof ApiError)) return null
  const body = error.body as
    | {
        detail?: {
          message?: string
          params?: {
            archivable?: boolean
            field?: string
            unconverted_count?: number
            values_count?: number
          }
        }
      }
    | undefined
  const detail = body?.detail
  if (!detail?.params?.archivable) return null
  const params = detail.params
  // How many it archives: the values a new type cannot read, or those of every dropped option.
  const count = params.unconverted_count ?? params.values_count ?? 0
  const values = `${count} ${count === 1 ? 'value' : 'values'}`
  if (code === 'class.option_in_use')
    return `${params.field}: ${values} ${count === 1 ? 'is an option' : 'are options'} no longer in the list.`
  const what = (detail.message ?? '').split(':')[0]
  return `${what}: ${values} ${count === 1 ? 'does' : 'do'} not fit.`
}

/** A save that changes the class it extends, refused until agreed: how many things it changes. */
function parentChangeCount(error: unknown): number | null {
  if (apiErrorCode(error) !== 'class.parent_change_unconfirmed') return null
  if (!(error instanceof ApiError)) return null
  const body = error.body as { detail?: { params?: { things?: number } } } | undefined
  return body?.detail?.params?.things ?? null
}

async function save(options: { discard?: boolean; archive?: boolean; reparent?: boolean } = {}) {
  // The address the save was made at: an answer arriving after the editor
  // moved on (another class, or another page) must not land anywhere.
  const target = classId.value
  // The class the form was made from: the server saves over it and nothing
  // newer, so a field added meanwhile is never deleted by this form.
  const base = original.value
  if (target && !base) return
  const name = draft.value.name.trim()
  const mine = editorGeneration
  const movedOn = () => mine !== editorGeneration
  saving.value = true
  failure.value = ''
  try {
    const payload = classPayload(draft.value)
    const result =
      target && base
        ? await api.updateClass(target, {
            ...payload,
            updated_at: base.updated_at,
            ...(options.archive ? { archive_unconverted: true } : {}),
            ...(options.discard ? { discard_values: true } : {}),
            ...(options.reparent ? { confirm_parent_change: true } : {}),
          })
        : await api.createClass(payload)
    if (movedOn()) {
      // Back on the class it saved. Nothing edited since: show what the
      // server now holds, or the next save would put the old values back.
      // Edited since: keep the edits and say, until the next load or save,
      // that this form now replaces a save the user may have forgotten —
      // unless the form was loaded with that save already in it.
      if (!unmounted && target && classId.value === target) {
        if (!dirty.value) void load()
        else {
          // Loaded before that save: the form now replaces it, as said, and
          // asks first if that deletes values in a field the save added.
          const loaded = original.value
          if (loaded && Date.parse(result.updated_at) > Date.parse(loaded.updated_at))
            original.value = result
          if (JSON.stringify(classPayload(draftFromClass(result))) !== saved.value)
            staleSave.value = `Your earlier changes to ${name} were saved meanwhile. Saving this form replaces them.`
        }
      }
      return
    }
    confirmingSave.value = false
    staleSave.value = ''
    original.value = result
    draft.value = draftFromClass(result)
    remember()
    // Said once it is in: the button's spinner stops, and the page alone would not tell.
    toast.success(target ? `${result.name} saved` : `${result.name} created`)
    if (!target) {
      created = result.id
      await router.replace(`/classes/${result.id}`)
    } else void loadMembers(result.id)
  } catch (error) {
    if (movedOn()) {
      // The editor is gone, and with it the edits: say so where the user is.
      toast.warning(
        target ? `The changes to ${name} could not be saved.` : `${name} could not be created.`,
      )
      return
    }
    confirmingSave.value = false
    const archivable = target && !options.archive ? archivableRefusal(error) : null
    if (archivable !== null) {
      saving.value = false
      // Values that do not fit the new type: kept on their things, archived, once agreed.
      const yes = await confirmAction({
        title: 'Archive the values that do not fit?',
        content: `${archivable} Saving anyway keeps those values on their things under Archived fields, where they can be restored or deleted.`,
        confirmLabel: 'Archive and save',
      })
      if (yes && !movedOn()) await save({ ...options, archive: true })
      return
    }
    const reparenting = target && !options.reparent ? parentChangeCount(error) : null
    if (reparenting !== null) {
      saving.value = false
      // Its things change with it: asked once, with how many.
      const things = `${reparenting} ${reparenting === 1 ? 'thing' : 'things'}`
      const parent = allClasses.value.find((cls) => cls.id === draft.value.parent_id)
      const yes = await confirmAction({
        title: `Change ${things}?`,
        content: parent
          ? `${things} of ${name} will count as ${parent.name} and get its fields. Values in fields they no longer have are kept under Archived fields, where they can be restored or deleted.`
          : `${things} of ${name} will no longer get the fields of the class it extended. Their values are kept under Archived fields, where they can be restored or deleted.`,
        confirmLabel: 'Change and save',
      })
      if (yes && !movedOn()) await save({ ...options, reparent: true })
      return
    }
    if (target && apiErrorCode(error) === 'class.stale') {
      // Saved anyway, the form would put back the class as it read it and
      // delete what was added since, with its values: the class as it is now.
      const read = await load()
      if (!movedOn()) failure.value = read ? CHANGED_MEANWHILE : CHANGED_UNREAD
      return
    }
    failure.value = saveFailureMessage(error, 'The class could not be saved')
  } finally {
    if (!movedOn()) saving.value = false
  }
}

watch(deleting, (open) => {
  if (open) discardOnDelete.value = false
})

async function removeClass() {
  if (!original.value) return
  const { id, name, things_count } = original.value
  const mine = editorGeneration
  const movedOn = () => mine !== editorGeneration
  deleteBusy.value = true
  deleteFailure.value = ''
  try {
    await api.deleteClass(id, things_count, discardOnDelete.value)
    if (movedOn()) return
    remember()
    deleting.value = false
    await router.replace('/classes')
  } catch (error) {
    if (movedOn()) {
      toast.warning(`${name} could not be deleted.`)
      return
    }
    deleteFailure.value = saveFailureMessage(error, 'The class could not be deleted')
    if (apiErrorCode(error) === 'class.use_changed') {
      // Another number of things carries it now: say that one, so the next
      // Delete is asked about it. Only the count: the form keeps its edits.
      try {
        const now = await api.getClass(id)
        if (!movedOn() && original.value?.id === id)
          original.value = { ...original.value, things_count: now.things_count }
      } catch {
        // The refusal's words stay; the next Delete is refused again until a read works.
      }
    }
  } finally {
    if (!movedOn()) deleteBusy.value = false
  }
}

// Leaving the page, another class's editor, a reload or closing the tab ask
// first while there are changes (a save or a delete navigates on its own).
useDiscardGuard({
  dirty: () => canEdit && dirty.value && !saving.value && !deleting.value,
  prompt: LEAVE_PROMPT,
  route: true,
})
</script>

<template>
  <PageShell>
    <Loading v-if="loading && !original && classId" label="Loading…" />
    <Card v-else-if="classId && !original">
      <EmptyState
        :title="missing ? 'This class is gone' : 'Something went wrong'"
        :description="missing ? 'It was deleted, or it was never here.' : failure"
      >
        <template #actions>
          <Button @click="router.push('/classes')">All classes</Button>
        </template>
      </EmptyState>
    </Card>

    <template v-else>
      <PageHeader eyebrow="Class" :title="draft.name.trim() || 'New class'" :description="subtitle">
        <template v-if="canEdit" #actions>
          <Button
            ref="saveButton"
            v-bind="saveKeys"
            variant="primary"
            :loading="saving"
            :disabled="!!classId && !dirty"
            @click="requestSave"
          >
            {{ classId ? 'Save changes' : 'Create class' }}
          </Button>
          <ActionMenu
            v-if="original"
            :options="[{ key: 'delete', label: 'Delete class' }]"
            aria-label="Class actions"
            @select="deleting = true"
          />
        </template>
      </PageHeader>

      <InlineNotice v-if="!canEdit" tone="info">{{ READ_ONLY_TEXT }}</InlineNotice>
      <!-- At the top of the page, while the user may be far down the fields: revealed. -->
      <InlineNotice v-if="failure" tone="error" reveal>{{ failure }}</InlineNotice>
      <InlineNotice v-if="staleSave" tone="warning">
        {{ staleSave }}
        <template #actions>
          <Button size="small" @click="load">Show saved version</Button>
        </template>
      </InlineNotice>

      <!-- A new class has nothing for the side column yet: the form takes the width. -->
      <div ref="form" class="t-cols" :class="{ 't-cols--single': !original }">
        <div class="t-stack">
          <Card>
            <CardContent padding="even">
              <!-- A viewer's inputs are shut; the cards' ⓘ tips stay outside, readable. -->
              <fieldset class="c-form" :disabled="!canEdit">
                <FormStack>
                  <Field label="Name" :error="errors.name">
                    <TextInput
                      v-model="draft.name"
                      maxlength="120"
                      placeholder="Server, Phone, Memory module…"
                    />
                  </Field>
                  <Field label="Extends" optional :hint="parentHint">
                    <Select
                      v-model="draft.parent_id"
                      :options="parentOptions"
                      clearable
                      placeholder="No class"
                      aria-label="Extends"
                    />
                  </Field>
                  <Field
                    label="Name template"
                    optional
                    hint="Auto-name for things without a name, e.g. {class} {maker} {model}"
                    :error="templateProblem"
                  >
                    <NameTemplateInput
                      v-model="draft.name_template"
                      :tokens="templateTokens"
                      :placeholder="DEFAULT_TEMPLATE"
                      :invalid="!!templateProblem"
                      describedby="class-template-preview"
                    />
                    <p id="class-template-preview" class="c-template-preview">
                      <span class="c-template-preview__label">{{ preview.label }}</span>
                      <span class="c-template-preview__name" data-testid="template-preview">{{
                        preview.name
                      }}</span>
                    </p>
                  </Field>
                  <Field label="Stock" optional :hint="countedHint">
                    <Checkbox
                      :model-value="countedInherited || !!draft.counted"
                      :disabled="countedInherited"
                      @update:model-value="draft.counted = $event"
                      >Counted: − and + beside the quantity</Checkbox
                    >
                  </Field>
                  <Field label="Description" optional>
                    <TextArea
                      v-model="draft.description"
                      :min-rows="2"
                      :max-rows="8"
                      maxlength="2000"
                      placeholder="What things of this class are"
                    />
                  </Field>
                </FormStack>
              </fieldset>
            </CardContent>
          </Card>

          <ClassFieldsCard
            v-model:fields="draft.fields"
            :errors="errors"
            :stored="original?.fields"
            :class-name="original?.name ?? draft.name"
            :in-use="!!original?.things_count"
            :accepts-options="acceptsOptions"
            :others="otherClasses"
            :blocks="builtinFields"
            :tip="SLOTS_TIP"
            :readonly="!canEdit"
            empty="No fields yet. Text and number fields hold a value; an item slot holds other things (a Server's RAM)."
          />
        </div>

        <div v-if="original" class="t-stack">
          <Card>
            <CardHeader title="Things with this class">
              <template v-if="membersTotal && thingsOfClass" #actions>
                <Button variant="ghost" size="small" :to="thingsOfClass">{{ membersCount }}</Button>
              </template>
            </CardHeader>
            <CardRows v-if="members.length">
              <Row
                v-for="thing in members"
                :key="thing.id"
                @activate="router.push(`/things/${thing.id}`)"
              >
                <template #leading>
                  <ThingThumb
                    :name="thing.name"
                    :place="thing.is_place"
                    :cover="thing.cover"
                    :size="28"
                  />
                </template>
                <span class="t-line t-strong">{{ thing.name }}</span>
                <template #trailing>
                  <span class="t-trail">
                    <ToneChip v-if="thing.missing_required.length" tone="brand" compact>
                      {{ thing.missing_required.length }}
                      missing
                    </ToneChip>
                    <ToneChip v-else tone="success" compact>complete</ToneChip>
                    <Icon name="forward" :size="16" class="t-dim" />
                  </span>
                </template>
              </Row>
              <!-- The list holds the first few: the rest are on Things. -->
              <Row v-if="membersTotal > members.length && thingsOfClass" :to="thingsOfClass">
                <span class="t-line t-brand">Show all {{ membersTotal }} →</span>
              </Row>
            </CardRows>
            <CardEmpty v-else :interactive="false">
              No thing has this class yet. Add it from a thing's page.
            </CardEmpty>
          </Card>
        </div>
      </div>

      <RemoveFieldsModal
        v-model:show="confirmingSave"
        :fields="removedInUse"
        :saving="saving"
        @confirm="(discard: boolean) => save({ discard })"
      />

      <Modal
        v-if="original"
        v-model:show="deleting"
        :title="`Delete ${original.name}?`"
        size="narrow"
        :busy="deleteBusy"
      >
        <FormStack>
          <p v-if="original.things_count" class="c-text">
            {{ original.things_count }}
            {{ original.things_count === 1 ? 'thing carries' : 'things carry' }}
            it. Their values of its fields are kept on them under Archived fields; things in its
            slots stay inside them.
          </p>
          <p v-else class="c-text">No thing carries it.</p>
          <Checkbox
            v-model="discardOnDelete"
            description="Its values go for good, with those kept from it before"
            >Delete archived values</Checkbox
          >
          <InlineNotice v-if="deleteFailure" tone="error">{{ deleteFailure }}</InlineNotice>
        </FormStack>
        <template #footer="{ requestClose }">
          <ModalFooter>
            <Button :disabled="deleteBusy" @click="requestClose">Cancel</Button>
            <Button variant="primary" tone="danger" :loading="deleteBusy" @click="removeClass">{{
              original.things_count ? 'Remove from things and delete' : 'Delete'
            }}</Button>
          </ModalFooter>
        </template>
      </Modal>
    </template>
  </PageShell>
</template>

<style scoped>
.c-template-preview {
  display: flex;
  flex-wrap: wrap;
  gap: 4px 8px;
  min-width: 0;
  margin: 6px 0 0;
  font-size: 13px;
  line-height: 18px;
}
.c-template-preview__label {
  color: var(--color-text-muted);
}
.c-template-preview__name {
  min-width: 0;
  overflow-wrap: anywhere;
  font-weight: 500;
}
.c-form {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
.c-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
