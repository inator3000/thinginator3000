<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { onBeforeRouteLeave, onBeforeRouteUpdate, useRoute, useRouter } from 'vue-router'
import { NIcon, NInput, useMessage } from 'naive-ui'
import { ChevronForwardOutline } from '@vicons/ionicons5'
import {
  ActionButton,
  ActionMenu,
  EmptyState,
  FormField,
  FormStack,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ModalCard,
  ModalFooter,
  PageCard,
  PageHeader,
  PageShell,
  SectionHeader,
  SoftButton,
  ToneChip,
  useConfirmAction,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { ThingClass, ThingSummary } from '../../api/contracts'
import ClassFieldsCard from '../../components/ClassFieldsCard.vue'
import RemoveFieldsModal from '../../components/RemoveFieldsModal.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import {
  CLASS_TEMPLATES,
  type ClassDraft,
  classDraftErrors,
  classPayload,
  draftFromClass,
  draftFromTemplate,
} from '../../lib/classes'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const confirmAction = useConfirmAction()

const classId = computed(() => {
  const id = String(route.params.id ?? '')
  return id === 'new' ? null : id
})
const original = ref<ThingClass | null>(null)
const draft = ref<ClassDraft>({ name: '', description: '', fields: [] })
// What the editor last loaded or saved; until the first load, the empty draft
// (leaving a class that is still loading asks nothing).
const saved = ref(JSON.stringify(classPayload(draft.value)))
const allClasses = ref<ThingClass[]>([])
const members = ref<ThingSummary[]>([])
const membersTotal = ref(0)
const loading = ref(false)
const missing = ref(false)
const failure = ref('')
// A save that landed after the user came back and edited again: the form's
// base is older than what the server holds, so saving it replaces that save.
const staleSave = ref('')
const saving = ref(false)
const touched = ref(false)
const confirmingSave = ref(false)
const deleting = ref(false)
const deleteBusy = ref(false)
const deleteFailure = ref('')
const template = ref('')

const acceptsOptions = computed(() => [
  { label: 'Any thing', value: '' },
  ...allClasses.value
    .filter((cls) => cls.id !== classId.value)
    .map((cls) => ({ label: cls.name, value: cls.id })),
  ...(classId.value && original.value
    ? [{ label: `${original.value.name} (this class)`, value: classId.value }]
    : []),
])

const errors = computed(() => (touched.value ? classDraftErrors(draft.value) : {}))
const dirty = computed(() => JSON.stringify(classPayload(draft.value)) !== saved.value)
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

// Only the newest load writes: /classes/A → /classes/B while A is still
// loading must not leave A in the editor under B's address.
let loadGeneration = 0

async function load() {
  const mine = ++loadGeneration
  staleSave.value = ''
  loading.value = true
  failure.value = ''
  missing.value = false
  touched.value = false
  try {
    const [list, cls] = await Promise.all([
      api.classes(),
      classId.value ? api.getClass(classId.value) : null,
    ])
    if (mine !== loadGeneration) return
    allClasses.value = list.items
    original.value = cls
    draft.value = cls ? draftFromClass(cls) : { name: '', description: '', fields: [] }
    template.value = ''
    remember()
    if (cls) void loadMembers(cls.id)
    else members.value = []
  } catch (error) {
    if (mine !== loadGeneration) return
    missing.value = isNotFoundFailure(error)
    failure.value = requestFailureMessage(error, 'This class could not be loaded')
  } finally {
    if (mine === loadGeneration) loading.value = false
  }
}

async function loadMembers(id: string) {
  try {
    const page = await api.listThings({ class_id: id, limit: 12 })
    if (original.value?.id !== id) return
    members.value = page.items
    membersTotal.value = page.total
  } catch {
    if (original.value?.id === id) members.value = []
  }
}

const message = useMessage()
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
    draft.value = { name: '', description: '', fields: [] }
    members.value = []
    remember()
    void load()
  },
  { immediate: true },
)

function useTemplate(name: string) {
  template.value = name
  const found = CLASS_TEMPLATES.find((item) => item.name === name)
  draft.value = found
    ? draftFromTemplate(found, allClasses.value)
    : { name: '', description: '', fields: [] }
}

function requestSave() {
  touched.value = true
  if (Object.keys(classDraftErrors(draft.value)).length) return
  if (removedInUse.value.length) confirmingSave.value = true
  else void save()
}

