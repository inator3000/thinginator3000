<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import {
  ActionMenu,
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
} from '@inator/ui-kit/v2'
import { api } from '../api/client'
import type { ThingList } from '../api/contracts'
import ShareListModal from './ShareListModal.vue'
import { byName, listInput, showsList, stateOf, type ThingsState } from '../lib/lists'

// The workspace's dynamic lists (saved searches) above the Things toolbar,
// as chips: All things, then each list by name. A chip is lit while the
// page shows exactly what its list saved (so a link to that state lights it
// too); a press applies it, and so does `?list=<id>` (a list opened from the
// Lists page). Owners and editors save the page as a new list ("Save as
// list", while no list matches), save it into the list last picked
// ("Update"), and rename or delete the lit one from its ⋮. A viewer uses
// them; the row stays even with none saved (All things alone), so the
// toolbar under it does not move as the lists load. Static lists, picked by
// hand, open on their own page and are not chips here.
const props = defineProps<{ state: ThingsState; canEdit: boolean; plain: boolean }>()
// `settled`: the lists have come (or could not), and the list `?list=` asks
// for, if there is one, is applied.
const emit = defineEmits<{ apply: [state: ThingsState]; reset: []; settled: [] }>()

const toast = useToast()
const confirmAction = useConfirmAction()
const route = useRoute()
const views = ref<ThingList[]>([])
const lit = computed(() => views.value.find((view) => showsList(props.state, view)) ?? null)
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

const menu: ActionMenuOption[] = [
  { label: 'Rename', key: 'rename' },
  { label: 'Share link…', key: 'share' },
  { type: 'divider', key: 'before-delete' },
  { label: 'Delete', key: 'delete', tone: 'danger' },
]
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
  if (key === 'rename') openName('rename', view)
  if (key === 'share') sharing.value = view
  if (key !== 'delete') return
  const yes = await confirmAction({
    title: `Delete “${view.name}”?`,
    content: 'The list goes for everyone in this workspace. The Things stay as they are.',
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
</script>

<template>
  <nav class="t-views" aria-label="Lists">
    <Button
      class="t-views__chip"
      size="small"
      :variant="plain && !lit ? 'soft' : 'quiet'"
      :aria-pressed="plain && !lit"
      @click="reset"
    >
      All things
    </Button>
    <span v-for="view in views" :key="view.id" class="t-views__item">
      <Button
        class="t-views__chip"
        size="small"
        :variant="lit?.id === view.id ? 'soft' : 'quiet'"
        :aria-pressed="lit?.id === view.id"
        @click="choose(view)"
      >
        {{ view.name }}
      </Button>
      <ActionMenu
        v-if="canEdit && lit?.id === view.id"
        :options="menu"
        :aria-label="`${view.name}: list actions`"
        variant="quiet"
        size="small"
        @select="act($event, view)"
      />
    </span>
    <template v-if="canEdit && !lit">
      <Button v-if="changed" size="small" variant="quiet" @click="update(changed)">
        Update “{{ changed.name }}”
      </Button>
      <Button size="small" variant="quiet" @click="openName('save')">
        <template #icon><Icon name="add" /></template>
        Save as list
      </Button>
    </template>
  </nav>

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
              ? 'The search, filters, view, columns and sort, for everyone in this workspace: its Things are found anew each time.'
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
        <Button variant="primary" :disabled="!name.trim()" :loading="busy" @click="submitName">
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
.t-views {
  display: flex;
  align-items: center;
  gap: 6px;
  min-height: 32px;
  overflow-x: auto;
  scrollbar-width: none;
}
.t-views__item {
  display: inline-flex;
  align-items: center;
  flex: none;
}
.t-views__chip {
  flex: none;
}
</style>
