<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  Button,
  InlineNotice,
  ListSection,
  LoadFailure,
  Loading,
  Modal,
  ModalFooter,
  SearchInput,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../api/client'
import type { SlotCandidate, SlotCandidates, SlotState, Thing, ThingField } from '../api/contracts'
import { orList, pluralName } from '../lib/classes'
import { pathText } from '../lib/things'
import SlotCandidateRow from './SlotCandidateRow.vue'

const props = defineProps<{
  thing: Thing
  field: (ThingField & { slot: SlotState }) | null
  className: string
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ filled: [] }>()

const query = ref('')
const found = ref<SlotCandidates | null>(null)
const loading = ref(false)
const picked = ref<SlotCandidate | null>(null)
const pickedAccepted = ref(false)
const busy = ref(false)
const failure = ref('')
const loadFailure = ref('')
let searchTimer: ReturnType<typeof setTimeout> | undefined
let generation = 0

const accepts = computed(() => props.field?.slot.accepts_classes ?? [])
const acceptsNames = computed(() => orList(accepts.value.map((cls) => cls.name)))
const acceptsPlural = computed(() =>
  orList(
    accepts.value.map((cls) => pluralName(cls.name)),
    'and',
  ),
)
const offClassWarning = computed(() => {
  if (!picked.value || !accepts.value.length || pickedAccepted.value) return ''
  return `${picked.value.thing.name} is not a ${acceptsNames.value}. It goes into ${props.field?.name} anyway, flagged.`
})
const moveWarning = computed(() => {
  const candidate = picked.value
  if (!candidate) return ''
  const from = pathText(candidate.thing.path)
  // Of a Thing of several, one goes into the slot (split off on the server).
  const quantity = candidate.thing.quantity ?? 1
  if (quantity > 1) {
    const rest = quantity - 1
    const where = candidate.will_move && from ? ` in ${from}` : ' where they are'
    return `One of the ${quantity} goes into ${props.field?.name}; ${rest} stay${where}.`
  }
  if (!candidate.will_move) return ''
  return `It moves out of ${from || 'where it is'}.`
})

async function search() {
  if (!props.field) return
  const mine = ++generation
  loadFailure.value = ''
  loading.value = true
  try {
    const result = await api.slotCandidates(props.thing.id, props.field.id, {
      q: query.value.trim() || undefined,
    })
    if (mine === generation) found.value = result
  } catch (error) {
    if (mine === generation)
      loadFailure.value = requestFailureMessage(error, 'Things could not be loaded')
  } finally {
    if (mine === generation) loading.value = false
  }
}

watch(show, async (open) => {
  if (!open || !props.field) return
  query.value = ''
  found.value = null
  picked.value = null
  failure.value = ''
  void search()
})
watch(query, () => {
  if (!show.value) return
  clearTimeout(searchTimer)
  searchTimer = setTimeout(search, 250)
})
onBeforeUnmount(() => clearTimeout(searchTimer))

function pick(candidate: SlotCandidate, isAccepted: boolean) {
  picked.value = candidate
  pickedAccepted.value = isAccepted
}

// What is inside already comes as one group, of an accepted class or not.
function isAccepted(candidate: SlotCandidate): boolean {
  const ids = new Set(accepts.value.map((cls) => cls.id))
  return !ids.size || candidate.thing.classes.some((cls) => ids.has(cls.id))
}

async function install() {
  if (!props.field) return
  failure.value = ''
  busy.value = true
  try {
    if (!picked.value) {
      failure.value = 'Pick a thing first'
      return
    }
    const { thing: candidate } = picked.value
    if ((candidate.quantity ?? 1) > 1)
      await api.moveThing(candidate.id, props.thing.id, props.field.id, 1)
    else await api.moveThing(candidate.id, props.thing.id, props.field.id)
    emit('filled')
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, `${props.field.name} could not be filled`)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <!-- `tall`: the list filters as one types and keeps one height. -->
  <Modal
    v-model:show="show"
    :title="field ? `Fill ${field.name}` : 'Fill'"
    size="compact"
    tall
    :busy="busy"
  >
    <div v-if="field" class="f-sheet">
      <p class="f-sheet__sub t-muted">
        {{ thing.name }}
        · {{ className }}
        <template v-if="field.slot.max !== null">
          · {{ field.slot.count }} of {{ field.slot.max }}</template
        >
      </p>
      <SearchInput
        v-model="query"
        :placeholder="
          accepts.length
            ? `Search ${acceptsPlural.toLowerCase()} and other things…`
            : 'Search things…'
        "
        aria-label="Search things"
      />
      <InlineNotice v-if="offClassWarning" tone="warning">{{ offClassWarning }}</InlineNotice>
      <InlineNotice v-if="moveWarning" tone="info">{{ moveWarning }}</InlineNotice>
      <Loading v-if="loading && !found" compact label="Looking…" />
      <template v-if="found">
        <!-- Loose inside the Thing already: the usual case on an older record,
               whose parts were put inside before it had slots. Only the slot changes. -->
        <ListSection
          v-if="found.inside.length"
          title="Already inside"
          :count="found.inside.length"
          note="stays where it is, goes into the slot"
          data-group="inside"
        >
          <SlotCandidateRow
            v-for="candidate in found.inside"
            :key="candidate.thing.id"
            :candidate="candidate"
            :picked="picked?.thing.id === candidate.thing.id"
            :slot-name="field.name"
            @pick="pick(candidate, isAccepted(candidate))"
          />
        </ListSection>
        <ListSection
          v-if="accepts.length"
          :title="acceptsPlural"
          :count="found.accepted.length"
          :note="`${field.name} accepts ${accepts.length === 1 ? 'this class' : 'these classes'}`"
          data-group="accepted"
        >
          <!-- The rows slot only when there are rows: the kit frames the slot
                 itself, and an empty list in it would still take its 4px. -->
          <template v-if="found.accepted.length" #default>
            <SlotCandidateRow
              v-for="candidate in found.accepted"
              :key="candidate.thing.id"
              :candidate="candidate"
              :picked="picked?.thing.id === candidate.thing.id"
              :slot-name="field.name"
              @pick="pick(candidate, true)"
            />
          </template>
          <template v-else #empty>
            No {{ acceptsNames }} {{ query.trim() ? 'matches' : 'yet' }}.
          </template>
        </ListSection>
        <ListSection
          :title="accepts.length ? 'Other things' : 'Things'"
          :count="found.others.length"
          :note="accepts.length ? 'allowed, with a warning' : ''"
          data-group="others"
        >
          <template v-if="found.others.length" #default>
            <SlotCandidateRow
              v-for="candidate in found.others"
              :key="candidate.thing.id"
              :candidate="candidate"
              :picked="picked?.thing.id === candidate.thing.id"
              :slot-name="field.name"
              @pick="pick(candidate, !accepts.length)"
            />
          </template>
          <template v-else #empty>Nothing else matches.</template>
        </ListSection>
      </template>

      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      <LoadFailure v-else-if="loadFailure" :message="loadFailure" @retry="search" />
    </div>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" @click="install"
          >Install into {{ thing.name }}</Button
        >
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.f-sheet {
  display: grid;
  gap: 12px;
}
.f-sheet__sub {
  margin: 0;
  font-size: 13.5px;
}
</style>
