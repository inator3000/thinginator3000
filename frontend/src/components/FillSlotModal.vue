<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  ListSection,
  Loading,
  Modal,
  ModalFooter,
  SearchInput,
  SegmentedPicker,
  Select,
  TextInput,
} from '@inator/ui-kit/v2'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type {
  SlotCandidate,
  SlotCandidates,
  SlotState,
  Thing,
  ThingClass,
  ThingField,
} from '../api/contracts'
import { orList, pluralName } from '../lib/classes'
import { useFollowing } from '../lib/following'
import { renderName } from '../lib/nameTemplates'
import { pathText } from '../lib/things'
import ClassFieldInput from './ClassFieldInput.vue'
import SlotCandidateRow from './SlotCandidateRow.vue'

const props = defineProps<{
  thing: Thing
  field: (ThingField & { slot: SlotState }) | null
  className: string
}>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ filled: [] }>()

type Mode = 'pick' | 'new'
const mode = ref<Mode>('pick')
const modes = [
  { value: 'pick' as Mode, label: 'Pick a thing' },
  { value: 'new' as Mode, label: 'New thing' },
]
const query = ref('')
const found = ref<SlotCandidates | null>(null)
const loading = ref(false)
const picked = ref<SlotCandidate | null>(null)
const pickedAccepted = ref(false)
const name = ref('')
const accepted = ref<ThingClass | null>(null)
/** The class a new Thing becomes, when the slot accepts several. */
const newClassId = ref('')
const values = ref<Record<string, string>>({})
const busy = ref(false)
const failure = ref('')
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
const newClassOptions = computed(() =>
  accepts.value.map((cls) => ({ value: cls.id, label: cls.name })),
)
const valueFields = computed(() =>
  (accepted.value?.fields ?? []).filter((field) => field.type !== 'item'),
)
// A field that follows another of the class shows its value as it is typed,
// and is left to the server while it follows. A new Thing has no built-in
// fields here: one following a column keeps what the server gives it.
const following = useFollowing({
  fields: () => valueFields.value,
  values: () => values.value,
  stored: () => '',
  source: (follows) => {
    const id = follows.field_id
    // Save sends a field typed into (below).
    const now = id && valueFields.value.some((field) => field.id === id) ? values.value[id] : ''
    const value = now?.trim() ?? ''
    return { changed: !!value, value }
  },
})
// Left empty, the new Thing's class names it: the name its template gives, as typed so far.
const autoName = computed(() => {
  const cls = accepted.value
  const fields = cls?.fields ?? []
  const typed = Object.fromEntries(
    fields.map((field) => [field.name, values.value[field.id]?.trim() || null]),
  )
  return renderName(cls?.name_template, cls?.name ?? null, {}, fields, typed)
})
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
  loading.value = true
  try {
    const result = await api.slotCandidates(props.thing.id, props.field.id, {
      q: query.value.trim() || undefined,
    })
    if (mine === generation) found.value = result
  } catch (error) {
    if (mine === generation)
      failure.value = requestFailureMessage(error, 'Things could not be loaded')
  } finally {
    if (mine === generation) loading.value = false
  }
}

// A new Thing typed in and not added: closing asks first (the kit's
// Modal `dirty`). Picking an existing one loses nothing.
const dirty = computed(
  () =>
    mode.value === 'new' &&
    (!!name.value.trim() || Object.values(values.value).some((value) => value.trim())),
)

watch(show, async (open) => {
  if (!open || !props.field) return
  mode.value = 'pick'
  query.value = ''
  found.value = null
  picked.value = null
  name.value = ''
  values.value = {}
  following.restart()
  failure.value = ''
  accepted.value = null
  newClassId.value = props.field.slot.accepts_classes[0]?.id ?? ''
  void search()
  void loadNewClass()
})
// Another class picked: the values typed were for the last one's fields.
watch(newClassId, () => {
  if (!show.value) return
  values.value = {}
  following.restart()
  void loadNewClass()
})

