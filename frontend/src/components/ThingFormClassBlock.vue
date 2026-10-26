<script setup lang="ts">
import { FormStack } from '@inator/ui-kit'
import type { FormClass } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'
import FormBlock from './FormBlock.vue'
import ThingFormGrid from './ThingFormGrid.vue'

// One class's block in the Thing form: its text and number fields, and the
// slots it brings (filled on the Thing's page). It fills the form's field values.
defineProps<{
  block: FormClass
  values: Record<string, string>
  /** Still on the Thing; off, the block folds until Save. */
  kept: boolean
  cleared: string
}>()
const emit = defineEmits<{ remove: []; undo: [] }>()
</script>

<template>
  <FormBlock
    :title="block.name"
    :removed="!kept"
    :cleared="cleared"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <FormStack :gap="12">
      <ThingFormGrid v-if="block.fields.length">
        <ClassFieldInput
          v-for="field in block.fields"
          :key="field.id"
          v-model="values[field.id]"
          :field="field"
        />
      </ThingFormGrid>
      <p v-if="block.slots.length" class="t-form__slots">
        Slots {{ block.slots.join(', ') }}: filled on the thing's page.
      </p>
    </FormStack>
  </FormBlock>
</template>

<style scoped>
.t-form__slots {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
