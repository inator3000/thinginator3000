<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { AddOutline, CreateOutline, PricetagOutline } from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader, ToneChip } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import { useEditMode } from '../lib/editMode'

// The Notes & tags card; in edit mode each empty part offers to add it, in
// view mode there is no card without notes or tags.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()
const edit = useEditMode()
const has = computed(() => !!props.thing.notes || props.thing.tags.length > 0)
</script>

<template>
  <PageCard v-if="edit || has" flush>
    <SectionHeader title="Notes & tags" :flush="false" size="sm">
      <template v-if="edit" #actions>
        <CardAction
          label="Edit notes & tags"
          :icon="CreateOutline"
          @click="emit('edit', 'notes')"
        />
      </template>
    </SectionHeader>
    <div class="t-body">
      <p v-if="thing.notes" class="t-notes">{{ thing.notes }}</p>
      <button
        v-else-if="edit"
        type="button"
        class="t-empty-action t-notes"
        @click="emit('edit', 'notes')"
      >
        <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
        <span>Add notes</span>
      </button>
      <div v-if="edit || thing.tags.length" class="t-tags">
        <ToneChip v-for="tag in thing.tags" :key="tag" compact>
          <template #leading
            ><n-icon :size="12"><PricetagOutline /></n-icon></template
          >
          {{ tag }}
        </ToneChip>
        <button v-if="edit" type="button" class="t-tags__add" @click="emit('edit', 'tags')"
          >+ tag</button
        >
      </div>
    </div>
  </PageCard>
</template>

<style scoped>
.t-notes {
  margin: 0;
  color: var(--color-text);
  font-size: 14px;
  line-height: 1.45;
  white-space: pre-line;
  overflow-wrap: anywhere;
}
.t-notes + .t-tags {
  margin-top: 10px;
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
  color: var(--color-brand);
  font: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
</style>