async function save() {
  // The address the save was made at: an answer arriving after the editor
  // moved on (another class, or another page) must not land anywhere.
  const target = classId.value
  const name = draft.value.name.trim()
  const mine = editorGeneration
  const movedOn = () => mine !== editorGeneration
  saving.value = true
  failure.value = ''
  try {
    const payload = classPayload(draft.value)
    const result = target ? await api.updateClass(target, payload) : await api.createClass(payload)
    if (movedOn()) {
      // Back on the class it saved. Nothing edited since: show what the
      // server now holds, or the next save would put the old values back.
      // Edited since: keep the edits and say, until the next load or save,
      // that this form now replaces a save the user may have forgotten —
      // unless the form was loaded with that save already in it.
      if (!unmounted && target && classId.value === target) {
        if (!dirty.value) void load()
        else if (JSON.stringify(classPayload(draftFromClass(result))) !== saved.value)
          staleSave.value = `Your earlier changes to ${name} were saved meanwhile. Saving this form replaces them.`
      }
      return
    }
    confirmingSave.value = false
    staleSave.value = ''
    original.value = result
    draft.value = draftFromClass(result)
    remember()
    if (!target) {
      created = result.id
      await router.replace(`/classes/${result.id}`)
    } else void loadMembers(result.id)
  } catch (error) {
    if (movedOn()) {
      // The editor is gone, and with it the edits: say so where the user is.
      message.warning(
        target ? `The changes to ${name} could not be saved.` : `${name} could not be created.`,
      )
      return
    }
    failure.value = requestFailureMessage(error, 'The class could not be saved')
    confirmingSave.value = false
  } finally {
    if (!movedOn()) saving.value = false
  }
}

async function removeClass() {
  if (!original.value) return
  const { id, name, things_count } = original.value
  const mine = editorGeneration
  const movedOn = () => mine !== editorGeneration
  deleteBusy.value = true
  deleteFailure.value = ''
  try {
    await api.deleteClass(id, things_count > 0)
    if (movedOn()) return
    remember()
    deleting.value = false
    await router.replace('/classes')
  } catch (error) {
    if (movedOn()) {
      message.warning(`${name} could not be deleted.`)
      return
    }
    deleteFailure.value = requestFailureMessage(error, 'The class could not be deleted')
  } finally {
    if (!movedOn()) deleteBusy.value = false
  }
}

function confirmLeave() {
  if (!dirty.value || saving.value || deleting.value) return true
  return confirmAction({
    title: 'Leave without saving?',
    content: 'The changes to this class are not saved yet.',
    confirmLabel: 'Leave',
    tone: 'danger',
  })
}

onBeforeRouteLeave(confirmLeave)
// /classes/A → /classes/B reuses this page: the same question.
onBeforeRouteUpdate((to, from) => (to.params.id === from.params.id ? true : confirmLeave()))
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
      <PageHeader eyebrow="Class" :title="draft.name.trim() || 'New class'" :subtitle="subtitle">
        <template #actions>
          <ActionButton :loading="saving" :disabled="!!classId && !dirty" @click="requestSave">
            {{ classId ? 'Save changes' : 'Create class' }}
          </ActionButton>
          <ActionMenu
            v-if="original"
            :options="[{ key: 'delete', label: 'Delete class…' }]"
            aria-label="Class actions"
            @select="deleting = true"
          />
        </template>
      </PageHeader>

      <InlineNotice v-if="failure" tone="error" class="c-gap">{{ failure }}</InlineNotice>
      <InlineNotice v-if="staleSave" tone="warning" class="c-gap">
        {{ staleSave }}
        <template #action>
          <SoftButton size="tiny" @click="load">Show saved version</SoftButton>
        </template>
      </InlineNotice>

      <div class="t-cols">
        <div class="t-stack">
          <PageCard v-if="!classId">
            <SectionHeader title="Start from" hint="a starting point you can change" size="sm" />
            <div class="inator-page-card__body c-templates">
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
                  type="textarea"
                  :autosize="{ minRows: 2, maxRows: 8 }"
                  maxlength="2000"
                  placeholder="What things of this class are"
                />
              </FormField>
            </FormStack>
          </PageCard>

          <ClassFieldsCard
            v-model:fields="draft.fields"
            :errors="errors"
            :stored="original?.fields"
            :accepts-options="acceptsOptions"
            empty="No fields yet. Text and number fields hold a value; an item slot holds other things (a Server's RAM)."
          />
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
            <p v-if="!members.length" class="t-empty t-inset">
              No thing has this class yet. Add it from a thing's page.
            </p>
          </PageCard>
        </div>
      </div>

      <RemoveFieldsModal
        v-model:show="confirmingSave"
        :fields="removedInUse"
        :saving="saving"
        @confirm="save"
      />

      <ModalCard
        v-if="original"
        v-model:show="deleting"
        :title="`Delete ${original.name}?`"
        size="narrow"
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
      </ModalCard>
    </template>
  </PageShell>
</template>

<style scoped>
.c-gap {
  margin-bottom: 12px;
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
.c-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
</style>
