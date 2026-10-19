<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'
import { NIcon } from 'naive-ui'
import {
  AddOutline,
  ChevronForwardOutline,
  CreateOutline,
  LocationOutline,
  MoveOutline,
  PricetagOutline,
  ShieldCheckmarkOutline,
  WarningOutline,
} from '@vicons/ionicons5'
import {
  ActionMenu,
  AutoLoadMore,
  EmptyState,
  Eyebrow,
  InlineNotice,
  InteractiveRow,
  LoadingState,
  ModalFooter,
  PageCard,
  PageShell,
  ResponsiveDrawer,
  SectionHeader,
  SoftButton,
  ToneChip,
  CopyButton,
  useCursorPager,
  useMediaQuery,
  useScopedLoader,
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
import AddClassDrawer from '../../components/AddClassDrawer.vue'
import CardAction from '../../components/CardAction.vue'
import ClassBlock from '../../components/ClassBlock.vue'
import ClassValuesDrawer from '../../components/ClassValuesDrawer.vue'
import DeleteThingDrawer from '../../components/DeleteThingDrawer.vue'
import FillSlotDrawer from '../../components/FillSlotDrawer.vue'
import MoveDrawer from '../../components/MoveDrawer.vue'
import SlotLimitsDrawer from '../../components/SlotLimitsDrawer.vue'
import ThingAvatar from '../../components/ThingAvatar.vue'
import ThingDocuments from '../../components/ThingDocuments.vue'
import ThingFormDrawer from '../../components/ThingFormDrawer.vue'
import ThingPhotos from '../../components/ThingPhotos.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingTile from '../../components/ThingTile.vue'
import ThingTimeline from '../../components/ThingTimeline.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import {
  describeEvent,
  formatDate,
  formatMoney,
  STATUS_LABELS,
  STATUS_TONES,
  thingSubtitle,
  warrantyState,
  whenText,
} from '../../lib/things'
import type { ThingFormFocus } from '../../lib/thingForm'
import { useThingView } from '../../lib/view'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const view = useThingView()
const isMobile = useMediaQuery('(max-width: 767px)')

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
// The class block a drawer works on.
const fillField = ref<(ThingField & { slot: SlotState }) | null>(null)
const fillClass = ref('')
const filling = ref(false)
const valuesBlock = ref<AppliedClass | null>(null)
const editingValues = ref(false)
const limitsBlock = ref<AppliedClass | null>(null)
const editingLimits = ref(false)
const removingBlock = ref<AppliedClass | null>(null)
const removingClass = ref(false)
const removeBusy = ref(false)
const removeError = ref('')

