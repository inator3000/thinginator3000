<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  Button,
  Card,
  CardContent,
  CardHeader,
  FormStack,
  Icon,
  InlineNotice,
  LoadFailure,
  Loading,
  PageHeader,
  PageShell,
  ToggleField,
  useDiscardGuard,
  useToast,
  type ToastHandle,
} from '@inator3000/ui-kit/v2'
import { apiErrorCode, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import { FIELD_TYPE_LABELS, LEAVE_PROMPT, refusalText } from '../../lib/classes'
import { revealInvalid } from '../../lib/formFocus'
import { READ_ONLY_TEXT, saveFailureMessage } from '../../lib/saveFailure'
import { useSettingsStore } from '../../stores/settings'
import type { BuiltinClass, ThingClass } from '../../api/contracts'
import ClassFieldsCard from '../../components/ClassFieldsCard.vue'
import NothingHere from '../../components/NothingHere.vue'
import RemoveFieldsModal from '../../components/RemoveFieldsModal.vue'
import { useNamedTitle } from '../../lib/pageTitle'
import { useSaveShortcut } from '../../lib/saveShortcut'
import {
  type BuiltinDraft,
  builtinDraft,
  builtinDraftErrors,
  builtinPayload,
  draftPlaces,
} from '../../lib/builtin'
import BuiltinOrderCard from '../../components/BuiltinOrderCard.vue'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const items = ref<BuiltinClass[]>([])
const loading = ref(true)
const failure = ref('')
const saveFailure = ref('')
const draft = ref<BuiltinDraft>({ hidden: [], fields: [], order: [] })
const saved = ref('')
const saving = ref(false)
const touched = ref(false)
const confirmingSave = ref(false)
const toast = useToast()
// A viewer of the workspace reads the class: its form is shut, with no Save.
const canEdit = useSettingsStore().canEdit()

const cls = computed(() => items.value.find((item) => item.key === route.params.block) ?? null)
// The tab names it once it is read.
useNamedTitle(() => cls.value?.name)
const subtitle = computed(() => {
  const count = cls.value?.things_count ?? 0
  const custom = draft.value.fields.length
  const parts = ['Built-in', `${count} ${count === 1 ? 'thing shows' : 'things show'} it`]
  if (custom) parts.push(`${custom} custom ${custom === 1 ? 'field' : 'fields'}`)
  return parts.join(' · ')
})
// A custom field may copy values from or follow the fields of the classes
// and of the other built-in class (its own block's are this class's fields).
const customClasses = ref<ThingClass[]>([])
const otherBlocks = computed(() =>
  items.value.map((item) => ({
    key: item.key,
    fields: item.key === cls.value?.key ? [] : item.custom_fields,
  })),
)
const otherClasses = computed(() =>
  customClasses.value.map((item) => ({ name: item.name, fields: item.fields })),
)
const shownCount = computed(
  () => (cls.value?.fields ?? []).filter((field) => !draft.value.hidden.includes(field.key)).length,
)

// A field's type in the words the class editor uses ("Link", not `url`).
const TYPE_LABELS: Record<string, string> = {
  ...FIELD_TYPE_LABELS,
  date: 'Date',
  money: 'Price and currency',
}
// Why a field cannot hide: what reads it.
const LOCKED_REASON: Record<string, string> = {
  quantity: 'Always shown: counts use it',
  price: 'Always shown: totals use it',
}

const payload = () => (cls.value ? JSON.stringify(builtinPayload(cls.value, draft.value)) : '')
const dirty = computed(() => !!cls.value && payload() !== saved.value)
const errors = computed(() =>
  touched.value && cls.value ? builtinDraftErrors(cls.value, draft.value) : {},
)
// Every field, built-in and custom, in the order the pages show them.
const places = computed(() => (cls.value ? draftPlaces(cls.value, draft.value) : []))

const removedInUse = computed(() => {
  const kept = new Set(draft.value.fields.map((field) => field.id))
  return (cls.value?.custom_fields ?? []).filter(
    (field) => !kept.has(field.id) && field.values_count,
  )
})

function reset() {
  draft.value = cls.value ? builtinDraft(cls.value) : { hidden: [], fields: [], order: [] }
  saved.value = payload()
  touched.value = false
}

function setShown(key: string, shown: boolean) {
  const hidden = draft.value.hidden.filter((item) => item !== key)
  draft.value.hidden = shown ? hidden : [...hidden, key]
}

const form = useTemplateRef<HTMLElement>('form')

// The last refused Save's toast: a press again replaces it, never stacks a copy.
let refusal: ToastHandle | undefined

function requestSave() {
  touched.value = true
  refusal?.dismiss()
  refusal = undefined
  if (!cls.value) return
  const refused = builtinDraftErrors(cls.value, draft.value)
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
    active: () => canEdit && !!cls.value,
    ready: () => dirty.value,
    save: () => requestSave(),
    within: () => saveButton.value,
  },
  () => 'Save changes',
)

async function save() {
  const current = cls.value
  if (!current) return
  saving.value = true
  saveFailure.value = ''
  try {
    const result = await api.updateBuiltinClass(current.key, builtinPayload(current, draft.value))
    items.value = items.value.map((item) => (item.key === result.key ? result : item))
    reset()
    toast.success(`${result.name} saved`)
  } catch (error) {
    if (apiErrorCode(error) === 'class.stale') {
      // Saved anyway, the form would delete a field added since, with its
      // values: the class as it is now, and the changes are made again.
      saveFailure.value = (await load())
        ? 'Someone changed this class meanwhile: here it is as it is now. Your changes were not saved.'
        : 'Someone changed this class meanwhile, so your changes were not saved. Reload the page to see it as it is now.'
    } else saveFailure.value = saveFailureMessage(error, 'The class could not be saved')
  } finally {
    confirmingSave.value = false
    saving.value = false
  }
}

