<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { AddOutline } from '@vicons/ionicons5'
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
import type { SavedView } from '../api/contracts'
import { showsView, stateOf, type ThingsState, viewInput } from '../lib/savedViews'

// The workspace's saved views above the Things toolbar, as chips: All
// things, then each view by name. A chip is lit while the page shows
// exactly what its view saved (so a link to that state lights it too); a
// press applies it. Owners and editors save the page as a new view
// ("Save view", while no view matches), save it into the view last picked
// ("Update"), and rename or delete the lit one from its ⋮. A viewer uses
// them; the row stays even with none saved (All things alone), so the
// toolbar under it does not move as the views load.
const props = defineProps<{ state: ThingsState; canEdit: boolean; plain: boolean }>()
const emit = defineEmits<{ apply: [state: ThingsState]; reset: [] }>()

const toast = useToast()
const confirmAction = useConfirmAction()
const views = ref<SavedView[]>([])
const lit = computed(() => views.value.find((view) => showsView(props.state, view)) ?? null)
// The view picked last; once the page differs from it, "Update" saves the page into it.
const picked = ref<string | null>(null)
const changed = computed(() => {
  const view = views.value.find((one) => one.id === picked.value)
  return view && !lit.value ? view : null
})
watch(lit, (now) => {
  if (now) picked.value = now.id
})

async function load() {
  try {
    views.value = (await api.savedViews()).items
  } catch {
    // No views to offer; the page works without them.
  }
}
onMounted(load)

function choose(view: SavedView) {
  picked.value = view.id
  emit('apply', stateOf(view))
}

const menu: ActionMenuOption[] = [
  { label: 'Rename…', key: 'rename' },
  { label: 'Delete', key: 'delete', tone: 'danger' },
]
async function act(key: string | number, view: SavedView) {
  if (key === 'rename') openName('rename', view)
  if (key !== 'delete') return
  const yes = await confirmAction({
    title: `Delete “${view.name}”?`,
    content: 'The view goes for everyone in this workspace. The Things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteSavedView(view.id)
    views.value = views.value.filter((one) => one.id !== view.id)
    toast.success(`“${view.name}” deleted`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The view could not be deleted'))
  }
}

async function update(view: SavedView) {
  try {
    const { name: _name, ...state } = viewInput(view.name, props.state)
    const saved = await api.updateSavedView(view.id, state)
    views.value = views.value.map((one) => (one.id === saved.id ? saved : one))
    toast.success(`“${saved.name}” updated`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The view could not be saved'))
  }
}

// The name dialog: a new view of the page, or another name for one.
const naming = ref(false)
const mode = ref<'save' | 'rename'>('save')
const renaming = ref<SavedView | null>(null)
const name = ref('')
const busy = ref(false)
const failure = ref('')
function openName(next: 'save' | 'rename', view: SavedView | null = null) {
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
        ? await api.updateSavedView(target.id, { name: wanted })
        : await api.createSavedView(viewInput(wanted, props.state))
    const others = views.value.filter((one) => one.id !== saved.id)
    views.value = [...others, saved].sort((a, b) =>
      a.name.localeCompare(b.name, undefined, { sensitivity: 'base' }),
    )
    picked.value = saved.id
    naming.value = false
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The view could not be saved')
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <nav class="t-views" aria-label="Saved views">
    <button
      type="button"
      class="t-views__chip"
      :class="{ 't-views__chip--on': plain && !lit }"
      :aria-pressed="plain && !lit"
      @click="emit('reset')"
    >
      All things
    </button>
    <span v-for="view in views" :key="view.id" class="t-views__item">
      <button
        type="button"
        class="t-views__chip"
        :class="{ 't-views__chip--on': lit?.id === view.id }"
        :aria-pressed="lit?.id === view.id"
        @click="choose(view)"
      >
        {{ view.name }}
      </button>
      <ActionMenu
        v-if="canEdit && lit?.id === view.id"
        :options="menu"
        :aria-label="`${view.name}: view actions`"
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
        <template #icon
          ><Icon><AddOutline /></Icon></template
        >
        Save view
      </Button>
    </template>
  </nav>

  <Modal
    v-model:show="naming"
    :title="mode === 'rename' ? 'Rename view' : 'Save view'"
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
              ? 'The search, filters, view, columns and sort, for everyone in this workspace.'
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
  height: 28px;
  padding: 0 12px;
  border: 1px solid var(--color-border);
  border-radius: 999px;
  background: var(--color-surface-1);
  color: var(--color-text-muted);
  font-family: var(--ik-font-mono);
  font-size: 12px;
  font-weight: 600;
  white-space: nowrap;
  cursor: pointer;
}
.t-views__chip:hover {
  color: var(--color-text-strong);
}
.t-views__chip:focus-visible {
  outline: 2px solid var(--color-brand);
  outline-offset: 2px;
}
.t-views__chip--on {
  border-color: var(--color-brand);
  color: var(--color-brand);
}
</style>
