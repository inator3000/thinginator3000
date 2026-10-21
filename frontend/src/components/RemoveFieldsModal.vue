<script setup lang="ts">
import { FormStack, ModalCard, ModalFooter, SoftButton } from '@inator/ui-kit'
import type { ThingClass } from '../api/contracts'

/** Asks before a save deletes fields Things have values in, or sit in. */
defineProps<{ fields: ThingClass['fields']; saving: boolean }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ confirm: [] }>()
</script>

<template>
  <ModalCard v-model:show="show" title="Remove fields in use?" size="narrow">
    <FormStack>
      <p class="c-text">Saving deletes these fields:</p>
      <ul class="c-list">
        <li v-for="field in fields" :key="field.id">
          <strong>{{ field.name }}</strong>
          <span class="t-muted">
            —
            {{
              field.type === 'item'
                ? `${field.slotted_count} ${field.slotted_count === 1 ? 'thing leaves' : 'things leave'} the slot and stay inside`
                : `${field.values_count} ${field.values_count === 1 ? 'value goes' : 'values go'}`
            }}
          </span>
        </li>
      </ul>
    </FormStack>
    <template #footer>
      <ModalFooter>
        <SoftButton @click="show = false">Cancel</SoftButton>
        <SoftButton tone="danger" :loading="saving" @click="emit('confirm')"
          >Save and remove</SoftButton
        >
      </ModalFooter>
    </template>
  </ModalCard>
</template>

<style scoped>
.c-text {
  margin: 0;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
.c-list {
  display: grid;
  gap: 6px;
  margin: 0;
  padding-left: 18px;
  font-size: 14px;
}
</style>
