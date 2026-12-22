<script setup lang="ts">
import {
  CardAction,
  FormGrid,
  FormSection,
  FormStack,
  Icon,
  icons,
  InfoTip,
} from '@inator3000/ui-kit/v2'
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
const slotCount = (count: number) => `${count} ${count === 1 ? 'slot' : 'slots'}`
</script>

<template>
  <FormSection
    :name="`class:${block.id}`"
    :title="block.name"
    :lit="lit"
    :removed="!kept"
    :cleared="cleared"
    :remove-label="`Remove ${block.name} from this thing`"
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
      <!-- The slots it brings, as one short line ("+ 10 slots ⓘ") under the
           fields: which they are and how they work is in the tip, so a class
           with many slots adds no paragraph to the form. The line stays for a
           class added in this form, whose slots button is not there yet. -->
      <div v-if="block.slots.length" class="t-form__slots">
        <InfoTip>
          <template #trigger>
            <span class="t-form__slots-count">+ {{ slotCount(block.slots.length) }}</span>
            <Icon name="info" :size="15" />
          </template>
          <span class="t-form__slots-names">{{ block.slots.join(', ') }}</span>
          Filled on the thing's page<template v-if="block.applied"
            >; how many this thing has is set from the slots button above and saved on its
            own</template
          >.
        </InfoTip>
      </div>
    </FormStack>
  </FormSection>
</template>

<style scoped>
.t-form__slots {
  display: flex;
  color: var(--color-text-muted);
  font-size: 13px;
}
.t-form__slots-count {
  margin-right: 6px;
}
.t-form__slots-names {
  display: block;
  margin-bottom: 4px;
  color: var(--color-text);
  font-weight: 600;
}
</style>
