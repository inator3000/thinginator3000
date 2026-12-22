<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { Button, Loading } from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import type { WorkspaceItemKind } from '../api/contracts'
import { useAuthStore } from '../stores/auth'
import NothingHere from './NothingHere.vue'

// The page of a Thing, list or class the open workspace does not have. A link
// from someone else may be into another workspace of the reader's: then the
// page says which one and opens it there. In none of theirs, it is gone.
const props = defineProps<{ kind: WorkspaceItemKind; id: string }>()

const auth = useAuthStore()
const workspaceId = ref<string | null>(null)
const looking = ref(true)
const workspaces = computed(() => auth.user?.workspaces ?? [])
const workspace = computed(
  () => workspaces.value.find((one) => String(one.id) === workspaceId.value) ?? null,
)

let ask = 0
watch(
  () => [props.kind, props.id] as const,
  async ([kind, id]) => {
    const mine = ++ask
    workspaceId.value = null
    looking.value = true
    try {
      // With one workspace there is no other to look in.
      if (workspaces.value.length < 2) return
      const found = await api.holdingWorkspace(kind, id)
      if (mine === ask) workspaceId.value = found.workspace_id
    } catch {
      // None of theirs (404), or not told: the page says that it is not here.
    } finally {
      if (mine === ask) looking.value = false
    }
  },
  { immediate: true },
)

const ALL = {
  thing: { to: '/things', label: 'All things' },
  list: { to: '/lists', label: 'All lists' },
  class: { to: '/classes', label: 'All classes' },
}
const all = computed(() => ALL[props.kind])

// The app draws the page again in the workspace now open, at the same address.
function open() {
  if (workspace.value) auth.setActiveWorkspace(String(workspace.value.id))
}
</script>

<template>
  <Loading v-if="looking" label="Loading…" />
  <NothingHere
    v-else-if="workspace"
    :title="`This ${kind} is in another workspace`"
    :description="`It is in “${workspace.name}”, another of your workspaces.`"
  >
    <template #actions>
      <Button :to="all.to">{{ all.label }}</Button>
      <Button variant="primary" @click="open">Switch and open it</Button>
    </template>
  </NothingHere>
  <NothingHere
    v-else
    :title="`This ${kind} is gone`"
    description="It was deleted, or it was never here."
  >
    <template #actions>
      <Button :to="all.to">{{ all.label }}</Button>
    </template>
  </NothingHere>
</template>
