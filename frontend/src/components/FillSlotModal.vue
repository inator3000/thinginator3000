<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import { NIcon, NInput } from 'naive-ui'
import { CheckmarkCircle, EllipseOutline } from '@vicons/ionicons5'
import {
  ActionButton,
  FormField,
  FormStack,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ModalCard,
  ModalFooter,
  SearchInput,
  SegmentedPicker,
  SoftButton,
  ToneChip,
} from '@inator/ui-kit'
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
import { pluralName } from '../lib/classes'
import { pathText } from '../lib/things'
import ThingAvatar from './ThingAvatar.vue'
import ThingPath from './ThingPath.vue'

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
const values = ref<Record<string, string>>({})
const busy = ref(false)
const failure = ref('')
const touched = ref(false)
let searchTimer: ReturnType<typeof setTimeout> | undefined
let generation = 0

const accepts = computed(() => props.field?.slot.accepts_class ?? null)
const valueFields = computed(() =>
  (accepted.value?.fields ?? []).filter((field) => field.type !== 'item'),
)
const offClassWarning = computed(() => {
  if (!picked.value || !accepts.value || pickedAccepted.value) return ''
  return `${picked.value.thing.name} is not a ${accepts.value.name}. It goes into ${props.field?.name} anyway, flagged.`
})
const moveWarning = computed(() => {
  const candidate = picked.value
  if (!candidate?.will_move) return ''
  const from = pathText(candidate.thing.path) || 'where it is'
  return `It moves out of ${from}.`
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
// ModalCard `dirty`). Picking an existing one loses nothing.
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
  failure.value = ''
  touched.value = false
  accepted.value = null
  void search()
  const fieldId = props.field.id
  const acceptsId = props.field.slot.accepts_class?.id
  if (acceptsId) {
    try {
      const cls = await api.getClass(acceptsId)
      // Closed and opened for another slot meanwhile: that slot's class, not this one.
      if (show.value && props.field?.id === fieldId) accepted.value = cls
    } catch {
      // The new Thing still gets its name; its fields can be filled later.
    }
  }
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

// Taking a Thing out of another Thing (or its slot) is worth a flag; out of a
// box or a shelf it is just where it was kept.
function movesOut(candidate: SlotCandidate): boolean {
  const holder = candidate.thing.path.at(-1)
  return candidate.will_move && (!!candidate.thing.slot_field_id || !holder?.is_place)
}

async function install() {
  if (!props.field) return
  failure.value = ''
  touched.value = true
  busy.value = true
  try {
    if (mode.value === 'pick') {
      if (!picked.value) {
        failure.value = 'Pick a thing first'
        return
      }
      await api.moveThing(picked.value.thing.id, props.thing.id, props.field.id)
    } else {
      if (!name.value.trim()) return
      await api.createThing({
        name: name.value.trim(),
        parent_id: props.thing.id,
        slot_field_id: props.field.id,
        class_ids: accepted.value ? [accepted.value.id] : [],
        field_values: Object.entries(values.value)
          .filter(([, value]) => value.trim())
          .map(([field_id, value]) => ({ field_id, value })),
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
  <ModalCard
    v-model:show="show"
    :title="field ? `Fill ${field.name}` : 'Fill'"
    size="compact"
    class="t-modal--tall"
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
            accepts
              ? `Search ${pluralName(accepts.name).toLowerCase()} and other things…`
              : 'Search things…'
          "
          aria-label="Search things"
        />
        <InlineNotice v-if="offClassWarning" tone="warning">{{ offClassWarning }}</InlineNotice>
        <InlineNotice v-if="moveWarning" tone="info">{{ moveWarning }}</InlineNotice>
        <LoadingState v-if="loading && !found" size="compact" label="Looking…" />
        <template v-if="found">
          <section v-if="accepts" class="f-group">
            <header class="f-group__head">
              <span class="f-group__title">{{ pluralName(accepts.name) }}</span>
              <span class="f-group__count t-mono">{{ found.accepted.length }}</span>
              <span class="f-group__note t-dim">{{ field.name }} accepts this class</span>
            </header>
            <div class="f-list">
              <InteractiveRow
                v-for="(candidate, index) in found.accepted"
                :key="candidate.thing.id"
                :last="index === found.accepted.length - 1"
                @activate="pick(candidate, true)"
              >
                <template #leading><ThingAvatar :name="candidate.thing.name" /></template>
                <span class="t-line t-strong">{{ candidate.thing.name }}</span>
                <span class="t-meta">
                  <ThingPath
                    v-if="candidate.thing.path.length"
                    :path="candidate.thing.path"
                    prefix="in"
                  />
                  <span v-else class="t-line">Top level</span>
                  <ToneChip v-if="movesOut(candidate)" tone="warning" compact>will move</ToneChip>
                </span>
                <template #trailing>
                  <n-icon
                    :size="20"
                    :class="picked?.thing.id === candidate.thing.id ? 't-brand' : 't-dim'"
                  >
                    <CheckmarkCircle v-if="picked?.thing.id === candidate.thing.id" />
                    <EllipseOutline v-else />
                  </n-icon>
                </template>
              </InteractiveRow>
              <p v-if="!found.accepted.length" class="t-empty f-none">
                No {{ accepts.name }} {{ query.trim() ? 'matches' : 'yet' }}. Add a new one.
              </p>
            </div>
          </section>
          <section class="f-group">
            <header class="f-group__head">
              <span class="f-group__title">{{ accepts ? 'Other things' : 'Things' }}</span>
              <span class="f-group__count t-mono">{{ found.others.length }}</span>
              <span v-if="accepts" class="f-group__note t-dim">allowed, with a warning</span>
            </header>
            <div class="f-list">
              <InteractiveRow
                v-for="(candidate, index) in found.others"
                :key="candidate.thing.id"
                :last="index === found.others.length - 1"
                @activate="pick(candidate, !accepts)"
              >
                <template #leading><ThingAvatar :name="candidate.thing.name" /></template>
                <span class="t-line t-strong">{{ candidate.thing.name }}</span>
                <span class="t-meta">
                  <ThingPath
                    v-if="candidate.thing.path.length"
                    :path="candidate.thing.path"
                    prefix="in"
                  />
                  <span v-else class="t-line">Top level</span>
                  <ToneChip v-if="movesOut(candidate)" tone="warning" compact>will move</ToneChip>
                </span>
                <template #trailing>
                  <n-icon
                    :size="20"
                    :class="picked?.thing.id === candidate.thing.id ? 't-brand' : 't-dim'"
                  >
                    <CheckmarkCircle v-if="picked?.thing.id === candidate.thing.id" />
                    <EllipseOutline v-else />
                  </n-icon>
                </template>
              </InteractiveRow>
              <p v-if="!found.others.length" class="t-empty f-none">Nothing else matches.</p>
            </div>
          </section>
        </template>
      </template>

      <FormStack v-else>
        <FormField label="Name" :error="touched && !name.trim() ? 'Give it a name' : ''" surface>
          <n-input
            v-model:value="name"
            maxlength="200"
            :placeholder="accepts ? `A ${accepts.name.toLowerCase()}` : 'What goes in'"
          />
        </FormField>
        <p v-if="accepted" class="f-sheet__sub t-muted">
          It becomes a <strong>{{ accepted.name }}</strong>{{ valueFields.length ? ':' : '.' }}
        </p>
        <div v-if="valueFields.length" class="f-values">
          <FormField
            v-for="valueField in valueFields"
            :key="valueField.id"
            :label="valueField.unit ? `${valueField.name} (${valueField.unit})` : valueField.name"
            :optional="!valueField.required"
            surface
          >
            <n-input
              v-model:value="values[valueField.id]"
              :inputmode="valueField.type === 'number' ? 'decimal' : 'text'"
              :placeholder="valueField.type === 'number' ? '0' : ''"
              maxlength="2000"
            />
          </FormField>
        </div>
      </FormStack>

      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </div>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="busy" @click="requestClose">Cancel</SoftButton>
        <ActionButton :loading="busy" @click="install">{{
          mode === 'pick' ? `Install into ${thing.name}` : `Add to ${field?.name ?? 'slot'}`
        }}</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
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
.f-group {
  display: grid;
  gap: 6px;
}
.f-group__head {
  display: flex;
  align-items: baseline;
  gap: 8px;
  min-width: 0;
}
.f-group__title {
  color: var(--color-text-strong);
  font-size: 14.5px;
  font-weight: 600;
}
.f-group__count {
  color: var(--color-text-dim);
  font-size: 12.5px;
}
.f-group__note {
  margin-left: auto;
  overflow: hidden;
  font-size: 12px;
  text-overflow: ellipsis;
  white-space: nowrap;
}
.f-list {
  overflow: hidden;
  border: 1px solid var(--color-border);
  border-radius: 12px;
}
.f-none {
  padding: 12px 16px;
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
