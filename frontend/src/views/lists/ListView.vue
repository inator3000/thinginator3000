<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { AddOutline, ArrowDownOutline, ArrowUpOutline, ReorderTwoOutline } from '@vicons/ionicons5'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Card,
  CardContent,
  CardRows,
  EmptyState,
  Field,
  FormStack,
  Icon,
  InlineNotice,
  Loading,
  Modal,
  ModalFooter,
  PageAction,
  PageHeader,
  PageShell,
  SegmentedPicker,
  SelectChip,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { isApiError } from '@inator/ui-kit/api'
import { api } from '../../api/client'
import type { ListItem, ThingClass, ThingList } from '../../api/contracts'
import AddThingsModal from '../../components/AddThingsModal.vue'
import ListNameModal from '../../components/ListNameModal.vue'
import ThingRow from '../../components/ThingRow.vue'
import ThingsTable from '../../components/ThingsTable.vue'
import ThingTile from '../../components/ThingTile.vue'
import ViewToggle from '../../components/ViewToggle.vue'
import { hiddenColumns } from '../../lib/builtin'
import { listPath, listSort, MANUAL, moved, stateOf } from '../../lib/lists'
import {
  classFieldColumns,
  DEFAULT_COLUMNS,
  fieldColumns,
  pickerOptions,
  tableColumns,
} from '../../lib/thingTable'
import { apiSort, sortFigure, type ThingSortDirection, type ThingView } from '../../lib/view'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

// A static list's page: the Things put in it, as rows, cards or a table,
// each with its note, in the list's own order or a Things sort. Owners and
// editors add Things, write a note, move a Thing (drag it by its handle, or
// up and down), take it out, and what they choose to show it in (view,
// columns, sort) is the list's, for everyone. A viewer may look at it in
// another view or sort; that stays on their screen.
const route = useRoute()
const router = useRouter()
const toast = useToast()
const confirmAction = useConfirmAction()
const canEdit = useSettingsStore().canEdit()

const listId = computed(() => String(route.params.id))
const list = ref<ThingList | null>(null)
const items = ref<ListItem[]>([])
const loading = ref(true)
const missing = ref(false)
const failure = ref('')

const view = ref<ThingView>('rows')
const columns = ref<string[]>([...DEFAULT_COLUMNS])
const sortKey = ref<string>(MANUAL)
const direction = ref<ThingSortDirection>('asc')
const manual = computed(() => sortKey.value === MANUAL)

const classList = ref<ThingClass[]>([])
const hiddenBuiltins = ref<string[]>([])
const fieldInfo = computed(() => classFieldColumns(classList.value))
const columnOptions = computed(() => pickerOptions(fieldInfo.value, hiddenBuiltins.value))
const askedFields = computed(() => (view.value === 'table' ? fieldColumns(columns.value) : []))
const things = computed(() => items.value.map((item) => item.thing))
const notes = computed(() => new Map(items.value.map((item) => [item.thing.id, item.note])))
const inList = computed(() => new Set(things.value.map((thing) => thing.id)))
const figure = (thing: ListItem['thing']) => (manual.value ? '' : sortFigure(sortKey.value, thing))
const tableSort = computed(() => ({ key: sortKey.value, direction: direction.value }))

const SORTS = [
  { value: MANUAL, label: 'Own order', menuLabel: 'Own order' },
  { value: 'name', label: 'Name', menuLabel: 'Name' },
  { value: 'added', label: 'Added', menuLabel: 'Recently added' },
  { value: 'price', label: 'Price', menuLabel: 'Price' },
  { value: 'warranty', label: 'Warranty', menuLabel: 'Warranty ends' },
]
const sortOptions = computed(() => {
  if (SORTS.some((one) => one.value === sortKey.value)) return SORTS
  // A table column's sort shows as one more, chosen, row.
  const label = tableColumns([sortKey.value], fieldInfo.value)[0]?.label ?? sortKey.value
  return [...SORTS, { value: sortKey.value, label, menuLabel: label }]
})
const directions = [
  { value: 'asc' as const, label: 'Asc', icon: ArrowUpOutline },
  { value: 'desc' as const, label: 'Desc', icon: ArrowDownOutline },
]
// Where a sort starts, as on the Things page.
const FIRST_DIRECTION: Record<string, ThingSortDirection> = { added: 'desc', price: 'desc' }

