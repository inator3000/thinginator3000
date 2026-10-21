<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { onBeforeRouteLeave, useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import { LockClosedOutline } from '@vicons/ionicons5'
import {
  ActionButton,
  EmptyState,
  FormStack,
  InlineNotice,
  LoadingState,
  PageCard,
  PageHeader,
  PageShell,
  SectionHeader,
  SoftButton,
  ToggleField,
  ToneChip,
  useConfirmAction,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { BuiltinClass } from '../../api/contracts'
import ClassFieldsCard from '../../components/ClassFieldsCard.vue'
import RemoveFieldsModal from '../../components/RemoveFieldsModal.vue'
import {
  type BuiltinDraft,
  builtinDraft,
  builtinDraftErrors,
  builtinPayload,
} from '../../lib/builtin'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const confirmAction = useConfirmAction()
const items = ref<BuiltinClass[]>([])
const loading = ref(true)
const failure = ref('')
const saveFailure = ref('')
const draft = ref<BuiltinDraft>({ hidden: [], fields: [] })
const saved = ref('')
const saving = ref(false)
const touched = ref(false)
const confirmingSave = ref(false)

const cls = computed(() => items.value.find((item) => item.key === route.params.block) ?? null)
const subtitle = computed(() => {
  const count = cls.value?.things_count ?? 0
  const custom = draft.value.fields.length
  const parts = ['Built-in', `${count} ${count === 1 ? 'thing shows' : 'things show'} it`]
  if (custom) parts.push(`${custom} custom ${custom === 1 ? 'field' : 'fields'}`)
  return parts.join(' · ')
})
const shownCount = computed(
  () => (cls.value?.fields ?? []).filter((field) => !draft.value.hidden.includes(field.key)).length,
)

const TYPE_LABELS: Record<string, string> = {
  text: 'Text',
  number: 'Number',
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
const removedInUse = computed(() => {
  const kept = new Set(draft.value.fields.map((field) => field.id))
  return (cls.value?.custom_fields ?? []).filter(
    (field) => !kept.has(field.id) && field.values_count,
  )
})

function reset() {
  draft.value = cls.value ? builtinDraft(cls.value) : { hidden: [], fields: [] }
  saved.value = payload()
  touched.value = false
}

function setShown(key: string, shown: boolean) {
  const hidden = draft.value.hidden.filter((item) => item !== key)
  draft.value.hidden = shown ? hidden : [...hidden, key]
}

function requestSave() {
  touched.value = true
  if (!cls.value || Object.keys(builtinDraftErrors(cls.value, draft.value)).length) return
  if (removedInUse.value.length) confirmingSave.value = true
  else void save()
}

async function save() {
  const current = cls.value
  if (!current) return
  saving.value = true
  saveFailure.value = ''
  try {
    const result = await api.updateBuiltinClass(current.key, builtinPayload(current, draft.value))
    items.value = items.value.map((item) => (item.key === result.key ? result : item))
    reset()
  } catch (error) {
    saveFailure.value = requestFailureMessage(error, 'The class could not be saved')
  } finally {
    confirmingSave.value = false
    saving.value = false
  }
}

onMounted(async () => {
  try {
    items.value = (await api.builtinClasses()).items
    reset()
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The class could not be loaded')
  } finally {
    loading.value = false
  }
})

onBeforeRouteLeave(() => {
  if (!dirty.value || saving.value) return true
  return confirmAction({
    title: 'Leave without saving?',
    content: 'The changes to this class are not saved yet.',
    confirmLabel: 'Leave',
    tone: 'danger',
  })
})
</script>

<template>
  <PageShell :padding-bottom="48">
    <LoadingState v-if="loading" label="Loading…" />
    <PageCard v-else-if="!cls">
      <EmptyState
        :title="failure ? 'Something went wrong' : 'No such class'"
        :description="failure || 'There is no built-in class by that name.'"
      >
        <template #actions>
          <SoftButton @click="router.push('/classes')">All classes</SoftButton>
        </template>
      </EmptyState>
    </PageCard>

    <template v-else>
      <PageHeader eyebrow="Class" :title="cls.name" :subtitle="subtitle">
        <template #actions>
          <ActionButton :loading="saving" :disabled="!dirty" @click="requestSave">
            Save changes
          </ActionButton>
        </template>
      </PageHeader>

      <InlineNotice v-if="saveFailure" tone="error" class="b-gap">{{ saveFailure }}</InlineNotice>

      <div class="t-cols">
        <div class="t-stack">
          <PageCard>
            <SectionHeader title="Built-in fields" :hint="`${shownCount} shown`" size="sm">
              <template #actions><ToneChip compact>Built-in</ToneChip></template>
            </SectionHeader>
            <div class="inator-page-card__body">
              <FormStack :gap="8">
                <ToggleField
                  v-for="field in cls.fields"
                  :key="field.key"
                  :label="field.name"
                  :model-value="field.hideable ? !draft.hidden.includes(field.key) : true"
                  :disabled="!field.hideable"
                  size="small"
                  :class="{ 'b-hidden': draft.hidden.includes(field.key) }"
                  @update:model-value="(shown) => setShown(field.key, shown)"
                >
                  <template #description>
                    <span class="b-desc">
                      <span>{{ TYPE_LABELS[field.type] ?? field.type }}</span>
                      <template v-if="!field.hideable">
                        <span class="b-lock">
                          <n-icon :size="12"><LockClosedOutline /></n-icon>
                          {{ LOCKED_REASON[field.key] ?? 'Always shown' }}
                        </span>
                      </template>
                      <span v-else-if="draft.hidden.includes(field.key)">Hidden · values kept</span>
                    </span>
                  </template>
                </ToggleField>
              </FormStack>
            </div>
          </PageCard>

          <ClassFieldsCard
            v-model:fields="draft.fields"
            title="Custom fields"
            :errors="errors"
            :types="['text', 'number']"
            :stored="cls.custom_fields"
            :empty="`Fields of your own, after the built-in ones: every thing that shows ${cls.name} gets them.`"
          />
        </div>

        <div class="t-stack">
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
        @confirm="save"
      />
    </template>
  </PageShell>
</template>

<style scoped>
.b-gap {
  margin-bottom: var(--inator-page-section-gap, 16px);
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
  color: var(--color-text-dim);
}
.b-hidden :deep(.inator-toggle-field__label) {
  color: var(--color-text-muted);
}
</style>
