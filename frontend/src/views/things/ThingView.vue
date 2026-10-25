<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  ChevronForwardOutline,
  CreateOutline,
  EnterOutline,
  LocationOutline,
  PricetagOutline,
  ShieldCheckmarkOutline,
  WarningOutline,
} from '@vicons/ionicons5'
import {
  ActionMenu,
  AutoLoadMore,
  EmptyState,
  INATOR_MOBILE_BREAKPOINT,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  PageCard,
  PageHeader,
  PageShell,
  SectionHeader,
  SoftButton,
  ToneChip,
  CopyButton,
  useCursorPager,
  useMediaQuery,
  useScopedLoader,
  CardAction,
} from '@inator/ui-kit'
import { isNotFoundFailure, requestFailureMessage } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type {
  AppliedClass,
  SlotState,
  Thing,
  ThingEvent,
  ThingField,
  ThingStatus,
  ThingSummary,
} from '../../api/contracts'
import AddClassModal from '../../components/AddClassModal.vue'
import ClassBlock from '../../components/ClassBlock.vue'
import ClassValuesModal from '../../components/ClassValuesModal.vue'
import DeleteThingModal from '../../components/DeleteThingModal.vue'
import FillSlotModal from '../../components/FillSlotModal.vue'
import MoveModal from '../../components/MoveModal.vue'
import SlotLimitsModal from '../../components/SlotLimitsModal.vue'
import ThingDocuments from '../../components/ThingDocuments.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ThingHistory from '../../components/ThingHistory.vue'
import ThingPhotos from '../../components/ThingPhotos.vue'
import ContentsValueChip from '../../components/ContentsValueChip.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { isHidden } from '../../lib/builtin'
import { valueText } from '../../lib/classes'
import { hasContentsValue } from '../../lib/contentsValue'
import { formatMoney, lineTotal } from '../../lib/currency'
import {
  formatDate,
  makerModelText,
  nestedText,
  STATUS_LABELS,
  STATUS_TONES,
  warrantyState,
} from '../../lib/things'
import type { ThingFormFocus } from '../../lib/thingForm'
import { useThingView } from '../../lib/view'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()
const isPhone = useMediaQuery(`(max-width: ${INATOR_MOBILE_BREAKPOINT}px)`)
const actionsSlot = computed(() => (isPhone.value ? 'mobile-actions' : 'actions'))

const thingId = computed(() => String(route.params.id ?? ''))
const thing = ref<Thing | null>(null)
const missing = ref(false)

const editing = ref(false)
// Where a card's pencil opened the form; the page header's Edit opens it at the top.
const editFocus = ref<ThingFormFocus | null>(null)
const moving = ref(false)
const deleting = ref(false)
const addingInside = ref(false)
const addingClass = ref(false)
const statusError = ref('')
// A save went through but the page could not reload what changed around it.
const refreshFailure = ref('')
// The class block a modal works on.
const fillField = ref<(ThingField & { slot: SlotState }) | null>(null)
const fillClass = ref('')
const filling = ref(false)
const valuesBlock = ref<AppliedClass | null>(null)
const editingValues = ref(false)
const limitsBlock = ref<AppliedClass | null>(null)
const editingLimits = ref(false)

const loader = useScopedLoader({
  // Reset only when the route moves to another Thing: a reload after a save
  // keeps the page (and its scroll position, photos and documents) in place,
  // and a reload that fails keeps the Thing on screen.
  scope: () => thingId.value || null,
  load: (id: string, { signal }) => api.getThing(id, { signal }),
  apply: (loaded) => {
    thing.value = loaded
    missing.value = false
    refreshFailure.value = ''
  },
  reset: () => {
    thing.value = null
    missing.value = false
    refreshFailure.value = ''
  },
  errorMessage: (error) => {
    missing.value = isNotFoundFailure(error)
    return requestFailureMessage(error, 'This thing could not be loaded')
  },
})

const inside = useCursorPager<ThingSummary>({
  fetchPage: (cursor, { signal }) =>
    // Things in a slot show in their class's block; "Inside" is the rest.
    api.listThings(
      { parent_id: thingId.value, slotted: false, limit: 50, cursor: cursor ?? undefined },
      { signal },
    ),
  errorMessage: (error) => requestFailureMessage(error, 'What is inside could not be loaded'),
})
const children = inside.items

const history = useCursorPager<ThingEvent>({
  fetchPage: (cursor, { signal }) =>
    api.thingEvents(thingId.value, { cursor, limit: 20 }, { signal }),
  errorMessage: (error) => requestFailureMessage(error, 'History could not be loaded'),
})
watch(
  thingId,
  (id) => {
    // The route reuses this page from one Thing to the next: drop the last
    // Thing's children and history at once, not when the new pages arrive.
    for (const pager of [inside, history]) {
      pager.clear()
      if (id) void pager.reset()
    }
  },
  { immediate: true },
)

