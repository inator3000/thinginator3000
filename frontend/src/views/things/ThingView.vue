<script setup lang="ts">
import { computed, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  CreateOutline,
  PricetagOutline,
  ShieldCheckmarkOutline,
  WarningOutline,
} from '@vicons/ionicons5'
import {
  AutoLoadMore,
  CardAction,
  EmptyState,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  PageCard,
  PageShell,
  SectionHeader,
  SoftButton,
  ToneChip,
} from '@inator/ui-kit'
import type { AppliedClass, SlotState, ThingField, ThingStatus } from '../../api/contracts'
import AddClassModal from '../../components/AddClassModal.vue'
import ClassBlock from '../../components/ClassBlock.vue'
import ClassValuesModal from '../../components/ClassValuesModal.vue'
import DeleteThingModal from '../../components/DeleteThingModal.vue'
import FillSlotModal from '../../components/FillSlotModal.vue'
import MoveModal from '../../components/MoveModal.vue'
import SlotLimitsModal from '../../components/SlotLimitsModal.vue'
import ThingDocuments from '../../components/ThingDocuments.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingHeader from '../../components/ThingHeader.vue'
import ThingHistory from '../../components/ThingHistory.vue'
import ThingPhotos from '../../components/ThingPhotos.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { formatMoney } from '../../lib/currency'
import { formatDate } from '../../lib/things'
import {
  columnShown,
  detailSpecs,
  firstFocus,
  insideCountText,
  installedCount,
  lineTotalParts,
  offeredSpecs,
  purchaseFocusFor,
  purchaseOfferText,
  purchaseRecorded,
  purchaseSpecs,
  showsInside,
  thingWarranty,
} from '../../lib/thingSpecs'
import type { ThingFormFocus } from '../../lib/thingForm'
import { useThingPage } from '../../lib/thingPage'
import { useThingView } from '../../lib/view'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()

const thingId = computed(() => String(route.params.id ?? ''))
const {
  thing,
  missing,
  statusError,
  refreshFailure,
  loader,
  inside,
  history,
  refresh,
  filesChanged,
  setStatus,
  applied,
} = useThingPage(thingId)
const children = inside.items

const editing = ref(false)
// Where a card's pencil opened the form; the page header's Edit opens it at the top.
const editFocus = ref<ThingFormFocus | null>(null)
const moving = ref(false)
const deleting = ref(false)
const addingInside = ref(false)
const addingClass = ref(false)
// The class block a modal works on.
const fillField = ref<(ThingField & { slot: SlotState }) | null>(null)
const fillClass = ref('')
const filling = ref(false)
const valuesBlock = ref<AppliedClass | null>(null)
const editingValues = ref(false)
const limitsBlock = ref<AppliedClass | null>(null)
const editingLimits = ref(false)

// What the cards show: the rules live in lib/thingSpecs, here only follow the Thing.
const shows = (column: string) => !!thing.value && columnShown(thing.value, column)
const specs = computed(() => (thing.value ? detailSpecs(thing.value) : []))
const filledSpecs = computed(() => specs.value.filter((spec) => spec.value))
const emptySpecs = computed(() => offeredSpecs(specs.value))
const purchaseCustom = computed(() => (thing.value ? purchaseSpecs(thing.value) : []))
const lineTotalText = computed(() => (thing.value ? lineTotalParts(thing.value) : null))
const hasPurchase = computed(() => !!thing.value && purchaseRecorded(thing.value))
const purchaseOffer = computed(() => (thing.value ? purchaseOfferText(thing.value) : ''))
const purchaseFocus = computed(() => (thing.value ? purchaseFocusFor(thing.value) : 'price'))
const detailsFocus = computed(() => firstFocus(specs.value))
const warranty = computed(() => (thing.value ? thingWarranty(thing.value) : null))
const slottedCount = computed(() => (thing.value ? installedCount(thing.value) : 0))
const insideHint = computed(() => (thing.value ? insideCountText(thing.value) : ''))
const showInside = computed(() => !!thing.value && showsInside(thing.value))

function edit(focus: ThingFormFocus | null = null) {
  editFocus.value = focus
  editing.value = true
}

function onMenu(key: string | number) {
  const action = String(key)
  if (action === 'move') moving.value = true
  else if (action === 'inside') addingInside.value = true
  else if (action === 'class') addingClass.value = true
  else if (action === 'delete') deleting.value = true
  else if (action.startsWith('status:')) void setStatus(action.slice(7) as ThingStatus)
}

