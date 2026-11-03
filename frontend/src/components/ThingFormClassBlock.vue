<script setup lang="ts">
import { OptionsOutline } from '@vicons/ionicons5'
import { CardAction, FormStack } from '@inator/ui-kit'
import type { FormClass } from '../lib/thingFormBlocks'
import ClassFieldInput from './ClassFieldInput.vue'
import ThingFormGrid from './ThingFormGrid.vue'
import ThingFormSection from './ThingFormSection.vue'

// One class's block in the Thing form: its text and number fields, and the
// slots it brings (filled on the Thing's page; how many this Thing has of
// each is set from here). It fills the form's field values.
defineProps<{
  block: FormClass
  values: Record<string, string>
  /** Still on the Thing; off, the block folds until Save. */
  kept: boolean
  cleared: string
  lit: boolean
}>()
const emit = defineEmits<{ remove: []; undo: []; limits: [] }>()
</script>

<template>
  <ThingFormSection
    :name="`class:${block.id}`"
    :title="block.name"
    :lit="lit"
    :removed="!kept"
    :cleared="cleared"
    :data-focus="`class:${block.id}`"
    @remove="emit('remove')"
    @undo="emit('undo')"
  >
    <template v-if="block.applied && block.slots.length" #actions>
      <CardAction label="Set slots for this thing" :icon="OptionsOutline" @click="emit('limits')" />
    </template>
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
        Slots {{ block.slots.join(', ') }}: filled on the thing's page<template v-if="block.applied"
          >; how many this thing has is set from the slots button above and saved on its
          own</template
        >.
      </p>
    </FormStack>
  </ThingFormSection>
</template>

<style scoped>
.t-form__slots {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 13px;
}
</style>
