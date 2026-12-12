<script setup lang="ts">
import { computed, onMounted, ref, useTemplateRef, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuItem,
  type ActionMenuOption,
  Button,
  Field,
  FormStack,
  Icon,
  Modal,
  ModalFooter,
  TextInput,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { ThingList } from '../api/contracts'
import ShareListModal from './ShareListModal.vue'
import { byName, listInput, showsList, stateOf, type ThingsState } from '../lib/lists'
import { useNamedTitle } from '../lib/pageTitle'
import { useSaveShortcut } from '../lib/saveShortcut'

// The workspace's dynamic lists (saved searches), switched between at the
// head of the Things page's results: its button (a ghost, no frame at rest:
// part of the head's line, not a row's action) names the list the page
// shows, All things while the search box is empty (the default search may
// apply), Custom search for any other search; its menu offers All things,
// then each list by name, the one shown checked. A list is shown while the
// page shows exactly what it saved (so a link to that state checks it too);
// choosing it applies it, and so does `?list=<id>` (a list opened from the
// Lists page). Under a line, owners and editors save the page as a new list
// ("Save as list…", while no list matches), save it into the list last
// picked ("Update"), and rename, share or delete the one shown. A viewer
// switches; with none saved the menu holds All things alone. Static lists,
// picked by hand, open on their own page and are not here. Last, for owners
// and editors, Export CSV: what the page finds, for a spreadsheet (`export`),
// while it finds something (`exportable`). A list opened here (`open`, chosen
// or `?list=`) and changed is a Custom search, even with an empty search box,
// until All things leaves it.
const props = withDefaults(
  defineProps<{
    state: ThingsState
    canEdit: boolean
    plain: boolean
    open?: boolean
    exportable?: boolean
  }>(),
  { open: false, exportable: false },
)
// `settled`: the lists have come (or could not), and the list `?list=` asks
// for, if there is one, is applied.
const emit = defineEmits<{
  apply: [state: ThingsState]
  reset: []
  settled: []
  export: []
  rule: []
}>()

const toast = useToast()
const confirmAction = useConfirmAction()
const route = useRoute()
const views = ref<ThingList[]>([])
const lit = computed(() => views.value.find((view) => showsList(props.state, view)) ?? null)
// The page's own: a plain page no list is open on.
const own = computed(() => props.plain && !props.open)
const title = computed(() => lit.value?.name ?? (own.value ? 'All things' : 'Custom search'))
// The tab names the list shown, as a list's own page does; until the lists
// have come, and with none shown, it says the page's own Things.
useNamedTitle(() => lit.value?.name)
// The list picked last; once the page differs from it, "Update" saves the page into it.
const picked = ref<string | null>(null)
const changed = computed(() => {
  const view = views.value.find((one) => one.id === picked.value)
  return view && !lit.value ? view : null
})
watch(lit, (now) => {
  if (now) picked.value = now.id
})
// All things un-picks the list: the plain page is no edit of it, and
// "Update" would overwrite it with the unfiltered list.
function reset() {
  picked.value = null
  emit('reset')
}

async function load() {
  try {
    views.value = (await api.lists()).items.filter((one) => one.kind === 'dynamic')
  } catch {
    // No lists to offer; the page works without them.
    emit('settled')
    return
  }
  const asked = views.value.find((one) => one.id === route.query.list)
  if (asked) choose(asked)
  emit('settled')
}
onMounted(load)

function choose(view: ThingList) {
  picked.value = view.id
  emit('apply', stateOf(view))
}

// The menu's own keys: a list's is its id, which none of these is. No row
// has an icon: one would set every label in by an icon's width, and the menu
// with a list's actions would start at another edge.
const ALL = ':all'
const SAVE = ':save'
const UPDATE = ':update'
const RENAME = ':rename'
const SHARE = ':share'
const DELETE = ':delete'
const RULE = ':maintenance-rule'
const EXPORT = ':export-csv'
const menu = computed<ActionMenuOption[]>(() => {
  const shown = lit.value
  const lists: ActionMenuOption[] = [
    { key: ALL, label: 'All things', checked: own.value && !shown },
    ...views.value.map((view) => ({
      key: view.id,
      label: view.name,
      checked: shown?.id === view.id,
    })),
  ]
  if (!props.canEdit) return lists
  const exportRow: ActionMenuOption[] = props.exportable
    ? [{ key: EXPORT, label: 'Export CSV' }]
    : []
  // A maintenance rule of the search the page shows: what it finds shows up
  // under Maintenance → Rules.
  if (props.state.q.trim()) exportRow.push({ key: RULE, label: 'Create maintenance rule…' })
  const actions: ActionMenuOption[] = shown
    ? [
        { key: RENAME, label: 'Rename…' },
        { key: SHARE, label: 'Share link…' },
        ...exportRow,
        { type: 'divider', key: 'before-delete' },
        { key: DELETE, label: 'Delete', tone: 'danger' },
      ]
    : [
        ...(changed.value
          ? [{ key: UPDATE, label: `Update “${changed.value.name}”` } satisfies ActionMenuItem]
          : []),
        { key: SAVE, label: 'Save as list…' },
        ...exportRow,
      ]
  return [...lists, { type: 'divider', key: 'actions' }, ...actions]
})
function select(key: string | number) {
  const shown = lit.value
  // All things checked already (the default search may apply): the page stays as it is.
  if (key === ALL && own.value && !shown) picked.value = null
  else if (key === ALL) reset()
  else if (key === SAVE) openName('save')
  else if (key === EXPORT && props.exportable) emit('export')
  else if (key === RULE) emit('rule')
  else if (key === UPDATE && changed.value) void update(changed.value)
  else if (shown && (key === RENAME || key === SHARE || key === DELETE)) void act(key, shown)
  else {
    const view = views.value.find((one) => one.id === key)
    if (view) choose(view)
  }
}
// The public link of the list in use (its dialog).
const sharing = ref<ThingList | null>(null)
const shareShown = computed({
  get: () => sharing.value !== null,
  set: (open) => {
    if (!open) sharing.value = null
  },
})
function shared(id: string, on: boolean) {
  views.value = views.value.map((one) => (one.id === id ? { ...one, shared: on } : one))
}
async function act(key: string | number, view: ThingList) {
  if (key === RENAME) openName('rename', view)
  if (key === SHARE) sharing.value = view
  if (key !== DELETE) return
  const yes = await confirmAction({
    title: `Delete “${view.name}”?`,
    content: 'The list goes for everyone in this workspace. The things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteList(view.id)
    views.value = views.value.filter((one) => one.id !== view.id)
    toast.success(`“${view.name}” deleted`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be deleted'))
  }
}

async function update(view: ThingList) {
  try {
    const { name: _name, kind: _kind, ...state } = listInput(view.name, props.state)
    const saved = await api.updateList(view.id, state)
    views.value = views.value.map((one) => (one.id === saved.id ? saved : one))
    toast.success(`“${saved.name}” updated`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be saved'))
  }
}

// The name dialog: a new list of the page, or another name for one.
const naming = ref(false)
const mode = ref<'save' | 'rename'>('save')
const renaming = ref<ThingList | null>(null)
const name = ref('')
const busy = ref(false)
const failure = ref('')
function openName(next: 'save' | 'rename', view: ThingList | null = null) {
  mode.value = next
  renaming.value = view
  name.value = view?.name ?? ''
  failure.value = ''
  naming.value = true
}
async function submitName() {
  const wanted = name.value.trim()
  if (!wanted || busy.value) return
  busy.value = true
  failure.value = ''
  try {
    const target = renaming.value
    const saved =
      mode.value === 'rename' && target
        ? await api.updateList(target.id, { name: wanted })
        : await api.createList(listInput(wanted, props.state))
    const others = views.value.filter((one) => one.id !== saved.id)
    views.value = byName([...others, saved])
    picked.value = saved.id
    naming.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The list could not be saved')
  } finally {
    busy.value = false
  }
}
// Ctrl+S / ⌘S presses Save, as its tooltip says.
const saveButton = useTemplateRef('saveButton')
const saveKeys = useSaveShortcut(
  {
    active: () => naming.value,
    ready: () => !!name.value.trim() && name.value.trim() !== renaming.value?.name,
    save: () => submitName(),
    within: () => saveButton.value,
  },
  () => (mode.value === 'rename' ? 'Rename' : 'Save'),
)
</script>

<template>
  <ActionMenu
    class="t-lists"
    :options="menu"
    :label="title"
    aria-label="Lists"
    variant="ghost"
    size="small"
    align="start"
    @select="select"
  >
    <template #icon><Icon name="expand" :size="16" /></template>
  </ActionMenu>

  <Modal
    v-model:show="naming"
    :title="mode === 'rename' ? 'Rename list' : 'Save as list'"
    size="compact"
    :busy="busy"
    :dirty="!!name.trim() && name.trim() !== renaming?.name"
  >
    <form @submit.prevent="submitName">
      <FormStack>
        <Field
          label="Name"
          :hint="
            mode === 'save'
              ? 'The search, filters, view, columns and sort, for everyone in this workspace: its things are found anew each time.'
              : ''
          "
          :error="failure"
        >
          <TextInput v-model="name" :maxlength="80" aria-label="Name" autocomplete="off" />
        </Field>
      </FormStack>
    </form>
    <template #footer="{ requestClose }">
      <ModalFooter>
        <Button :disabled="busy" @click="requestClose">Cancel</Button>
        <Button
          ref="saveButton"
          v-bind="saveKeys"
          variant="primary"
          :disabled="!name.trim()"
          :loading="busy"
          @click="submitName"
        >
          {{ mode === 'rename' ? 'Rename' : 'Save' }}
        </Button>
      </ModalFooter>
    </template>
  </Modal>
  <ShareListModal
    v-if="canEdit && sharing"
    v-model:show="shareShown"
    :list="sharing"
    @shared="shared(sharing.id, $event)"
  />
</template>

<style scoped>
/* A switcher: the name, its chevron after it; a long name ends in an
   ellipsis past half its line or 24rem. */
.t-lists {
  flex: none;
  min-width: 0;
  max-width: min(24rem, 50%);
}
/* ui-kit#261: drop once ActionMenu has a trailing-chevron trigger. */
.t-lists :deep(.ik-action-menu__trigger) {
  flex-direction: row-reverse;
  max-width: 100%;
  font-weight: 600;
}
</style>
