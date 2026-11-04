<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NInput } from 'naive-ui'
import { InlineNotice } from '@inator/ui-kit'
import { Button, Field, FormStack, Modal, ModalFooter } from '@inator/ui-kit/v2'
import type { ThingStatus } from '../api/contracts'
import { STATUS_LABELS, STATUS_NOTE_MAX, statusNotePlaceholder } from '../lib/things'

// "Mark as gone" from the Thing page's menu: the change of status, and why, if the user says.
const props = defineProps<{ status: ThingStatus | null; busy: boolean; failure: string }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ confirm: [note: string] }>()

const note = ref('')
watch(show, (open) => {
  if (open) note.value = ''
})
const label = computed(() =>
  props.status ? `Mark as ${STATUS_LABELS[props.status].toLowerCase()}` : '',
)
// A note typed and not saved: closing asks first (the kit's Modal `dirty`).
const dirty = computed(() => !!note.value.trim())

function confirm() {
  if (!props.busy) emit('confirm', note.value.trim())
}
</script>

<template>
  <Modal v-model:show="show" :title="label" size="compact" :busy="busy" :dirty="dirty">
    <form @submit.prevent="confirm">
      <FormStack>
        <Field label="Why?" optional>
          <n-input
            v-model:value="note"
            :placeholder="status ? statusNotePlaceholder(status) : ''"
            :maxlength="STATUS_NOTE_MAX"
            aria-label="Why the status changes"
          />
        </Field>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" @click="confirm">{{ label }}</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
