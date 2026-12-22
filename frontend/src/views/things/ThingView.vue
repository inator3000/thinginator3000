<script setup lang="ts">
import { computed, nextTick, ref, useTemplateRef, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import {
  CardAction,
  icons,
  InlineNotice,
  LoadFailure,
  Loading,
  PageShell,
  SectionHeader,
  useMediaQuery,
  useToast,
} from '@inator3000/ui-kit/v2'
import { requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type {
  AppliedClass,
  MaintenanceSpent,
  SlotState,
  Thing,
  ThingField,
  ThingListRef,
  ThingStatus,
} from '../../api/contracts'
import AddClassModal from '../../components/AddClassModal.vue'
import ClassBlock from '../../components/ClassBlock.vue'
import DeleteThingModal from '../../components/DeleteThingModal.vue'
import FixClassModal from '../../components/FixClassModal.vue'
import ItemMissing from '../../components/ItemMissing.vue'
import FillSlotModal from '../../components/FillSlotModal.vue'
import AddToListModal from '../../components/AddToListModal.vue'
import MoveModal from '../../components/MoveModal.vue'
import SlotLimitsModal from '../../components/SlotLimitsModal.vue'
import StatusNoteModal from '../../components/StatusNoteModal.vue'
import ThingArchivedFields from '../../components/ThingArchivedFields.vue'
import ThingDetailsCard from '../../components/ThingDetailsCard.vue'
import ThingDocuments from '../../components/ThingDocuments.vue'
import ThingFormModal from '../../components/ThingFormModal.vue'
import ExportModal from '../../components/ExportModal.vue'
import ThingCodeModal from '../../components/ThingCodeModal.vue'
import ThingHeader from '../../components/ThingHeader.vue'
import ThingHistory from '../../components/ThingHistory.vue'
import ThingInsideCard from '../../components/ThingInsideCard.vue'
import ThingMaintenance from '../../components/ThingMaintenance.vue'
import ThingNotesCard from '../../components/ThingNotesCard.vue'
import ThingPhotos from '../../components/ThingPhotos.vue'
import ThingPurchaseCard from '../../components/ThingPurchaseCard.vue'
import {
  type DropTarget,
  notPhotosText,
  routeDrop,
  usePageFileDrop,
  usePastedImages,
} from '../../lib/pageDrop'
import type { ThingFormFocus } from '../../lib/thingForm'
import { provideCanEdit, provideEditMode, useEditModeChoice } from '../../lib/editMode'
import { saveCsv } from '../../lib/csvExport'
import { saveFailureMessage } from '../../lib/saveFailure'
import { chosenColumns } from '../../lib/thingTable'
import { provideSideColumn } from '../../lib/sideColumn'
import { type DraggedThing, provideThingDrag } from '../../lib/thingDrag'
import { useInsideCount } from '../../lib/statusInside'
import { useNamedTitle } from '../../lib/pageTitle'
import { useThingPage } from '../../lib/thingPage'
import { installedCount, showsInside } from '../../lib/thingSpecs'
import { useThingView } from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

const route = useRoute()
const router = useRouter()
const { view } = useThingView()
// The workspace's "Warranty ends soon" colours the warranty row.
const settings = useSettingsStore()
void settings.load()

const thingId = computed(() => String(route.params.id ?? ''))
const {
  thing,
  missing,
  statusError,
  duplicateError,
  refreshFailure,
  loader,
  inside,
  insideSort,
  showGone,
  goneInside,
  history,
  historyKind,
  refresh,
  filesChanged,
  setStatus,
  duplicate,
  applied,
} = useThingPage(thingId)

// The Thing could not be read: what is inside it and its history, asked for
// with it, are asked for again too.
function retry() {
  void loader.load()
  void inside.reset()
  void history.reset()
}

// The tab and the browser's history name the Thing; "Thing" until it is read.
useNamedTitle(() => (thing.value?.id === thingId.value ? thing.value.name : null))

const editing = ref(false)
// Counts up when History logged, edited or deleted maintenance: the
// Maintenance card reads its plan again (an edit can make an entry planned).
const maintenanceVersion = ref(0)
// What the Thing's done maintenance cost: the Maintenance card loads it, History's Maintenance tab says it.
const maintenanceSpent = ref<MaintenanceSpent[]>([])
// Where a card's pencil opened the form; the page header's Edit opens it at the top.
const editFocus = ref<ThingFormFocus | null>(null)
const moving = ref(false)
const addingToList = ref(false)
// The static lists it is in, under its name; none to show when they cannot be read.
const inLists = ref<ThingListRef[]>([])
let listsAsk = 0
watch(
  thingId,
  async (id) => {
    const ask = ++listsAsk
    inLists.value = []
    try {
      const found = (await api.thingLists(id)).items
      if (ask === listsAsk) inLists.value = found
    } catch {
      // The page works without them.
    }
  },
  { immediate: true },
)
const deleting = ref(false)
const exporting = ref(false)
const showingCode = ref(false)
const addingInside = ref(false)
const addingClass = ref(false)
// The class block a modal works on.
const fillField = ref<(ThingField & { slot: SlotState }) | null>(null)
const fillClass = ref('')
const filling = ref(false)
const limitsBlock = ref<AppliedClass | null>(null)
const editingLimits = ref(false)
// "Mark as …" asks why first; the note is optional.
const statusTarget = ref<ThingStatus | null>(null)
const markingStatus = ref(false)
const statusBusy = ref(false)
// Which question is open: an answer to an earlier one leaves it alone.
let statusAsk = 0
const insideToo = useInsideCount()
const insideCount = insideToo.count

const slottedCount = computed(() => (thing.value ? installedCount(thing.value) : 0))
// A class with no fields and no slots has nothing to show: no block, and no
// "Parts & slots" over nothing. Its chip in the header still says it is there.
const classBlocks = computed(
  () => thing.value?.applied_classes.filter((block) => block.fields.length) ?? [],
)
// One view and one sort for every list of Things on the page: a class's
// slots and Inside. Their control sits on the first card that lists Things,
// the first class whose slots hold some, else Inside; the sort shows once
// some list has more than one Thing to order.
const slotLists = computed(() =>
  classBlocks.value.flatMap((block) =>
    block.fields.flatMap((field) => (field.slot ? [{ block, things: field.slot.children }] : [])),
  ),
)
const controlsBlock = computed(
  () => slotLists.value.find((list) => list.things.length)?.block.id ?? null,
)
const sortable = computed(
  () => slotLists.value.some((list) => list.things.length > 1) || inside.items.value.length > 1,
)

// Edit mode stays as the user left it, on this Thing and the next (view mode at first).
// A viewer of the workspace is never in it, and no card offers them a change.
const canEdit = settings.canEdit()
provideCanEdit(canEdit)
const editChoice = useEditModeChoice()
const editMode = computed({
  get: () => canEdit && editChoice.value,
  set: (on: boolean) => {
    editChoice.value = on
  },
})
provideEditMode(editMode)
// A Thing dragged from Inside into a slot, or out of a slot: the cards do the
// asking, the page does the move.
provideThingDrag()
// With nothing to show on the right (view mode, nothing recorded there) the
// page draws no side column. The photos and documents the Thing says it has
// count before their cards have loaded them, so the column does not come in late.
const side = provideSideColumn()
// The page's two columns (things.css `.t-cols`); below, one column ending on History.
const twoColumns = useMediaQuery('(min-width: 1024px)')
const historyCard = useTemplateRef<InstanceType<typeof ThingHistory>>('historyCard')
// Moving History's node takes the focus out of it (to <body>): what had it
// (a tab, Log, an entry's button) gets it back once the card is in its place.
watch(
  twoColumns,
  () => {
    const root = historyCard.value?.$el as Element | undefined
    const focused = document.activeElement
    if (!root || !(focused instanceof HTMLElement) || !root.contains(focused)) return
    void nextTick(() => {
      if (focused.isConnected && document.activeElement !== focused) focused.focus()
    })
  },
  { flush: 'pre' },
)
const photoShown = computed(() => side.photo.value || !!thing.value?.photos_count)
const stackShown = computed(() => side.stack.value || !!thing.value?.documents_count)

function edit(focus: ThingFormFocus | null = null) {
  editFocus.value = focus
  editing.value = true
}

// A copy just made opens with its name ready to change. After the page has rendered it:
// the form is mounted anew with the Thing, and a form mounted open would stay blank.
const renameOnLoad = ref<string | null>(null)
watch(
  thing,
  (loaded) => {
    if (!loaded || loaded.id !== renameOnLoad.value) return
    renameOnLoad.value = null
    edit('name')
  },
  { flush: 'post' },
)

async function duplicateThing() {
  const copy = await duplicate()
  if (!copy) return
  renameOnLoad.value = copy.id
  void router.push(`/things/${copy.id}`)
}

// Export inside as CSV: everything it holds, at any depth, with the table's
// columns as last chosen, each Thing's path, and what the owned ones cost.
// One at a time: the row is off until the download starts.
const csvBusy = ref(false)
async function exportInsideCsv() {
  const shown = thing.value
  if (!shown || csvBusy.value) return
  csvBusy.value = true
  try {
    await saveCsv(
      await api.exportThingsCsv({ within: shown.id, columns: chosenColumns(), totals: true }),
    )
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The CSV could not be made'))
  } finally {
    csvBusy.value = false
  }
}

function onMenu(key: string | number) {
  const action = String(key)
  if (action === 'move') moving.value = true
  else if (action === 'inside') addingInside.value = true
  else if (action === 'class') addingClass.value = true
  else if (action === 'duplicate') void duplicateThing()
  else if (action === 'list') addingToList.value = true
  else if (action === 'export') exporting.value = true
  else if (action === 'export-csv') void exportInsideCsv()
  else if (action === 'qr') showingCode.value = true
  else if (action === 'labels')
    void router.push({ path: '/labels', query: { within: thing.value!.id } })
  else if (action === 'delete') deleting.value = true
  else if (action.startsWith('status:')) markStatus(action.slice(7) as ThingStatus)
}

// Asked on one Thing, never answered on the next one the page shows.
watch(thingId, () => {
  statusAsk += 1
  markingStatus.value = false
  statusBusy.value = false
})

function markStatus(status: ThingStatus) {
  statusAsk += 1
  statusBusy.value = false
  statusTarget.value = status
  statusError.value = ''
  markingStatus.value = true
  // "Also mark the N things inside": counted only for a Thing that holds some.
  if (thing.value && thing.value.descendants_count > 0) void insideToo.ask([thing.value.id], status)
  else insideToo.forget()
}

async function confirmStatus(note: string, alsoInside: boolean) {
  if (!statusTarget.value) return
  const ask = statusAsk
  statusBusy.value = true
  const changed = await setStatus(statusTarget.value, note, () => ask === statusAsk, alsoInside)
  // Answered after another question was opened, on this Thing or another.
  if (ask !== statusAsk) return
  statusBusy.value = false
  if (changed) markingStatus.value = false
}

function openFill(block: AppliedClass, field: ThingField & { slot: SlotState }) {
  fillField.value = field
  fillClass.value = block.name
  filling.value = true
}

// Dropped on a slot, a Thing of the page goes into it (it is inside already,
// so only the slot changes), or one of it when it is several (split off, the
// rest stay loose); dropped on Inside, it leaves its slot.
async function dropIntoSlot(field: ThingField & { slot: SlotState }, dragged: DraggedThing) {
  if (!thing.value) return
  try {
    if (dragged.quantity > 1) await api.moveThing(dragged.id, thing.value.id, field.id, 1)
    else await api.moveThing(dragged.id, thing.value.id, field.id)
  } catch (error) {
    toast.error(saveFailureMessage(error, `${dragged.name} could not go into ${field.name}`))
    return
  }
  await refresh()
}

async function dropInside(dragged: DraggedThing) {
  try {
    await api.setSlot(dragged.id, null)
  } catch (error) {
    toast.error(saveFailureMessage(error, `${dragged.name} could not leave its slot`))
    return
  }
  await refresh()
}

// "not a SSD" on a Thing in a slot: the class its slot asks for, added in one
// tap; a choice first when the slot takes more than one.
type SlotClass = NonNullable<NonNullable<typeof thing.value>['slot']>['accepts_classes'][number]
const fixClasses = ref<readonly SlotClass[]>([])
const fixingClass = ref(false)
const fixBusy = ref('')
const fixFailure = ref('')
function fixClass(classes: readonly SlotClass[]) {
  fixFailure.value = ''
  if (classes.length === 1) void addSlotClass(classes[0]!)
  else {
    fixClasses.value = classes
    fixingClass.value = true
  }
}
async function addSlotClass(cls: SlotClass) {
  const target = thing.value
  if (!target || fixBusy.value) return
  fixBusy.value = cls.id
  fixFailure.value = ''
  try {
    const next = await api.applyClass(target.id, cls.id)
    // Not busy first: the dialog does not close while it is.
    fixBusy.value = ''
    fixingClass.value = false
    applied(next)
    toast.success(`${target.name} is a ${cls.name} now`)
  } catch (error) {
    fixBusy.value = ''
    const text = saveFailureMessage(error, `${cls.name} could not be added`)
    if (fixingClass.value) fixFailure.value = text
    else toast.error(text)
  }
}

// The quantity's − and +: the tile shows the new count at once and the
// server is told, one request at a time for each Thing; presses made
// meanwhile send their latest count once it answers, so the last count
// pressed is the one saved, on this Thing and on one the page has left. A
// refusal puts back the last count the server answered and re-reads the
// Thing on the page: it shows what the server holds, even if the re-read fails.
const wantedQuantity = new Map<string, number>()
const sendingQuantity = new Set<string>()
const savedQuantity = new Map<string, number>()
function stepQuantity(next: number) {
  const target = thing.value
  if (!target || next < 0) return
  if (!sendingQuantity.has(target.id)) savedQuantity.set(target.id, target.quantity)
  target.quantity = next
  wantedQuantity.set(target.id, next)
  if (!sendingQuantity.has(target.id)) void sendQuantity(target.id, target.name)
}
async function sendQuantity(id: string, name: string) {
  sendingQuantity.add(id)
  try {
    while (wantedQuantity.has(id)) {
      const sending = wantedQuantity.get(id)!
      wantedQuantity.delete(id)
      const saved = await api.updateThing(id, { quantity: sending })
      savedQuantity.set(id, saved.quantity)
      if (!wantedQuantity.has(id) && thing.value?.id === id) applied(saved)
    }
  } catch (error) {
    wantedQuantity.delete(id)
    // For a Thing the page has left, the toast says which one.
    const message = saveFailureMessage(error, 'The quantity could not be changed')
    toast.error(thing.value?.id === id ? message : `${name}: ${message}`)
    if (thing.value?.id === id) {
      const known = savedQuantity.get(id)
      if (known !== undefined) thing.value.quantity = known
      // Nothing was saved: a quiet re-read, not the modals' "Saved, but…" refresh.
      await loader.load()
      // A press made during the re-read: its count stays on the tile while it is sent.
      const pressed = wantedQuantity.get(id)
      if (pressed !== undefined && thing.value?.id === id) thing.value.quantity = pressed
    }
  } finally {
    sendingQuantity.delete(id)
    // A press the loop did not take (one made during the re-read): sent now.
    if (wantedQuantity.has(id)) void sendQuantity(id, name)
  }
}

// The slots dialog opens over the form, from a class block's own button there.
function openLimits(classId: string) {
  const block = thing.value?.applied_classes.find((candidate) => candidate.id === classId)
  if (!block) return
  limitsBlock.value = block
  editingLimits.value = true
}

// Files dragged onto the page or an image pasted into it: each goes where it fits.
const photosCard = useTemplateRef<InstanceType<typeof ThingPhotos>>('photosCard')
const documentsCard = useTemplateRef<InstanceType<typeof ThingDocuments>>('documentsCard')
const toast = useToast()
// A viewer adds nothing: no drop, no paste.
const loaded = () => !!thing.value && canEdit
const drop = usePageFileDrop(loaded, (files, target) => {
  const routed = routeDrop(files, target)
  if (routed.photos.length) photosCard.value?.addFiles(routed.photos)
  if (!routed.documents.length) return
  void documentsCard.value?.addFiles(routed.documents).then((added) => {
    // Said of what went in; the card says what did not.
    if (target !== 'documents' && added.length) toast.info(notPhotosText(added))
  })
})
usePastedImages(loaded, (files) => photosCard.value?.addFiles(files))

/** How a card shows the files dragged over the page. */
function dropState(target: DropTarget) {
  if (!drop.active.value) return null
  return drop.hovered.value === target ? 'hover' : 'page'
}

// The Delete dialog was refused for a count that had changed and read this
// Thing again: the page shows what it holds now, and the next Delete asks
// about that, also after Cancel.
function subtreeChanged(next: Thing) {
  applied(next)
  void inside.reset()
}

function afterDelete() {
  const parent = thing.value?.path.at(-1)
  void router.replace(parent ? `/things/${parent.id}` : '/things')
}
</script>

<template>
  <PageShell>
    <Loading v-if="loader.loading.value && !thing" label="Loading…" />
    <ItemMissing v-else-if="!thing && missing" :id="thingId" kind="thing" />
    <LoadFailure v-else-if="!thing" :message="loader.error.value ?? ''" @retry="retry" />

    <template v-else>
      <ThingHeader
        v-model:edit="editMode"
        :thing="thing"
        :lists="inLists"
        :csv-busy="csvBusy"
        @move="moving = true"
        @edit="edit()"
        @menu="onMenu"
        @fix-class="fixClass"
      />

      <InlineNotice v-if="statusError && !markingStatus" tone="error">{{
        statusError
      }}</InlineNotice>
      <InlineNotice v-if="duplicateError" tone="error">{{ duplicateError }}</InlineNotice>
      <InlineNotice v-if="refreshFailure" tone="warning">{{ refreshFailure }}</InlineNotice>
      <InlineNotice v-if="thing.missing_required.length" tone="warning">
        Required but missing: {{ thing.missing_required.join(', ') }}.
      </InlineNotice>

      <div class="t-cols t-cols--photo" :class="{ 't-cols--single': !photoShown && !stackShown }">
        <ThingPhotos
          ref="photosCard"
          class="t-cols__photo"
          :thing-id="thing.id"
          :thing-name="thing.name"
          :drop="dropState('photos')"
          @changed="filesChanged"
        />

        <div class="t-stack t-cols__main">
          <ThingDetailsCard
            v-if="thing.details_shown"
            :thing="thing"
            @edit="edit"
            @quantity="stepQuantity"
          />

          <div v-if="classBlocks.length" class="t-parts">
            <SectionHeader
              title="Parts & slots"
              :hint="slottedCount ? `${slottedCount} installed` : ''"
              size="sm"
            >
              <template #actions>
                <CardAction v-if="editMode" label="Add class" @click="addingClass = true">
                  <icons.add />
                </CardAction>
              </template>
            </SectionHeader>
            <ClassBlock
              v-for="block in classBlocks"
              :key="block.id"
              v-model:view="view"
              :block="block"
              :sort="insideSort"
              :controls="block.id === controlsBlock"
              :sortable="sortable"
              @fill="(field) => openFill(block, field)"
              @edit="edit"
              @drop="dropIntoSlot"
            />
          </div>

          <ThingArchivedFields :thing="thing" @changed="applied" />

          <ThingInsideCard
            v-if="showsInside(thing)"
            v-model:view="view"
            :thing="thing"
            v-model:show-gone="showGone"
            :pager="inside"
            :sort="insideSort"
            :gone-count="goneInside"
            :controls="!controlsBlock"
            @add="addingInside = true"
            @drop="dropInside"
          />

          <!-- History ends the page. On a desktop that is the main column's
               end, beside the side column; in one column it goes after the
               side column's cards, moved in the DOM (one instance, its state
               kept) so reading and Tab order match the screen. -->
          <Teleport to="#t-history-end" :disabled="twoColumns" defer>
            <ThingHistory
              ref="historyCard"
              v-model:kind="historyKind"
              :thing-id="thingId"
              :pager="history"
              :spent="maintenanceSpent"
              @maintenance-changed="maintenanceVersion += 1"
            />
          </Teleport>
        </div>

        <div v-show="stackShown" class="t-stack t-cols__side">
          <ThingPurchaseCard
            v-if="thing.purchase_shown"
            :thing="thing"
            :soon-days="settings.warrantySoonDays"
            @edit="edit"
            @changed="filesChanged"
          />
          <ThingNotesCard :thing="thing" @edit="edit" />
          <ThingDocuments
            ref="documentsCard"
            :thing-id="thing.id"
            :drop="dropState('documents')"
            @changed="filesChanged"
          />
          <ThingMaintenance
            :thing-id="thing.id"
            :version="maintenanceVersion"
            @changed="filesChanged"
            @spent="maintenanceSpent = $event"
          />
        </div>

        <div id="t-history-end" class="t-cols__end" />
      </div>

      <ThingFormModal
        v-model:show="editing"
        :thing="thing"
        :focus="editFocus"
        @saved="refresh"
        @photos-changed="photosCard?.reload()"
        @limits="openLimits"
      />
      <ThingFormModal
        v-model:show="addingInside"
        :parent="{ id: thing.id, name: thing.name }"
        @saved="refresh"
        @added-another="refresh"
      />
      <MoveModal v-model:show="moving" :thing="thing" @moved="refresh" />
      <AddToListModal v-model:show="addingToList" v-model:lists="inLists" :thing="thing" />
      <DeleteThingModal
        v-model:show="deleting"
        :thing="thing"
        @deleted="afterDelete"
        @changed="subtreeChanged"
      />
      <ExportModal v-model:show="exporting" :thing="thing" />
      <ThingCodeModal v-model:show="showingCode" :thing="thing" />
      <AddClassModal v-model:show="addingClass" :thing="thing" @applied="applied" />
      <FixClassModal
        v-model:show="fixingClass"
        :name="thing.name"
        :classes="fixClasses"
        :busy="fixBusy"
        :failure="fixFailure"
        @pick="addSlotClass"
      />
      <FillSlotModal
        v-model:show="filling"
        :thing="thing"
        :field="fillField"
        :class-name="fillClass"
        @filled="refresh"
      />
      <StatusNoteModal
        v-model:show="markingStatus"
        :status="statusTarget"
        :inside="insideCount"
        :busy="statusBusy"
        :failure="markingStatus ? statusError : ''"
        @confirm="confirmStatus"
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
   above Purchase & warranty; the main column spans both rows.
   The step under the photo is its own margin, not the rows' gap: without a
   photo the side column starts level with the main one. */
@media (min-width: 1024px) {
  .t-cols--photo {
    grid-template-rows: auto 1fr;
    row-gap: 0;
  }
  .t-cols__photo {
    grid-row: 1;
    grid-column: 2;
    margin-bottom: var(--ik-card-step);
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
/* No side column: a photo card still loading (and showing nothing yet) does not open one. */
.t-cols--single > .t-cols__photo {
  display: none;
}
/* History's place in one column: no box of its own, so the card is the
   grid's next cell after the side column, a card step below it, and the
   empty place adds no row on a desktop. */
.t-cols__end {
  display: contents;
}
.t-parts {
  display: grid;
  gap: 10px;
}
</style>
