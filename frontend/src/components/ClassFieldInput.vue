<script setup lang="ts">
import { computed, ref } from 'vue'
import { Field, TextInput } from '@inator/ui-kit/v2'
import { linkError } from '../lib/links'
import { fieldLabel } from '../lib/thingFormBlocks'

/** A text, number or link field of a class, or a custom field of a built-in class, in the Thing form. */
const props = defineProps<{
  field: { id: string; name: string; type: string; unit?: string | null; required: boolean }
  /** What the form says of it: a number that is no number, a value the server refused. */
  error?: string
}>()
const value = defineModel<string | undefined>({ required: true })

// A link that is no web address is said once it is entered (the field left), not while typed.
const left = ref(false)
const error = computed(
  () => props.error || (props.field.type === 'url' && left.value ? linkError(value.value) : ''),
)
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
      @change="left = true"
    />
    <TextInput
      v-else
      v-model="value"
      :inputmode="field.type === 'number' ? 'decimal' : 'text'"
      :placeholder="field.type === 'number' ? '0' : ''"
      maxlength="2000"
    />
  </Field>
</template>