function openFill(block: AppliedClass, field: ThingField & { slot: SlotState }) {
  fillField.value = field
  fillClass.value = block.name
  filling.value = true
}

function openValues(block: AppliedClass) {
  valuesBlock.value = block
  editingValues.value = true
}

function openLimits(block: AppliedClass) {
  limitsBlock.value = block
  editingLimits.value = true
}

function afterDelete() {
  const parent = thing.value?.path.at(-1)
  void router.replace(parent ? `/things/${parent.id}` : '/things')
}
</script>

<template>
  <PageShell :padding-bottom="48">
    <LoadingState v-if="loader.loading.value && !thing" label="Loading…" />
    <PageCard v-else-if="!thing">
      <EmptyState
        :title="missing ? 'This thing is gone' : 'Something went wrong'"
        :description="missing ? 'It was deleted, or it was never here.' : (loader.error.value ?? '')"
      >
        <template #actions>
          <SoftButton @click="router.push('/things')">All things</SoftButton>
        </template>
      </EmptyState>
    </PageCard>

    <template v-else>
      <ThingHeader :thing="thing" @move="moving = true" @edit="edit()" @menu="onMenu" />

      <InlineNotice v-if="statusError" tone="error">{{ statusError }}</InlineNotice>
      <InlineNotice v-if="refreshFailure" tone="warning">{{ refreshFailure }}</InlineNotice>
      <InlineNotice v-if="thing.missing_required.length" tone="warning" class="t-attention">
        Required but missing: {{ thing.missing_required.join(', ') }}.
      </InlineNotice>

      <div class="t-cols t-cols--photo">
        <ThingPhotos
          class="t-cols__photo"
          :thing-id="thing.id"
          :thing-name="thing.name"
          @changed="filesChanged"
        />

        <div class="t-stack t-cols__main">
          <PageCard v-if="thing.details_shown">
            <SectionHeader title="Details" size="sm">
              <template #actions>
                <CardAction
                  label="Edit details"
                  :icon="CreateOutline"
                  @click="edit(detailsFocus)"
                />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body t-specs">
              <div v-for="spec in filledSpecs" :key="spec.focus" class="t-spec">
                <span class="t-spec__label">{{ spec.label }}</span>
                <span class="t-spec__value">{{ spec.value }}</span>
              </div>
              <button
                v-for="spec in emptySpecs"
                :key="spec.focus"
                type="button"
                class="t-spec t-spec--empty"
                @click="edit(spec.focus)"
              >
                <span class="t-spec__label">{{ spec.label }}</span>
                <span class="t-spec__value t-spec__value--empty">tap to set</span>
              </button>
            </div>
          </PageCard>

          <div v-if="thing.applied_classes.length" class="t-parts">
            <SectionHeader
              title="Parts & slots"
              :hint="slottedCount ? `${slottedCount} installed` : ''"
              size="sm"
            >
              <template #actions>
                <ViewToggle v-if="slottedCount" v-model="view" />
                <CardAction label="Add class" :icon="AddOutline" @click="addingClass = true" />
              </template>
            </SectionHeader>
            <ClassBlock
              v-for="block in thing.applied_classes"
              :key="block.id"
              :block="block"
              :view="view"
              @fill="(field) => openFill(block, field)"
              @values="openValues(block)"
              @limits="openLimits(block)"
            />
          </div>

          <PageCard v-if="showInside" flush>
            <SectionHeader title="Inside" :hint="insideHint" :flush="false" size="sm">
              <template v-if="children.length" #actions>
                <ViewToggle v-model="view" />
              </template>
            </SectionHeader>
            <template v-if="children.length && view === 'rows'">
              <ThingRow v-for="child in children" :key="child.id" :thing="child" />
            </template>
            <div v-else-if="children.length" class="t-inset">
              <div class="t-tiles">
                <ThingTile v-for="child in children" :key="child.id" :thing="child" />
              </div>
            </div>
            <div v-if="inside.loadError.value" class="t-inset">
              <InlineNotice tone="error">{{ inside.loadError.value }}</InlineNotice>
            </div>
            <AutoLoadMore :pager="inside" />
            <InteractiveRow last class="t-inside__add" @activate="addingInside = true">
              <template #leading>
                <span class="t-inside__plus"
                  ><n-icon :size="16"><AddOutline /></n-icon></span
                >
              </template>
              <span class="t-line t-brand">Add inside</span>
              <span v-if="!children.length && inside.loaded.value" class="t-meta">
                <span class="t-line">Nothing inside yet</span>
              </span>
            </InteractiveRow>
          </PageCard>

          <ThingHistory :thing-id="thingId" :pager="history" />
        </div>

        <div class="t-stack t-cols__side">
          <PageCard v-if="thing.purchase_shown">
            <SectionHeader title="Purchase & warranty" size="sm">
              <template #actions>
                <CardAction
                  label="Edit purchase & warranty"
                  :icon="CreateOutline"
                  @click="edit(purchaseFocus)"
                />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body">
              <dl v-if="hasPurchase" class="t-kv">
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
              <button v-else type="button" class="t-empty-action" @click="edit(purchaseFocus)">
                <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
                <span>{{ purchaseOffer }}</span>
              </button>
              <div v-if="warranty" class="t-warranty" :class="`t-warranty--${warranty.tone}`">
                <n-icon :size="15">
                  <component
                    :is="warranty.tone === 'success' ? ShieldCheckmarkOutline : WarningOutline"
                  />
                </n-icon>
                <span>{{ warranty.text }}</span>
              </div>
            </div>
          </PageCard>

          <PageCard>
            <SectionHeader title="Notes & tags" size="sm">
              <template #actions>
                <CardAction
                  label="Edit notes & tags"
                  :icon="CreateOutline"
                  @click="edit('notes')"
                />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body">
              <p v-if="thing.notes" class="t-notes">{{ thing.notes }}</p>
              <button v-else type="button" class="t-empty-action t-notes" @click="edit('notes')">
                <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
                <span>Add notes</span>
              </button>
              <div class="t-tags">
                <ToneChip v-for="tag in thing.tags" :key="tag" compact>
                  <template #leading
                    ><n-icon :size="12"><PricetagOutline /></n-icon></template
                  >
                  {{ tag }}
                </ToneChip>
                <button type="button" class="t-tags__add" @click="edit('tags')">+ tag</button>
              </div>
            </div>
          </PageCard>

          <ThingDocuments :thing-id="thing.id" @changed="filesChanged" />
        </div>
      </div>

      <ThingFormModal v-model:show="editing" :thing="thing" :focus="editFocus" @saved="refresh" />
      <ThingFormModal
        v-model:show="addingInside"
        :parent="{ id: thing.id, name: thing.name, is_place: thing.is_place }"
        @saved="refresh"
      />
      <MoveModal v-model:show="moving" :thing="thing" @moved="refresh" />
      <DeleteThingModal v-model:show="deleting" :thing="thing" @deleted="afterDelete" />
      <AddClassModal v-model:show="addingClass" :thing="thing" @applied="applied" />
      <FillSlotModal
        v-model:show="filling"
        :thing="thing"
        :field="fillField"
        :class-name="fillClass"
        @filled="refresh"
      />
      <ClassValuesModal
        v-model:show="editingValues"
        :thing="thing"
        :block="valuesBlock"
        @saved="applied"
      />
      <SlotLimitsModal
        v-model:show="editingLimits"
        :thing="thing"
        :block="limitsBlock"
        @saved="refresh"
      />
    </template>
  </PageShell>
</template>

<style scoped>
/* The photo opens the page on a phone and tops the side column on a desktop,
   above Purchase & warranty (Misaka 18160); the main column spans both rows. */
@media (min-width: 1024px) {
  .t-cols--photo {
    grid-template-rows: auto 1fr;
  }
  .t-cols__photo {
    grid-row: 1;
    grid-column: 2;
  }
  .t-cols__main {
    grid-row: 1 / span 2;
    grid-column: 1;
  }
  .t-cols__side {
    grid-row: 2;
    grid-column: 2;
  }
}
.t-attention {
  margin-bottom: var(--inator-page-section-gap, 16px);
}
.t-parts {
  display: grid;
  gap: 10px;
}
.t-inside__plus {
  display: grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border: 1px dashed var(--color-brand);
  border-radius: 9px;
  color: var(--color-brand);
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
  color: var(--color-brand);
  font: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
</style>
