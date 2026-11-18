<script setup lang="ts">
import {
  CardAction,
  FormGrid,
  FormSection,
  FormStack,
  Icon,
  icons,
  InfoTip,
} from '@inator/ui-kit/v2'
import type { FormClass } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'

// One class's block in the Thing form: its text and number fields, and the
// slots it brings (filled on the Thing's page; how many this Thing has of
// each is set from here). It fills the form's field values.
defineProps<{
  block: FormClass
  values: Record<string, string>
  /** The fields' errors by field id. */
  fieldErrors: Record<string, string>
  /** Still on the Thing; off, the block folds until Save. */
  kept: boolean
  cleared: string
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: []; limits: [] }>()
</script>

<template>
  <FormSection
    :name="`class:${block.id}`"
    :title="block.name"
    :lit="lit"
    :removed="!kept"
    :cleared="cleared"
    remove-label="Remove from this thing"
    :data-focus="`class:${block.id}`"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <template v-if="block.applied && block.slots.length" #actions>
      <CardAction label="Set slots for this thing" @click="emit('limits')">
        <icons.options />
      </CardAction>
    </template>
    <FormStack :gap="12">
      <FormGrid v-if="block.fields.length">
        <ClassFieldInput
          v-for="field in block.fields"
          :key="field.id"
          v-model="values[field.id]"
          :field="field"
          :error="fieldErrors[field.id]"
        />
      </FormGrid>
      <!-- The slots by name; how they work is behind the ⓘ, not in the form's way. -->
      <p v-if="block.slots.length" class="t-form__slots">
        <span class="t-form__slots-title">Slots</span>
        <span>{{ block.slots.join(', ') }}</span>
        <InfoTip class="t-form__slots-tip" aria-label="About slots">
          <template #trigger>
            <Icon name="info" :size="15" />
          </template>
          Filled on the thing's page<template v-if="block.applied"
            >; how many this thing has is set from the slots button above and saved on its
            own</template
          >.
        </InfoTip>
      </p>
    </FormStack>
  </FormSection>
</template>

<style scoped>
.t-form__slots {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 6px;
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-form__slots-title {
  color: var(--color-text);
  font-weight: 600;
}
.t-form__slots-tip {
  color: var(--color-text-muted);
}
</style>
