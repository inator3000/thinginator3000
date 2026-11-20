<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Card,
  CardRows,
  EmptyState,
  Icon,
  icons,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  PageShell,
  Row,
  SectionHeader,
  ToneChip,
  requestFailureMessage,
  useConfirmAction,
  useToast,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { ThingList } from '../../api/contracts'
import ListNameModal from '../../components/ListNameModal.vue'
import ShareListModal from '../../components/ShareListModal.vue'
import SubtitleLine from '../../components/SubtitleLine.vue'
import { byName, listPath, listSummary } from '../../lib/lists'
import { useSettingsStore } from '../../stores/settings'
import '../../styles/things.css'

// The workspace's lists: the ones picked by hand (static), then the saved
// searches (dynamic). A row opens its list: a static one on its own page, a
// dynamic one as the Things page with its search. A new list here is a
// static one; a search is saved as a list from the Things page, where it is
// set up. Owners and editors rename and delete from a row's ⋮.
const router = useRouter()
const toast = useToast()
const confirmAction = useConfirmAction()
const canEdit = useSettingsStore().canEdit()

const lists = ref<ThingList[]>([])
const loading = ref(true)
const failure = ref('')
const picked = computed(() => lists.value.filter((one) => one.kind === 'static'))
const searches = computed(() => lists.value.filter((one) => one.kind === 'dynamic'))

async function load() {
  loading.value = true
  failure.value = ''
  try {
    lists.value = (await api.lists()).items
  } catch (error) {
    failure.value = requestFailureMessage(error, 'The lists could not be loaded')
  } finally {
    loading.value = false
  }
}
onMounted(load)

const creating = ref(false)
async function create(name: string) {
  const made = await api.createList({ kind: 'static', name })
  await router.push(listPath(made))
}

const renaming = ref<ThingList | null>(null)
const renameShown = computed({
  get: () => renaming.value !== null,
  set: (open) => {
    if (!open) renaming.value = null
  },
})
async function rename(name: string) {
  const target = renaming.value
  if (!target) return
  const saved = await api.updateList(target.id, { name })
  lists.value = byName(lists.value.map((one) => (one.id === saved.id ? saved : one)))
}

// The public link of one list: its dialog, and the badge it leaves on the row.
const sharing = ref<ThingList | null>(null)
const shareShown = computed({
  get: () => sharing.value !== null,
  set: (open) => {
    if (!open) sharing.value = null
  },
})
function shared(id: string, on: boolean) {
  lists.value = lists.value.map((one) => (one.id === id ? { ...one, shared: on } : one))
}

const menu: ActionMenuOption[] = [
  { label: 'Rename', key: 'rename' },
  { label: 'Share link…', key: 'share' },
  { type: 'divider', key: 'before-delete' },
  { label: 'Delete', key: 'delete', tone: 'danger' },
]
async function act(key: string | number, list: ThingList) {
  if (key === 'rename') renaming.value = list
  if (key === 'share') sharing.value = list
  if (key !== 'delete') return
  const yes = await confirmAction({
    title: `Delete “${list.name}”?`,
    content:
      list.kind === 'static'
        ? 'The list and its notes go for everyone in this workspace. The things stay as they are.'
        : 'The saved search goes for everyone in this workspace. The things stay as they are.',
    confirmLabel: 'Delete',
    tone: 'danger',
  })
  if (!yes) return
  try {
    await api.deleteList(list.id)
    lists.value = lists.value.filter((one) => one.id !== list.id)
    toast.success(`“${list.name}” deleted`)
  } catch (error) {
    toast.error(requestFailureMessage(error, 'The list could not be deleted'))
  }
}

const sections = computed(() => [
  { key: 'static', title: 'Picked by hand', lists: picked.value, icon: icons.lists },
  { key: 'dynamic', title: 'Saved searches', lists: searches.value, icon: icons.search },
])
</script>

<template>
  <PageShell>
    <PageHeader title="Lists">
      <template #description>
        <SubtitleLine
          :text="lists.length ? `${lists.length} ${lists.length === 1 ? 'list' : 'lists'}` : ''"
        />
      </template>
      <template v-if="canEdit" #actions>
        <PageAction label="New list" @click="creating = true">
          <template #icon><Icon name="add" /></template>
        </PageAction>
      </template>
    </PageHeader>

    <InlineNotice v-if="failure" tone="error">
      {{ failure }}
      <template #actions>
        <Button size="small" @click="load()">Try again</Button>
      </template>
    </InlineNotice>
    <Loading v-if="loading && !lists.length" label="Loading lists…" />
    <div v-else-if="!failure" class="t-stack">
      <section v-for="section in sections" :key="section.key" class="t-stack l-section">
        <SectionHeader :title="section.title" size="sm" />
        <Card v-if="section.lists.length">
          <CardRows>
            <Row
              v-for="list in section.lists"
              :key="list.id"
              @activate="router.push(listPath(list))"
            >
              <template #leading>
                <span class="l-icon" aria-hidden="true"
                  ><Icon :size="18"><component :is="section.icon" /></Icon></span
                >
              </template>
              <span class="t-line t-strong">{{ list.name }}</span>
              <span class="t-meta"><span class="t-line">{{ listSummary(list) }}</span></span>
              <template #trailing>
                <ToneChip v-if="list.shared" tone="info" compact>Shared</ToneChip>
                <Icon name="forward" :size="16" class="t-dim" />
              </template>
              <template v-if="canEdit" #actions>
                <ActionMenu
                  :options="menu"
                  :aria-label="`${list.name}: list actions`"
                  variant="quiet"
                  size="small"
                  @select="act($event, list)"
                />
              </template>
            </Row>
          </CardRows>
        </Card>
        <Card v-else-if="section.key === 'static'">
          <EmptyState
            title="No lists picked by hand yet"
            description="A wishlist, what to pack, what to sell: things put in by hand, in your order, each with a note."
            compact
          >
            <template v-if="canEdit" #actions>
              <Button variant="primary" @click="creating = true">New list</Button>
            </template>
          </EmptyState>
        </Card>
        <Card v-else>
          <EmptyState
            title="No saved searches yet"
            description="On Things, set up a search, filters and a view, then Save as list: it finds its things anew each time."
            compact
          >
            <template #actions>
              <Button @click="router.push('/things')">Go to Things</Button>
            </template>
          </EmptyState>
        </Card>
      </section>
    </div>

    <ListNameModal
      v-model:show="creating"
      title="New list"
      action="Create"
      hint="Picked by hand: put things in from here or from a thing's page."
      :save="create"
    />
    <ListNameModal
      v-model:show="renameShown"
      title="Rename list"
      action="Rename"
      :initial="renaming?.name ?? ''"
      :save="rename"
    />
    <ShareListModal
      v-if="canEdit && sharing"
      v-model:show="shareShown"
      :list="sharing"
      @shared="shared(sharing.id, $event)"
    />
  </PageShell>
</template>

<style scoped>
.l-section {
  gap: 8px;
}
.l-icon {
  display: inline-grid;
  place-items: center;
  width: 36px;
  height: 36px;
  border-radius: 10px;
  background: var(--color-surface-2);
  color: var(--color-text-muted);
}
</style>
