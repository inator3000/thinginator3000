<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  ActionMenu,
  type ActionMenuOption,
  Button,
  Card,
  CardContent,
  CardRows,
  EmptyState,
  Icon,
  InlineNotice,
  Loading,
  PageAction,
  PageHeader,
  Row,
  SearchInput,
  useConfirmAction,
  useToast,
} from '@inator3000/ui-kit/v2'
import { apiErrorCode, requestFailureMessage } from '@inator3000/ui-kit/api'
import { api } from '../../api/client'
import type { Tag } from '../../api/contracts'
import TagChip from '../../components/TagChip.vue'
import TagEditDialog from '../../components/TagEditDialog.vue'
import { matchesWords, searchWords } from '../../lib/classes'
import { rememberTags } from '../../lib/tagLooks'
import { tagTree, tagTreeMatching } from '../../lib/tagTree'
// The page's shared pieces (the list's stack): its own, not left to the page
// that happened to load them first.
import '../../styles/things.css'

// The Tags page (/tags, in the main menu; Settings had it as a tab), laid out
// as Classes is: New tag in the header, a search above the list, a row per
// tag. The workspace's tags as a tree, each under the tag it sits under, with
// its chip as it shows on a Thing; a search keeps the tags above a match, so
// it shows where it sits. A row (its chip and its count) opens Things
// filtered by the tag, as a Thing's tag chip does; owners and editors edit a
// tag from its ⋯ → Edit (put it under another, give it an icon and a color)
// and delete it (⋯ → Delete: off every thing that has it, the tags under it
// up a level); a viewer only sees them.
const props = defineProps<{ id: string; canEdit: boolean }>()

const tags = ref<Tag[] | null>(null)
const loadError = ref('')
const editing = ref<Tag | null>(null)
const editOpen = ref(false)
const query = ref('')
const toast = useToast()
const confirmAction = useConfirmAction()

const words = computed(() => searchWords(query.value))
const searching = computed(() => words.value.length > 0)
const nodes = computed(() => tagTree(tags.value ?? []))
const shown = computed(() =>
  tagTreeMatching(nodes.value, (tag) => matchesWords(words.value, [tag.name])),
)
const countText = computed(() => {
  const count = tags.value?.length ?? 0
  return count ? `${count} ${count === 1 ? 'tag' : 'tags'}` : ''
})

// Read from the workspace this page is of, never the active one. An answer
// that arrives once the page is of another workspace is dropped; one that
// arrives after a switch has replaced the page (Settings remounts it) only
// reaches the chips if its workspace is still the active one (rememberTags).
const pinned = () => ({ workspace: false, headers: { 'X-Workspace-ID': props.id } })

async function load() {
  const id = props.id
  loadError.value = ''
  try {
    const loaded = await api.tags(pinned())
    if (props.id !== id) return
    tags.value = loaded
    rememberTags(id, loaded)
  } catch (error) {
    if (props.id !== id) return
    loadError.value = requestFailureMessage(error, 'The tags could not be loaded')
  }
}
watch(
  () => props.id,
  () => {
    tags.value = null
    void load()
  },
  { immediate: true },
)

function edit(tag: Tag | null) {
  editing.value = tag
  editOpen.value = true
}

const menu: ActionMenuOption[] = [
  { key: 'edit', label: 'Edit' },
  { key: 'delete', label: 'Delete', tone: 'danger' },
]

function onMenu(tag: Tag, key: string | number) {
  if (key === 'edit') edit(tag)
  else if (key === 'delete') void remove(tag)
}

const thingsWord = (count: number) => (count === 1 ? '1 thing' : `${count} things`)

/** What Delete does to the tag, said before it does it. */
function deleteQuestion(tag: Tag): { title: string; content: string; confirmLabel: string } {
  const used = tag.things_count
  const under = (tags.value ?? []).filter((one) => one.parent_id === tag.id).length
  const parent = (tags.value ?? []).find((one) => one.id === tag.parent_id)
  const sentences: string[] = []
  sentences.push(
    used
      ? `“${tag.name}” is taken off the ${thingsWord(used)} that have it; the things stay.`
      : `No thing has “${tag.name}”.`,
  )
  if (under)
    sentences.push(
      `The ${under === 1 ? 'tag' : `${under} tags`} under it move${under === 1 ? 's' : ''} up ${parent ? `under “${parent.name}”` : 'to the top'}.`,
    )
  return {
    title: used ? `Remove from ${thingsWord(used)} and delete?` : `Delete “${tag.name}”?`,
    content: sentences.join(' '),
    confirmLabel: used ? 'Remove and delete' : 'Delete',
  }
}

