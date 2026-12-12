<script setup lang="ts">
import { computed } from 'vue'
import { PageShell } from '@inator3000/ui-kit/v2'
import { useAuthStore } from '../../stores/auth'
import { useSettingsStore } from '../../stores/settings'
import WorkspaceTags from './WorkspaceTags.vue'

// The Tags page of the workspace in use. Everyone in it sees the tags; owners
// and editors change them, as they did in Settings.
const auth = useAuthStore()
const settings = useSettingsStore()
const workspace = computed(() => (auth.activeWorkspaceId ? String(auth.activeWorkspaceId) : ''))
const canEdit = computed(() => !!workspace.value && settings.canEdit())
</script>

<template>
  <PageShell>
    <WorkspaceTags v-if="workspace" :id="workspace" :can-edit="canEdit" />
  </PageShell>
</template>