// Whether the classes came; a failure says why on the page when there is none yet.
async function load(): Promise<boolean> {
  try {
    const [blocks, classes] = await Promise.all([
      api.builtinClasses(),
      // Only sources for Copy or follow: the class edits without them.
      api.classes().catch(() => null),
    ])
    items.value = blocks.items
    if (classes) customClasses.value = classes.items
    reset()
    return true
  } catch (error) {
    if (!items.value.length)
      failure.value = requestFailureMessage(error, 'The class could not be loaded')
    return false
  }
}

async function open() {
  loading.value = true
  failure.value = ''
  await load()
  loading.value = false
}
onMounted(open)

// Leaving the page, a reload or closing the tab ask first while there are changes.
useDiscardGuard({
  dirty: () => canEdit && dirty.value && !saving.value,
  prompt: LEAVE_PROMPT,
  route: true,
})
</script>

<template>
  <PageShell>
    <Loading v-if="loading" label="Loading…" />
    <LoadFailure v-else-if="failure && !cls" :message="failure" @retry="open" />
    <NothingHere
      v-else-if="!cls"
      title="No such class"
      description="There is no built-in class by that name."
    >
      <template #actions>
        <Button @click="router.push('/classes')">All classes</Button>
      </template>
    </NothingHere>

    <template v-else>
      <PageHeader eyebrow="Class" :title="cls.name" :description="subtitle">
        <template v-if="canEdit" #actions>
          <Button
            ref="saveButton"
            v-bind="saveKeys"
            variant="primary"
            :loading="saving"
            :disabled="!dirty"
            @click="requestSave"
          >
            Save changes
          </Button>
        </template>
      </PageHeader>

      <InlineNotice v-if="!canEdit" tone="info">{{ READ_ONLY_TEXT }}</InlineNotice>
      <InlineNotice v-if="saveFailure" tone="error" reveal>{{ saveFailure }}</InlineNotice>

      <div ref="form" class="t-cols">
        <div class="t-stack">
          <Card>
            <CardHeader title="Built-in fields" :hint="`${shownCount} shown`" badge="Built-in" />
            <CardContent>
              <!-- A viewer's toggles are shut. -->
              <fieldset class="c-form" :disabled="!canEdit">
                <FormStack :gap="8">
                  <ToggleField
                    v-for="field in cls.fields"
                    :key="field.key"
                    :label="field.name"
                    :model-value="field.hideable ? !draft.hidden.includes(field.key) : true"
                    :disabled="!field.hideable"
                    @update:model-value="(shown) => setShown(field.key, shown)"
                  >
                    <template #description>
                      <span class="b-desc">
                        <span>{{ TYPE_LABELS[field.type] ?? field.type }}</span>
                        <template v-if="!field.hideable">
                          <span class="b-lock">
                            <Icon name="lock" :size="12" />
                            {{ LOCKED_REASON[field.key] ?? 'Always shown' }}
                          </span>
                        </template>
                        <span v-else-if="draft.hidden.includes(field.key)"
                          >Hidden · values kept</span
                        >
                      </span>
                    </template>
                  </ToggleField>
                </FormStack>
              </fieldset>
            </CardContent>
          </Card>

          <ClassFieldsCard
            v-model:fields="draft.fields"
            title="Custom fields"
            :errors="errors"
            :types="['text', 'number', 'url', 'date', 'choice', 'boolean']"
            :stored="cls.custom_fields"
            :class-name="cls.name"
            :in-use="!!cls.things_count"
            :others="otherClasses"
            :blocks="otherBlocks"
            :empty="`Fields of your own, beside the built-in ones: every thing that shows ${cls.name} gets them.`"
            :readonly="!canEdit"
            :reorderable="false"
          />
        </div>

        <div class="t-stack">
          <BuiltinOrderCard
            :places="places"
            :block-name="cls.name"
            :readonly="!canEdit"
            @update:order="(order) => (draft.order = order)"
          />

          <InlineNotice tone="info">
            Built-in fields cannot be renamed, retyped or deleted. A hidden one leaves every thing's
            page, card and edit form; its values stay and come back when you show it again, and
            search still finds them. Custom fields work like a class's: removing
            {{ cls.name }}
            from a thing clears them with the rest.
          </InlineNotice>
        </div>
      </div>

      <RemoveFieldsModal
        v-model:show="confirmingSave"
        :fields="removedInUse"
        :saving="saving"
        :discardable="false"
        @confirm="save()"
      />
    </template>
  </PageShell>
</template>

<style scoped>
.c-form {
  min-width: 0;
  margin: 0;
  padding: 0;
  border: 0;
}
.b-desc {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 10px;
}
.b-lock {
  display: inline-flex;
  align-items: center;
  gap: 4px;
  color: var(--color-text-muted);
}
/* A locked field says why it cannot hide. The kit dims a disabled
   ToggleField whole, which left that reason at 2.75:1; here only the name and
   the switch are dimmed, and the reason reads as the other notes do. */
.c-form :deep(.ik-toggle-field--disabled) {
  opacity: 1;
}
.c-form :deep(.ik-toggle-field--disabled .ik-toggle-field__label),
.c-form :deep(.ik-toggle-field--disabled .ik-toggle) {
  opacity: 0.6;
}
</style>