// The count the question names goes with the Delete: when another number of
// things has the tag by then, nothing is deleted, and the question is asked
// again with the number now.
async function remove(tag: Tag) {
  const yes = await confirmAction({ ...deleteQuestion(tag), tone: 'danger' })
  if (!yes) return
  try {
    const done = await api.deleteTag(tag.id, tag.things_count, pinned())
    toast.success(
      done.things_count
        ? `“${tag.name}” deleted and taken off ${thingsWord(done.things_count)}`
        : `“${tag.name}” deleted`,
    )
  } catch (error) {
    if (apiErrorCode(error) === 'tag.things_changed') {
      await load()
      const now = tags.value?.find((one) => one.id === tag.id)
      if (now) return remove(now)
      return
    }
    toast.error(requestFailureMessage(error, 'The tag could not be deleted'))
  }
  await load()
}

// The Things of the tag itself; a tag only others sit under has none of its own.
function thingsText(count: number): string {
  if (count === 0) return 'No things of its own'
  return thingsWord(count)
}

/** The row's name as a link: what it opens (the tags under it too), and the tag's own count. */
function linkLabel(tag: Tag): string {
  const own = tag.things_count ? `, ${thingsWord(tag.things_count)} of its own` : ''
  return `Things tagged ${tag.name}${own}`
}

/** Things filtered by the tag, as a Thing's tag chip opens them (the tags under it too). */
const thingsOf = (tag: Tag) => ({ path: '/things', query: { tag: tag.name } })
</script>

<template>
  <PageHeader title="Tags" :description="countText" reserve-description>
    <template v-if="canEdit" #actions>
      <PageAction label="New tag" @click="edit(null)">
        <template #icon><Icon name="add" /></template>
      </PageAction>
    </template>
  </PageHeader>
  <InlineNotice v-if="loadError && !tags" tone="error">
    {{ loadError }}
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!tags" label="Loading the tags" />
  <Card v-else-if="!nodes.length">
    <EmptyState
      title="No tags yet"
      :description="
        canEdit
          ? 'Make one with New tag, or give a thing a tag.'
          : 'A tag shows here once someone makes one or gives a thing a tag.'
      "
      compact
    >
      <template v-if="canEdit" #actions>
        <Button variant="primary" @click="edit(null)">New tag</Button>
      </template>
    </EmptyState>
  </Card>
  <div v-else class="t-stack">
    <Card>
      <CardContent padding="compact">
        <SearchInput
          v-model="query"
          clearable
          placeholder="Search tags…"
          aria-label="Search tags"
        />
      </CardContent>
    </Card>
    <Card v-if="searching && !shown.length">
      <EmptyState
        title="No tag matches"
        :description="`No tag has “${query.trim()}” in its name.`"
        compact
      />
    </Card>
    <Card v-else>
      <!-- Each level one step in (the row's indent): the tree reads from the chips' left edges. -->
      <CardRows>
        <Row
          v-for="node in shown"
          :key="node.tag.id"
          class="t-tag-row"
          :class="{ 't-tag-row--context': !node.match }"
          interactive
          :to="thingsOf(node.tag)"
          :aria-label="linkLabel(node.tag)"
          :indent="node.depth"
        >
          <span class="t-tag-row__line">
            <span class="t-tag-row__name">
              <TagChip
                :name="node.tag.name"
                :look="{ icon: node.tag.icon ?? null, color: node.tag.color ?? null }"
              />
            </span>
            <span class="t-tag-row__count">{{ thingsText(node.tag.things_count) }}</span>
          </span>
          <template v-if="canEdit" #actions>
            <ActionMenu
              variant="quiet"
              :options="menu"
              :aria-label="`${node.tag.name} actions`"
              @select="(key: string | number) => onMenu(node.tag, key)"
            />
          </template>
        </Row>
      </CardRows>
    </Card>
  </div>
  <TagEditDialog
    v-model:show="editOpen"
    :tag="editing"
    :tags="tags ?? []"
    :workspace="id"
    @saved="load"
  />
</template>

<style scoped>
/* The chip and its count on one line, whichever page loaded first. */
.t-tag-row__line {
  display: flex;
  align-items: center;
  gap: 10px;
  min-width: 0;
}
.t-tag-row__name {
  display: inline-flex;
  min-width: 0;
}
.t-tag-row__count {
  flex: none;
  font-size: 12.5px;
  color: var(--color-text-muted);
  white-space: nowrap;
}
/* Shown for a match under it, not a match itself: quiet, as the tree's context rows. */
.t-tag-row--context .t-tag-row__name {
  opacity: 0.6;
}
</style>
