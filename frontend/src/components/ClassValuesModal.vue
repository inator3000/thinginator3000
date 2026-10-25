<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { NInput } from 'naive-ui'
import {
  ActionButton,
  FormField,
  FormStack,
  InlineNotice,
  ModalCard,
  ModalFooter,
  SoftButton,
} from '@inator/ui-kit'
import { requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../api/client'
import type { AppliedClass, Thing } from '../api/contracts'

const props = defineProps<{ thing: Thing; block: AppliedClass | null }>()
const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ saved: [thing: Thing] }>()

const values = ref<Record<string, string>>({})
const busy = ref(false)
const failure = ref('')

const fields = computed(() => (props.block?.fields ?? []).filter((field) => field.type !== 'item'))

watch(show, (open) => {
  if (!open) return
  failure.value = ''
  values.value = Object.fromEntries(fields.value.map((field) => [field.id, field.value ?? '']))
})

// A value typed and not saved: closing asks first (the kit's ModalCard `dirty`).
const dirty = computed(() =>
  fields.value.some((field) => (values.value[field.id] ?? '').trim() !== (field.value ?? '')),
)

async function save() {
  // Only what changed: an untouched field is not sent, so it cannot overwrite.
  const changed = fields.value
    .filter((field) => (values.value[field.id] ?? '').trim() !== (field.value ?? ''))
    .map((field) => ({ field_id: field.id, value: values.value[field.id]?.trim() || null }))
  if (!changed.length) {
    show.value = false
    return
  }
  busy.value = true
  failure.value = ''
  try {
    emit('saved', await api.setFieldValues(props.thing.id, changed))
    show.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The values could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <ModalCard
    v-model:show="show"
    :title="block ? `${block.name} of ${thing.name}` : ''"
    size="compact"
    :busy="busy"
    :dirty="dirty"
  >
    <form class="v-form" @submit.prevent="save">
      <FormStack>
        <FormField
          v-for="field in fields"
          :key="field.id"
          :label="field.unit ? `${field.name} (${field.unit})` : field.name"
          :optional="!field.required"
          :hint="field.required ? 'Required: empty shows as needing attention' : ''"
          surface
        >
          <n-input
            v-model:value="values[field.id]"
            :inputmode="field.type === 'number' ? 'decimal' : 'text'"
            :placeholder="field.type === 'number' ? '0' : ''"
            maxlength="2000"
          />
        </FormField>
        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <SoftButton :disabled="busy" @click="requestClose">Cancel</SoftButton>
        <ActionButton :loading="busy" @click="save">Save</ActionButton>
      </ModalFooter>
    </template>
  </ModalCard>
</template>
