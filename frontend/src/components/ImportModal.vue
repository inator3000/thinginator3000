<script setup lang="ts">
import { computed, ref, useId, watch, type Component } from 'vue'
import { NIcon } from 'naive-ui'
import { ArchiveOutline, ChevronForwardOutline, CubeOutline } from '@vicons/ionicons5'
import { InteractiveRow, PageCard } from '@inator/ui-kit'
import { Modal } from '@inator/ui-kit/v2'
import { api } from '../api/client'
import ImportFlow from './ImportFlow.vue'
import '../styles/things.css'

// Things → Import…: first what is imported, then that source's own flow. An
// import runs on the server: closing this leaves it running, and opening it
// again goes straight back to an import that is not finished.
type Source = 'thinginator' | 'homebox'

const SOURCES: { key: Source; title: string; description: string; icon: Component }[] = [
  {
    key: 'homebox',
    title: 'Homebox export (.zip)',
    description:
      'Places, things, photos, documents, tags and maintenance from Homebox’s collection export.',
    icon: ArchiveOutline,
  },
  {
    key: 'thinginator',
    title: 'Thinginator export (.zip)',
    description:
      'Things with what they hold, classes, photos, documents and history from ⋮ → Export…',
    icon: CubeOutline,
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
    <PageCard v-if="!source && !checking" flush role="list" aria-label="Import types">
      <InteractiveRow
        v-for="(item, index) in SOURCES"
        :key="item.key"
        role="listitem"
        :last="index === SOURCES.length - 1"
        @activate="source = item.key"
      >
        <template #leading>
          <n-icon :size="24" class="t-brand"><component :is="item.icon" /></n-icon>
        </template>
        <span class="t-line t-strong">{{ item.title }}</span>
        <span class="t-meta">{{ item.description }}</span>
        <template #trailing>
          <n-icon :size="16" class="t-dim"><ChevronForwardOutline /></n-icon>
        </template>
      </InteractiveRow>
    </PageCard>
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
