<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  CardRows,
  EmptyState,
  Field,
  FormStack,
  Icon,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  Row,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { ThingList, ThingListRef } from '../api/contracts'
import { byName, takeOutQuestion } from '../lib/lists'

// Puts the Thing in the workspace's static lists, or takes it out: each list
// a row with Add, or Remove once it is in; a new list made here takes it at
// once. The note goes with the Thing into the lists it is added to now.
// `lists` is what the page shows of the lists that hold it; the dialog keeps
// it up to date.
const props = defineProps<{ thing: { id: string; name: string } }>()
const show = defineModel<boolean>('show', { required: true })
const holding = defineModel<ThingListRef[]>('lists', { required: true })

const lists = ref<ThingList[]>([])
const loading = ref(false)
const failure = ref('')
const loadFailure = ref('')
const note = ref('')
const busy = ref<string | null>(null)
const newName = ref('')
const holds = computed(() => new Set(holding.value.map((one) => one.id)))
const confirmAction = useConfirmAction()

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
    failure.value = ''
    void load()
  },
  { immediate: true },
)

function counted(list: ThingList, by: number): ThingList {
  return { ...list, item_count: (list.item_count ?? 0) + by }
}

async function add(list: ThingList) {
  if (busy.value) return
  busy.value = list.id
  failure.value = ''
  try {
    await api.addListItem(list.id, props.thing.id, note.value.trim() || null)
    holding.value = byName([...holding.value, { id: list.id, name: list.name }])
    lists.value = lists.value.map((one) => (one.id === list.id ? counted(one, 1) : one))
  } catch (error) {
    failure.value = requestFailureMessage(error, `It could not be put in “${list.name}”`)
  } finally {
    busy.value = null
  }
}

async function remove(list: ThingList) {
  if (busy.value) return
  if (!(await confirmAction(takeOutQuestion(props.thing.name, list.name)))) return
  busy.value = list.id
  failure.value = ''
  try {
    await api.removeListItem(list.id, props.thing.id)
    holding.value = holding.value.filter((one) => one.id !== list.id)
    lists.value = lists.value.map((one) => (one.id === list.id ? counted(one, -1) : one))
  } catch (error) {
    failure.value = requestFailureMessage(error, `It could not be taken out of “${list.name}”`)
  } finally {
    busy.value = null
  }
}

async function createAndAdd() {
  const name = newName.value.trim()
  if (!name || busy.value) return
  busy.value = 'new'
  failure.value = ''
  try {
    const made = await api.createList({ kind: 'static', name })
    lists.value = byName([...lists.value, made])
    newName.value = ''
    busy.value = null
    await add(made)
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The list could not be made')
  } finally {
    if (busy.value === 'new') busy.value = null
  }
}
</script>

<template>
  <Modal v-model:show="show" :title="`Add “${thing.name}” to a list`" size="medium">
    <FormStack>
      <Field
        label="Note in the list for this thing"
        hint="Optional, in the lists it goes into now: “the 50mm one”, “for Dad”."
      >
        <TextInput
          v-model="note"
          :maxlength="200"
          aria-label="Note in the list for this thing"
          autocomplete="off"
        />
      </Field>
      <Loading v-if="loading" label="Loading lists…" />
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
      <EmptyState
        v-else-if="!lists.length"
        title="No lists picked by hand yet"
        description="Name one below: the thing goes in at once."
        compact
      />
      <CardRows v-else class="l-pick">
        <Row v-for="list in lists" :key="list.id" :interactive="false">
          <span class="t-line t-strong">{{ list.name }}</span>
          <span class="t-meta"
            ><span class="t-line"
              >{{ list.item_count ?? 0 }}
              {{ list.item_count === 1 ? 'thing' : 'things' }}</span
            ></span
          >
          <template #trailing>
            <span v-if="holds.has(list.id)" class="l-pick__in">
              <Icon name="done" :size="16" class="l-pick__check" />
              <Button
                size="small"
                variant="quiet"
                tone="danger"
                :loading="busy === list.id"
                :aria-label="`Take it out of ${list.name}`"
                @click="remove(list)"
              >
                Remove
              </Button>
            </span>
            <Button
              v-else
              size="small"
              :loading="busy === list.id"
              :aria-label="`Add to ${list.name}`"
              @click="add(list)"
            >
              Add
            </Button>
          </template>
        </Row>
      </CardRows>
      <form class="l-new" @submit.prevent="createAndAdd">
        <Field label="New list" :error="failure">
          <div class="l-new__line">
            <TextInput
              v-model="newName"
              :maxlength="80"
              aria-label="New list name"
              placeholder="Wishlist, To sell…"
              autocomplete="off"
            />
            <Button :disabled="!newName.trim()" :loading="busy === 'new'" @click="createAndAdd">
              Create and add
            </Button>
          </div>
        </Field>
      </form>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button variant="primary" @click="requestClose">Done</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.l-pick__in {
  display: inline-flex;
  align-items: center;
  gap: 4px;
}
.l-pick__check {
  color: var(--color-success, var(--color-brand));
}
.l-new__line {
  display: flex;
  gap: 8px;
}
.l-new__line > :first-child {
  flex: 1;
  min-width: 0;
}
</style>
