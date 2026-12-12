<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Field,
  FormStack,
  Modal,
  ModalFooter,
  TextArea,
  requestFailureMessage,
} from '@inator3000/ui-kit/v2'

// A list's description: plain text, at most 2000 characters (the server's
// limit), its lines kept. Saving it empty takes it away. `save` does the
// request; the dialog stays open with its failure until it succeeds.
const DESCRIPTION_MAX = 2000
const props = defineProps<{
  initial: string | null
  save: (description: string | null) => Promise<unknown>
}>()
const show = defineModel<boolean>('show', { required: true })

const text = ref('')
const busy = ref(false)
const failure = ref('')
watch(show, (open) => {
  if (!open) return
  text.value = props.initial ?? ''
  failure.value = ''
})
const changed = computed(() => text.value.trim() !== (props.initial ?? '').trim())

async function submit() {
  if (busy.value) return
  busy.value = true
  failure.value = ''
  try {
    await props.save(text.value.trim() || null)
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The description could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <Modal v-model:show="show" title="Description" size="compact" :busy="busy" :dirty="changed">
    <form @submit.prevent="submit">
      <FormStack>
        <Field
          label="Description"
          optional
          :hint="`Shown on the list and its public link. ${text.length} / ${DESCRIPTION_MAX}`"
          :error="failure"
        >
          <TextArea
            v-model="text"
            :maxlength="DESCRIPTION_MAX"
            :min-rows="4"
            :max-rows="12"
            placeholder="e.g. delivery address, date"
            aria-label="Description"
          />
        </Field>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button variant="primary" :disabled="!changed" :loading="busy" @click="submit">
          Save
        </Button>
      </ModalFooter>
    </template>
  </Modal>
</template>
