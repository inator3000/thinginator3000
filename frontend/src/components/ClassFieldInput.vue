<script setup lang="ts">
import { Field, TextInput } from '@inator/ui-kit/v2'

/** A text or number field of a class, or a custom field of a built-in class, in the Thing form. */
defineProps<{
  field: { id: string; name: string; type: string; unit?: string | null; required: boolean }
}>()
const value = defineModel<string | undefined>({ required: true })
</script>

<template>
  <Field
    :label="field.unit ? `${field.name} (${field.unit})` : field.name"
    :optional="!field.required"
    :data-focus="`field:${field.id}`"
  >
    <TextInput
      v-model="value"
      :inputmode="field.type === 'number' ? 'decimal' : 'text'"
      :placeholder="field.type === 'number' ? '0' : ''"
      maxlength="2000"
    />
  </Field>
</template>
