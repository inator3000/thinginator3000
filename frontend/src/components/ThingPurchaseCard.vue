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
// `soonDays`: the workspace's "Warranty ends soon", from which the row is amber.
const props = defineProps<{ thing: Thing; soonDays?: number }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus] }>()

const edit = useEditMode()
const shown = computed(() => shownSpecs(purchaseFields(props.thing), edit.value))
const lineTotalText = computed(() => lineTotalParts(props.thing))
const warranty = computed(() => thingWarranty(props.thing, undefined, props.soonDays))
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
          <dd v-else-if="spec.focus === 'warranty_until' && warranty" class="t-warranty">
            <span class="t-warranty__left" :class="`t-warranty__left--${warranty.tone}`">
              <Icon :size="14">
                <component
                  :is="warranty.tone === 'success' ? ShieldCheckmarkOutline : WarningOutline"
                />
              </Icon>
              {{ warranty.text }}
            </span>
            <span class="t-muted t-warranty__until">until {{ spec.value }}</span>
          </dd>
          <dd v-else-if="spec.focus === 'warranty_until'">
            <span class="t-muted">until</span> {{ spec.value }}
          </dd>
          <dd v-else>{{ spec.value }}</dd>
        </template>
      </dl>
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
/* The warranty's row: how long is left in its tone, the day under it, quieter,
   as the Bought row puts its quiet "1y ago" before the day. */
.t-warranty {
  display: grid;
  justify-items: end;
  gap: 2px;
  white-space: normal;
}
.t-warranty__left {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  font-weight: 600;
}
.t-warranty__left--success {
  color: var(--color-success, var(--ik-tone-success-fallback));
}
.t-warranty__left--warning {
  color: var(--color-warning, var(--ik-tone-warning-fallback));
}
.t-warranty__left--neutral {
  color: var(--color-text-muted);
}
.t-warranty__until {
  font-size: 12.5px;
  font-weight: 400;
}
</style>
