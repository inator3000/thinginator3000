<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { Field, TextInput } from '@inator/ui-kit/v2'
import { linkError } from '../lib/links'
import { type BlockField, fieldLabel, followNote } from '../lib/thingFormBlocks'

/** A text, number or link field of a class, or a custom field of a built-in class, in the Thing form. */
const props = defineProps<{
  field: BlockField
  /** What the form says of it: a number that is no number, a value the server refused. */
  error?: string
}>()
const value = defineModel<string | undefined>({ required: true })

// A link that is no web address is said once it is entered (the field left), not while typed.
const left = ref(false)
const error = computed(
  () => props.error || (props.field.type === 'url' && left.value ? linkError(value.value) : ''),
)
// Where its value comes from, under the control: what it follows, and
// whether this thing still follows it.
const note = computed(() => followNote(props.field))
const noteId = useId()
</script>

<template>
  <Field
    :label="fieldLabel(field)"
    :optional="!field.required"
    :error="error"
    :data-focus="`field:${field.id}`"
  >
    <TextInput
      v-if="field.type === 'url'"
      v-model="value"
      type="url"
      inputmode="url"
      placeholder="https://…"
      maxlength="2000"
      :aria-describedby="note ? noteId : undefined"
      @change="left = true"
    />
    <TextInput
      v-else
      v-model="value"
      :inputmode="field.type === 'number' ? 'decimal' : 'text'"
      :placeholder="field.type === 'number' ? '0' : ''"
      maxlength="2000"
      :aria-describedby="note ? noteId : undefined"
    />
    <span v-if="note" :id="noteId" class="t-field-note">{{ note }}</span>
  </Field>
</template>

<style scoped>
/* A quiet line under the control, wrapping in a narrow column. */
.t-field-note {
  color: var(--color-text-muted);
  font-size: 12px;
  line-height: 1.4;
  overflow-wrap: anywhere;
}
</style>
