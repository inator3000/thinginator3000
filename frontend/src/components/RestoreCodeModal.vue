<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  InlineNotice,
  Modal,
  ModalFooter,
  TextInput,
} from '@inator3000/ui-kit/v2'
import { parseCode } from '../lib/reservations'

// "I reserved something": the visitor types the code another browser showed
// them for this list, and this browser keeps it from then on.
const props = defineProps<{ busy: boolean; failure: string }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ restore: [key: string] }>()

const text = ref('')
const touched = ref(false)
const key = computed(() => parseCode(text.value))
const malformed = computed(() => touched.value && text.value.trim() !== '' && !key.value)
watch(show, (open) => {
  if (open) {
    text.value = ''
    touched.value = false
  }
})

function submit() {
  touched.value = true
  if (key.value && !props.busy) emit('restore', key.value)
}
</script>

<template>
  <Modal v-model:show="show" title="Enter your code" size="compact" :busy="busy">
    <form @submit.prevent="submit">
      <FormStack>
        <p class="p-restore__text">
          The code for this list from the browser you reserved on. This browser then shows your
          reservations and can undo them.
        </p>
        <Field label="Code for this list">
          <TextInput
            v-model="text"
            mono
            placeholder="ABCD-EFGH-JK"
            autocomplete="off"
            aria-label="Code for this list"
            @blur="touched = true"
          />
        </Field>
        <InlineNotice v-if="malformed" tone="warning">
          A code is ten letters and digits, like ABCD-EFGH-JK.
        </InlineNotice>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :loading="busy" :disabled="!key" @click="submit">Restore</Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.p-restore__text {
  margin: 0;
  color: var(--color-text-muted);
  line-height: 1.5;
}
</style>