// The class a new Thing becomes, with the fields it fills right away.
// What is on its way, for which slot: an answer for another slot is dropped.
let classOnItsWay = ''
async function loadNewClass() {
  const fieldId = props.field?.id
  const classId = newClassId.value
  const key = `${fieldId}:${classId}`
  if (accepted.value?.id !== classId) accepted.value = null
  if (!classId || accepted.value || classOnItsWay === key) return
  classOnItsWay = key
  try {
    const cls = await api.getClass(classId)
    // Closed and opened for another slot (or another class picked) meanwhile.
    if (show.value && props.field?.id === fieldId && newClassId.value === classId)
      accepted.value = cls
  } catch {
    // The new Thing still gets its name and class; its fields can be filled later.
  } finally {
    if (classOnItsWay === key) classOnItsWay = ''
  }
}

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
    if (mode.value === 'pick') {
      if (!picked.value) {
        failure.value = 'Pick a thing first'
        return
      }
      const { thing: candidate } = picked.value
      if ((candidate.quantity ?? 1) > 1)
        await api.moveThing(candidate.id, props.thing.id, props.field.id, 1)
      else await api.moveThing(candidate.id, props.thing.id, props.field.id)
    } else {
      await api.createThing({
        // Left empty, its class's template names it.
        name: name.value.trim() || null,
        parent_id: props.thing.id,
        slot_field_id: props.field.id,
        // The class picked, whether its fields have come yet or not; values
        // only of the fields shown, which are that class's; none still
        // following another (the server fills it).
        class_ids: newClassId.value ? [newClassId.value] : [],
        field_values: valueFields.value
          .filter((field) => values.value[field.id]?.trim() && !following.following(field))
          .map((field) => ({ field_id: field.id, value: values.value[field.id]! })),
      })
    }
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
    :dirty="dirty"
  >
    <div v-if="field" class="f-sheet">
      <p class="f-sheet__sub t-muted">
        {{ thing.name }}
        · {{ className }}
        <template v-if="field.slot.max !== null">
          · {{ field.slot.count }} of {{ field.slot.max }}</template
        >
      </p>
      <SegmentedPicker v-model="mode" :options="modes" aria-label="Fill with" />

      <template v-if="mode === 'pick'">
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
                @pick="pick(candidate, true)"
              />
            </template>
            <template v-else #empty>
              No {{ acceptsNames }} {{ query.trim() ? 'matches' : 'yet' }}. Add a new one.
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
                @pick="pick(candidate, !accepts.length)"
              />
            </template>
            <template v-else #empty>Nothing else matches.</template>
          </ListSection>
        </template>
      </template>

      <FormStack v-else>
        <Field label="Name" :hint="name.trim() ? 'Clear it to name it from its class' : 'Auto'">
          <TextInput v-model="name" maxlength="200" :placeholder="autoName" />
        </Field>
        <Field v-if="accepts.length > 1" label="It becomes a">
          <Select
            v-model="newClassId"
            :options="newClassOptions"
            aria-label="Class of the new thing"
          />
        </Field>
        <p v-if="accepted && accepts.length === 1" class="f-sheet__sub t-muted">
          It becomes a <strong>{{ accepted.name }}</strong>{{ valueFields.length ? ':' : '.' }}
        </p>
        <div v-if="valueFields.length" class="f-values">
          <!-- The Thing form's own inputs: a link field is a url input that says a bad address. -->
          <ClassFieldInput
            v-for="valueField in valueFields"
            :key="valueField.id"
            v-model="values[valueField.id]"
            :field="valueField"
          />
        </div>
      </FormStack>

      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </div>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" @click="install">{{
          mode === 'pick' ? `Install into ${thing.name}` : `Add to ${field?.name ?? 'slot'}`
        }}</Button>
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
.f-values {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 12px;
}
@media (max-width: 480px) {
  .f-values {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
