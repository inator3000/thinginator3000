<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import {
  ActionMenu,
  type ActionMenuOption,
  Card,
  CardAction,
  CardContent,
  CardHeader,
  CardRows,
  Icon,
  icons,
  InlineNotice,
  Row,
  useConfirmAction,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { Purchase, PurchaseStats, Thing } from '../api/contracts'
import type { ThingFormFocus } from '../lib/thingForm'
import {
  lineTotalParts,
  purchaseFields,
  purchaseFocusFor,
  shownSpecs,
  thingWarranty,
} from '../lib/thingSpecs'
import { useCanEdit, useEditMode } from '../lib/editMode'
import { purchasePriceText, statsLines } from '../lib/purchases'
import { useSideCard } from '../lib/sideColumn'
import { agoText, formatDate } from '../lib/things'
import LinkValue from './LinkValue.vue'
import PurchaseModal from './PurchaseModal.vue'

// The Purchase & warranty card: in edit mode every field, the empty ones as a
// "tap to set"; in view mode only what is recorded, and no card without
// anything. The purchase fields are the Thing's latest purchase; bought two
// times or more, the card lists each purchase under them, with the average
// price of one and the cheapest, per currency. "Buy more" records another
// purchase, starting from the latest one.
// `soonDays`: the workspace's "Warranty ends soon", from which the row is amber.
const props = defineProps<{ thing: Thing; soonDays?: number }>()
const emit = defineEmits<{ edit: [focus: ThingFormFocus]; changed: [] }>()

const edit = useEditMode()
const canEdit = useCanEdit()
const confirmAction = useConfirmAction()
const shown = computed(() => shownSpecs(purchaseFields(props.thing), edit.value))
const lineTotalText = computed(() => lineTotalParts(props.thing))
const warranty = computed(() => thingWarranty(props.thing, undefined, props.soonDays))
const focus = computed(() => purchaseFocusFor(props.thing))
// How long ago, quieter, then the day it was bought: "2y ago · 15 Oct 2024",
// as the warranty's row reads "until 20 Oct 2027".
const boughtAgo = computed(() => agoText(props.thing.purchased_at))
const shownCard = computed(() => edit.value || !!shown.value.length || !!warranty.value)
useSideCard(() => shownCard.value)

const purchases = ref<Purchase[]>([])
const stats = ref<PurchaseStats[]>([])
const actionError = ref('')
const recorded = computed(
  () => !!(props.thing.purchased_at || props.thing.price || props.thing.vendor || props.thing.link),
)
// A Thing bought once reads as it always has: its fields, no list. Its fields
// cleared while other purchases stay (it shows none of them): those, listed.
const listed = computed(() =>
  purchases.value.length >= 2 || (purchases.value.length && !recorded.value) ? purchases.value : [],
)
const statLines = computed(() => (listed.value.length ? statsLines(stats.value) : []))

async function loadPurchases() {
  if (!recorded.value && !edit.value) {
    purchases.value = []
    stats.value = []
    return
  }
  try {
    const list = await api.purchases(props.thing.id)
    purchases.value = list.items
    stats.value = list.stats
  } catch {
    // The list is extra: the card still shows the Thing's own fields.
    purchases.value = []
    stats.value = []
  }
}
watch(
  () => [props.thing.id, props.thing.updated_at, recorded.value, edit.value],
  () => void loadPurchases(),
  { immediate: true },
)

const modalOpen = ref(false)
// Mounted once first opened: a card only looked at never loads the form.
const modalUsed = ref(false)
const editing = ref<Purchase | null>(null)
function openModal(purchase: Purchase | null) {
  editing.value = purchase
  modalUsed.value = true
  modalOpen.value = true
}
function buyMore() {
  openModal(null)
}
/** Opened from elsewhere (a low-stock row): "Buy more" on this Thing. */
defineExpose({ buyMore })

function purchaseTitle(purchase: Purchase): string {
  return (
    [purchase.purchased_at && formatDate(purchase.purchased_at), purchase.vendor]
      .filter(Boolean)
      .join(' · ') || 'Purchase'
  )
}
function menu(): ActionMenuOption[] {
  return [
    { key: 'edit', label: 'Edit' },
    { key: 'delete', label: 'Delete', tone: 'danger' as const },
  ]
}
async function remove(purchase: Purchase) {
  const yes = await confirmAction({
    title: 'Delete this purchase?',
    content: `${purchaseTitle(purchase)}. The quantity stays ${props.thing.quantity}: change it apart if some are gone.`,
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  actionError.value = ''
  try {
    await api.deletePurchase(props.thing.id, purchase.id)
    emit('changed')
  } catch (error) {
    actionError.value = requestFailureMessage(error, 'The purchase could not be deleted')
  }
}
function onMenu(purchase: Purchase, key: string | number) {
  if (String(key) === 'edit') openModal(purchase)
  else if (String(key) === 'delete') void remove(purchase)
}
</script>

<template>
  <Card v-if="shownCard">
    <CardHeader title="Purchase & warranty">
      <template v-if="canEdit" #actions>
        <CardAction label="Buy more" @click="buyMore">
          <icons.shopping />
        </CardAction>
        <CardAction v-if="edit" label="Edit purchase & warranty" @click="emit('edit', focus)">
          <icons.edit />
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
                <component :is="warranty.tone === 'success' ? icons.warranty : icons.warning" />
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
    <template v-if="listed.length">
      <CardRows aria-label="Purchases">
        <Row v-for="purchase in listed" :key="purchase.id">
          <span class="t-strong t-clamp-2">{{ purchaseTitle(purchase) }}</span>
          <span class="t-meta t-purchase__meta">
            <span v-if="purchasePriceText(purchase)" class="t-num">{{
              purchasePriceText(purchase)
            }}</span>
            <span v-else>{{ purchase.quantity }} bought</span>
            <span v-if="purchase.receipt_name"> · {{ purchase.receipt_name }}</span>
          </span>
          <template v-if="canEdit" #actions>
            <ActionMenu
              variant="quiet"
              :options="menu()"
              :aria-label="`${purchaseTitle(purchase)} actions`"
              @select="(key: string | number) => onMenu(purchase, key)"
            />
          </template>
        </Row>
      </CardRows>
      <CardContent v-if="statLines.length">
        <dl class="t-kv" data-test="purchase-stats">
          <template v-for="(line, index) in statLines" :key="index">
            <dt>Average for one</dt>
            <dd class="t-num">{{ line.average }}</dd>
            <dt>Cheapest</dt>
            <dd>{{ line.cheapest }}</dd>
          </template>
        </dl>
      </CardContent>
    </template>
    <CardContent v-if="actionError">
      <InlineNotice tone="error">{{ actionError }}</InlineNotice>
    </CardContent>
    <PurchaseModal
      v-if="modalUsed"
      v-model:show="modalOpen"
      :thing-id="thing.id"
      :thing-quantity="thing.quantity"
      :purchase="editing"
      :latest="purchases[0] ?? null"
      @saved="emit('changed')"
    />
  </Card>
</template>

<style scoped>
.t-kv__link {
  min-width: 0;
}
.t-bought-ago {
  font-weight: 400;
}
.t-purchase__meta {
  flex-wrap: wrap;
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
