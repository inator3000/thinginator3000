<script setup lang="ts">
import { NIcon } from 'naive-ui'
import { AddOutline, CreateOutline, PricetagOutline } from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader, ToneChip } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'

// The Notes & tags card; each empty part offers to add it.
defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()
</script>

<template>
  <PageCard>
    <SectionHeader title="Notes & tags" size="sm">
      <template #actions>
        <CardAction
          label="Edit notes & tags"
          :icon="CreateOutline"
          @click="emit('edit', 'notes')"
        />
      </template>
    </SectionHeader>
    <div class="inator-page-card__body">
      <p v-if="thing.notes" class="t-notes">{{ thing.notes }}</p>
      <button v-else type="button" class="t-empty-action t-notes" @click="emit('edit', 'notes')">
        <n-icon :size="15"><AddOutline /></n-icon>
        <span>Add notes</span>
      </button>
      <div class="t-tags">
        <ToneChip v-for="tag in thing.tags" :key="tag" compact>
          <template #leading
            ><n-icon :size="12"><PricetagOutline /></n-icon></template
          >
          {{ tag }}
        </ToneChip>
        <button type="button" class="t-tags__add" @click="emit('edit', 'tags')">+ tag</button>
      </div>
    </div>
  </PageCard>
</template>

<style scoped>
.t-notes {
  margin: 0 0 10px;
  color: var(--color-text);
  font-size: 14px;
  line-height: 1.45;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.t-tags {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 6px;
}
.t-tags__add {
  display: inline-flex;
  align-items: center;
  min-height: 32px;
  padding: 0 8px 0 4px;
  border: 0;
  border-radius: 6px;
  background: none;
  color: var(--color-text-muted);
  font: inherit;
  font-size: 12.5px;
  font-weight: 500;
  cursor: pointer;
}
.t-tags__add:hover {
  color: var(--color-brand);
}
</style>
