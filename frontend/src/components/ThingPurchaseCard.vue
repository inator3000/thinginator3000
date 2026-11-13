<script setup lang="ts">
import { computed } from 'vue'
import { CreateOutline, ShieldCheckmarkOutline, WarningOutline } from '@vicons/ionicons5'
import { Card, CardAction, CardContent, CardHeader, Icon } from '@inator/ui-kit/v2'
import type { Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import {
  lineTotalParts,
  purchaseFields,
  purchaseFocusFor,
  shownSpecs,
  thingWarranty,
} from '../lib/thingSpecs'
import { useEditMode } from '../lib/editMode'
import { useSideCard } from '../lib/sideColumn'
import { agoText } from '../lib/things'
import LinkValue from './LinkValue.vue'

// The Purchase & warranty card: in edit mode every field, the empty ones as a
// "tap to set"; in view mode only what is recorded, and no card without
// anything.
const props = defineProps<{ thing: Thing }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const edit = useEditMode()
const shown = computed(() => shownSpecs(purchaseFields(props.thing), edit.value))
const lineTotalText = computed(() => lineTotalParts(props.thing))
const warranty = computed(() => thingWarranty(props.thing))
const focus = computed(() => purchaseFocusFor(props.thing))
// How long ago, quieter, then the day it was bought: "2y ago · 15 Oct 2024",
// as the warranty's row reads "until 20 Oct 2027".
const boughtAgo = computed(() => agoText(props.thing.purchased_at))
const shownCard = computed(() => edit.value || !!shown.value.length || !!warranty.value)
useSideCard(() => shownCard.value)
</script>

<template>
  <Card v-if="shownCard">
    <CardHeader title="Purchase & warranty">
      <template v-if="edit" #actions>
        <CardAction label="Edit purchase & warranty" @click="emit('edit', focus)">
          <CreateOutline />
        </CardAction>
      </template>
    </CardHeader>
    <CardContent>
      <dl v-if="shown.length" class="t-kv">
        <template v-for="spec in shown" :key="spec.focus">
          <dt>{{ spec.label }}</dt>
          <dd v-if="!spec.value">
            <span v-if="spec.required" class="t-set__required">required</span>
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
          <dd v-else-if="spec.focus === 'purchased_at'">
            <span v-if="boughtAgo" class="t-muted t-bought-ago">{{ boughtAgo }} · </span>
            {{ spec.value }}
          </dd>
          <dd v-else-if="spec.link" class="t-kv__link"><LinkValue :url="spec.value" /></dd>
          <dd v-else-if="spec.focus === 'warranty_until'">
            <span class="t-muted">until</span> {{ spec.value }}
          </dd>
          <dd v-else>{{ spec.value }}</dd>
        </template>
      </dl>
      <div v-if="warranty" class="t-warranty" :class="`t-warranty--${warranty.tone}`">
        <Icon :size="15">
          <component :is="warranty.tone === 'success' ? ShieldCheckmarkOutline : WarningOutline" />
        </Icon>
        <span>{{ warranty.text }}</span>
      </div>
    </CardContent>
  </Card>
</template>

<style scoped>
.t-kv__link {
  min-width: 0;
}
.t-bought-ago {
  font-weight: 400;
}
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