// A modal saved. A Thing it returns is this page's (not a new Thing added
// inside): shown at once, then the page reloads quietly for the counts,
// slots and history around it.
async function refresh(next?: Thing) {
  const id = thingId.value
  if (next?.id === id) thing.value = next
  const reloaded = await loader.load()
  if (thingId.value !== id) return
  if (!reloaded)
    refreshFailure.value =
      'Saved, but the page could not be refreshed. Reload it to see the change.'
  void inside.reset()
  void history.reset()
}

// A photo or document changed: the cover, the counts and the history follow.
function filesChanged() {
  void history.reset()
  void loader.load()
}

type Spec = { label: string; value: string | null; focus: ThingFormFocus; required?: boolean }

// What the workspace shows of a built-in field: hidden ones leave the page, their values stay.
const shows = (column: string) => !!thing.value && !isHidden(thing.value, column)
const customSpecs = (fields: ThingField[]): Spec[] =>
  fields.map((field) => ({
    label: field.name,
    value: field.value === null ? null : valueText(field),
    focus: `field:${field.id}`,
    required: field.required,
  }))
const specs = computed<Spec[]>(() => {
  const t = thing.value
  if (!t) return []
  const columns: Spec[] = [
    { label: 'Manufacturer', value: t.manufacturer, focus: 'manufacturer' },
    { label: 'Model', value: t.model, focus: 'model' },
    { label: 'Serial number', value: t.serial_number, focus: 'serial_number' },
    { label: 'Quantity', value: t.quantity > 1 ? `×${t.quantity}` : '1', focus: 'quantity' },
  ]
  return [...columns.filter((spec) => shows(spec.focus)), ...customSpecs(t.builtin_fields.details)]
})
const filledSpecs = computed(() => specs.value.filter((spec) => spec.value))
// Empty fields offered for a tap: every required one, at least two in all.
const emptySpecs = computed(() => {
  const empty = specs.value.filter((spec) => !spec.value)
  const required = empty.filter((spec) => spec.required)
  return [...required, ...empty.filter((spec) => !spec.required)].slice(
    0,
    Math.max(2, required.length),
  )
})
const purchaseCustom = computed(() => customSpecs(thing.value?.builtin_fields.purchase ?? []))
// A price is what one piece cost: with more than one, the line total follows
// it ("₴4,199 × 3 = ₴12,597"), as every total counts it.
const lineTotalText = computed(() => {
  const t = thing.value
  if (!t?.price || t.quantity <= 1) return null
  const total = lineTotal(t.price, t.quantity)
  if (!total) return null
  return {
    times: `× ${new Intl.NumberFormat('en-GB').format(t.quantity)} =`,
    total: formatMoney(total, t.currency),
  }
})
const hasPurchase = computed(() => {
  const t = thing.value
  if (!t) return false
  const columns = [
    ['purchased_at', t.purchased_at],
    ['price', t.price],
    ['vendor', t.vendor],
    ['warranty_until', t.warranty_until],
  ] as const
  return (
    columns.some(([column, value]) => value && shows(column)) ||
    purchaseCustom.value.some((spec) => spec.value)
  )
})
// The empty card's offer, naming what the workspace shows.
const purchaseOffer = computed(() => {
  const names = (
    [
      ['purchased_at', 'purchase date'],
      ['price', 'price'],
      ['warranty_until', 'warranty'],
    ] as const
  )
    .filter(([column]) => shows(column))
    .map(([, name]) => name)
  const last = names.pop()
  return `Add ${names.length ? `${names.join(', ')} or ${last}` : last}`
})
const purchaseFocus = computed<ThingFormFocus>(() =>
  shows('purchased_at') ? 'purchased_at' : 'price',
)
const detailsFocus = computed<ThingFormFocus>(() => specs.value[0]?.focus ?? 'quantity')
const warranty = computed(() =>
  shows('warranty_until') ? warrantyState(thing.value?.warranty_until) : null,
)
const slottedCount = computed(() =>
  (thing.value?.applied_classes ?? [])
    .flatMap((block) => block.fields)
    .reduce((sum, field) => sum + (field.slot?.count ?? 0), 0),
)
const looseCount = computed(() => (thing.value?.children_count ?? 0) - slottedCount.value)
const insideHint = computed(() => {
  const t = thing.value
  if (!t || !looseCount.value) return ''
  // With slots, the nested count would count the parts too.
  return t.descendants_count > looseCount.value && !slottedCount.value
    ? `${looseCount.value} · ${nestedText(t.descendants_count)}`
    : String(looseCount.value)
})
const showInside = computed(() => !!thing.value && (thing.value.is_place || looseCount.value > 0))

const menu = computed(() => {
  const t = thing.value
  if (!t) return []
  const status = (['owned', 'wanted', 'gone'] as ThingStatus[])
    .filter((value) => value !== t.status)
    .map((value) => ({
      key: `status:${value}`,
      label: `Mark as ${STATUS_LABELS[value].toLowerCase()}`,
    }))
  return [
    { key: 'move', label: 'Move to…' },
    { key: 'inside', label: 'Add inside' },
    { key: 'class', label: 'Add class' },
    ...status,
    { key: 'delete', label: 'Delete' },
  ]
})

