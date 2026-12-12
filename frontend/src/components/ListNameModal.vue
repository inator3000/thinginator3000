<script setup lang="ts">
import { ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  TextInput,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'

// A list's name (or a dashboard page's): for a new one, or another one for
// it. `save` does the request; the dialog stays open with its failure until
// it succeeds.
const props = withDefaults(
  defineProps<{
    title: string
    action: string
    initial?: string
    hint?: string
    maxlength?: number
    failureText?: string
    save: (name: string) => Promise<unknown>
  }>(),
  { initial: '', hint: '', maxlength: 80, failureText: 'The list could not be saved' },
)
const show = defineModel<boolean>('show', { required: true })

const name = ref('')
const busy = ref(false)
const failure = ref('')
watch(show, (open) => {
  if (!open) return
  name.value = props.initial
  failure.value = ''
})

async function submit() {
  const wanted = name.value.trim()
  if (!wanted || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    await props.save(wanted)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, props.failureText)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal
    v-model:show="show"
    :title="title"
    size="compact"
    :busy="busy"
    :dirty="!!name.trim() && name.trim() !== initial"
  >
    <form @submit.prevent="submit">
      <FormStack>
        <Field label="Name" :hint="hint" :error="failure">
          <TextInput v-model="name" :maxlength="maxlength" aria-label="Name" autocomplete="off" />
        </Field>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :disabled="!name.trim()" :loading="busy" @click="submit">
          {{ action }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
