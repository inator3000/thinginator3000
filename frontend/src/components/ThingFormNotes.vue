<script setup lang="ts">
import { ComboBox, Field, FormSection, FormStack, TextArea } from '@inator3000/ui-kit/v2'
import type { ThingDraft } from '../lib/thingForm'

// The Thing form's Notes & tags block, which every Thing has; it fills the form's draft.
const props = defineProps<{
  draft: ThingDraft
  tagOptions: { label: string; value: string }[]
  lit: boolean
}>()

// The tags are a list; the ComboBox may hand back one value or none.
function pickTags(value: string | string[] | null) {
  props.draft.tags = Array.isArray(value) ? value : value === null ? [] : [value]
}
</script>

<template>
  <FormSection name="notes" title="Notes & tags" fixed :lit="lit">
    <FormStack :gap="12">
      <Field label="Notes" optional data-focus="notes">
        <TextArea
          v-model="draft.notes"
          :min-rows="3"
          :max-rows="8"
          placeholder="Anything worth remembering"
        />
      </Field>
      <Field label="Tags" optional data-focus="tags">
        <ComboBox
          :model-value="draft.tags"
          :options="tagOptions"
          multiple
          filterable
          creatable
          placeholder="Type a tag and press Enter"
          @update:model-value="pickTags"
        />
      </Field>
    </FormStack>
  </FormSection>
</template>
