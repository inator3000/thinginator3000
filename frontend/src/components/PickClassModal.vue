<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  CardRows,
  EmptyState,
  InlineNotice,
  LoadFailure,
  Loading,
  Modal,
  Row,
  SearchInput,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { ThingClass } from '../api/contracts'
import { classSummary } from '../lib/classes'
import ThingAvatar from './ThingAvatar.vue'

// The class the Things picked on the Things page all get: one of the
// workspace's. The page applies it (`pick`) and says how it went in
// `failure`; the dialog only chooses.
const props = defineProps<{
  count: number
  busy: boolean
  failure: string
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ pick: [cls: ThingClass] }>()

const classes = ref<ThingClass[]>([])
const query = ref('')
const loading = ref(false)
const loadFailure = ref('')

const offered = computed(() => {
  const q = query.value.trim().toLocaleLowerCase()
  return classes.value.filter((cls) => !q || cls.name.toLocaleLowerCase().includes(q))
})

async function load() {
  loadFailure.value = ''
  loading.value = true
  try {
    classes.value = (await api.classes()).items
  } catch (error) {
    loadFailure.value = requestFailureMessage(error, 'Classes could not be loaded')
  } finally {
    loading.value = false
  }
}
watch(
  show,
  (open) => {
    if (!open) return
    query.value = ''
    void load()
  },
  { immediate: true },
)

function pick(cls: ThingClass) {
  if (!props.busy) emit('pick', cls)
}
</script>

<template>
  <!-- `tall`: the list filters as one types and keeps one height. -->
  <Modal
    v-model:show="show"
    :title="`Add a class to ${count} ${count === 1 ? 'thing' : 'things'}`"
    size="compact"
    tall
    :busy="busy"
  >
    <div class="t-pick-class">
      <SearchInput v-model="query" placeholder="Search classes…" aria-label="Search classes" />
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="load" />
      <Loading v-if="loading && !classes.length" compact label="Loading…" />
      <EmptyState
        v-else-if="!classes.length && !loadFailure"
        title="No classes yet"
        description="Make one in Classes: it gives things fields and slots."
        compact
      />
      <CardRows v-else-if="offered.length" class="t-modal-bleed">
        <Row
          v-for="cls in offered"
          :key="cls.id"
          :disabled="busy"
          :aria-label="`Add ${cls.name}`"
          @activate="pick(cls)"
        >
          <template #leading><ThingAvatar :name="cls.name" /></template>
          <span class="t-line t-strong">{{ cls.name }}</span>
          <span class="t-meta"><span class="t-line">{{ classSummary(cls) }}</span></span>
        </Row>
      </CardRows>
    </div>
  </Modal>
</template>

<style scoped>
.t-pick-class {
  display: grid;
  gap: 12px;
}
</style>
