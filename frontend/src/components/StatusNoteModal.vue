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
import type { ThingStatus } from '../api/contracts'
import { STATUS_LABELS, STATUS_NOTE_MAX, statusNotePlaceholder } from '../lib/things'
import StatusInsideCheckbox from './StatusInsideCheckbox.vue'

// "Mark as gone" from the Thing page's menu: the change of status, and why, if
// the user says; the Things page's bulk Status asks here too, without the why
// (`note` false), when what is picked holds others. `inside`: how many Things
// inside would change too ("Also mark the 3 things inside as gone", unticked
// each time it opens; 0 asks nothing).
const props = withDefaults(
  defineProps<{
    status: ThingStatus | null
    busy: boolean
    failure: string
    inside?: number
    /** How many Things change, when more than the page's one: "Mark 3 things gone". */
    count?: number
    note?: boolean
  }>(),
  { inside: 0, count: 1, note: true },
)
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ confirm: [note: string, inside: boolean] }>()

const text = ref('')
const alsoInside = ref(false)
watch(show, (open) => {
  if (open) {
    text.value = ''
    alsoInside.value = false
  }
})
const label = computed(() =>
  props.status ? `Mark as ${STATUS_LABELS[props.status].toLowerCase()}` : '',
)
const title = computed(() =>
  props.status && props.count > 1
    ? `Mark ${props.count} things ${STATUS_LABELS[props.status].toLowerCase()}`
    : label.value,
)
// A note typed and not saved: closing asks first (the kit's Modal `dirty`).
const dirty = computed(() => !!text.value.trim())

function confirm() {
  if (!props.busy) emit('confirm', text.value.trim(), props.inside > 0 && alsoInside.value)
}
</script>

<template>
  <Modal v-model:show="show" :title="title" size="compact" :busy="busy" :dirty="dirty">
    <form @submit.prevent="confirm">
      <FormStack>
        <Field v-if="note" label="Why?" optional>
          <TextInput
            v-model="text"
            :placeholder="status ? statusNotePlaceholder(status) : ''"
            :maxlength="STATUS_NOTE_MAX"
            aria-label="Why the status changes"
          />
        </Field>
        <StatusInsideCheckbox v-model="alsoInside" :count="inside" :status="status" />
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
