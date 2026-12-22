<script setup lang="ts">
import { computed, onBeforeUnmount, ref, useTemplateRef, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  TextInput,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { isApiError, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { MaintenanceRule, ThingListItem } from '../api/contracts'
import { loadQueryVocabulary } from '../lib/queryVocabulary'
import { useSaveShortcut } from '../lib/saveShortcut'
import { type QueryProblem, type QueryVocabulary, queryProblem } from '../lib/thingQuery'
import ThingQueryInput from './ThingQueryInput.vue'

// A maintenance rule: a name and a search, typed in the Things page's own
// search box (its suggestions and help). Under it, what the search finds
// right now: how many, and the first few by name. A new rule may come with
// a search already (Create maintenance rule on Things).
const props = withDefaults(
  defineProps<{
    rule?: MaintenanceRule | null
    query?: string
  }>(),
  { rule: null, query: '' },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [rule: MaintenanceRule]; deleted: [id: string] }>()

const PREVIEW = 6
const toast = useToast()
const confirmAction = useConfirmAction()
const name = ref('')
const q = ref('')
const opened = ref({ name: '', q: '' })
const busy = ref(false)
const failure = ref('')
const vocabulary = ref<QueryVocabulary>({ classes: [], tags: [], places: [] })
const found = ref<{ total: number; items: ThingListItem[] } | null>(null)
const problem = ref<(QueryProblem & { text: string }) | null>(null)
const looking = ref(false)

watch(
  show,
  async (open) => {
    if (!open) return
    name.value = props.rule?.name ?? ''
    q.value = props.rule?.q ?? props.query.trim()
    opened.value = { name: name.value.trim(), q: q.value.trim() }
    failure.value = ''
    found.value = null
    problem.value = null
    void look()
    vocabulary.value = await loadQueryVocabulary()
  },
  { immediate: true },
)

// The preview reads after a pause in typing, as the Things page does.
let timer: ReturnType<typeof setTimeout> | undefined
let asked = 0
watch(q, () => {
  clearTimeout(timer)
  timer = setTimeout(() => void look(), 300)
})
onBeforeUnmount(() => clearTimeout(timer))

async function look() {
  const text = q.value.trim()
  const ask = ++asked
  if (!text) {
    found.value = null
    problem.value = null
    return
  }
  looking.value = true
  try {
    const page = await api.listThings({ q: text, limit: PREVIEW })
    if (ask !== asked) return
    found.value = { total: page.total ?? page.items.length, items: page.items }
    problem.value = null
  } catch (error) {
    if (ask !== asked) return
    found.value = null
    const said = isApiError(error) && error.status === 422 ? queryProblem(text, error.body) : null
    problem.value = said ? { ...said, text } : null
  } finally {
    if (ask === asked) looking.value = false
  }
}

const shownProblem = computed(() =>
  problem.value && problem.value.text === q.value.trim() ? problem.value : null,
)
const changed = computed(
  () => name.value.trim() !== (props.rule?.name ?? '') || q.value.trim() !== (props.rule?.q ?? ''),
)
// What the dialog opened with, a search from Things included: closing asks
// only about what was typed since.
const edited = computed(
  () => name.value.trim() !== opened.value.name || q.value.trim() !== opened.value.q,
)
const ready = computed(
  () => !!name.value.trim() && !!q.value.trim() && !shownProblem.value && changed.value,
)
const matches = computed(() => {
  if (!found.value) return ''
  const { total } = found.value
  return total === 1 ? '1 thing matches now' : `${total} things match now`
})

async function save() {
  if (!ready.value || busy.value) return
  busy.value = true
  failure.value = ''
  const body = { name: name.value.trim(), q: q.value.trim() }
  try {
    const saved = props.rule
      ? await api.updateMaintenanceRule(props.rule.id, body)
      : await api.createMaintenanceRule(body)
    emit('saved', saved)
    show.value = false
  } catch (error) {
    const said = isApiError(error) && error.status === 422 ? queryProblem(body.q, error.body) : null
    if (said) problem.value = { ...said, text: body.q }
    else failure.value = requestFailureMessage(error, 'The rule could not be saved')
  } finally {
    busy.value = false
  }
}

async function remove() {
  const rule = props.rule
  if (!rule) return
  const yes = await confirmAction({
    title: `Delete “${rule.name}”?`,
    content: 'The rule goes for everyone in this workspace. The things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  busy.value = true
  try {
    await api.deleteMaintenanceRule(rule.id)
    emit('deleted', rule.id)
    show.value = false
    toast.success(`“${rule.name}” deleted`)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The rule could not be deleted')
  } finally {
    busy.value = false
  }
}

const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut(
  {
    active: () => show.value,
    ready: () => ready.value && !busy.value,
    save,
    within: () => saveButton.value,
  },
  () => (props.rule ? 'Save' : 'Create rule'),
)
</script>

<template>
  <Modal
    v-model:show="show"
    :title="rule ? 'Edit maintenance rule' : 'New maintenance rule'"
    size="medium"
    :busy="busy"
    :dirty="edited"
  >
    <form @submit.prevent="save">
      <FormStack>
        <Field label="Name" :error="failure">
          <TextInput
            v-model="name"
            :maxlength="80"
            aria-label="Name"
            placeholder="SIM cards expiring"
            autocomplete="off"
          />
        </Field>
        <Field
          label="Search"
          hint="Every thing this search finds shows up under the rule. Compare a date to give each one a due day: sim.expiry<+60d, warranty<today."
        >
          <ThingQueryInput
            v-model="q"
            :vocabulary="vocabulary"
            :problem="shownProblem"
            placeholder="class:sim sim.expiry<+60d"
            aria-label="Search"
          />
        </Field>
        <div class="t-rule-preview" data-testid="rule-preview" aria-live="polite">
          <template v-if="found">
            <span class="t-strong">{{ matches }}</span>
            <ul v-if="found.items.length" class="t-rule-preview__names">
              <li v-for="thing in found.items" :key="thing.id">{{ thing.name }}</li>
              <li v-if="found.total > found.items.length" class="t-meta">
                and {{ found.total - found.items.length }} more
              </li>
            </ul>
          </template>
          <span v-else-if="!q.trim()" class="t-meta">Type a search to see what it finds.</span>
        </div>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button v-if="rule" tone="danger" :disabled="busy" class="t-rule-delete" @click="remove">
          Delete
        </Button>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :disabled="!ready"
          :loading="busy"
          @click="save"
        >
          {{ rule ? 'Save' : 'Create rule' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-rule-preview {
  display: grid;
  gap: var(--ik-space-1, 4px);
  min-height: 1.5em;
}
.t-rule-preview__names {
  margin: 0;
  padding-left: 1.2em;
  display: grid;
  gap: 2px;
}
.t-rule-delete {
  margin-right: auto;
}
</style>