let itemsAsk = 0
async function loadItems() {
  const ask = ++itemsAsk
  failure.value = ''
  const sort = manual.value
    ? { sort: MANUAL }
    : { ...apiSort(sortKey.value), direction: direction.value }
  try {
    const body = await api.listItems(listId.value, { fields: askedFields.value, ...sort })
    if (ask === itemsAsk) items.value = body.items
  } catch (error) {
    if (ask === itemsAsk)
      failure.value = requestFailureMessage(error, 'The list could not be loaded')
  }
}

async function load() {
  loading.value = true
  missing.value = false
  failure.value = ''
  try {
    const found = await api.getList(listId.value)
    // A saved search is the Things page with its search.
    if (found.kind !== 'static') {
      await router.replace(listPath(found))
      return
    }
    list.value = found
    const state = stateOf(found)
    view.value = state.view
    columns.value = state.columns
    sortKey.value = state.sort
    direction.value = state.direction
    await loadItems()
  } catch (error) {
    if (isApiError(error) && error.status === 404) missing.value = true
    else failure.value = requestFailureMessage(error, 'The list could not be loaded')
  } finally {
    loading.value = false
  }
}
async function loadColumns() {
  try {
    const [classes, builtins] = await Promise.all([
      api.classes(),
      api.builtinClasses().catch(() => null),
    ])
    classList.value = classes.items
    if (builtins) hiddenBuiltins.value = hiddenColumns(builtins.items)
  } catch {
    // The table shows its built-in columns only.
  }
}
onMounted(() => {
  void load()
  void loadColumns()
})
watch(listId, () => void load())
watch(
  () => askedFields.value.join(','),
  () => {
    if (list.value) void loadItems()
  },
)

// What it is shown in is the list's, saved for everyone by its editors.
async function keep(patch: Parameters<typeof api.updateList>[1]) {
  if (!canEdit || !list.value) return
  try {
    list.value = await api.updateList(list.value.id, patch)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be saved'))
  }
}
function showAs(next: ThingView) {
  view.value = next
  void keep({ view: next })
}
function showColumns(next: string[]) {
  columns.value = next
  void keep({ columns: next })
}
function sortTo(key: string, toward: ThingSortDirection) {
  sortKey.value = key
  direction.value = toward
  void loadItems()
  void keep(listSort(key, toward))
}
function pickSort(key: string) {
  sortTo(key, FIRST_DIRECTION[key] ?? 'asc')
}

// Its own order: moved here at once, kept by the server; an order made
// before someone else changed the list is refused, and the list reloads.
async function move(from: number, to: number) {
  if (!list.value || from === to) return
  const before = items.value
  const order = moved(before, from, to)
  items.value = order
  try {
    await api.reorderList(
      list.value.id,
      order.map((item) => item.thing.id),
    )
  } catch (error) {
    if (isApiError(error) && error.status === 409) {
      toast.error('The list changed meanwhile: here it is as it is now')
      await loadItems()
    } else {
      items.value = before
      toast.error(requestFailureMessage(error, 'The order could not be saved'))
    }
  }
}
const dragging = ref<number | null>(null)
const over = ref<number | null>(null)
function dragStart(event: DragEvent, index: number) {
  dragging.value = index
  event.dataTransfer?.setData('text/plain', items.value[index]?.thing.name ?? '')
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'move'
}
function dragOver(index: number) {
  if (dragging.value !== null) over.value = index
}
function drop(index: number) {
  const from = dragging.value
  dragging.value = null
  over.value = null
  if (from !== null) void move(from, index)
}
function dragEnd() {
  dragging.value = null
  over.value = null
}

