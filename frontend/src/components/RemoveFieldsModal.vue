<script setup lang="ts">
import { ref, watch } from 'vue'
import { Button, Checkbox, FormStack, Modal, ModalFooter } from '@inator3000/ui-kit/v2'
import type { ThingClass } from '../api/contracts'

/** Asks before a save deletes fields Things have values in, or sit in. The
 * values are kept on their Things as archived values unless "Delete archived
 * values" is ticked (`confirm(true)`). */
const props = withDefaults(
  defineProps<{ fields: ThingClass['fields']; saving: boolean; discardable?: boolean }>(),
  { discardable: true },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ confirm: [discard: boolean] }>()
const discard = ref(false)
watch(show, (open) => {
  if (open) discard.value = false
})
const holdsValues = () => props.fields.some((field) => field.type !== 'item' && field.values_count)
</script>

<template>
  <Modal v-model:show="show" title="Remove fields in use?" size="narrow" :busy="saving">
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
                : discard
                  ? `${field.values_count} ${field.values_count === 1 ? 'value goes' : 'values go'}`
                  : `${field.values_count} ${field.values_count === 1 ? 'value is' : 'values are'} archived`
            }}
          </span>
        </li>
      </ul>
      <p v-if="holdsValues() && !discard" class="c-text">
        Archived values stay on their things under Archived fields; a field of the same name brings
        them back.
      </p>
      <Checkbox v-if="discardable && holdsValues()" v-model="discard"
        >Delete archived values</Checkbox
      >
    </FormStack>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="saving" @click="requestClose">Cancel</Button>
        <Button variant="primary" tone="danger" :loading="saving" @click="emit('confirm', discard)"
          >Save and remove</Button
        >
      </ModalFooter>
    </template>
  </Modal>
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
