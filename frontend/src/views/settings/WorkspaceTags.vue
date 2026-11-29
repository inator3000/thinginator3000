<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import {
  Button,
  InlineNotice,
  Loading,
  SettingsGroup,
  SettingsHeadParts,
  SettingsRow,
  requestFailureMessage,
} from '@inator/ui-kit/v2'
import { api } from '../../api/client'
import type { Tag } from '../../api/contracts'
import TagChip from '../../components/TagChip.vue'
import TagEditDialog from '../../components/TagEditDialog.vue'
import { rememberTags } from '../../lib/tagLooks'
import { tagPathText, tagTree } from '../../lib/tagTree'

// Settings → Workspace → Tags: the workspace's tags as a tree, each under the
// tag it sits under, with its chip as it shows on a Thing. Owners and editors
// put a tag under another and give it an icon and a colour; a viewer only
// sees them. A tag is here once a Thing has it (or a tag under it).
const props = defineProps<{ id: string; canEdit: boolean }>()

const tags = ref<Tag[] | null>(null)
const loadError = ref('')
const editing = ref<Tag | null>(null)
const editOpen = ref(false)

const nodes = computed(() => tagTree(tags.value ?? []))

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
  <SettingsHeadParts title="Tags">
    <template #description>
      Put a tag under another to group them: filtering by a tag also finds the things with the tags
      under it.
    </template>
  </SettingsHeadParts>
  <InlineNotice v-if="loadError && !tags" tone="error">
    {{ loadError }}
    <template #actions>
      <Button size="small" @click="load">Try again</Button>
    </template>
  </InlineNotice>
  <Loading v-else-if="!tags" label="Loading the tags" />
  <SettingsGroup v-else-if="!nodes.length" title="Tags" :count="0">
    <template #empty>No tags yet. A tag shows here once a thing has it.</template>
  </SettingsGroup>
  <SettingsGroup v-else title="Tags" :count="nodes.length">
    <SettingsRow
      v-for="node in nodes"
      :key="node.tag.id"
      :label="tagPathText(node.path)"
      class="t-tag-row"
      :style="{ '--t-tag-depth': node.depth }"
    >
      <template #label>
        <span class="t-tag-row__name">
          <TagChip
            :name="node.tag.name"
            :look="{ icon: node.tag.icon ?? null, color: node.tag.color ?? null }"
          />
        </span>
      </template>
      <template #meta>{{ thingsText(node.tag.things_count) }}</template>
      <Button
        v-if="canEdit"
        size="small"
        variant="quiet"
        :aria-label="`Edit ${node.tag.name}`"
        @click="edit(node.tag)"
      >
        Edit
      </Button>
    </SettingsRow>
  </SettingsGroup>
  <TagEditDialog
    v-model:show="editOpen"
    :tag="editing"
    :tags="tags ?? []"
    :workspace="id"
    @saved="load"
  />
</template>

<style scoped>
/* Each level one step in: the tree reads from the chips' left edges. */
.t-tag-row__name {
  display: inline-flex;
  padding-inline-start: calc(var(--t-tag-depth, 0) * 20px);
}
</style>