const loader = useScopedLoader({
  scope: () => thingId.value || null,
  resetOn: 'load',
  load: (id: string, { signal }) => api.getThing(id, { signal }),
  apply: (loaded) => {
    thing.value = loaded
    missing.value = false
  },
  reset: () => {
    thing.value = null
    missing.value = false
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

async function refresh() {
  await loader.load()
  void inside.reset()
  void history.reset()
}

// A photo or document changed: the cover, the counts and the history follow,
// without blanking the page the way a full reload does.
async function filesChanged() {
  const id = thingId.value
  void history.reset()
  try {
    const fresh = await api.getThing(id)
    if (thingId.value === id) thing.value = fresh
  } catch {
    // The page keeps the Thing it shows; the next visit reloads it.
  }
}

const timeline = computed(() =>
  history.items.value.map((event) => ({
    id: event.id,
    ...describeEvent(event),
    when: whenText(event.created_at),
  })),
)

const specs = computed(() => {
  const t = thing.value
  if (!t) return []
  return [
    { label: 'Manufacturer', value: t.manufacturer, focus: 'manufacturer' as const },
    { label: 'Model', value: t.model, focus: 'model' as const },
    { label: 'Serial number', value: t.serial_number, focus: 'serial_number' as const },
    {
      label: 'Quantity',
      value: t.quantity > 1 ? `×${t.quantity}` : '1',
      focus: 'quantity' as const,
    },
  ]
})
const filledSpecs = computed(() => specs.value.filter((spec) => spec.value))
const hasPurchase = computed(() => {
  const t = thing.value
  return !!t && !!(t.purchased_at || t.price || t.vendor || t.warranty_until)
})
const warranty = computed(() => warrantyState(thing.value?.warranty_until))
const slottedCount = computed(() =>
  (thing.value?.applied_classes ?? [])
    .flatMap((block) => block.fields)
    .reduce((sum, field) => sum + (field.slot?.count ?? 0), 0),
)
const looseCount = computed(() => (thing.value?.children_count ?? 0) - slottedCount.value)
const insideHint = computed(() => {
  const t = thing.value
  if (!t || !looseCount.value) return ''
  // With slots, "in all" would count the parts too.
  return t.descendants_count > looseCount.value && !slottedCount.value
    ? `${looseCount.value} · ${t.descendants_count} in all`
    : String(looseCount.value)
})
const removeText = computed(() => {
  const block = removingBlock.value
  if (!block) return ''
  const values = block.fields.filter((field) => field.value !== null).length
  const inSlots = block.fields.reduce((sum, field) => sum + (field.slot?.count ?? 0), 0)
  const parts = []
  if (values) parts.push(`its ${values} ${values === 1 ? 'value goes' : 'values go'}`)
  if (inSlots)
    parts.push(
      `${inSlots} ${inSlots === 1 ? 'thing leaves' : 'things leave'} its slots and ${inSlots === 1 ? 'stays' : 'stay'} inside`,
    )
  return parts.length ? `${parts.join('; ')}.` : 'Nothing is recorded in it yet.'
})
const historyHint = computed(() => {
  if (history.hasMore.value) return ''
  const count = history.items.value.length
  return `${count} ${count === 1 ? 'event' : 'events'}`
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
    { key: 'edit', label: 'Edit' },
    { key: 'move', label: 'Move to…' },
    { key: 'inside', label: 'Add inside' },
    { key: 'class', label: 'Add class…' },
    ...status,
    { key: 'delete', label: 'Delete…' },
  ]
})

async function setStatus(status: ThingStatus) {
  if (!thing.value) return
  statusError.value = ''
  try {
    thing.value = await api.updateThing(thing.value.id, { status })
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
  if (action === 'edit') edit()
  else if (action === 'move') moving.value = true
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

function openRemove(block: AppliedClass) {
  removingBlock.value = block
  removeError.value = ''
  removingClass.value = true
}

function applied(next: Thing) {
  thing.value = next
  void history.reset()
}

async function removeClass() {
  if (!thing.value || !removingBlock.value) return
  removeBusy.value = true
  removeError.value = ''
  try {
    thing.value = await api.removeClass(thing.value.id, removingBlock.value.id)
    removingClass.value = false
    void inside.reset()
    void history.reset()
  } catch (error) {
    removeError.value = requestFailureMessage(error, 'The class could not be removed')
  } finally {
    removeBusy.value = false
  }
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
      <header class="t-head">
        <Eyebrow tone="muted" class="t-head__path">
          <n-icon :size="13"><LocationOutline /></n-icon>
          <template v-if="thing.path.length">
            <template v-for="(step, index) in thing.path" :key="step.id">
              <RouterLink :to="`/things/${step.id}`" class="t-head__crumb">{{
                step.name
              }}</RouterLink>
              <n-icon v-if="index < thing.path.length - 1" :size="12" class="t-dim">
                <ChevronForwardOutline />
              </n-icon>
            </template>
          </template>
          <span v-else>Top level</span>
        </Eyebrow>
        <div class="t-head__row">
          <ThingAvatar :name="thing.name" :place="thing.is_place" :cover="thing.cover" :size="56" />
          <div class="t-head__title-block">
            <h1 class="t-head__title">{{ thing.name }}</h1>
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
            </div>
            <div v-if="thingSubtitle(thing)" class="t-head__sub t-muted">{{
              thingSubtitle(thing)
            }}</div>
          </div>
          <div class="t-head__actions">
            <SoftButton v-if="!isMobile" size="small" @click="edit()">Edit</SoftButton>
            <ActionMenu :options="menu" aria-label="Thing actions" @select="onMenu" />
          </div>
        </div>
      </header>

      <InlineNotice v-if="statusError" tone="error">{{ statusError }}</InlineNotice>
      <InlineNotice v-if="thing.missing_required.length" tone="warning" class="t-attention">
        Required but missing: {{ thing.missing_required.join(', ') }}.
      </InlineNotice>

      <div class="t-cols">
        <div class="t-stack">
          <ThingPhotos :thing-id="thing.id" :thing-name="thing.name" @changed="filesChanged" />

          <PageCard>
            <SectionHeader title="Details" size="sm">
              <template #actions>
                <CardAction
                  label="Edit details"
                  :icon="CreateOutline"
                  @click="edit('manufacturer')"
                />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body t-specs">
              <div v-for="spec in filledSpecs" :key="spec.label" class="t-spec">
                <span class="t-spec__label">{{ spec.label }}</span>
                <span class="t-spec__value">{{ spec.value }}</span>
              </div>
              <button
                v-for="spec in specs.filter((item) => !item.value).slice(0, 2)"
                :key="spec.label"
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
              @remove="openRemove(block)"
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

          <PageCard flush>
            <SectionHeader title="History" :hint="historyHint" :flush="false" size="sm" />
            <div class="t-history">
              <InlineNotice v-if="history.loadError.value" tone="error">{{
                history.loadError.value
              }}</InlineNotice>
              <ThingTimeline v-if="timeline.length" :events="timeline" />
              <LoadingState v-else-if="history.loading.value" size="compact" />
              <AutoLoadMore :pager="history" />
            </div>
          </PageCard>
        </div>

        <div class="t-stack">
          <PageCard>
            <SectionHeader title="Where it lives" size="sm">
              <template #actions>
                <CardAction label="Move" :icon="MoveOutline" @click="moving = true" />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body">
              <ol class="t-where">
                <li
                  v-for="(step, index) in thing.path"
                  :key="step.id"
                  class="t-where__item"
                  :style="{ '--lvl': index }"
                >
                  <ThingAvatar :name="step.name" :place="step.is_place" :size="28" />
                  <RouterLink :to="`/things/${step.id}`" class="t-where__name">{{
                    step.name
                  }}</RouterLink>
                </li>
                <li
                  class="t-where__item t-where__item--self"
                  :style="{ '--lvl': thing.path.length }"
                >
                  <ThingAvatar
                    :name="thing.name"
                    :place="thing.is_place"
                    :cover="thing.cover"
                    :size="28"
                    class="t-where__self"
                  />
                  <span class="t-where__name t-strong">{{ thing.name }}</span>
                  <span v-if="thing.children_count" class="t-where__count t-mono">
                    {{ thing.children_count }}
                    inside
                  </span>
                </li>
              </ol>
              <button
                v-if="!thing.path.length"
                type="button"
                class="t-empty-action t-where__loose"
                @click="moving = true"
              >
                <n-icon :size="15" class="t-brand"><MoveOutline /></n-icon>
                <span>Not inside anything yet · put it in a place</span>
              </button>
              <p v-if="thing.slot" class="t-where__slot">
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
          </PageCard>

          <PageCard>
            <SectionHeader title="Purchase & warranty" size="sm">
              <template #actions>
                <CardAction
                  label="Edit purchase & warranty"
                  :icon="CreateOutline"
                  @click="edit('purchased_at')"
                />
              </template>
            </SectionHeader>
            <div class="inator-page-card__body">
              <dl v-if="hasPurchase" class="t-kv">
                <dt>Bought</dt>
                <dd :class="{ 't-dim': !thing.purchased_at }">{{
                  formatDate(thing.purchased_at) || 'not recorded'
                }}</dd>
                <dt>Price</dt>
                <dd :class="thing.price ? 't-num' : 't-dim'">
                  {{ formatMoney(thing.price, thing.currency) || 'not recorded' }}
                </dd>
                <template v-if="thing.vendor">
                  <dt>Shop</dt>
                  <dd>{{ thing.vendor }}</dd>
                </template>
                <dt>Warranty</dt>
                <dd v-if="thing.warranty_until"
                  ><span class="t-muted">until</span> {{ formatDate(thing.warranty_until) }}</dd
                >
                <dd v-else class="t-dim">not recorded</dd>
              </dl>
              <button v-else type="button" class="t-empty-action" @click="edit('purchased_at')">
                <n-icon :size="15" class="t-brand"><AddOutline /></n-icon>
                <span>Add purchase date, price or warranty</span>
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

      <ThingFormDrawer v-model:show="editing" :thing="thing" :focus="editFocus" @saved="refresh" />
      <ThingFormDrawer
        v-model:show="addingInside"
        :parent="{ id: thing.id, name: thing.name, is_place: thing.is_place }"
        @saved="refresh"
      />
      <MoveDrawer v-model:show="moving" :thing="thing" @moved="refresh" />
      <DeleteThingDrawer v-model:show="deleting" :thing="thing" @deleted="afterDelete" />
      <AddClassDrawer v-model:show="addingClass" :thing="thing" @applied="applied" />
      <FillSlotDrawer
        v-model:show="filling"
        :thing="thing"
        :field="fillField"
        :class-name="fillClass"
        @filled="refresh"
      />
      <ClassValuesDrawer
        v-model:show="editingValues"
        :thing="thing"
        :block="valuesBlock"
        @saved="applied"
      />
      <SlotLimitsDrawer
        v-model:show="editingLimits"
        :thing="thing"
        :block="limitsBlock"
        @saved="refresh"
      />
      <ResponsiveDrawer
        v-model="removingClass"
        :title="`Remove ${removingBlock?.name ?? 'class'} from ${thing.name}?`"
        :width="460"
      >
        <p class="t-remove__text">{{ removeText }}</p>
        <InlineNotice v-if="removeError" tone="error">{{ removeError }}</InlineNotice>
        <template #footer>
          <ModalFooter>
            <SoftButton @click="removingClass = false">Cancel</SoftButton>
            <SoftButton tone="danger" :loading="removeBusy" @click="removeClass">Remove</SoftButton>
          </ModalFooter>
        </template>
      </ResponsiveDrawer>
    </template>
  </PageShell>
</template>

<style scoped>
.t-attention {
  margin-bottom: var(--inator-page-section-gap, 16px);
}
.t-parts {
  display: grid;
  gap: 10px;
}
.t-where__slot {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px 6px;
  margin: 12px 0 0;
  font-size: 13.5px;
}
.t-remove__text {
  margin: 0 0 12px;
  color: var(--color-text-muted);
  font-size: 14px;
  line-height: 1.45;
}
/* The timeline's events carry their own 10px row padding. */
.t-history {
  padding: 4px var(--inator-page-card-padding, 20px);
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
.t-head {
  display: grid;
  gap: 8px;
  margin-bottom: var(--inator-page-section-gap, 16px);
}
.t-head__path {
  display: inline-flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 4px;
  min-width: 0;
}
.t-head__crumb {
  color: var(--color-text-muted);
  text-decoration: none;
}
.t-head__crumb:hover {
  color: var(--color-brand);
}
.t-head__row {
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: start;
  gap: 12px;
}
.t-head__title-block {
  display: grid;
  gap: 5px;
  min-width: 0;
}
.t-head__title {
  margin: 0;
  font-size: 24px;
  font-weight: 700;
  letter-spacing: -0.02em;
  line-height: 1.15;
  overflow-wrap: anywhere;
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
  font-size: 13px;
}
.t-head__actions {
  display: flex;
  align-items: center;
  gap: 8px;
}
.t-where {
  display: grid;
  gap: 6px;
  margin: 0;
  padding: 0;
  list-style: none;
}
.t-where__item {
  position: relative;
  display: grid;
  grid-template-columns: auto minmax(0, 1fr) auto;
  align-items: center;
  gap: 10px;
  padding-left: calc(var(--lvl) * 18px);
}
.t-where__item:not(:first-child)::before {
  position: absolute;
  top: -8px;
  left: calc(var(--lvl) * 18px - 10px);
  width: 8px;
  height: 22px;
  border-bottom: 1px solid var(--color-border-strong);
  border-left: 1px solid var(--color-border-strong);
  border-bottom-left-radius: 5px;
  content: '';
}
.t-where__name {
  min-width: 0;
  overflow: hidden;
  color: var(--color-text);
  font-size: 14px;
  text-decoration: none;
  text-overflow: ellipsis;
  white-space: nowrap;
}
a.t-where__name:hover {
  color: var(--color-brand);
}
.t-where__count {
  color: var(--color-text-dim);
  font-size: 12px;
}
.t-where__self {
  outline: 2px solid var(--color-brand);
  outline-offset: 1px;
}
.t-where__loose {
  margin-top: 10px;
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
  padding: 0 4px;
  border: 0;
  background: none;
  color: var(--color-brand);
  font: inherit;
  font-size: 12.5px;
  font-weight: 600;
  cursor: pointer;
}
@media (max-width: 767px) {
  .t-head__title {
    font-size: 22px;
  }
}
</style>