function itemMenu(index: number): ActionMenuOption[] {
  const last = items.value.length - 1
  return [
    { label: 'Edit note…', key: 'note' },
    ...(manual.value && index > 0 ? [{ label: 'Move to top', key: 'top' }] : []),
    ...(manual.value && index < last ? [{ label: 'Move to bottom', key: 'bottom' }] : []),
    { type: 'divider', key: 'before-remove' },
    { label: 'Remove from list', key: 'remove', tone: 'danger' },
  ]
}
function itemAction(key: string | number, index: number) {
  const item = items.value[index]
  if (!item) return
  if (key === 'note') openNote(item)
  else if (key === 'top') void move(index, 0)
  else if (key === 'bottom') void move(index, items.value.length - 1)
  else if (key === 'remove') void remove(item)
}

async function remove(item: ListItem) {
  if (!list.value) return
  try {
    await api.removeListItem(list.value.id, item.thing.id)
    items.value = items.value.filter((one) => one.thing.id !== item.thing.id)
    list.value = { ...list.value, item_count: items.value.length }
    toast.success(`“${item.thing.name}” taken out of the list`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'It could not be taken out'))
  }
}
function added(item: ListItem) {
  // Put in last; in another sort, the server says where it goes. The add's
  // answer carries no class fields, so a table showing some asks again.
  if (manual.value && askedFields.value.length === 0) items.value = [...items.value, item]
  else void loadItems()
  if (list.value) list.value = { ...list.value, item_count: (list.value.item_count ?? 0) + 1 }
}
const addingThings = ref(false)

// A Thing's note in this list.
const noteFor = ref<ListItem | null>(null)
const noteText = ref('')
const noteBusy = ref(false)
const noteFailure = ref('')
const noteShown = computed({
  get: () => noteFor.value !== null,
  set: (open) => {
    if (!open) noteFor.value = null
  },
})
function openNote(item: ListItem) {
  noteFor.value = item
  noteText.value = item.note ?? ''
  noteFailure.value = ''
}
async function saveNote() {
  const item = noteFor.value
  if (!item || !list.value || noteBusy.value) return
  noteBusy.value = true
  noteFailure.value = ''
  try {
    const saved = await api.updateListItem(
      list.value.id,
      item.thing.id,
      noteText.value.trim() || null,
    )
    items.value = items.value.map((one) =>
      one.thing.id === saved.thing.id ? { ...one, note: saved.note } : one,
    )
    noteFor.value = null
  } catch (error) {
    noteFailure.value = requestFailureMessage(error, 'The note could not be saved')
  } finally {
    noteBusy.value = false
  }
}

