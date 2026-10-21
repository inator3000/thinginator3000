<script setup lang="ts">
import { NInput } from 'naive-ui'
import { FormField } from '@inator/ui-kit'

/** A text or number field of a class, or a custom field of a built-in class, in the Thing form. */
defineProps<{
  field: { id: string; name: string; type: string; unit?: string | null; required: boolean }
}>()
const value = defineModel<string | undefined>({ required: true })
</script>

<template>
  <FormField
    :label="field.unit ? `${field.name} (${field.unit})` : field.name"
    :optional="!field.required"
    surface
    :data-focus="`field:${field.id}`"
  >
    <n-input
      v-model:value="value"
      :inputmode="field.type === 'number' ? 'decimal' : 'text'"
      :placeholder="field.type === 'number' ? '0' : ''"
      maxlength="2000"
    />
  </FormField>
</template>