async function setStatus(status: ThingStatus) {
  if (!thing.value) return
  const id = thing.value.id
  statusError.value = ''
  try {
    const updated = await api.updateThing(id, { status })
    // The page may show another Thing by now.
    if (thingId.value !== id) return
    thing.value = updated
    // A reload sent before this change (after a save) must not put the old
    // status back: a new one supersedes it.
    void loader.load()
    void history.reset()
  } catch (error) {
    statusError.value = requestFailureMessage(error, 'The status could not be changed')
  }
}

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

function applied(next: Thing) {
  if (next.id !== thingId.value) return
  thing.value = next
  // As in setStatus: supersede a reload sent before this change.
  void loader.load()
  void history.reset()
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
      <!-- No thumbnail here: the Photos card right below shows the photo. -->
      <PageHeader :title="thing.name" class="t-head">
        <template #meta>
          <div class="t-head__meta">
            <!-- The path is where it lives; a top-level Thing has none to show. -->
            <nav v-if="thing.path.length" class="t-head__path" aria-label="Where it lives">
              <n-icon :size="14" class="t-head__pin"><LocationOutline /></n-icon>
              <!-- Each chevron stays with the crumb before it, so a wrapped line never starts with one. -->
              <span v-for="(step, index) in thing.path" :key="step.id" class="t-head__step">
                <RouterLink :to="`/things/${step.id}`" class="t-head__crumb">{{
                  step.name
                }}</RouterLink>
                <n-icon v-if="index < thing.path.length - 1" :size="12" class="t-dim">
                  <ChevronForwardOutline />
                </n-icon>
              </span>
            </nav>
            <div class="t-head__chips">
              <CopyButton
                v-if="thing.asset_label"
                :value="thing.asset_label"
                label="Asset ID"
                mono
                size="tiny"
                class="t-head__asset"
              />
              <ToneChip :tone="STATUS_TONES[thing.status]" dot compact>{{
                STATUS_LABELS[thing.status]
              }}</ToneChip>
              <ToneChip v-if="thing.is_place" tone="brand" compact>Place</ToneChip>
              <ToneChip v-for="cls in thing.classes" :key="cls.id" tone="brand" compact>{{
                cls.name
              }}</ToneChip>
              <!-- Last, so on a phone it wraps alone and the class chips stay up. -->
              <ContentsValueChip
                v-if="hasContentsValue(thing.contents_value)"
                :value="thing.contents_value"
                :name="thing.name"
              />
            </div>
            <!-- Quantity lives in Details; the header says only what the Thing is. -->
            <div v-if="makerModelText(thing)" class="t-head__sub t-muted">{{
              makerModelText(thing)
            }}</div>
            <p v-if="thing.slot" class="t-head__slot">
              <span class="t-muted">Fills</span>
              <strong>{{ thing.slot.field_name }}</strong>
              <span class="t-muted">of its {{ thing.slot.class_name }}</span>
              <ToneChip
                v-if="thing.slot.off_class && thing.slot.accepts_class"
                tone="warning"
                compact
              >
                not a {{ thing.slot.accepts_class.name }}
              </ToneChip>
            </p>
          </div>
        </template>
        <!-- On a phone the kit puts these on the title's row; rendered once, in one slot. -->
        <template #[actionsSlot]>
          <div class="t-head__actions">
            <CardAction page label="Move to…" :icon="EnterOutline" @click="moving = true" />
            <CardAction page label="Edit" :icon="CreateOutline" @click="edit()" />
            <ActionMenu :options="menu" aria-label="Thing actions" @select="onMenu" />
          </div>
        </template>
      </PageHeader>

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
/* The actions stay on the title's row: PageHeader centres them on its whole copy
   block, which here runs four lines (kit gap, ui-kit #113). */
@media (min-width: 768px) {
  .t-head.ak-page-header {
    align-items: flex-start;
  }
}
.t-head__meta {
  display: grid;
  flex-basis: 100%;
  gap: 6px;
  min-width: 0;
}
/* One quiet line under the title: normal-case muted text, wraps between crumbs. */
.t-head__path {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 2px 5px;
  min-width: 0;
  color: var(--color-text-muted);
  font-size: var(--inator-font-body);
  line-height: 1.35;
}
.t-head__pin {
  margin-right: 1px;
}
.t-head__step {
  display: inline-flex;
  align-items: center;
  gap: 5px;
  min-width: 0;
}
.t-head__crumb {
  position: relative;
  color: inherit;
  text-decoration: none;
  overflow-wrap: anywhere;
}
/* A crumb is text in a wrapping line; its tap area reaches 32 px tall without
   spacing the line out. */
.t-head__crumb::after {
  content: '';
  position: absolute;
  inset: -7px -2px;
}
.t-head__crumb:hover {
  color: var(--color-brand);
}
.t-head__chips {
  display: flex;
  flex-wrap: wrap;
  gap: 6px;
}
/* The label's number as a chip; a tap copies it. */
.t-head__asset {
  height: 22px;
  padding: 0 8px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  font-size: 12px;
}
.t-head__sub {
  font-size: var(--inator-font-body);
}
.t-head__slot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 0;
  font-size: var(--inator-font-body);
}
.t-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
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