const pageMenu: ActionMenuOption[] = [
  { label: 'Rename…', key: 'rename' },
  { type: 'divider', key: 'before-delete' },
  { label: 'Delete list', key: 'delete', tone: 'danger' },
]
const renaming = ref(false)
async function rename(name: string) {
  if (!list.value) return
  list.value = await api.updateList(list.value.id, { name })
}
async function pageAction(key: string | number) {
  if (key === 'rename') renaming.value = true
  if (key !== 'delete' || !list.value) return
  const doomed = list.value
  const yes = await confirmAction({
    title: `Delete “${doomed.name}”?`,
    content:
      'The list and its notes go for everyone in this workspace. The Things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteList(doomed.id)
    toast.success(`“${doomed.name}” deleted`)
    await router.push('/lists')
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be deleted'))
  }
}
const subtitle = computed(() => {
  const count = list.value?.item_count ?? items.value.length
  return `${count} ${count === 1 ? 'thing' : 'things'} · picked by hand`
})
</script>

<template>
  <PageShell>
    <Loading v-if="loading && !list" label="Loading the list…" />
    <Card v-else-if="!list">
      <EmptyState
        :title="missing ? 'This list is gone' : 'Something went wrong'"
        :description="missing ? 'It was deleted, or it was never here.' : failure"
      >
        <template #actions>
          <Button @click="router.push('/lists')">All lists</Button>
        </template>
      </EmptyState>
    </Card>

    <template v-else>
      <PageHeader :title="list.name" :description="subtitle">
        <template v-if="canEdit" #actions>
          <ActionMenu :options="pageMenu" aria-label="List actions" @select="pageAction" />
          <PageAction label="Add things" @click="addingThings = true">
            <template #icon
              ><Icon><AddOutline /></Icon></template
            >
          </PageAction>
        </template>
      </PageHeader>

      <div class="t-stack">
        <Card>
          <CardContent padding="compact">
            <div class="l-toolbar">
              <div class="t-sort">
                <span class="t-muted t-sort__caption">Sort</span>
                <SelectChip
                  :model-value="sortKey"
                  :options="sortOptions"
                  aria-label="Sort by"
                  @update:model-value="pickSort(String($event))"
                />
                <SegmentedPicker
                  v-if="!manual"
                  :model-value="direction"
                  :options="directions"
                  aria-label="Sort direction"
                  size="small"
                  fit="content"
                  @update:model-value="sortTo(sortKey, $event)"
                />
              </div>
              <ViewToggle :model-value="view" table @update:model-value="showAs" />
            </div>
          </CardContent>
        </Card>

        <InlineNotice v-if="failure" tone="error">{{ failure }}</InlineNotice>

        <Card v-if="!items.length && !failure">
          <EmptyState
            title="Nothing in this list yet"
            description="Put Things in from here, or from a Thing's page: ⋮, then Add to list."
          >
            <template v-if="canEdit" #actions>
              <Button variant="primary" @click="addingThings = true">Add things</Button>
            </template>
          </EmptyState>
        </Card>

        <Card v-else-if="view === 'table'">
          <ThingsTable
            :columns="columns"
            :items="things"
            :options="columnOptions"
            :fields="fieldInfo"
            :sort="tableSort"
            :notes="notes"
            @update:columns="showColumns"
            @sort="sortTo($event.key, $event.direction)"
          >
            <template v-if="canEdit" #actions="{ thing, index }">
              <template v-if="manual">
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === 0"
                  :aria-label="`Move ${thing.name} up`"
                  @click="move(index, index - 1)"
                >
                  <template #icon><ArrowUpOutline /></template>
                </Button>
                <Button
                  icon-only
                  size="small"
                  variant="quiet"
                  :disabled="index === items.length - 1"
                  :aria-label="`Move ${thing.name} down`"
                  @click="move(index, index + 1)"
                >
                  <template #icon><ArrowDownOutline /></template>
                </Button>
              </template>
              <ActionMenu
                :options="itemMenu(index)"
                :aria-label="`${thing.name}: list item actions`"
                variant="quiet"
                size="small"
                @select="itemAction($event, index)"
              />
            </template>
          </ThingsTable>
        </Card>

        <Card v-else-if="view === 'rows'">
          <CardRows>
            <div
              v-for="(item, index) in items"
              :key="item.thing.id"
              class="l-item"
              :class="{
                'l-item--over': over === index && dragging !== index,
                'l-item--dragging': dragging === index,
              }"
              @dragover.prevent="dragOver(index)"
              @drop.prevent="drop(index)"
            >
              <ThingRow
                :thing="item.thing"
                meta="path"
                :figure="figure(item.thing)"
                :note="item.note ?? ''"
              >
                <template v-if="canEdit" #actions>
                  <span class="l-actions">
                    <template v-if="manual">
                      <span
                        class="l-handle"
                        draggable="true"
                        role="img"
                        :aria-label="`Drag ${item.thing.name} to move it`"
                        :title="'Drag to move'"
                        @dragstart="dragStart($event, index)"
                        @dragend="dragEnd"
                        ><Icon :size="18"><ReorderTwoOutline /></Icon></span
                      >
                      <Button
                        icon-only
                        size="small"
                        variant="quiet"
                        :disabled="index === 0"
                        :aria-label="`Move ${item.thing.name} up`"
                        @click="move(index, index - 1)"
                      >
                        <template #icon><ArrowUpOutline /></template>
                      </Button>
                      <Button
                        icon-only
                        size="small"
                        variant="quiet"
                        :disabled="index === items.length - 1"
                        :aria-label="`Move ${item.thing.name} down`"
                        @click="move(index, index + 1)"
                      >
                        <template #icon><ArrowDownOutline /></template>
                      </Button>
                    </template>
                    <ActionMenu
                      :options="itemMenu(index)"
                      :aria-label="`${item.thing.name}: list item actions`"
                      variant="quiet"
                      size="small"
                      @select="itemAction($event, index)"
                    />
                  </span>
                </template>
              </ThingRow>
            </div>
          </CardRows>
        </Card>

        <Card v-else>
          <CardContent>
            <div class="t-tiles">
              <div
                v-for="(item, index) in items"
                :key="item.thing.id"
                class="l-tile"
                :class="{
                  'l-item--over': over === index && dragging !== index,
                  'l-item--dragging': dragging === index,
                }"
                :draggable="canEdit && manual ? 'true' : undefined"
                @dragstart="dragStart($event, index)"
                @dragend="dragEnd"
                @dragover.prevent="dragOver(index)"
                @drop.prevent="drop(index)"
              >
                <ThingTile :thing="item.thing" meta="path" :figure="figure(item.thing)" />
                <div v-if="item.note || canEdit" class="l-tile__foot">
                  <span class="l-tile__note">{{ item.note }}</span>
                  <ActionMenu
                    v-if="canEdit"
                    :options="itemMenu(index)"
                    :aria-label="`${item.thing.name}: list item actions`"
                    variant="quiet"
                    size="small"
                    @select="itemAction($event, index)"
                  />
                </div>
              </div>
            </div>
          </CardContent>
        </Card>
      </div>

      <AddThingsModal
        v-if="canEdit"
        v-model:show="addingThings"
        :list-id="list.id"
        :in-list="inList"
        @added="added"
      />
      <ListNameModal
        v-model:show="renaming"
        title="Rename list"
        action="Rename"
        :initial="list.name"
        :save="rename"
      />
      <Modal
        v-model:show="noteShown"
        :title="noteFor ? `Note on ${noteFor.thing.name}` : 'Note'"
        size="compact"
        :busy="noteBusy"
        :dirty="noteText.trim() !== (noteFor?.note ?? '')"
      >
        <form @submit.prevent="saveNote">
          <FormStack>
            <Field
              label="Note"
              hint="In this list only: “the 50mm one”, “for Dad”. Empty: no note."
              :error="noteFailure"
            >
              <TextInput v-model="noteText" :maxlength="200" aria-label="Note" autocomplete="off" />
            </Field>
          </FormStack>
        </form>
        <template #footer="{ requestClose }">
          <ModalFooter>
            <Button :disabled="noteBusy" @click="requestClose">Cancel</Button>
            <Button variant="primary" :loading="noteBusy" @click="saveNote">Save</Button>
          </ModalFooter>
        </template>
      </Modal>
    </template>
  </PageShell>
</template>

<style scoped>
.l-toolbar {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  justify-content: space-between;
  gap: 8px 16px;
}
.l-item {
  border-top: 2px solid transparent;
}
.l-item--over {
  border-top-color: var(--color-brand);
}
.l-item--dragging {
  opacity: 0.5;
}
.l-actions {
  display: inline-flex;
  align-items: center;
  gap: 2px;
}
.l-handle {
  display: inline-grid;
  place-items: center;
  width: 28px;
  height: 28px;
  color: var(--color-text-muted);
  cursor: grab;
}
/* A finger does not drag: ↑ and ↓ move a Thing there. */
@media (pointer: coarse) {
  .l-handle {
    display: none;
  }
}
.l-tile {
  display: flex;
  flex-direction: column;
  gap: 4px;
  min-width: 0;
  border-top: 2px solid transparent;
}
.l-tile__foot {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 4px;
  min-height: 28px;
}
.l-tile__note {
  min-width: 0;
  overflow: hidden;
  color: var(--color-text-muted);
  font-size: 13px;
  font-style: italic;
  text-overflow: ellipsis;
  white-space: nowrap;
}
</style>
