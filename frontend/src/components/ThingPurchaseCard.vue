<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import { CreateOutline, ShieldCheckmarkOutline, WarningOutline } from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import {
  foldEmpty,
  lineTotalParts,
  purchaseFields,
  purchaseFocusFor,
  thingWarranty,
} from '../lib/thingSpecs'
import { useEditMode } from '../lib/editMode'
import EmptyFieldsFold from './EmptyFieldsFold.vue'

// The Purchase & warranty card: what is recorded and the required empty fields,
// the other empty ones folded; in view mode only what is recorded, and no
// card without anything.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const edit = useEditMode()
const fold = computed(() => foldEmpty(purchaseFields(props.thing)))
const shown = computed(() =>
  edit.value ? fold.value.shown : fold.value.shown.filter((spec) => spec.value),
)
const lineTotalText = computed(() => lineTotalParts(props.thing))
const warranty = computed(() => thingWarranty(props.thing))
const focus = computed(() => purchaseFocusFor(props.thing))
</script>

<template>
  <PageCard v-if="edit || shown.length || warranty" flush>
    <SectionHeader title="Purchase & warranty" :flush="false" size="sm">
      <template v-if="edit" #actions>
        <CardAction
          label="Edit purchase & warranty"
          :icon="CreateOutline"
          @click="emit('edit', focus)"
        />
      </template>
    </SectionHeader>
    <div class="t-body">
      <dl v-if="shown.length" class="t-kv">
        <template v-for="spec in shown" :key="spec.focus">
          <dt>{{ spec.label }}</dt>
          <dd v-if="!spec.value">
            <span class="t-set__required">required</span>
            <button
              type="button"
              class="t-set"
              :aria-label="`${spec.label}: tap to set`"
              @click="emit('edit', spec.focus)"
              >tap to set</button
            >
          </dd>
          <dd v-else-if="spec.focus === 'price'" class="t-num">
            {{ spec.value }}
            <template v-if="lineTotalText">
              <span class="t-muted">{{ lineTotalText.times }}</span>
              {{ lineTotalText.total }}
            </template>
          </dd>
          <dd v-else-if="spec.focus === 'warranty_until'">
            <span class="t-muted">until</span> {{ spec.value }}
          </dd>
          <dd v-else>{{ spec.value }}</dd>
        </template>
      </dl>
      <EmptyFieldsFold v-if="edit" :count="fold.folded.length">
        <dl class="t-kv">
          <template v-for="spec in fold.folded" :key="spec.focus">
            <dt>{{ spec.label }}</dt>
            <dd>
              <button
                type="button"
                class="t-set"
                :aria-label="`${spec.label}: tap to set`"
                @click="emit('edit', spec.focus)"
              >
                tap to set
              </button>
            </dd>
          </template>
        </dl>
      </EmptyFieldsFold>
      <div v-if="warranty" class="t-warranty" :class="`t-warranty--${warranty.tone}`">
        <n-icon :size="15">
          <component :is="warranty.tone === 'success' ? ShieldCheckmarkOutline : WarningOutline" />
        </n-icon>
        <span>{{ warranty.text }}</span>
      </div>
    </div>
  </PageCard>
</template>

<style scoped>
.t-warranty {
  display: inline-flex;
  align-items: center;
  gap: 6px;
  margin-top: 12px;
  padding: 4px 10px;
  border-radius: 999px;
  font-size: 12.5px;
  font-weight: 600;
}
.t-warranty--success {
  background: rgba(91, 231, 169, 0.12);
  color: var(--thing-ok);
}
.t-warranty--warning {
  background: var(--thing-wanted-soft);
  color: var(--thing-wanted);
}
.t-warranty--neutral {
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
</style>
