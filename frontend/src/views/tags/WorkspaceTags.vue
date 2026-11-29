<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  Card,
  CardRows,
  EmptyState,
  InlineNotice,
  Loading,
  PageHeader,
  Row,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { Tag } from '../../api/contracts'
import TagChip from '../../components/TagChip.vue'
import TagEditDialog from '../../components/TagEditDialog.vue'
import { rememberTags } from '../../lib/tagLooks'
import { tagTree } from '../../lib/tagTree'

// The Tags page (/tags, in the main menu; Settings had it as a tab): the
// workspace's tags as a tree, each under the tag it sits under, with its chip
// as it shows on a Thing. Owners and editors put a tag under another and give
// it an icon and a color; a viewer only sees them. A tag is here once a Thing
// has it (or a tag under it).
const props = defineProps<{ id: string; canEdit: boolean }>()

const tags = ref<Tag[] | null>(null)
const loadError = ref('')
const editing = ref<Tag | null>(null)
const editOpen = ref(false)

const nodes = computed(() => tagTree(tags.value ?? []))
const countText = computed(() => {
  const count = tags.value?.length ?? 0
  return count ? `${count} ${count === 1 ? 'tag' : 'tags'}` : ''
})

// Read from the workspace this page is of, never the active one. An answer
// that arrives once the page is of another workspace is dropped; one that
// arrives after a switch has replaced the page (Settings remounts it) only
// reaches the chips if its workspace is still the active one (rememberTags).

async function load() {
  const id = props.id
  loadError.value = ''
  try {
    const loaded = await api.tags({ workspace: false, headers: { 'X-Workspace-ID': id } })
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

function edit(tag: Tag) {
  editing.value = tag
  editOpen.value = true
}

// The Things of the tag itself; a tag only others sit under has none of its own.
function thingsText(count: number): string {
  if (count === 0) return 'No things of its own'
  return count === 1 ? '1 thing' : `${count} things`
}
</script>

<template>
  <PageHeader title="Tags" :description="countText" reserve-description />
  <InlineNotice v-if="loadError && !tags" tone="error">
    {{ loadError }}
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!tags" label="Loading the tags" />
  <Card v-else-if="!nodes.length">
    <EmptyState title="No tags yet" description="A tag shows here once a thing has it." compact />
  </Card>
  <div v-else class="t-stack">
    <p class="t-meta">
      Put a tag under another to group them: filtering by a tag also finds the things with the tags
      under it.
    </p>
    <Card>
      <!-- Each level one step in (the row's indent): the tree reads from the chips' left edges. -->
      <CardRows>
        <Row
          v-for="node in nodes"
          :key="node.tag.id"
          class="t-tag-row"
          :interactive="false"
          :indent="node.depth"
        >
          <span class="t-tag-row__name">
            <TagChip
              :name="node.tag.name"
              :look="{ icon: node.tag.icon ?? null, color: node.tag.color ?? null }"
            />
          </span>
          <span class="t-meta">{{ thingsText(node.tag.things_count) }}</span>
          <template v-if="canEdit" #trailing>
            <Button
              size="small"
              variant="quiet"
              :aria-label="`Edit ${node.tag.name}`"
              @click="edit(node.tag)"
            >
              Edit
            </Button>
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
.t-tag-row__name {
  display: inline-flex;
}
</style>
