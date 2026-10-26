<script setup lang="ts">
import { NInput, NSelect } from 'naive-ui'
import { FormField, FormStack } from '@inator/ui-kit'
import type { ThingDraft } from '../lib/thingForm'
import ThingFormSection from './ThingFormSection.vue'

// The Thing form's Notes & tags block, which every Thing has; it fills the form's draft.
defineProps<{ draft: ThingDraft; tagOptions: { label: string; value: string }[]; lit: boolean }>()
</script>

<template>
  <ThingFormSection name="notes" title="Notes & tags" fixed :removed="false" :lit="lit">
    <FormStack :gap="12">
      <FormField label="Notes" optional surface data-focus="notes">
        <n-input
          v-model:value="draft.notes"
          type="textarea"
          :autosize="{ minRows: 3, maxRows: 8 }"
          placeholder="Anything worth remembering"
        />
      </FormField>
      <FormField label="Tags" optional surface data-focus="tags">
        <n-select
          v-model:value="draft.tags"
          multiple
          filterable
          tag
          :options="tagOptions"
          placeholder="Type a tag and press Enter"
        />
      </FormField>
    </FormStack>
  </ThingFormSection>
</template>
