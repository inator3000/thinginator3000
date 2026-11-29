<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import { DateInput, Field, SegmentedPicker, Select, TextInput } from '@inator/ui-kit/v2'
import { BOOLEAN_OPTIONS } from '../lib/fieldValues'
import { linkError } from '../lib/links'
import { type BlockField, fieldLabel, followNote } from '../lib/thingFormBlocks'

/** A field of a class (not a slot), or a custom field of a built-in class, in the Thing form. */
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

// A date and a choice have no text: empty is null to their inputs.
const picked = computed({
  get: () => value.value || null,
  set: (next: string | null) => {
    value.value = next ?? ''
  },
})
const choices = computed(() =>
  (props.field.options ?? []).map((option) => ({ value: option, label: option })),
)
// Not answered stays apart from No: a field left optional offers it as its own segment.
const answers = computed(() =>
  props.field.required
    ? [...BOOLEAN_OPTIONS]
    : [{ value: '', label: 'Not set' }, ...BOOLEAN_OPTIONS],
)
const answer = computed({
  get: () => value.value ?? '',
  set: (next: string) => {
    value.value = next
  },
})
</script>

<template>
  <!-- Yes and No are several buttons under one caption: a fieldset, so a
       click on one is not handed to the first as a label's would be. -->
  <Field
    :label="fieldLabel(field)"
    :group="field.type === 'boolean'"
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
    <DateInput
      v-else-if="field.type === 'date'"
      v-model="picked"
      clearable
      placeholder="Pick a date"
      :aria-describedby="note ? noteId : undefined"
    />
    <Select
      v-else-if="field.type === 'choice'"
      v-model="picked"
      :options="choices"
      clearable
      placeholder="Pick one"
      :aria-describedby="note ? noteId : undefined"
    />
    <SegmentedPicker
      v-else-if="field.type === 'boolean'"
      v-model="answer"
      :options="answers"
      :aria-label="fieldLabel(field)"
      fit="content"
      :aria-describedby="note ? noteId : undefined"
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
