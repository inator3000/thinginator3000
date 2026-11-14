<script setup lang="ts">
import { onBeforeUnmount, ref, watch } from 'vue'
import {
  Button,
  CardRows,
  EmptyState,
  Field,
  Loading,
  Modal,
  ModalFooter,
  Row,
  TextInput,
  ToneChip,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { ListItem, ThingListItem } from '../api/contracts'
import { pathText } from '../lib/things'
import ThingThumb from './ThingThumb.vue'

// Puts Things in a static list from its page: a search of the workspace's
// Things (the Things page's search, words or `class:server`), each found
// one with Add, or marked as in the list already. It stays open for more.
const props = defineProps<{ listId: string; inList: ReadonlySet<string> }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ added: [item: ListItem] }>()

const query = ref('')
const found = ref<ThingListItem[]>([])
const searching = ref(false)
const failure = ref('')
const adding = ref<string | null>(null)
let timer: ReturnType<typeof setTimeout> | undefined
let asked = 0

async function search() {
  const ask = ++asked
  searching.value = true
  failure.value = ''
  try {
    const page = await api.listThings({ q: query.value.trim() || undefined, limit: 20 })
    if (ask === asked) found.value = page.items
  } catch (error) {
    if (ask === asked) failure.value = requestFailureMessage(error, 'The search failed')
  } finally {
    if (ask === asked) searching.value = false
  }
}
watch(show, (open) => {
  if (!open) return
  query.value = ''
  found.value = []
  void search()
})
watch(query, () => {
  clearTimeout(timer)
  timer = setTimeout(() => void search(), 250)
})
onBeforeUnmount(() => clearTimeout(timer))

async function add(thing: ThingListItem) {
  if (adding.value) return
  adding.value = thing.id
  failure.value = ''
  try {
    emit('added', await api.addListItem(props.listId, thing.id))
  } catch (error) {
    failure.value = requestFailureMessage(error, `“${thing.name}” could not be added`)
  } finally {
    adding.value = null
  }
}
</script>

<template>
  <Modal v-model:show="show" title="Add things" size="default">
    <Field label="Search" :error="failure">
      <TextInput
        v-model="query"
        :maxlength="500"
        aria-label="Search things"
        placeholder="A name, or class:server"
        autocomplete="off"
      />
    </Field>
    <Loading v-if="searching && !found.length" label="Searching…" />
    <EmptyState v-else-if="!found.length" title="Nothing found" compact />
    <CardRows v-else class="l-found">
      <Row v-for="thing in found" :key="thing.id" :interactive="false">
        <template #leading>
          <ThingThumb :name="thing.name" :place="thing.is_place" :cover="thing.cover" :size="32" />
        </template>
        <span class="t-line t-strong">{{ thing.name }}</span>
        <span v-if="thing.path.length" class="t-meta"
          ><span class="t-line">{{ pathText(thing.path) }}</span></span
        >
        <template #trailing>
          <ToneChip v-if="inList.has(thing.id)" compact>In the list</ToneChip>
          <Button
            v-else
            size="small"
            :loading="adding === thing.id"
            :aria-label="`Add ${thing.name}`"
            @click="add(thing)"
          >
            Add
          </Button>
        </template>
      </Row>
    </CardRows>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button variant="primary" @click="requestClose">Done</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.l-found {
  margin-top: 12px;
}
</style>
