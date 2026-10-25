<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ActionButton,
  FormField,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SoftButton,
} from '@inator/ui-kit'
import { NInputNumber } from 'naive-ui'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { AppliedClass, SlotState, Thing, ThingField } from '../api/contracts'
import { slotPreview } from '../lib/classes'

type Limits = { min: number; max: number | null }

const props = defineProps<{ thing: Thing; block: AppliedClass | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [] }>()

const limits = ref<Record<string, Limits>>({})
const busy = ref(false)
const failure = ref('')

const slots = computed(
  () =>
    (props.block?.fields ?? []).filter((field) => field.slot) as (ThingField & {
      slot: SlotState
    })[],
)

watch(show, (open) => {
  if (!open) return
  failure.value = ''
  limits.value = Object.fromEntries(
    slots.value.map((field) => [field.id, { min: field.slot.min, max: field.slot.max }]),
  )
})

function classLimits(field: ThingField & { slot: SlotState }): Limits {
  return { min: field.slot.class_min, max: field.slot.class_max }
}

function same(a: Limits, b: Limits): boolean {
  return a.min === b.min && a.max === b.max
}

// A limit changed and not saved: closing asks first (the kit's ModalCard `dirty`).
const dirty = computed(() =>
  slots.value.some(
    (field) =>
      limits.value[field.id] &&
      !same(limits.value[field.id], { min: field.slot.min, max: field.slot.max }),
  ),
)

function reset(field: ThingField & { slot: SlotState }) {
  limits.value[field.id] = classLimits(field)
}

async function save() {
  busy.value = true
  failure.value = ''
  try {
    for (const field of slots.value) {
      const wanted = limits.value[field.id]
      if (!wanted) continue
      const current = { min: field.slot.min, max: field.slot.max }
      if (same(wanted, current)) continue
      if (same(wanted, classLimits(field))) await api.clearSlotLimits(props.thing.id, field.id)
      else await api.setSlotLimits(props.thing.id, field.id, wanted)
    }
    emit('saved')
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The slots could not be set')
    emit('saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ModalCard
    v-model:show="show"
    :title="`Slots of ${thing.name}`"
    size="compact"
    :busy="busy"
    :dirty="dirty"
  >
    <FormStack>
      <p class="s-text">
        Only for {{ thing.name }}: when its {{ block?.name ?? 'class' }} differs from the others
        (this board has 4 DIMM). Other things of the class keep the class's numbers.
      </p>
      <div v-for="field in slots" :key="field.id" class="s-row">
        <div class="s-row__name">
          <span class="t-strong">{{ field.name }}</span>
          <span class="s-row__class t-dim">
            class: {{ slotPreview(field.slot.class_min, field.slot.class_max) }}
          </span>
        </div>
        <template v-if="limits[field.id]">
          <FormField label="Required" group surface>
            <n-input-number
              :value="limits[field.id]!.min"
              :min="0"
              placeholder="0"
              :max="100"
              :precision="0"
              button-placement="both"
              aria-label="Required count"
              @update:value="(value) => (limits[field.id]!.min = value ?? 0)"
            />
          </FormField>
          <FormField label="Max" group surface>
            <n-input-number
              v-model:value="limits[field.id]!.max"
              :min="Math.max(1, limits[field.id]!.min)"
              :max="1000"
              :precision="0"
              clearable
              placeholder="No limit"
              button-placement="both"
              aria-label="Maximum count"
            />
          </FormField>
          <div class="s-row__actions">
            <SoftButton
              v-if="!same(limits[field.id]!, classLimits(field))"
              size="tiny"
              variant="quiet"
              @click="reset(field)"
              >Use the class's</SoftButton
            >
          </div>
        </template>
      </div>
      <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="busy" @click="requestClose">Cancel</SoftButton>
        <ActionButton :loading="busy" @click="save">Save</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
</template>

<style scoped>
.s-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13.5px;
  line-height: 1.45;
}
.s-row {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  align-items: end;
  gap: 8px 12px;
  padding: 12px 0;
  border-top: 1px solid var(--color-border);
}
.s-row__name {
  display: grid;
  grid-column: 1 / -1;
  gap: 2px;
}
.s-row__class {
  font-size: 12.5px;
}
.s-row :deep(.n-input-number) {
  width: 100%;
}
.s-row__actions {
  grid-column: 1 / -1;
  display: flex;
  flex-wrap: wrap;
  gap: 4px;
}
@media (min-width: 481px) {
  .s-row {
    grid-template-columns: 136px 136px minmax(0, 1fr);
  }
  .s-row__actions {
    grid-column: auto;
  }
}
</style>
