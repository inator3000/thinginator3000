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

// Settings → a workspace → Delete: everything in it goes for every member,
// so the name is typed out first (the server compares it too).
const props = defineProps<{ name: string; summary: string; busy: boolean; failure: string }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ confirm: [typed: string] }>()

const typed = ref('')
watch(show, (open) => {
  if (open) typed.value = ''
})
const matches = computed(() => typed.value.trim() === props.name.trim())

function confirm() {
  if (matches.value && !props.busy) emit('confirm', typed.value.trim())
}
</script>

<template>
  <Modal v-model:show="show" :title="`Delete ${name}`" size="compact" :busy="busy">
    <form @submit.prevent="confirm">
      <FormStack>
        <p class="t-delete-workspace__text">
          Deletes {{ summary }} for every member. This can’t be undone; export it first to keep a
          copy.
        </p>
        <Field :label="`Type ${name} to confirm`">
          <TextInput v-model="typed" autocomplete="off" :aria-label="`Type ${name} to confirm`" />
        </Field>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          variant="primary"
          tone="danger"
          :disabled="!matches"
          :loading="busy"
          @click="confirm"
        >
          Delete workspace
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>

<style scoped>
.t-delete-workspace__text {
  margin: 0;
  color: var(--color-text-muted);
  line-height: 1.5;
}
</style>
