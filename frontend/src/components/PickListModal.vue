<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  CardRows,
  EmptyState,
  Field,
  FormStack,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  Row,
  TextInput,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { ThingList } from '../api/contracts'
import { byName } from '../lib/lists'

// The static list the Things picked on the Things page go into: one of the
// workspace's, or a new one named here. The page puts them in (`pick`) and
// says how it went in `failure`; the dialog only chooses.
const props = defineProps<{
  count: number
  busy: boolean
  failure: string
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ pick: [list: ThingList, note: string | null] }>()

const lists = ref<ThingList[]>([])
const loading = ref(false)
const loadFailure = ref('')
const makeFailure = ref('')
const note = ref('')
const newName = ref('')
const creating = ref(false)

async function load() {
  loadFailure.value = ''
  loading.value = true
  try {
    lists.value = (await api.lists()).items.filter((one) => one.kind === 'static')
  } catch (error) {
    loadFailure.value = requestFailureMessage(error, 'The lists could not be loaded')
  } finally {
    loading.value = false
  }
}
watch(
  show,
  (open) => {
    if (!open) return
    note.value = ''
    newName.value = ''
    makeFailure.value = ''
    void load()
  },
  { immediate: true },
)

function pick(list: ThingList) {
  if (props.busy || creating.value) return
  emit('pick', list, note.value.trim() || null)
}

async function createAndPick() {
  const name = newName.value.trim()
  if (!name || props.busy || creating.value) return
  creating.value = true
  makeFailure.value = ''
  try {
    const made = await api.createList({ kind: 'static', name })
    lists.value = byName([...lists.value, made])
    newName.value = ''
    creating.value = false
    pick(made)
  } catch (error) {
    makeFailure.value = requestFailureMessage(error, 'The list could not be made')
  } finally {
    creating.value = false
  }
}

const noteLabel = computed(() =>
  props.count === 1 ? 'Note in the list for this thing' : 'Note in the list for these things',
)
const noteHint = computed(
  () => `Optional, shown beside ${props.count === 1 ? 'it' : 'each of them'}: “for Dad”.`,
)
</script>

<template>
  <Modal
    v-model:show="show"
    :title="`Add ${count} ${count === 1 ? 'thing' : 'things'} to a list`"
    size="medium"
    :busy="busy"
  >
    <FormStack>
      <Field :label="noteLabel" :hint="noteHint">
        <TextInput v-model="note" :maxlength="200" :aria-label="noteLabel" autocomplete="off" />
      </Field>
      <InlineNotice v-if="failure || makeFailure" tone="error">{{
        failure || makeFailure
      }}</InlineNotice>
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
      <Loading v-if="loading" label="Loading lists…" />
      <EmptyState
        v-else-if="!lists.length && !loadFailure"
        title="No lists picked by hand yet"
        description="Name one below: they go in at once."
        compact
      />
      <CardRows v-else-if="lists.length" class="t-pick-list">
        <Row
          v-for="list in lists"
          :key="list.id"
          :disabled="busy || creating"
          :aria-label="`Add to ${list.name}`"
          @activate="pick(list)"
        >
          <span class="t-line t-strong">{{ list.name }}</span>
          <span class="t-meta"
            ><span class="t-line"
              >{{ list.item_count ?? 0 }} {{ list.item_count === 1 ? 'thing' : 'things' }}</span
            ></span
          >
          <template #trailing>
            <span class="t-pick-list__add">Add</span>
          </template>
        </Row>
      </CardRows>
      <form class="t-pick-list__new" @submit.prevent="createAndPick">
        <Field label="New list">
          <div class="t-pick-list__line">
            <TextInput
              v-model="newName"
              :maxlength="80"
              aria-label="New list name"
              placeholder="Wishlist, To sell…"
              autocomplete="off"
            />
            <Button type="submit" :disabled="!newName.trim() || busy" :loading="creating">
              Create and add
            </Button>
          </div>
        </Field>
      </form>
    </FormStack>
  </Modal>
</template>

<style scoped>
.t-pick-list__add {
  color: var(--color-brand);
  font-size: 13px;
  font-weight: 600;
}
.t-pick-list__line {
  display: flex;
  gap: 8px;
}
.t-pick-list__line > :first-child {
  flex: 1;
  min-width: 0;
}
</style>
