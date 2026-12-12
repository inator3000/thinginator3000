<script setup lang="ts">
import { computed, ref, useId, watch, type Component } from 'vue'
import { Card, CardRows, Icon, icons, Modal, Row } from '@inator3000/ui-kit/v2'
import { api } from '../api/client'
import ImportFlow from './ImportFlow.vue'
import '../styles/things.css'

// Settings → General → Import (or "Import from a file" on Things): first what is imported, then that source's own flow. An
// import runs on the server: closing this leaves it running, and opening it
// again goes straight back to an import that is not finished.
type Source = 'thinginator' | 'homebox'

const SOURCES: { key: Source; title: string; description: string; icon: Component }[] = [
  {
    key: 'homebox',
    title: 'Homebox export (.zip)',
    description:
      'Places, things, photos, documents, tags and maintenance from Homebox’s collection export.',
    icon: icons.archive,
  },
  {
    key: 'thinginator',
    title: 'Thinginator export (.zip)',
    description:
      'Things with what they hold, classes, photos, documents and history from Settings → General → Export',
    icon: icons.inventory,
  },
]
const TITLES: Record<Source, string> = {
  thinginator: 'Import a Thinginator export',
  homebox: 'Import from Homebox',
}

const show = defineModel<boolean>('show', { required: true })
const emit = defineEmits<{ imported: [] }>()

const source = ref<Source | null>(null)
const checking = ref(false)
// A source's flow says when a request is out; the modal then stays open.
const busy = ref(false)
// The flow's actions are pinned in the modal's footer.
const footerId = `import-footer-${useId()}`
const title = computed(() => (source.value ? TITLES[source.value] : 'What do you import?'))

watch(
  show,
  async (open) => {
    if (!open) return
    busy.value = false
    source.value = null
    checking.value = true
    try {
      const { items } = await api.imports()
      const latest = items[0]
      if (latest && latest.status !== 'done') source.value = latest.source as Source
    } catch {
      // The source's own flow says what is wrong once it is picked.
    } finally {
      checking.value = false
    }
  },
  { immediate: true },
)
</script>

<template>
  <Modal v-model:show="show" :title="title" size="medium" :busy="busy">
    <Card v-if="!source && !checking">
      <CardRows role="list" aria-label="Import types">
        <Row v-for="item in SOURCES" :key="item.key" role="listitem" @activate="source = item.key">
          <template #leading>
            <Icon :size="24" class="t-brand"><component :is="item.icon" /></Icon>
          </template>
          <span class="t-line t-strong">{{ item.title }}</span>
          <span class="t-meta">{{ item.description }}</span>
          <template #trailing>
            <Icon name="forward" :size="16" class="t-dim" />
          </template>
        </Row>
      </CardRows>
    </Card>
    <ImportFlow
      v-else-if="source"
      :source="source"
      back
      :footer-to="`#${footerId}`"
      @back="source = null"
      @close="show = false"
      @busy="(value) => (busy = value)"
      @imported="emit('imported')"
    />
    <template v-if="source" #footer><div :id="footerId" /></template>
  </Modal>
</template>
