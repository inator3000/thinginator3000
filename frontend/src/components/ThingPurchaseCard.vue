<script setup lang="ts">
import { computed } from 'vue'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  CreateOutline,
  ShieldCheckmarkOutline,
  WarningOutline,
} from '@vicons/ionicons5'
import { CardAction, PageCard, SectionHeader } from '@inator/ui-kit'
import type { Thing } from '../api/contracts'
import { formatMoney } from '../lib/currency'
import type { ThingFormFocus } from '../lib/thingForm'
import { formatDate } from '../lib/things'
import {
  columnShown,
  lineTotalParts,
  purchaseFocusFor,
  purchaseOfferText,
  purchaseRecorded,
  purchaseSpecs,
  thingWarranty,
} from '../lib/thingSpecs'

// The Purchase & warranty card: what is recorded, or an offer to add it.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const shows = (column: string) => columnShown(props.thing, column)
const purchaseCustom = computed(() => purchaseSpecs(props.thing))
const lineTotalText = computed(() => lineTotalParts(props.thing))
const warranty = computed(() => thingWarranty(props.thing))
const focus = computed(() => purchaseFocusFor(props.thing))
</script>

<template>
  <PageCard>
    <SectionHeader title="Purchase & warranty" size="sm">
      <template #actions>
        <CardAction
          label="Edit purchase & warranty"
          :icon="CreateOutline"
          @click="emit('edit', focus)"
        />
      </template>
    </SectionHeader>
    <div class="inator-page-card__body">
      <dl v-if="purchaseRecorded(thing)" class="t-kv">
        <template v-if="shows('purchased_at')">
          <dt>Bought</dt>
          <dd :class="{ 't-dim': !thing.purchased_at }">{{
            formatDate(thing.purchased_at) || 'not recorded'
          }}</dd>
        </template>
        <dt>Price</dt>
        <dd :class="thing.price ? 't-num' : 't-dim'">
          {{ formatMoney(thing.price, thing.currency) || 'not recorded' }}
          <template v-if="lineTotalText">
            <span class="t-muted">{{ lineTotalText.times }}</span>
            {{ lineTotalText.total }}
          </template>
        </dd>
        <template v-if="thing.vendor && shows('vendor')">
          <dt>Shop</dt>
          <dd>{{ thing.vendor }}</dd>
        </template>
        <template v-if="shows('warranty_until')">
          <dt>Warranty</dt>
          <dd v-if="thing.warranty_until"
            ><span class="t-muted">until</span> {{ formatDate(thing.warranty_until) }}</dd
          >
          <dd v-else class="t-dim">not recorded</dd>
        </template>
        <template v-for="spec in purchaseCustom" :key="spec.focus">
          <dt>{{ spec.label }}</dt>
          <dd v-if="spec.value">{{ spec.value }}</dd>
          <dd v-else :class="spec.required ? 't-brand' : 't-dim'">
            {{ spec.required ? 'required' : 'not recorded' }}
          </dd>
        </template>
      </dl>
      <button v-else type="button" class="t-empty-action" @click="emit('edit', focus)">
        <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
        <span>{{ purchaseOfferText(thing) }}</span>
      </button>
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
